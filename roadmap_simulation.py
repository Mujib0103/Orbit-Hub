"""Orbit Simulation Lab: simulasi *andaikan* (what-if) untuk Roadmap Mata Kuliah.

Pertanyaan utamanya: apa yang terjadi pada perjalanan akademikku bila sesuatu tidak
berjalan sesuai rencana?

Empat lapisan sengaja dipisah:
1. Status pribadi asli (``statuses``)     -> hanya dibaca, tidak pernah diubah.
2. Rencana semester asli (``plan``)        -> hanya dibaca, tidak pernah diubah.
3. Skenario andaikan (daftar ``Override``) -> sementara; hidup di URL, tidak disimpan.
4. Hasil simulasi                          -> dihitung ulang dari 1-3 setiap kali diminta.

Semua fungsi murni Python tanpa Flask atau basis data, jadi mudah diuji dan dijelaskan.

Aturan penelusuran dampak:
- Arah sisi tetap ``prasyarat -> mata kuliah lanjutan`` dari dataset; tidak ada relasi baru.
- Dampak menjalar dengan BFS dari setiap masukan skenario. Mata kuliah yang (sungguhan atau
  dalam andaian) sudah lulus DICAPAI tetapi TIDAK diteruskan: kelulusan yang sudah ada tidak
  dibatalkan, jadi dampak tidak menembus mata kuliah itu.
- Beberapa masukan digabung tanpa hitung ganda: setiap mata kuliah dicatat sekali dengan jarak
  terkecil, masukan mana saja yang menjangkaunya, dan satu jalur wakil (bukan semua jalur).

Bahasa hasilnya hati-hati. Relasi di dataset belum diverifikasi sebagai aturan resmi, jadi
hasil berupa "berpotensi terdampak", "rencana perlu ditinjau", atau "prasyarat yang diketahui
belum terpenuhi", bukan keputusan kelayakan registrasi. Jarak di graf bukan jumlah semester.
"""
from dataclasses import dataclass
import hashlib
import json
import re

from roadmap_engine import EVALUATION_LABELS, MAX_PLAN_SEMESTER, STATUS_LABELS, analyse_plan, evaluate_all, recorded_credits

NOT_PASSED = "not_passed"
POSTPONE = "postpone"
COMPLETE = "complete"
KINDS = (NOT_PASSED, POSTPONE, COMPLETE)
NEGATIVE = (NOT_PASSED, POSTPONE)
SLUGS = {NOT_PASSED: "tidak-lulus", POSTPONE: "tunda", COMPLETE: "lulus"}
KIND_OF_SLUG = {slug: kind for kind, slug in SLUGS.items()}
MAX_INPUTS = 12
TOKEN = re.compile(r"([A-Z0-9]{4,16})\.(tidak-lulus|lulus|tunda-(\d{1,2}))")
ALERTS = ("warning", "unknown")
# Urutan "kesiapan menurut daftar sumber": makin besar makin baik. Hanya untuk arah perubahan.
EVALUATION_RANK = {"listed_unmet": 0, "insufficient": 1, "review": 2, "no_listed": 3, "listed_met": 3}
TONE_LABELS = {
    "scenario": "Masukan skenario",
    "conflict": "Rencana perlu ditinjau",
    "unmet": "Prasyarat yang diketahui belum terpenuhi",
    "satisfied": "Prasyarat yang diketahui baru terpenuhi",
    "related": "Berpotensi terdampak",
    "kept": "Sudah lulus, tidak dibatalkan",
}


@dataclass(frozen=True)
class Override:
    """Satu andaian untuk satu mata kuliah. Tidak pernah disimpan; di URL berupa token."""
    code: str
    kind: str
    semester: int | None = None

    @property
    def token(self):
        return f"{self.code}.{SLUGS[self.kind]}" + (f"-{self.semester}" if self.kind == POSTPONE else "")

    def describe(self):
        if self.kind == POSTPONE:
            return f"Ditunda ke semester {self.semester}"
        return "Andaikan tidak lulus" if self.kind == NOT_PASSED else "Andaikan lulus"

    def as_dict(self):
        return {"code": self.code, "kind": self.kind, "semester": self.semester,
                "token": self.token, "label": self.describe()}


# --------------------------------------------------------------------------- lapisan 3: skenario
def make_override(curriculum, code, slug, semester=None):
    """Satu andaian dari isian formulir. Hasil: (Override, None) atau (None, pesan galat)."""
    if code not in curriculum.courses:
        return None, "Pilih mata kuliah dari daftar."
    kind = KIND_OF_SLUG.get(slug)
    if kind is None:
        return None, "Jenis andaian tidak dikenal."
    if kind != POSTPONE:
        return Override(code, kind), None
    try:
        number = int(semester)
    except (TypeError, ValueError):
        return None, "Pilih semester tujuan penundaan."
    if not 1 <= number <= MAX_PLAN_SEMESTER:
        return None, f"Semester tujuan harus 1–{MAX_PLAN_SEMESTER}."
    return Override(code, POSTPONE, number), None


def parse_scenario(tokens, curriculum):
    """Token URL (mis. ``CSGE601021.tidak-lulus``, ``CSGE601021.tunda-5``) -> skenario.

    Hasil: (daftar Override, masalah, catatan).
    - Masalah: masukan tidak sah yang dibuang (format, kode tak dikenal, semester di luar
      1–14, lebih dari ``MAX_INPUTS``).
    - Catatan: andaian ganda untuk mata kuliah yang sama. Satu mata kuliah hanya punya
      satu andaian; yang TERAKHIR dipakai dan menempati posisi yang pertama, jadi hasilnya
      selalu bisa ditebak.
    """
    tokens = [] if tokens is None else tokens
    if not isinstance(tokens, (list, tuple)) or not all(isinstance(t, str) for t in tokens):
        return [], ["Skenario harus berupa daftar teks."], []
    problems, notes = [], []
    if len(tokens) > MAX_INPUTS:
        problems.append(f"Skenario dibatasi {MAX_INPUTS} masukan; {len(tokens) - MAX_INPUTS} masukan terakhir diabaikan.")
        tokens = tokens[:MAX_INPUTS]
    chosen = {}
    for raw in tokens:
        text = raw.strip()
        match = TOKEN.fullmatch(text) if len(text) <= 32 else None
        if not match:
            problems.append(f"Masukan “{text[:32]}” tidak dikenali dan diabaikan.")
            continue
        code, slug, number = match.groups()
        if code not in curriculum.courses:
            problems.append(f"Kode {code} tidak ada di kurikulum ini dan diabaikan.")
            continue
        override, problem = make_override(curriculum, code, "tunda" if number else slug, number)
        if problem:
            problems.append(f"{curriculum.courses[code]['name']}: {problem}")
            continue
        if code in chosen and chosen[code] != override:
            notes.append(f"{curriculum.courses[code]['name']}: andaian sebelumnya diganti dengan "
                         f"“{override.describe().lower()}”.")
        chosen[code] = override
    return list(chosen.values()), problems, notes


def replace_override(overrides, new):
    """Tambah atau ganti andaian untuk satu mata kuliah tanpa mengubah urutan yang lain."""
    result = [o for o in overrides]
    for index, old in enumerate(result):
        if old.code == new.code:
            result[index] = new
            return result
    return result + [new]


def baseline_fingerprint(statuses, plan):
    """Sidik singkat data asli. Bila berubah, hasil simulasi lama sudah basi."""
    text = json.dumps({"statuses": statuses, "plan": plan}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------- keadaan andaikan
def apply_scenario(curriculum, statuses, plan, overrides):
    """Bangun keadaan andaikan dari SALINAN data asli; argumen tidak pernah diubah.

    Hasil: (status andaikan, rencana andaikan, efek per masukan). Andaian yang tidak
    bisa berlaku (mis. "andaikan lulus" untuk yang sudah lulus) tetap dicatat dengan
    alasannya, tetapi tidak mengubah apa pun.
    """
    hyp_statuses = dict(statuses)
    hyp_plan = {code: dict(entry) for code, entry in plan.items()}
    effects = []
    for override in overrides:
        code = override.code
        actual = statuses.get(code, "unknown")
        planned = plan.get(code, {}).get("semester")
        effect = {"override": override, "code": code, "kind": override.kind, "effective": True,
                  "actual": actual, "planned": planned, "planned_after": planned, "note": ""}
        if override.kind == COMPLETE:
            if actual == "passed":
                effect.update(effective=False, note="Catatanmu sudah menandainya lulus, jadi andaian ini tidak mengubah apa pun.")
            else:
                hyp_statuses[code] = "passed"
        elif override.kind == NOT_PASSED:
            # Status nyata "not_started" hanya dipakai untuk menghitung: artinya "belum lulus".
            # Status "gagal" sengaja tidak ada (DECISIONS D16); label yang tampil tetap "andaikan tidak lulus".
            hyp_statuses[code] = "not_started"
            if actual == "passed":
                effect["note"] = ("Catatanmu menandainya lulus. Simulasi tetap mengandaikan belum lulus; "
                                  "mata kuliah lanjutan yang sudah lulus tidak dibatalkan.")
        elif actual == "passed":
            effect.update(effective=False, note="Sudah lulus menurut catatanmu, jadi tidak ada yang bisa ditunda.")
        elif planned is None:
            effect.update(effective=False, note="Belum ada di rencanamu, jadi tidak ada semester yang bisa ditunda. "
                                                "Tambahkan dulu ke Rencana bila ingin membandingkan.")
        elif override.semester <= planned:
            effect.update(effective=False, note=f"Semester tujuan ({override.semester}) tidak setelah semester "
                                                f"rencana ({planned}), jadi bukan penundaan.")
        else:
            hyp_plan[code]["semester"] = override.semester
            effect["planned_after"] = override.semester
            if actual == "in_progress":
                hyp_statuses[code] = "planned"
        effects.append(effect)
    return hyp_statuses, hyp_plan, effects


def _mark_not_passed(curriculum, analysis, failing):
    """analyse_plan menganggap prasyarat yang direncanakan lebih dulu "bergantung pada kelulusannya".
    Untuk prasyarat yang diandaikan tidak lulus, catatan itu menjadi peringatan."""
    if not failing:
        return
    for notes in analysis["notes"].values():
        for index, (kind, other, text) in enumerate(notes):
            if other in failing:
                notes[index] = ("warning", other, f"{curriculum.courses[other]['name']} diandaikan tidak lulus, "
                                                  "jadi prasyarat yang diketahui ini belum terpenuhi.")
    for semester in analysis["semesters"]:
        semester["warnings"] = sum(1 for code in semester["codes"]
                                   for kind, *_ in analysis["notes"][code] if kind in ALERTS)


# --------------------------------------------------------------------------- lapisan 4: hasil
def simulate(curriculum, statuses, plan, overrides, target_credits=None):
    """Hitung hasil simulasi dari data asli + skenario. Tidak menulis apa pun.

    Kompleksitas untuk V mata kuliah, E sisi, k masukan: penelusuran O(k·(V+E)),
    evaluasi prasyarat dan pemeriksaan rencana O(V+E) masing-masing dua kali (asli dan andaikan).
    """
    graph = curriculum.graph
    courses = curriculum.courses
    hyp_statuses, hyp_plan, effects = apply_scenario(curriculum, statuses, plan, overrides)
    by_code = {effect["code"]: effect for effect in effects}
    sources = [effect["code"] for effect in effects if effect["effective"]]
    passed_after = {code for code, status in hyp_statuses.items() if status == "passed"}
    reach = graph.reach_union(sources, stop=passed_after)
    structural = graph.reach_union(sources)

    before_eval = evaluate_all(curriculum, statuses)
    after_eval = evaluate_all(curriculum, hyp_statuses)
    before_plan = analyse_plan(curriculum, plan, statuses, target_credits)
    after_plan = analyse_plan(curriculum, hyp_plan, hyp_statuses, target_credits)
    _mark_not_passed(curriculum, after_plan, {code for code in sources if by_code[code]["kind"] == NOT_PASSED})

    context = {"curriculum": curriculum, "statuses": statuses, "hyp_statuses": hyp_statuses, "plan": plan,
               "hyp_plan": hyp_plan, "by_code": by_code, "reach": reach, "structural": structural,
               "before_eval": before_eval, "after_eval": after_eval,
               "before_notes": before_plan["notes"], "after_notes": after_plan["notes"]}
    impacts = {}
    for code in courses:
        item = _course_impact(context, code)
        if item:
            impacts[code] = item

    groups = _groups(curriculum, impacts)
    return {
        "scenario": [dict(effect["override"].as_dict(), effective=effect["effective"], note=effect["note"],
                          actual=effect["actual"], planned=effect["planned"], planned_after=effect["planned_after"])
                     for effect in effects],
        "impacts": impacts,
        "groups": groups,
        "summary": _summary(curriculum, impacts, reach, structural, by_code),
        "comparison": _comparison(curriculum, statuses, hyp_statuses, before_eval, after_eval, before_plan, after_plan),
        "graph": _graph_payload(graph, impacts, reach, sources, by_code, passed_after),
        # Di hilir secara struktural, tetapi semua jalurnya melewati mata kuliah yang sudah lulus.
        "blocked": sorted(code for code in structural if code not in reach and code not in by_code),
        "baseline": baseline_fingerprint(statuses, plan),
    }


def _names(curriculum, codes):
    return ", ".join(curriculum.courses[code]["name"] for code in codes)


def _course_impact(ctx, code):
    """Penjelasan dampak untuk satu mata kuliah, atau None bila tidak tersentuh skenario."""
    cur = ctx["curriculum"]
    graph = cur.graph
    statuses, hyp_statuses = ctx["statuses"], ctx["hyp_statuses"]
    actual = statuses.get(code, "unknown")
    effect = ctx["by_code"].get(code)
    link = ctx["reach"].get(code)
    before, after = ctx["before_eval"][code], ctx["after_eval"][code]

    prerequisites = graph.direct_prerequisites(code)
    newly_met = [p for p in prerequisites if statuses.get(p, "unknown") != "passed" and hyp_statuses.get(p, "unknown") == "passed"]
    newly_unmet = [p for p in prerequisites if statuses.get(p, "unknown") == "passed" and hyp_statuses.get(p, "unknown") != "passed"]
    touched = [{"code": p, "label": ctx["by_code"][p]["override"].describe()} for p in prerequisites
               if p in ctx["by_code"] and ctx["by_code"][p]["effective"]]
    credits_before, credits_after = before["credits"], after["credits"]
    credits_flip = bool(credits_before) and credits_before["met_by_record"] != credits_after["met_by_record"]
    rank_before, rank_after = EVALUATION_RANK[before["state"]], EVALUATION_RANK[after["state"]]
    worse = bool(newly_unmet) or rank_after < rank_before or (credits_flip and not credits_after["met_by_record"])
    better = bool(newly_met) or rank_after > rank_before or (credits_flip and credits_after["met_by_record"])
    requirement_changed = actual != "passed" and (before["state"] != after["state"] or bool(newly_met)
                                                   or bool(newly_unmet) or credits_flip)

    before_alerts = {(kind, other) for kind, other, _ in ctx["before_notes"].get(code, []) if kind in ALERTS}
    after_alerts = {(kind, other): text for kind, other, text in ctx["after_notes"].get(code, []) if kind in ALERTS}
    new_alerts = [text for key, text in after_alerts.items() if key not in before_alerts]
    resolved = [text for kind, other, text in ctx["before_notes"].get(code, [])
                if kind in ALERTS and (kind, other) not in after_alerts]
    planned_before = ctx["plan"].get(code, {}).get("semester")
    planned_after = ctx["hyp_plan"].get(code, {}).get("semester")
    plan_review = bool(new_alerts) and planned_after is not None and hyp_statuses.get(code) != "passed" and not effect
    if actual == "passed" and not effect:
        resolved, requirement_changed = [], False

    if not (effect or link or requirement_changed or new_alerts or resolved):
        return None

    if effect:
        tone = "scenario"
    elif actual == "passed":
        tone = "kept"
    elif plan_review:
        tone = "conflict"
    elif worse and requirement_changed:
        tone = "unmet"
    elif (better and requirement_changed) or resolved:
        tone = "satisfied"
    else:
        tone = "related"

    sources = []
    if link:
        for source, distance in sorted(link["sources"].items(), key=lambda pair: (pair[1], pair[0])):
            sources.append({"code": source, "distance": distance, "label": ctx["by_code"][source]["override"].describe()})
    relation = None if not link else ("direct" if link["distance"] == 1 else "indirect")
    blocked = not link and not effect and code in ctx["structural"]

    item = {
        "code": code,
        "tone": tone,
        "tone_label": TONE_LABELS[tone],
        "relation": relation,
        "distance": link["distance"] if link else None,
        "via": link["via"] if link else None,
        "sources": sources,
        "path": link["path"] if link else None,
        "blocked": blocked,
        "actual": actual,
        "actual_label": STATUS_LABELS[actual],
        "hypothetical": (effect["override"].describe() if effect and effect["effective"]
                         else "Tidak berubah (andaian tanpa efek)" if effect else "Tidak diubah langsung"),
        "scenario": dict(effect["override"].as_dict(), effective=effect["effective"], note=effect["note"]) if effect else None,
        "requirement": {
            "changed": requirement_changed,
            "direction": "worse" if worse and not better else "better" if better and not worse else "mixed" if worse else "same",
            "before": before["state"], "before_label": EVALUATION_LABELS[before["state"]],
            "after": after["state"], "after_label": EVALUATION_LABELS[after["state"]],
            "newly_met": newly_met, "newly_unmet": newly_unmet, "touched": touched,
            "unmet": after["unmet"], "unknown": after["unknown"], "extra": after["extra"],
            "credits_before": credits_before, "credits_after": credits_after, "credits_changed": credits_flip,
        },
        "plan": {"before": planned_before, "after": planned_after, "review": plan_review,
                 "new_alerts": new_alerts, "resolved": resolved},
    }
    item["brief"] = _brief(cur, item)
    item["reason"] = _reason(cur, item, effect)
    return item


def _brief(cur, item):
    """Satu baris untuk daftar hasil dan label simpul."""
    tone, req = item["tone"], item["requirement"]
    if tone == "scenario":
        return item["scenario"]["note"] or item["scenario"]["label"]
    if tone == "kept":
        return "Sudah lulus · tidak dibatalkan"
    if tone == "conflict":
        return f"Semester {item['plan']['after']} · {item['plan']['new_alerts'][0]}"
    if tone == "unmet":
        if req["newly_unmet"] or req["touched"]:
            return "Prasyarat yang diketahui belum terpenuhi: " + _names(cur, req["newly_unmet"] or [t["code"] for t in req["touched"]])
        return "Syarat yang diketahui belum terpenuhi dalam simulasi"
    if tone == "satisfied":
        if req["newly_met"]:
            more = "" if req["after"] in ("listed_met", "no_listed") else " · masih ada syarat lain"
            return "Prasyarat yang diketahui terpenuhi: " + _names(cur, req["newly_met"]) + more
        return "Catatan rencana atau syarat SKS teratasi dalam simulasi"
    via = cur.courses[item["via"]]["name"]
    return f"Langsung dari {via}" if item["relation"] == "direct" else f"{item['distance']} langkah dari {via}"


def _reason(cur, item, effect):
    """Kalimat "mengapa muncul di hasil" untuk inspektur dampak."""
    tone = item["tone"]
    if tone == "scenario":
        override = effect["override"]
        if not effect["effective"]:
            return effect["note"]
        if override.kind == NOT_PASSED:
            text = ("Masukan skenario: mata kuliah ini diandaikan tidak lulus. Mata kuliah lanjutan yang belum "
                    "lulus ikut ditelusuri; yang sudah lulus tidak dibatalkan.")
            return f"{text} {effect['note']}".strip()
        if override.kind == POSTPONE:
            return (f"Masukan skenario: ditunda dari semester {effect['planned']} ke semester {override.semester}. "
                    "Orbit tidak memindahkan mata kuliah lain secara otomatis.")
        return ("Masukan skenario: mata kuliah ini diandaikan lulus. Itu hanya memenuhi prasyarat yang tercantum; "
                "syarat lain tetap perlu diperiksa.")
    if tone == "kept":
        return ("Sudah lulus menurut catatanmu. Simulasi tidak membatalkan mata kuliah yang sudah lulus, "
                "dan dampak tidak diteruskan melewatinya.")
    if tone == "conflict":
        return (f"Direncanakan di semester {item['plan']['after']}, tetapi dalam simulasi urutan prasyarat yang "
                "diketahui tidak lagi cocok. Rencana perlu ditinjau; Orbit tidak menjadwalkan ulang otomatis.")
    if tone == "unmet":
        return ("Dalam simulasi, prasyarat yang diketahui belum terpenuhi. Ini tidak berarti mata kuliah ini gagal "
                "atau tertutup; rencanamu mungkin perlu disesuaikan.")
    if tone == "satisfied":
        return ("Dalam simulasi, sebagian syarat yang diketahui menjadi terpenuhi. Terpenuhinya prasyarat yang "
                "tercantum bukan jaminan kelayakan registrasi.")
    via = cur.courses[item["via"]]["name"]
    where = "langsung" if item["relation"] == "direct" else f"{item['distance']} langkah ketergantungan"
    return (f"Berpotensi terdampak karena berada {where} di hilir {via}. Menurut catatanmu tidak ada perubahan "
            "persyaratan yang diketahui untuk mata kuliah ini.")


def _groups(curriculum, impacts):
    """Kelompok daftar hasil. Setiap mata kuliah muncul di SATU kelompok saja."""
    def order(item):
        return (item["plan"]["after"] or 99, item["distance"] or 99, curriculum.courses[item["code"]]["name"])
    keys = {"conflict": "review", "unmet": "unmet", "satisfied": "satisfied", "kept": "kept"}
    groups = {name: [] for name in ("review", "unmet", "satisfied", "direct", "indirect", "kept")}
    for item in sorted(impacts.values(), key=order):
        if item["tone"] == "scenario":
            continue
        if item["tone"] == "related":
            groups["direct" if item["relation"] == "direct" else "indirect"].append(item["code"])
        else:
            groups[keys[item["tone"]]].append(item["code"])
    return groups


def _summary(curriculum, impacts, reach, structural, by_code):
    """Angka ringkas. Mata kuliah masukan dan yang sudah lulus tidak dihitung sebagai "terdampak"."""
    affected = [item for code, item in impacts.items() if code not in by_code and item["tone"] != "kept" and item["relation"]]
    changed = [item for code, item in impacts.items() if code not in by_code and item["tone"] != "kept"]
    review = [item for item in changed if item["plan"]["review"]]
    return {
        "inputs": len(by_code),
        "effective": sum(effect["effective"] for effect in by_code.values()),
        "direct": sum(item["relation"] == "direct" for item in affected),
        "indirect_only": sum(item["relation"] == "indirect" for item in affected),
        "related_total": len(affected),
        "plan_review": len(review),
        "plan_review_credits": sum(curriculum.courses[item["code"]]["credits"] or 0 for item in review),
        "requirement_changes": sum(item["requirement"]["changed"] for item in changed),
        "newly_satisfied": sum(item["requirement"]["changed"] and item["requirement"]["direction"] in ("better", "mixed")
                               for item in changed),
        "newly_unmet": sum(item["requirement"]["changed"] and item["requirement"]["direction"] in ("worse", "mixed")
                           for item in changed),
        "unresolved": sum((item["requirement"]["changed"] or item["plan"]["review"])
                          and item["requirement"]["after"] not in ("listed_met", "no_listed") for item in changed),
        "kept": sum(item["tone"] == "kept" for item in impacts.values()),
        "structural_total": sum(code not in by_code for code in structural),
        "blocked": sum(code not in by_code and code not in reach for code in structural),
    }


def _comparison(curriculum, statuses, hyp_statuses, before_eval, after_eval, before_plan, after_plan):
    """Baris sebelum/sesudah. SKS rencana dihitung dari susunan rencana andaikan yang sebenarnya:
    tidak ada SKS yang dikurangi hanya karena mata kuliahnya "berpotensi terdampak"."""
    def open_met(state_of, evaluations):
        return sum(1 for code in curriculum.courses
                   if state_of.get(code, "unknown") != "passed" and evaluations[code]["state"] == "listed_met")
    rows = [
        ("SKS lulus tercatat di roadmap", recorded_credits(curriculum, statuses), recorded_credits(curriculum, hyp_statuses)),
        ("Belum lulus, prasyarat tercantum tampak terpenuhi", open_met(statuses, before_eval), open_met(hyp_statuses, after_eval)),
        ("SKS dalam rencana", before_plan["total_credits"], after_plan["total_credits"]),
        ("Catatan rencana yang perlu dicek", sum(s["warnings"] for s in before_plan["semesters"]),
         sum(s["warnings"] for s in after_plan["semesters"])),
    ]
    before_sem = {s["semester"]: s["credits"] for s in before_plan["semesters"]}
    after_sem = {s["semester"]: s["credits"] for s in after_plan["semesters"]}
    for semester in sorted(set(before_sem) | set(after_sem)):
        if before_sem.get(semester, 0) != after_sem.get(semester, 0):
            rows.append((f"SKS rencana semester {semester}", before_sem.get(semester, 0), after_sem.get(semester, 0)))
    return [{"label": label, "before": before, "after": after, "delta": after - before} for label, before, after in rows]


def _graph_payload(graph, impacts, reach, sources, by_code, passed_after):
    """Data tampilan untuk peta: nada simpul, sisi ASLI yang membawa dampak, dan jalur wakil.
    Sisi hanya diambil dari ``graph.edges``; tidak ada sisi yang dibuat."""
    tags = {"kept": "Lulus · tetap", "conflict": "Cek rencana", "unmet": "Belum terpenuhi", "satisfied": "Baru terpenuhi"}
    nodes = {}
    for code, item in impacts.items():
        if item["tone"] == "scenario":
            scenario = item["scenario"]
            tag = ("Tanpa efek" if not scenario["effective"] else f"Tunda → S{scenario['semester']}"
                   if scenario["kind"] == POSTPONE else "Andai lulus" if scenario["kind"] == COMPLETE else "Tidak lulus")
            nodes[code] = {"tone": "scenario", "kind": scenario["kind"], "inert": not scenario["effective"], "tag": tag}
        else:
            rel = None if not item["relation"] else ("1" if item["relation"] == "direct" else "n")
            tag = tags.get(item["tone"]) or ("Langsung" if rel == "1" else f"{item['distance']} langkah")
            nodes[code] = {"tone": item["tone"], "rel": rel, "tag": tag}
    source_set = set(sources)
    edges = []
    for s, t in graph.edges:
        if t not in reach or not (s in source_set or (s in reach and s not in passed_after)):
            continue
        chain = ({s} if s in source_set else set()) | set(reach.get(s, {}).get("sources", {}))
        tone = "neg" if any(by_code[c]["kind"] in NEGATIVE for c in chain) else "pos"
        edges.append([s, t, tone, s in source_set])
    return {"nodes": nodes, "edges": edges,
            "paths": {code: entry["path"] for code, entry in reach.items()},
            "focus": sorted(set(by_code) | set(reach))}


# --------------------------------------------------------------------------- saran awal
def suggestions(curriculum, statuses, plan, exclude=(), limit=3):
    """Titik awal dari data asli: yang sedang diambil (andaikan tidak lulus), yang direncanakan
    (andaikan ditunda satu semester), lalu mata kuliah belum lulus dengan lanjutan terbanyak."""
    graph = curriculum.graph
    counts = {code: graph.dependency_counts(code)["down_total"] for code in curriculum.courses}
    def weight(code):
        return (-counts[code], curriculum.courses[code]["name"])
    picks = [Override(code, NOT_PASSED) for code in sorted(
        (code for code, status in statuses.items() if status == "in_progress"), key=weight)]
    picks += [Override(code, POSTPONE, plan[code]["semester"] + 1) for code in sorted(
        plan, key=lambda code: (plan[code]["semester"], weight(code)))
        if plan[code]["semester"] < MAX_PLAN_SEMESTER and statuses.get(code) != "passed"]
    picks += [Override(code, NOT_PASSED) for code in sorted(curriculum.courses, key=weight)
              if counts[code] and statuses.get(code, "unknown") != "passed"]
    result, seen = [], set(exclude)
    for override in picks:
        if override.code not in seen:
            seen.add(override.code)
            result.append(override)
        if len(result) == limit:
            break
    return result
