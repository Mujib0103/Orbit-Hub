"""Blueprint Roadmap Mata Kuliah: halaman eksplorasi, API kecil, dan status pribadi.

Identitas pemilik SAMA dengan Kalkulator IP (``akademik.owner``): akun SCELE yang
sedang masuk atau cookie tamu ``orbit_tamu``. Tidak ada identitas baru.
Status dan rencana disimpan di ``instance/roadmap.sqlite3`` (milik modul ini),
terpisah dari basis data modul lain. Logika akademik ada di ``roadmap_engine``.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from flask import (Blueprint, abort, current_app, jsonify, redirect, render_template,
                   request, session, url_for)

import akademik
from kalkulator import calculate
from roadmap_engine import (EVALUATION_LABELS, MAX_PLAN_SEMESTER, STATUS_LABELS, STATUSES, CurriculumError,
                            analyse_plan, clean_plan, clean_statuses, evaluate_all,
                            evaluate_course, filter_courses, focus_layout, load_curriculum,
                            merge_statuses, normalise, overview_layout, progress_summary,
                            search_courses)

bp = Blueprint("roadmap", __name__, url_prefix="/modul/roadmap")
# Sesi SCELE yang kedaluwarsa, CSRF, header privat, dan cookie tamu mengikuti modul akademik.
bp.before_request(akademik.verify)
bp.after_request(akademik.private)

DATA_DIR = Path(__file__).resolve().parent / "data" / "roadmap"
DEMO_PATH = DATA_DIR / "demo_curriculum.json"
ALIASES_PATH = DATA_DIR / "aliases.json"
SCHEMA = """CREATE TABLE IF NOT EXISTS roadmap_progress (
    owner TEXT NOT NULL,
    program TEXT NOT NULL,
    statuses TEXT NOT NULL,
    plan TEXT NOT NULL,
    settings TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (owner, program))"""
_cache = {}
# Mode ruang kerja. Dibawa lewat ?tampilan= agar tautan, riwayat browser, dan formulir
# tanpa JavaScript kembali ke mode yang sama. Nilai lain jatuh ke Peta.
WORKSPACES = ("peta", "daftar", "rencana")


def workspace_mode(value):
    return value if value in WORKSPACES else "peta"


# --------------------------------------------------------------------------- data kurikulum
def dataset_path():
    configured = current_app.config.get("ORBIT_ROADMAP_DATA")
    return Path(configured) if configured else Path(current_app.instance_path) / "roadmap" / "curriculum.json"


def wants_demo():
    source = request.get_json(silent=True) if request.is_json else None
    value = (source or {}).get("kurikulum") if isinstance(source, dict) else None
    return (value or request.values.get("kurikulum")) == "demo"


def load(demo):
    """(kurikulum, data turunan, pesan galat). Hasil disimpan di memori sampai berkas berubah."""
    path = DEMO_PATH if demo else dataset_path()
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return None, None, None
    cached = _cache.get(str(path))
    if cached and cached[0] == stamp:
        return cached[1], cached[2], None
    try:
        curriculum = load_curriculum(path, ALIASES_PATH)
    except (OSError, ValueError, CurriculumError) as error:
        return None, None, str(error)
    derived = {
        "layout": overview_layout(curriculum),
        "relations": {code: {"up": curriculum.graph.prerequisites(code),
                             "down": curriculum.graph.dependents(code)} for code in curriculum.courses},
        "focus": {code: focus_layout(curriculum, code) for code in curriculum.courses},
    }
    _cache[str(path)] = (stamp, curriculum, derived)
    return curriculum, derived, None


def required_curriculum():
    curriculum, derived, _ = load(wants_demo())
    if curriculum is None:
        abort(404)
    return curriculum, derived


# --------------------------------------------------------------------------- penyimpanan
def store_path():
    configured = current_app.config.get("ORBIT_ROADMAP_DB")
    return Path(configured) if configured else Path(current_app.instance_path) / "roadmap.sqlite3"


def clean_settings(raw):
    target = raw.get("target_credits") if isinstance(raw, dict) else None
    return {"target_credits": target if type(target) is int and 1 <= target <= 40 else None}


def parse_row(row, curriculum):
    if not row:
        return {"statuses": {}, "plan": {}, "settings": clean_settings({})}
    try:
        statuses, plan, settings = (json.loads(value) for value in row)
    except ValueError:
        statuses, plan, settings = {}, {}, {}
    return {"statuses": clean_statuses(statuses, curriculum), "plan": clean_plan(plan, curriculum),
            "settings": clean_settings(settings)}


def read_progress(curriculum):
    """Baca tanpa menulis apa pun: GET tidak membuat berkas atau tabel."""
    path = store_path()
    if not path.exists():
        return parse_row(None, curriculum)
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
            row = con.execute("SELECT statuses, plan, settings FROM roadmap_progress WHERE owner=? AND program=?",
                              (akademik.owner(), curriculum.program)).fetchone()
    except sqlite3.Error:
        row = None
    return parse_row(row, curriculum)


def change_progress(curriculum, mutate):
    """Baca, ubah, dan tulis dalam satu transaksi. Koneksi selalu ditutup."""
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    owner = akademik.owner()
    with closing(sqlite3.connect(path, timeout=10)) as con:
        con.execute(SCHEMA)
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT statuses, plan, settings FROM roadmap_progress WHERE owner=? AND program=?",
                          (owner, curriculum.program)).fetchone()
        progress = parse_row(row, curriculum)
        message = mutate(progress)
        con.execute(
            "INSERT INTO roadmap_progress VALUES (?,?,?,?,?,?) ON CONFLICT(owner, program) DO UPDATE SET "
            "statuses=excluded.statuses, plan=excluded.plan, settings=excluded.settings, updated_at=excluded.updated_at",
            (owner, curriculum.program, json.dumps(progress["statuses"]), json.dumps(progress["plan"]),
             json.dumps(progress["settings"]), datetime.now(timezone.utc).isoformat(timespec="seconds")))
        con.commit()
    return progress, message


# --------------------------------------------------------------------------- integrasi kalkulator
def calculator_matches(curriculum, code):
    """Catatan Kalkulator IP milik pemilik yang sama dengan nama, alias, atau kode PERSIS sama.

    Nama yang cocok ke lebih dari satu mata kuliah diabaikan. Status roadmap tidak
    pernah diubah otomatis dari sini.
    """
    path = Path(current_app.config.get("ORBIT_DB") or Path(current_app.instance_path) / "akademik.sqlite3")
    if not path.exists():
        return []
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
            records, snapshot, _ = akademik.read(con)
    except (sqlite3.Error, ValueError, KeyError, TypeError):
        return []
    keys = {}
    for other, course in curriculum.courses.items():
        for text in [course["name"], other] + curriculum.aliases.get(other, []):
            keys.setdefault(normalise(text), set()).add(other)
    found = []
    for record in records:
        name = normalise(record.get("name", ""))
        codes = set(keys.get(name, set())) | {c for c in curriculum.courses if c.lower() in name.split()}
        if codes != {code}:
            continue
        report = calculate(record, akademik.course_source(record, snapshot))
        final = (record.get("mode") == "letter" and bool(record.get("letter"))) or report.get("final") is not None
        found.append({
            "id": record["id"], "name": record["name"], "sks": record.get("sks"),
            "letter": report.get("letter") or (report.get("interim_letter") if not final else ""),
            "final": final, "scele": bool(record.get("source")),
        })
    return found


# --------------------------------------------------------------------------- tampilan
def course_view(curriculum, derived, code, progress):
    statuses = progress["statuses"]
    relations = derived["relations"][code]
    def sort(items):
        return sorted(items, key=lambda pair: (pair[1], curriculum.courses[pair[0]]["name"]))
    return {
        "course": curriculum.courses[code],
        "status": statuses.get(code, "unknown"),
        "evaluation": evaluate_course(curriculum, code, statuses),
        "up_direct": [c for c, d in sort(relations["up"].items()) if d == 1],
        "up_indirect": sort([(c, d) for c, d in relations["up"].items() if d > 1]),
        "down_direct": [c for c, d in sort(relations["down"].items()) if d == 1],
        "down_indirect": sort([(c, d) for c, d in relations["down"].items() if d > 1]),
        "planned": progress["plan"].get(code),
        "calculator": calculator_matches(curriculum, code),
    }


def common_context(curriculum, progress, demo):
    return {
        "cur": curriculum,
        "demo": demo,
        "statuses": progress["statuses"],
        "status_labels": STATUS_LABELS,
        "status_order": STATUSES,
        "plan": progress["plan"],
        "analysis": analyse_plan(curriculum, progress["plan"], progress["statuses"],
                                 progress["settings"]["target_credits"]),
        "progress": progress_summary(curriculum, progress["statuses"]),
        "max_semester": MAX_PLAN_SEMESTER,
        "settings": progress["settings"],
        "workspace": workspace_mode(request.args.get("tampilan")),
    }


def state_payload(curriculum, derived, progress, demo, code=None, message=None):
    """Jawaban JSON setelah perubahan: status, evaluasi, dan potongan HTML yang diperbarui."""
    context = common_context(curriculum, progress, demo)
    evaluations = evaluate_all(curriculum, progress["statuses"])
    html = {"plan": render_template("roadmap/_plan.html", **context),
            "stats": render_template("roadmap/_stats.html", **context)}
    if code:
        html["detail"] = render_template("roadmap/_detail.html", **context,
                                         view=course_view(curriculum, derived, code, progress))
    return {
        "statuses": progress["statuses"],
        "evaluations": {c: e["state"] for c, e in evaluations.items()},
        "plan": {c: e["semester"] for c, e in progress["plan"].items()},
        "message": message,
        "html": html,
    }


def client_payload(curriculum, derived, progress, demo, selected):
    evaluations = evaluate_all(curriculum, progress["statuses"])
    base = {"kurikulum": "demo"} if demo else {}
    return {
        "program": curriculum.program,
        "demo": demo,
        "csrf": session.get("csrf"),
        "urls": {
            "detail": url_for(".detail", code="__CODE__", **base),
            "path": url_for(".path", **base),
            "search": url_for(".search", **base),
            "status": url_for(".status"),
            "plan": url_for(".plan"),
            "importLocal": url_for(".import_local"),
        },
        "courses": [{
            "code": c["code"], "name": c["name"], "credits": c["credits"], "kind": c["state"],
            "elective": c["elective"], "semester": c["semester"], "cluster": c["cluster"],
            "extra": bool(c["extra_requirements"]),
        } for c in curriculum.courses.values()],
        "edges": curriculum.graph.edges,
        "layout": derived["layout"],
        "relations": derived["relations"],
        "focus": derived["focus"],
        "statuses": progress["statuses"],
        "evaluations": {c: e["state"] for c, e in evaluations.items()},
        "plan": {c: e["semester"] for c, e in progress["plan"].items()},
        "selected": selected,
        "statusLabels": STATUS_LABELS,
        "evaluationLabels": EVALUATION_LABELS,
    }


def grouped_codes(curriculum, codes):
    """Kelompok daftar: semester 1..n lalu pilihan per klaster. Urutan nama di tiap kelompok."""
    groups = {}
    for code in codes:
        course = curriculum.courses[code]
        if course["elective"]:
            key = (1, course["cluster"] or "Tanpa klaster", f"Pilihan · {course['cluster'] or 'Tanpa klaster'}")
        elif course["semester"] is None:
            key = (0, 99, "Tanpa semester")
        else:
            key = (0, course["semester"], f"Semester {course['semester']}")
        groups.setdefault(key, []).append(code)
    return [(key[2], sorted(items, key=lambda c: curriculum.courses[c]["name"]),
             sum(curriculum.courses[c]["credits"] or 0 for c in items)) for key, items in sorted(groups.items())]


# --------------------------------------------------------------------------- rute
@bp.get("/")
def index():
    demo = request.args.get("kurikulum") == "demo"
    curriculum, derived, error = load(demo)
    if curriculum is None:
        return render_template("roadmap/missing.html", error=error, dataset=dataset_path().name), 200
    progress = read_progress(curriculum)
    filters = {key: request.args.get(key, "").strip()[:80] for key in ("q", "semester", "jenis", "klaster", "status")}
    if filters["status"] not in STATUSES:
        filters["status"] = ""
    codes = filter_courses(curriculum, progress["statuses"], filters["q"], filters["semester"],
                           filters["jenis"], filters["klaster"], filters["status"])
    selected = request.args.get("matkul")
    if selected not in curriculum.courses:
        selected = None
    context = common_context(curriculum, progress, demo)
    return render_template(
        "roadmap/index.html", **context,
        filters=filters, groups=grouped_codes(curriculum, curriculum.codes), matching=set(codes), shown=len(codes),
        clusters=sorted({c["cluster"] for c in curriculum.courses.values() if c["cluster"]}),
        semesters=sorted({c["semester"] for c in curriculum.courses.values() if c["semester"] and not c["elective"]}),
        evaluations=evaluate_all(curriculum, progress["statuses"]), relations=derived["relations"],
        view=course_view(curriculum, derived, selected, progress) if selected else None,
        payload=client_payload(curriculum, derived, progress, demo, selected))


@bp.get("/matkul/<code>")
def detail(code):
    curriculum, derived = required_curriculum()
    if code not in curriculum.courses:
        abort(404)
    progress = read_progress(curriculum)
    return render_template("roadmap/_detail.html", **common_context(curriculum, progress, wants_demo()),
                           view=course_view(curriculum, derived, code, progress))


@bp.get("/cari")
def search():
    curriculum, _ = required_curriculum()
    query = request.args.get("q", "")[:80]
    codes = search_courses(curriculum, query, limit=len(curriculum.courses))
    return jsonify(query=query, results=[{"code": c, "name": curriculum.courses[c]["name"]} for c in codes])


@bp.get("/jalur")
def path():
    curriculum, _ = required_curriculum()
    origin, target = request.args.get("dari", ""), request.args.get("ke", "")
    if origin not in curriculum.courses or target not in curriculum.courses:
        return jsonify(error="Pilih mata kuliah asal dan tujuan dari daftar."), 400
    graph = curriculum.graph
    route = graph.shortest_path(origin, target) if origin != target else None
    reverse = graph.shortest_path(target, origin) if route is None and origin != target else None
    shortest, total = graph.count_paths(origin, target) if route else (0, 0)
    result = {"origin": origin, "target": target, "path": route, "reverse": reverse,
              "steps": len(route) - 1 if route else None, "shortest_count": shortest, "total_count": total,
              "same": origin == target}
    result["html"] = render_template("roadmap/_path.html", cur=curriculum, result=result)
    return jsonify(result)


def submitted():
    data = request.get_json(silent=True) if request.is_json else request.form
    if not hasattr(data, "get"):
        abort(400)
    return data


def respond(curriculum, derived, progress, code, message):
    demo = wants_demo()
    if request.is_json:
        return jsonify(state_payload(curriculum, derived, progress, demo, code, message))
    args = {"kurikulum": "demo"} if demo else {}
    if code:
        args["matkul"] = code
    mode = workspace_mode(request.form.get("tampilan"))
    if mode != "peta":
        args["tampilan"] = mode
    return redirect(url_for(".index", **args, _anchor="detail" if code else "rencana"), 303)


def bad_request(message):
    if request.is_json:
        return jsonify(error=message), 422
    abort(400)


@bp.post("/status")
def status():
    curriculum, derived = required_curriculum()
    data = submitted()
    code, value = data.get("code"), data.get("status")
    if code not in curriculum.courses or value not in STATUSES:
        return bad_request("Mata kuliah atau status tidak dikenal.")

    def apply(progress):
        if value == "unknown":
            progress["statuses"].pop(code, None)
        else:
            progress["statuses"][code] = value
        return f"Status {curriculum.courses[code]['name']}: {STATUS_LABELS[value]}."
    progress, message = change_progress(curriculum, apply)
    return respond(curriculum, derived, progress, code, message)


def remove_from_plan(progress, code):
    entry = progress["plan"].pop(code, None)
    if entry and progress["statuses"].get(code) == "planned":
        # Kembalikan status sebelum direncanakan; status lain (mis. lulus) tidak diubah.
        if entry["prior"] in ("unknown", "planned"):
            progress["statuses"].pop(code, None)
        else:
            progress["statuses"][code] = entry["prior"]


@bp.post("/rencana")
def plan():
    curriculum, derived = required_curriculum()
    data = submitted()
    action, code = data.get("aksi"), data.get("code")
    try:
        semester = int(data.get("semester")) if data.get("semester") not in (None, "") else None
    except (TypeError, ValueError):
        return bad_request("Semester harus berupa angka.")
    if action in ("tambah", "pindah", "hapus") and code not in curriculum.courses:
        return bad_request("Mata kuliah tidak dikenal.")
    if action in ("tambah", "pindah") and (semester is None or not 1 <= semester <= MAX_PLAN_SEMESTER):
        return bad_request(f"Pilih semester 1–{MAX_PLAN_SEMESTER}.")
    if action == "target":
        try:
            raw = data.get("target")
            target = int(raw) if raw not in (None, "") else None
        except (TypeError, ValueError):
            return bad_request("Target SKS harus berupa angka.")
        if target is not None and not 1 <= target <= 40:
            return bad_request("Target SKS per semester harus 1–40.")
    elif action not in ("tambah", "pindah", "hapus", "kosongkan"):
        return bad_request("Aksi rencana tidak dikenal.")
    if action == "kosongkan" and data.get("konfirmasi") not in ("ya", True):
        return bad_request("Konfirmasi dulu sebelum mengosongkan rencana.")

    def apply(progress):
        plan_ = progress["plan"]
        if action == "tambah" or (action == "pindah" and code in plan_):
            if code in plan_:
                plan_[code]["semester"] = semester
            else:
                current = progress["statuses"].get(code, "unknown")
                plan_[code] = {"semester": semester, "prior": current}
                if current in ("unknown", "not_started"):
                    progress["statuses"][code] = "planned"
            return f"{curriculum.courses[code]['name']} direncanakan di semester {semester}."
        if action == "hapus":
            remove_from_plan(progress, code)
            return f"{curriculum.courses[code]['name']} dikeluarkan dari rencana."
        if action == "kosongkan":
            for other in list(plan_):
                remove_from_plan(progress, other)
            return "Rencana dikosongkan. Status lulus dan sedang diambil tidak diubah."
        if action == "target":
            progress["settings"]["target_credits"] = target
            return "Target SKS disimpan sebagai preferensi pribadi." if target else "Target SKS dihapus."
        raise ValueError
    try:
        progress, message = change_progress(curriculum, apply)
    except ValueError:
        return bad_request("Mata kuliah ini belum ada di rencana.")
    return respond(curriculum, derived, progress, code if action in ("tambah", "pindah", "hapus") else None, message)


@bp.post("/impor-lokal")
def import_local():
    """Jalur migrasi dari kontrak penyimpanan browser (roadmap.course_statuses).

    Hanya mengisi mata kuliah yang statusnya masih belum diketahui di server.
    """
    curriculum, derived = required_curriculum()
    data = submitted()
    incoming = clean_statuses(data.get("statuses"), curriculum)
    if not incoming:
        return bad_request("Tidak ada status valid untuk diimpor.")

    def apply(progress):
        progress["statuses"], added = merge_statuses(progress["statuses"], incoming)
        return f"{added} status dari browser ini ditambahkan. Status yang sudah ada tidak ditimpa."
    progress, message = change_progress(curriculum, apply)
    return respond(curriculum, derived, progress, None, message)
