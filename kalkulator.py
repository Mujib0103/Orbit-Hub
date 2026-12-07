"""Aturan perhitungan nilai mata kuliah, target C, dan IP semester."""
from decimal import Decimal as D, InvalidOperation
from fractions import Fraction
from uuid import uuid4
import re
import unicodedata
from math import isfinite

SCALE = [(85, "A", 4), (80, "A-", 3.7), (75, "B+", 3.3), (70, "B", 3),
         (65, "B-", 2.7), (60, "C+", 2.3), (55, "C", 2), (40, "D", 1), (0, "E", 0)]
POINTS = {letter: D(str(points)) for _, letter, points in SCALE} | {"T": D(0)}
LETTERS = list(POINTS) + ["I", "BS"]
ZERO, HUNDRED = D(0), D(100)

# Examples to edit against the lecturer's assessment plan.
SCHEMES = {
    "ujian": ("Berbasis ujian", [("Kuis", 20, 4), ("UTS", 35, 1), ("UAS", 45, 1)]),
    "praktikum": ("Praktikum", [("Lab", 45, 6), ("Laporan", 25, 3), ("Ujian praktik", 30, 1)]),
    "proyek": ("Proyek & presentasi", [("Proposal", 15, 1), ("Progres proyek", 25, 2),
                                       ("Presentasi", 20, 1), ("Proyek akhir", 40, 1)]),
}


def uid():
    return uuid4().hex


def num(value, label, maximum=100, integer=False):
    if value in ("", None):
        return None
    try:
        n = D(str(value).replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"{label} harus berupa angka.") from None
    if not n.is_finite() or not isfinite(float(n)) or n < 0 or (maximum is not None and n > maximum) or (integer and n != int(n)):
        limits = f"0–{maximum}" if maximum is not None else "angka positif atau nol"
        raise ValueError(f"Periksa {label.lower()} ({limits}).")
    return int(n) if integer else (truncate(n) if label == "Nilai" else float(n))


def text_field(value, default):
    if not isinstance(value, str):
        raise ValueError("Periksa nama pada formulir.")
    return value.strip()[:400] or default


def validate(raw):
    if not isinstance(raw, dict) or raw.get("mode") not in ("components", "letter", "published"):
        raise ValueError("Mode penilaian belum valid.")
    sks = num(raw.get("sks"), "SKS", 100, True)
    if sks == 0:
        raise ValueError("SKS minimal 1.")
    letter = raw.get("letter", "")
    if letter and letter not in LETTERS:
        raise ValueError("Nilai huruf belum valid.")
    if not isinstance(raw.get("groups"), list):
        raise ValueError("Jenis penilaian belum valid.")
    used_ids, refs, groups = set(), set(), []
    def identifier(obj):
        key = obj.get("id")
        if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", key) or key in used_ids:
            raise ValueError("Identitas baris tidak valid. Muat ulang halaman.")
        used_ids.add(key)
        return key
    for g in raw["groups"]:
        if not isinstance(g, dict) or not isinstance(g.get("items"), list):
            raise ValueError("Daftar nilai belum valid.")
        items = []
        for i in g["items"]:
            if not isinstance(i, dict):
                raise ValueError("Nilai belum valid.")
            ref = i.get("ref") or ""
            if not isinstance(ref, str) or len(ref) > 300 or (ref and ref in refs):
                raise ValueError("Satu nilai SCELE hanya boleh dipakai satu kali.")
            refs.add(ref)
            items.append(dict(id=identifier(i), name=text_field(i.get("name", ""), "Penilaian"),
                              manual=num(i.get("manual"), "Nilai", maximum=None), ref=ref,
                              override=bool(ref) and i.get("override") is True))
        best = num(g.get("best"), "Jumlah terbaik", 10000, True)
        if best == 0:
            raise ValueError("Isi jumlah terbaik minimal 1 atau kosongkan untuk memakai semua.")
        groups.append(dict(id=identifier(g), name=text_field(g.get("name", ""), "Penilaian"),
                           weight=num(g.get("weight"), "Bobot", maximum=None), best=best, items=items))
    return dict(name=text_field(raw.get("name", ""), "Mata kuliah"), sks=sks,
                mode=raw["mode"], letter=letter, groups=groups,
                weights_complete=raw.get("weights_complete") is True)


def item(name, ref=""):
    return dict(id=uid(), name=name, ref=ref, manual=None)


def group(name, weight=None, count=1, best=None):
    return dict(id=uid(), name=name, weight=weight, best=best,
                items=[item(f"{name} {i+1}" if count > 1 else name) for i in range(count)])


def make_course(name, preset, source=""):
    groups = []
    sks = None
    if preset in SCHEMES:
        groups = [group(label, weight, count) for label, weight, count in SCHEMES[preset][1]]
    elif preset == "ddp":
        groups = [group("Kuis", 10, 15, 10), group("Lab", 10, 10),
                  group("UTS", 30), group("UAS", 40), group("Proyek akhir", 15)]
        sks = 4
    elif preset == "prepost":
        groups = [group("Pre-class Quiz", 12, 12, 12), group("Post-class Quiz", 28, 7, 7),
                  group("UTS", 30), group("UAS", 30)]
    return dict(id=uid(), name=name, sks=sks, source=source, mode="components",
                letter="", groups=groups)


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", s).lower()).strip()


def kind(name):
    for pattern, label in [(r"pre\s*(?:class|quiz|kuis)", "Pre-class Quiz"),
                           (r"post\s*(?:class|quiz|kuis)", "Post-class Quiz"),
                           (r"\b(uts|midterm|ujian tengah)", "UTS"), (r"\b(uas|final exam|ujian akhir)", "UAS"),
                           (r"\b(proyek|proje[ck]t?|tugas akhir|final project)", "Proyek akhir"),
                           (r"\b(lab|praktikum)", "Lab"), (r"\b(quiz|kuis)", "Kuis"),
                           (r"\b(tugas|assignment)", "Tugas")]:
        if re.search(pattern, norm(name)):
            return label
    return ""


def merge_grades(course, source):
    """Link new gradebook leaves once. Existing mappings and manual values survive refreshes."""
    groups = course["groups"]
    known = set(course.get("ignored", [])) | {i["ref"] for g in groups for i in g["items"] if i["ref"]}
    for row in source.get("grades", []):
        if row.get("score") is None or row["ref"] in known:
            continue
        known.add(row["ref"])
        name = row["name"]
        label = row.get("category") or kind(name) or name
        exact = [i for g in groups for i in g["items"] if not i["ref"] and norm(i["name"]) == norm(name)]
        if len(exact) == 1:
            exact[0]["ref"] = row["ref"]
            continue
        # Match numbered preset slots even when a lecturer uses an English spelling.
        family = kind(name)
        found = next((g for g in groups if norm(g["name"]) == norm(label)), None)
        if not found and family:
            found = next((g for g in groups if norm(g["name"]) == norm(family)), None)
        if not found:
            found = group(label, None, 0)
            groups.append(found)
        # SCELE can call a manual slot "Lab 6" by the name "Lab 06".
        nums = re.findall(r"\d+", name)
        slot = None
        if len(nums) == 1:
            number = nums[0].lstrip("0")
            matches = [i for i in found["items"] if not i["ref"]
                       and [n.lstrip("0") for n in re.findall(r"\d+", i["name"])] == [number]]
            if len(matches) == 1:
                slot = matches[0]
        if slot is None and len(found["items"]) == 1 and norm(found["items"][0]["name"]) == norm(found["name"]):
            only = found["items"][0]
            if not only["ref"] and only["manual"] is None:
                slot = only
        if slot is None:
            slot = item(name)
            found["items"].append(slot)
        slot.update(name=name, ref=row["ref"])

    # Equal leaf weights agree with a simple category mean. Unequal weights
    # require a separate group per weight or a policy supplied by the lecturer.
    rows = {r["ref"]: r for r in source.get("grades", [])}
    for g in groups:
        if g["weight"] is not None or not g["items"]:
            continue
        linked = [rows.get(i["ref"], {}) for i in g["items"]]
        if any("category_weight" in row for row in linked):
            categories = {r.get("category") for r in linked}
            weights = {r.get("category_weight") for r in linked}
            if len(categories) == 1 and len(weights) == 1 and None not in weights:
                g["weight"] = weights.pop()
            continue
        weights = [rows.get(i["ref"], {}).get("effective_weight") for i in g["items"]]
        if all(w is not None and w >= 0 for w in weights) and len(set(weights)) == 1:
            total = round(sum(weights), 8)
            if total > 0 and isfinite(total):
                g["weight"] = total


def dec(n):
    return D(str(n))


def truncate(n):
    """Potong setelah dua desimal. Pecahan dipertahankan selama perhitungan."""
    number = n if isinstance(n, Fraction) else Fraction(str(n))
    cents = int(number * 100)
    if cents % 100 == 0:
        return cents // 100
    return float(D(cents).scaleb(-2))


def letter_for(n):
    return next(letter for cut, letter, _ in SCALE if n >= cut)


def calculate(course, source=None):
    source = source or {}
    rows = {r["ref"]: r for r in source.get("grades", [])}
    report = dict(letter="", points=None, quality=None, final=None, groups=[], issues=[],
                  minimum=None, maximum=None, advice="", weight=0, ready=False)
    weighted = []
    assessed_weight = Fraction(0)
    earned = Fraction(0)
    report.update(interim=None, interim_letter="", assessed_weight=0, unallocated=None)
    for g in course["groups"]:
        values = []
        named = []
        for i in g["items"]:
            official = rows.get(i["ref"], {}).get("score")
            score = i["manual"] if i.get("override") or official is None else official
            if score is not None:
                points = Fraction(str(truncate(score)))
                values.append(points)
                named.append((points, i["name"]))
        count = len(g["items"])
        keep = g["best"] or count
        pending = count - len(values)
        w = Fraction(str(g["weight"] or 0))
        values.sort(reverse=True)
        chosen = values[:keep]
        score_sum = sum(chosen, Fraction(0))
        avg = score_sum / len(chosen) if chosen else None
        detail = dict(id=g["id"], name=g["name"], count=count, pending=pending, weight=g["weight"],
                      score_sum=truncate(score_sum), used_count=len(chosen),
                      mean=truncate(avg) if avg is not None else None, keep=keep,
                      contribution=truncate(avg*w/100)
                      if chosen and g["weight"] is not None else None,
                      selected=[{"name": name, "score": float(v)} for v,name in
                                sorted(named, key=lambda pair: pair[0], reverse=True)[:keep]] if g["best"] else [],
                      target=None)
        report["groups"].append(detail)
        if g["weight"] is None:
            report["issues"].append(f'Isi bobot {g["name"]}.')
        elif w > 0 and (not count or keep > count):
            report["issues"].append(f'Lengkapi jumlah penilaian {g["name"]} sesuai aturan terbaik.')
        if w and chosen:
            # Each assessed category contributes its current mean once, at its full weight.
            assessed_weight += w
            earned += avg * w
        if w and count and keep <= count:
            weighted.append((values, pending, keep, w, detail))
    weights = sum((dec(g["weight"] or 0) for g in course["groups"]), ZERO)
    report["weight"] = truncate(weights)
    mode = course["mode"]
    if mode == "letter":
        report["issues"] = [] if course["letter"] else ["Pilih nilai huruf atau status akademik."]
        report["letter"] = course["letter"]
    elif mode == "published":
        total = course.get("saved_final")
        report["issues"] = [] if total is not None else ["Nilai akhir belum tersimpan."]
        if total is not None:
            report.update(final=total, letter=letter_for(dec(total)))
    else:
        if assessed_weight:
            current = earned / assessed_weight
            report.update(interim=truncate(current), interim_letter=letter_for(current),
                          assessed_weight=truncate(assessed_weight))
        if weights == 0:
            report["issues"].append("Isi minimal satu bobot di atas 0%.")
        elif weights < 100 and not course.get("weights_complete"):
            # Show a conditional plan while the student is still listing assessments.
            remainder = HUNDRED - weights
            rest = {"weight": truncate(remainder), "target": None}
            report["unallocated"] = rest
            weighted.append(([], 1, 1, Fraction(remainder), rest))
        if not report["issues"]:
            def evaluate(targets):
                result = Fraction(0)
                for (known, missing, k, w, _), target in zip(weighted, targets):
                    selected = sorted(known + [target]*missing, reverse=True)[:k]
                    result += sum(selected, Fraction(0)) * w / (100*k)
                return min(100, result)
            low = evaluate([0]*len(weighted))
            high = evaluate([100]*len(weighted))
            report.update(minimum=truncate(low), maximum=truncate(high))
            if not any(missing for _, missing, *_ in weighted):
                report.update(final=truncate(low), letter=letter_for(low), advice="complete")
            elif low >= 55:
                report["advice"] = "secured"
                for _, missing, _, _, detail in weighted:
                    if missing:
                        detail["target"] = 0
            else:
                if high < 55:
                    # One pending group alone could reach 55 at this upper bound.
                    hi = min(1 + int(5500*k/(w*min(k, missing)))
                             for _, missing, k, w, _ in weighted if missing)
                    lo = 101
                    def targets(score):
                        return [score] * len(weighted)
                    report["advice"] = "impossible"  # Without extra credit.
                else:
                    observed = [score for values, *_ in weighted for score in values]
                    prior = sum(observed)/len(observed) if observed else Fraction(55)
                    # Two prior observations shrink sparse categories towards the course mean.
                    baseline = [min(100, int((sum(v) + 2*prior)/(len(v) + 2))) for v, *_ in weighted]
                    def targets(shift):
                        return [max(0, min(100, b + shift)) for b in baseline]
                    lo, hi = -100, 100
                    report["advice"] = "plan"
                while lo < hi:
                    mid = (lo + hi) // 2
                    if evaluate(targets(mid)) >= 55:
                        hi = mid
                    else:
                        lo = mid + 1
                for entry, target in zip(weighted, targets(lo)):
                    if entry[1]:
                        entry[4]["target"] = target
    letter = report["letter"]
    if letter in POINTS:
        report["points"] = float(POINTS[letter])
        if course["sks"]:
            report.update(ready=True, quality=truncate(POINTS[letter]*course["sks"]))
    return report


def semester(courses, reports):
    credits = passed = registered = 0
    quality = ZERO
    estimate_credits = 0
    estimate_quality = ZERO
    for c, r in zip(courses, reports):
        registered += c["sks"] or 0
        if r["ready"]:
            credits += c["sks"]
            quality += dec(r["quality"])
            if r["points"] >= 2:
                passed += c["sks"]
        elif c["sks"] and r["interim_letter"]:
            estimate_credits += c["sks"]
            estimate_quality += POINTS[r["interim_letter"]] * c["sks"]
    estimate = truncate((quality + estimate_quality)/(credits + estimate_credits)) if estimate_credits else None
    return dict(registered=registered, credits=credits, passed=passed, quality=truncate(quality),
                estimate=estimate, estimate_credits=credits + estimate_credits,
                ip=truncate(quality/credits) if credits else None,
                pending=sum(not r["ready"] for r in reports))
