"""Orbit Career Galaxy (v2.3): katalog bidang minat dan jalur akademiknya.

Pertanyaan yang dijawab: "aku tertarik pada bidang X; mata kuliah mana yang relevan, apa fondasinya,
dan prasyarat apa yang benar-benar dibutuhkan pilihan yang kuincar?"

Empat konsep sengaja dipisah:
- FONDASI   : kurasi Orbit. Pengetahuan yang mendukung bidang (mis. aljabar linear untuk AI).
- INTI      : kurasi Orbit. Isi mata kuliahnya langsung tentang bidang itu.
- PILIHAN   : kurasi Orbit. Mata kuliah pilihan untuk dijelajahi. TIDAK pernah dianggap wajib;
              hanya pilihan yang dipilih pengguna sebagai SASARAN yang ikut ke jalur.
- PRASYARAT : dihitung, bukan dikurasi. Prasyarat (langsung atau tidak) dari fondasi + inti + sasaran
              yang bukan bagian kurasi bidang. Dibutuhkan menurut graf, tetapi bukan pokok bidangnya.

Relevansi bidang adalah kurasi yang bisa dijelaskan (alasan + istilah bukti yang diperiksa terhadap
dataset), bukan relasi prasyarat. Relasi prasyarat selalu diambil dari graf dataset; modul ini tidak
pernah membuat sisi baru. Bidang adalah jalur eksplorasi, bukan peminatan resmi atau jaminan kerja.

Semua fungsi murni Python (tanpa Flask dan tanpa basis data). Algoritma graf memakai ulang
``roadmap_analytics`` (penutupan prasyarat, subgraf terinduksi, profil jalur) dan ``roadmap_engine``.
"""
import json
import re
from pathlib import Path

from roadmap_analytics import pathway_profile, prerequisite_closure, ranking, subgraph
from roadmap_engine import STATUSES

ROLES = ("fondasi", "inti", "pilihan")
ROLE_LABELS = {
    "fondasi": "Fondasi",
    "inti": "Inti bidang",
    "pilihan": "Pilihan peminatan",
    "sasaran": "Pilihan sasaranmu",
    "prasyarat": "Prasyarat pendukung",
}
ROLE_HINTS = {
    "fondasi": "Pengetahuan pendukung bidang ini (kurasi Orbit).",
    "inti": "Isinya langsung tentang bidang ini (kurasi Orbit).",
    "pilihan": "Pilihan untuk dijelajahi; tidak wajib untuk bidang ini.",
    "sasaran": "Pilihan yang kamu tandai sebagai sasaran.",
    "prasyarat": "Tidak dikurasi untuk bidang ini, tetapi menjadi prasyarat (langsung atau tidak) jalur pilihanmu menurut graf.",
}
MAX_TARGETS = 12
FIELD_ID = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?")
PALETTES = ("lavender", "zamrud", "biru", "tembaga", "magenta", "es", "emas", "nila")
PATTERNS = ("pita", "arus", "kisi", "perisai", "pusaran", "awan", "logam", "segi")
# Kunci metadata akademik SETELAH dinormalisasi roadmap_engine (learningOutcomes -> outcomes).
EVIDENCE_SOURCES = (("topics", "topik"), ("description", "deskripsi"), ("outcomes", "capaian pembelajaran"),
                    ("sub_outcomes", "sub-capaian pembelajaran"))


class CatalogueError(ValueError):
    """Berkas katalog tidak bisa dibaca sama sekali (bukan JSON, struktur dasar salah)."""


# --------------------------------------------------------------------------- memuat katalog
def read_catalogue(path):
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as error:
        # strerror saja: pesan ini bisa tampil di halaman, jadi lokasi berkas tidak ikut disebut.
        raise CatalogueError(f"Katalog bidang tidak bisa dibaca: {error.strerror or 'galat berkas'}.") from error
    except ValueError as error:
        raise CatalogueError(f"Katalog bidang bukan JSON yang sah: {error}") from error
    if not isinstance(raw, dict) or not isinstance(raw.get("bidang"), list):
        raise CatalogueError("Katalog bidang harus berisi daftar 'bidang'.")
    return raw


def _text(value):
    if isinstance(value, list):
        return " \n ".join(str(item) for item in value)
    return str(value or "")


def _squash(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def find_evidence(course, term):
    """Cari istilah bukti di metadata akademik mata kuliah. Hasil: nama sumber atau None."""
    academic = course.get("academic") or {}
    needle = _squash(term)
    if not needle:
        return None
    for key, label in EVIDENCE_SOURCES:
        if needle in _squash(_text(academic.get(key))):
            return label
    return None


def build_catalogue(raw, curriculum):
    """Validasi katalog terhadap kurikulum yang terpasang. Tidak pernah mengganti kode yang hilang.

    Hasil: {"program", "synthetic", "fields": {id: bidang}, "order": [id...], "issues": [teks...],
    "installed": True, "error": None}.
    Mata kuliah dengan kode tak dikenal, peran tak dikenal, atau peran "pilihan" untuk mata kuliah
    wajib dibuang dari bidangnya dan dicatat di ``issues``. Bukti yang tidak ditemukan di dataset
    juga dicatat; mata kuliahnya tetap ada tetapi buktinya ditandai belum terverifikasi.
    """
    issues = []
    if raw.get("program") not in (None, curriculum.program):
        return {"program": raw.get("program"), "synthetic": bool(raw.get("sintetis")), "fields": {}, "order": [],
                "issues": [f"Katalog untuk program {raw.get('program')}, bukan {curriculum.program}."],
                "installed": True, "error": None}
    fields, order = {}, []
    for index, item in enumerate(raw["bidang"]):
        if not isinstance(item, dict):
            issues.append(f"Bidang ke-{index + 1} bukan objek dan diabaikan.")
            continue
        fid = item.get("id")
        if not isinstance(fid, str) or not FIELD_ID.fullmatch(fid):
            issues.append(f"Bidang ke-{index + 1} tidak punya id yang sah dan diabaikan.")
            continue
        if fid in fields:
            issues.append(f"Id bidang {fid} ganda; yang kedua diabaikan.")
            continue
        field = _build_field(item, fid, curriculum, issues)
        fields[fid] = field
        order.append(fid)
    return {"program": curriculum.program, "synthetic": bool(raw.get("sintetis")), "fields": fields,
            "order": order, "issues": issues, "installed": True, "error": None}


def _build_field(item, fid, curriculum, issues):
    name = str(item.get("nama") or fid)
    visual = item.get("visual") if isinstance(item.get("visual"), dict) else {}
    field = {
        "id": fid,
        "name": name,
        "name_en": str(item.get("nama_en") or ""),
        "summary": str(item.get("ringkas") or ""),
        "competencies": [str(c) for c in item.get("kompetensi") or [] if isinstance(c, str)][:8],
        "note": str(item.get("catatan") or "") or None,
        "visual": {
            "palette": visual.get("palet") if visual.get("palet") in PALETTES else PALETTES[0],
            "pattern": visual.get("pola") if visual.get("pola") in PATTERNS else PATTERNS[0],
            "rings": min(3, max(0, int(visual.get("cincin", 1)))) if str(visual.get("cincin", 1)).isdigit() else 1,
            "tilt": max(-40, min(40, visual.get("miring", 0))) if isinstance(visual.get("miring", 0), (int, float)) else 0,
        },
        "courses": {},
        "by_role": {role: [] for role in ROLES},
        "missing": [],
    }
    for entry in item.get("matkul") or []:
        if not isinstance(entry, dict):
            issues.append(f"{name}: entri mata kuliah bukan objek dan diabaikan.")
            continue
        code, role = entry.get("kode"), entry.get("peran")
        if code not in curriculum.courses:
            field["missing"].append(str(code))
            issues.append(f"{name}: kode {code} tidak ada di kurikulum ini; tidak diganti dengan mata kuliah lain.")
            continue
        course = curriculum.courses[code]
        if code in field["courses"]:
            issues.append(f"{name}: {code} tercantum dua kali; entri kedua diabaikan.")
            continue
        if role not in ROLES:
            issues.append(f"{name}: peran '{role}' untuk {code} tidak dikenal; mata kuliah diabaikan.")
            continue
        if role == "pilihan" and not course["elective"]:
            issues.append(f"{name}: {code} berstatus {course['state']} di dataset, jadi tidak boleh disebut pilihan.")
            continue
        listed = entry.get("nama")
        if listed and _squash(listed) != _squash(course["name"]):
            issues.append(f"{name}: nama {code} di katalog ('{listed}') berbeda dengan dataset ('{course['name']}'). "
                          "Periksa apakah mata kuliahnya masih sama.")
        why = str(entry.get("alasan") or "").strip()
        if len(why) < 20:
            issues.append(f"{name}: alasan untuk {code} terlalu pendek.")
        evidence = []
        for term in entry.get("bukti") or []:
            source = find_evidence(course, str(term))
            evidence.append({"term": str(term), "source": source})
            if source is None:
                issues.append(f"{name}: bukti '{term}' tidak ditemukan di metadata {code}.")
        field["courses"][code] = {"role": role, "why": why, "evidence": evidence}
        field["by_role"][role].append(code)
    for role in ROLES:
        field["by_role"][role].sort(key=lambda code: _sort_key(curriculum, code))
    return field


def _sort_key(curriculum, code):
    course = curriculum.courses[code]
    return (course["semester"] or 99, course["name"], code)


MISSING_CATALOGUE = "Katalog bidang belum dipasang."


def load_catalogue(path, curriculum):
    """Baca + validasi. Tidak pernah fatal dan tidak pernah menebak bidang.

    ``installed`` False berarti berkas tidak ada (``error`` None) atau tidak bisa dibaca (``error``
    berisi alasannya, tanpa lokasi berkas). Katalog asli tidak ikut Git, jadi keadaan ini normal
    di salinan baru: halaman Galaksi lalu menampilkan petunjuk pemasangan, bukan bidang kosong.
    """
    empty = {"program": curriculum.program, "synthetic": False, "fields": {}, "order": [], "installed": False}
    if not Path(path).is_file():
        return {**empty, "issues": [MISSING_CATALOGUE], "error": None}
    try:
        raw = read_catalogue(path)
    except CatalogueError as error:
        return {**empty, "issues": [str(error)], "error": str(error)}
    return build_catalogue(raw, curriculum)


def course_fields(catalogue, code):
    """Bidang yang memuat sebuah mata kuliah: [(id, nama, peran)], urut katalog."""
    return [(fid, catalogue["fields"][fid]["name"], catalogue["fields"][fid]["courses"][code]["role"])
            for fid in catalogue["order"] if code in catalogue["fields"][fid]["courses"]]


# --------------------------------------------------------------------------- jalur
def clean_targets(field, raw):
    """Sasaran = mata kuliah PILIHAN di bidang ini, tanpa duplikat, paling banyak MAX_TARGETS."""
    problems, targets = [], []
    electives = set(field["by_role"]["pilihan"])
    for code in raw or []:
        if not isinstance(code, str) or len(code) > 16:
            problems.append("Sasaran tidak dikenali dan diabaikan.")
            continue
        if code not in electives:
            problems.append(f"{code} bukan pilihan peminatan di bidang {field['name']} dan diabaikan.")
            continue
        if code not in targets:
            targets.append(code)
    if len(targets) > MAX_TARGETS:
        problems.append(f"Sasaran dibatasi {MAX_TARGETS}; sisanya diabaikan.")
        targets = targets[:MAX_TARGETS]
    return targets, problems


def role_of(field, pathway, code):
    """Peran tampilan: sasaran > peran kurasi > prasyarat pendukung."""
    if code in pathway["targets"]:
        return "sasaran"
    if code in field["courses"]:
        return field["courses"][code]["role"]
    return "prasyarat"


def build_pathway(curriculum, field, targets=()):
    """Jalur bidang untuk fondasi + inti + sasaran yang dipilih.

    - ``anchor``   = fondasi ∪ inti ∪ sasaran.
    - ``closure``  = anchor ∪ semua prasyaratnya (BFS mundur; roadmap_analytics.prerequisite_closure).
    - ``support``  = closure − kurasi bidang  (prasyarat pendukung, dihitung).
    - ``optional`` = pilihan kurasi yang BELUM dipilih sebagai sasaran. Tidak ikut closure.
    - ``edges``    = sisi asli dataset di antara mata kuliah yang ditampilkan (subgraf terinduksi).
    Kompleksitas: O(V+E) per mata kuliah anchor untuk penutupan, O(V+E) untuk urutan topologis.
    """
    graph = curriculum.graph
    roles = field["by_role"]
    targets = [code for code in targets if code in field["courses"] and field["courses"][code]["role"] == "pilihan"]
    anchor = list(dict.fromkeys(roles["fondasi"] + roles["inti"] + targets))
    closure = prerequisite_closure(graph, anchor)
    curated = set(field["courses"])
    support = sorted(closure - curated, key=lambda code: _sort_key(curriculum, code))
    optional = [code for code in roles["pilihan"] if code not in targets]
    shown = closure | set(optional)
    inside = subgraph(graph, closure)
    order = inside.topological_order()
    cycle = inside.find_cycle() if order is None else None
    extra = []
    for code in sorted(closure, key=lambda code: _sort_key(curriculum, code)):
        course = curriculum.courses[code]
        if course["extra_requirements"] or course["minimum_credits"]:
            extra.append({"code": code, "texts": list(course["extra_requirements"]),
                          "minimum_credits": course["minimum_credits"]})
    outside = {code: [p for p in graph.before[code] if p not in closure] for code in optional}
    return {
        "field": field["id"],
        "targets": targets,
        "anchor": anchor,
        "closure": closure,
        "support": support,
        "optional": optional,
        "shown": shown,
        "edges": graph.induced_edges(shown),
        "order": order,
        "cycle": cycle,
        "extra": extra,
        "outside": {code: codes for code, codes in outside.items() if codes},
    }


def credit_total(curriculum, codes):
    """(jumlah SKS yang diketahui, banyak mata kuliah tanpa data SKS)."""
    known = [curriculum.courses[code]["credits"] for code in codes]
    return sum(c for c in known if c is not None), sum(1 for c in known if c is None)


def depth_columns(curriculum, pathway):
    """Kolom tata letak: kedalaman terpanjang di dalam penutupan (prasyarat selalu di kiri).

    Pilihan opsional ditaruh satu kolom setelah prasyaratnya yang ditampilkan. Bila ada siklus,
    kolom memakai semester rekomendasi agar tetap terbaca (tidak ada sisi yang dibuang).
    """
    graph = curriculum.graph
    closure = pathway["closure"]
    depth = {}
    if pathway["order"] is not None:
        for code in pathway["order"]:
            depth[code] = max([depth[p] + 1 for p in graph.before[code] if p in closure] or [0])
    else:
        for code in closure:
            depth[code] = max(0, (curriculum.courses[code]["semester"] or 1) - 1)
    for code in pathway["optional"]:
        depth[code] = max([depth[p] + 1 for p in graph.before[code] if p in depth and p in closure] or [0])
    return depth


ROLE_ORDER = {"fondasi": 0, "prasyarat": 1, "inti": 2, "sasaran": 3, "pilihan": 4}


def pathway_layout(curriculum, field, pathway, node_w=196, node_h=58, gap_x=56, gap_y=12, pad=8):
    """Koordinat SVG untuk tampilan Jalur (dirender server, jadi juga berfungsi tanpa JavaScript)."""
    depth = depth_columns(curriculum, pathway)
    columns = {}
    for code in depth:
        columns.setdefault(depth[code], []).append(code)
    nodes = {}
    for col, codes in columns.items():
        codes.sort(key=lambda code: (ROLE_ORDER[role_of(field, pathway, code)],) + _sort_key(curriculum, code))
        for row, code in enumerate(codes):
            nodes[code] = {"x": pad + col * (node_w + gap_x), "y": pad + row * (node_h + gap_y), "col": col, "row": row,
                           "role": role_of(field, pathway, code)}
    width = pad * 2 + (max(columns, default=0) + 1) * (node_w + gap_x) - gap_x
    height = pad * 2 + max((len(c) for c in columns.values()), default=0) * (node_h + gap_y) - gap_y
    edges = []
    for a, b in pathway["edges"]:
        if a not in nodes or b not in nodes:
            continue
        x1, y1 = nodes[a]["x"] + node_w, nodes[a]["y"] + node_h / 2
        x2, y2 = nodes[b]["x"], nodes[b]["y"] + node_h / 2
        bend = max(24, (x2 - x1) / 2)
        edges.append({"from": a, "to": b, "optional": b in pathway["optional"],
                      "d": f"M{x1:.0f} {y1:.0f} C{x1 + bend:.0f} {y1:.0f} {x2 - bend:.0f} {y2:.0f} {x2:.0f} {y2:.0f}"})
    return {"nodes": nodes, "edges": edges, "width": max(width, node_w + pad * 2), "height": max(height, node_h + pad * 2),
            "node_w": node_w, "node_h": node_h}


# --------------------------------------------------------------------------- kemajuan pribadi
def pathway_progress(curriculum, field, pathway, statuses):
    """Kemajuan pada kelompok yang penyebutnya jelas. Status asli dibaca apa adanya.

    Kelompok: fondasi, inti, sasaran (hanya pilihan yang DIPILIH), prasyarat pendukung.
    Pilihan yang belum dipilih tidak pernah masuk penyebut; yang sudah lulus disebut terpisah.
    "Belum diketahui" dihitung sendiri, tidak pernah sebagai tidak lulus.
    """
    groups = []
    for key, codes in (("fondasi", field["by_role"]["fondasi"]), ("inti", field["by_role"]["inti"]),
                       ("sasaran", pathway["targets"]), ("prasyarat", pathway["support"])):
        counts = {status: 0 for status in STATUSES}
        for code in codes:
            counts[statuses.get(code, "unknown")] += 1
        passed = [code for code in codes if statuses.get(code) == "passed"]
        credits, unknown_credits = credit_total(curriculum, codes)
        passed_credits, _ = credit_total(curriculum, passed)
        groups.append({"key": key, "label": ROLE_LABELS[key], "total": len(codes), "counts": counts,
                       "passed": len(passed), "credits": credits, "passed_credits": passed_credits,
                       "unknown_credits": unknown_credits, "codes": list(codes)})
    path_codes = sorted(pathway["closure"])
    credits, unknown_credits = credit_total(curriculum, path_codes)
    passed = [code for code in path_codes if statuses.get(code) == "passed"]
    return {
        "groups": groups,
        "total": len(path_codes),
        "passed": len(passed),
        "credits": credits,
        "passed_credits": credit_total(curriculum, passed)[0],
        "unknown_credits": unknown_credits,
        "unknown": sum(1 for code in path_codes if statuses.get(code, "unknown") == "unknown"),
        "optional_passed": [code for code in pathway["optional"] if statuses.get(code) == "passed"],
        "empty": not any(statuses.get(code, "unknown") != "unknown" for code in field["courses"]),
    }


# --------------------------------------------------------------------------- perbandingan
def compare_fields(curriculum, field_a, field_b, targets_a=(), targets_b=(), statuses=None):
    """Perbandingan dua bidang dengan himpunan kode kanonis.

    Dua lapis yang tidak dicampur:
    - kurasi  : semua mata kuliah yang dikurasi di masing-masing bidang (termasuk pilihan opsional);
    - jalur   : penutupan prasyarat dari fondasi + inti + sasaran (yang benar-benar dibutuhkan graf).
    """
    statuses = statuses or {}
    path_a = build_pathway(curriculum, field_a, targets_a)
    path_b = build_pathway(curriculum, field_b, targets_b)

    def split(a, b):
        out = {}
        for key, codes in (("shared", a & b), ("only_a", a - b), ("only_b", b - a)):
            ordered = sorted(codes, key=lambda code: _sort_key(curriculum, code))
            credits, unknown = credit_total(curriculum, ordered)
            out[key] = {"codes": ordered, "credits": credits, "unknown_credits": unknown,
                        "passed": sum(1 for code in ordered if statuses.get(code) == "passed")}
        return out

    curated = split(set(field_a["courses"]), set(field_b["courses"]))
    pathway = split(path_a["closure"], path_b["closure"])
    union = len(set(field_a["courses"]) | set(field_b["courses"]))
    return {"a": field_a["id"], "b": field_b["id"], "curated": curated, "pathway": pathway,
            "path_a": path_a, "path_b": path_b, "curated_union": union}


# --------------------------------------------------------------------------- analisis bidang
def field_analysis(curriculum, field, pathway, global_metrics):
    """Pengaruh struktural di dalam jalur bidang, dibandingkan dengan pengaruh global (v2.2).

    Memakai ``pathway_profile``: subgraf terinduksi penutupan prasyarat, lalu ukuran yang sama dengan
    v2.2 (jangkauan hilir, betweenness, rantai terpanjang). "Menuju sasaran" = sasaran eksplisit (atau,
    bila belum ada sasaran, mata kuliah inti) yang terjangkau dari mata kuliah itu di graf penuh.
    """
    profile = pathway_profile(curriculum, pathway["anchor"])
    names = {code: curriculum.courses[code]["name"] for code in curriculum.courses}
    goal = set(pathway["targets"] or field["by_role"]["inti"])
    within = {code: profile["profile"][code]["within"]["down_total"] for code in profile["closure"]}
    rows = ranking(within, names)
    reach_goal = {code: sorted(goal & set(curriculum.graph.dependents(code)),
                               key=lambda c: _sort_key(curriculum, c)) for code in profile["closure"]}
    for row in rows:
        code = row["code"]
        row["global"] = global_metrics[code]["down_total"]
        row["between"] = profile["profile"][code]["within"]["betweenness"]
        row["goal"] = reach_goal[code]
    chain = profile["analysis"]["global_chain"]
    return {"rows": rows, "values": within, "goal": sorted(goal, key=lambda c: _sort_key(curriculum, c)),
            "goal_is_targets": bool(pathway["targets"]), "chain": chain, "acyclic": profile["analysis"]["acyclic"],
            "max": max(within.values(), default=0)}


# --------------------------------------------------------------------------- simulasi
def simulation_overlap(curriculum, statuses, plan, code, pathway_codes, simulate, make_override):
    """Dampak "andaikan tidak lulus" (mesin Simulation Lab v2.1) yang beririsan dengan jalur bidang.

    Fungsi simulasi diberikan pemanggil agar modul ini tidak bergantung pada urutan impor; tidak ada
    yang ditulis ke catatan pribadi.
    """
    override, problem = make_override(curriculum, code, "tidak-lulus")
    if problem:
        return None
    result = simulate(curriculum, statuses, plan, [override])
    affected = set(result["impacts"]) - {code}
    inside = sorted(affected & set(pathway_codes), key=lambda c: _sort_key(curriculum, c))
    return {"total": len(affected), "in_pathway": inside, "blocked": len(result["blocked"]),
            "passed_kept": statuses.get(code) == "passed"}
