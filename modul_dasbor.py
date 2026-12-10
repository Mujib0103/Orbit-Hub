"""Dasbor Orbit dan Ringkasan Mata Kuliah Terhubung (v3.0).

Rute (blueprint ``dasbor``, prefix ``/dashboard``):
    GET  /dashboard                      Pusat akademik pribadi (data nyata dari semua modul)
    GET  /dashboard/matkul/<kunci>       Satu mata kuliah lintas modul (kunci = kode kurikulum atau m-<hash>)
    POST /dashboard/tautan               Konfirmasi/lepaskan pemetaan catatan -> kode kurikulum
    GET  /dashboard/data-tamu            Pratinjau penyalinan data tamu ke akun
    POST /dashboard/data-tamu            Salin bagian yang dipilih (eksplisit, idempoten)
    GET  /dashboard/sinkron              Keadaan SCELE: nilai (modul akademik) dan tenggat (opsional)
    POST /dashboard/sinkron/tenggat      Ambil tenggat dari kalender SCELE (bila token mengizinkan)
    POST /dashboard/sinkron/tambah       Tambahkan satu tenggat SCELE ke Agenda dengan estimasi pengguna

Dasbor TIDAK menghitung ulang apa pun: IP dari kalkulator.semester, prioritas dan beban dari
focus_engine, kemajuan dan analisis dari modul Roadmap. Semua halaman memakai identitas, CSRF, dan
header privat (no-store) yang sama dengan modul akademik.
"""
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

import academic_sources as sources
import akademik
import modul_focus
import modul_roadmap
import orbit_identity
import orbit_store
import scele_agenda
from akun_scele import SceleTidakTersedia, hapus_token, token_aktif
from course_registry import MATCHED, STATUS_LABELS, manual_key
from data_scele import SesiHabis, api
from focus_engine import dashboard as agenda_dashboard, validate as validate_task, TYPES
from roadmap_analytics import DEFAULT_SCOPE, personal_analysis
from roadmap_engine import STATUS_LABELS as ROADMAP_STATUS, evaluate_course, progress_summary
from roadmap_specialization import ROLE_LABELS, course_fields

bp = Blueprint("dasbor", __name__, url_prefix="/dashboard")
bp.before_request(akademik.verify)
bp.after_request(akademik.private)
RETURN_PREFIXES = ("/dashboard", "/modul/roadmap", "/modul/focus", "/kalkulator", "/scele")
SOURCE_LABELS = {"kalkulator": "Kalkulator IP", "scele": "Kelas SCELE", "agenda": "Agenda"}


# --------------------------------------------------------------------------- bantuan
def safe_return(value):
    """Alamat kembali HANYA ke jalur internal Orbit yang dikenal. Mencegah open redirect."""
    if not value or len(value) > 400 or "\\" in value or any(ord(ch) < 32 for ch in value):
        return None
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or not parts.path.startswith("/") or parts.path.startswith("//"):
        return None
    return value if any(parts.path == p or parts.path.startswith(p + "/") or parts.path.startswith(p + "?")
                        for p in RETURN_PREFIXES) else None


def bundle():
    """Semua sumber untuk pemilik aktif, sekali per permintaan."""
    if "orbit_bundle" in g:
        return g.orbit_bundle
    owner = akademik.owner()
    calc = sources.calculator(owner)
    agenda = sources.agenda(owner)
    roadmap = sources.roadmap()
    reg = sources.registry(roadmap["curriculum"])
    links = sources.personal_links(owner, reg)
    index = sources.course_index(owner, calc, agenda["tasks"], reg, links)
    g.orbit_bundle = {"owner": owner, "calc": calc, "agenda": agenda, "roadmap": roadmap, "reg": reg,
                      "links": links, "index": index}
    return g.orbit_bundle


def grade_view(record, report):
    """Nilai satu catatan Kalkulator, dengan jenisnya dibedakan secara eksplisit."""
    if record["mode"] == "letter" and record.get("letter"):
        return {"kind": "final", "label": "Nilai akhir yang kamu isi", "letter": record["letter"], "value": None}
    if report.get("final") is not None:
        return {"kind": "final", "label": "Nilai akhir tersimpan", "letter": report["letter"], "value": report["final"]}
    if report.get("interim") is not None:
        return {"kind": "estimate", "label": f"Perkiraan sementara dari {report['assessed_weight']}% bobot yang sudah dinilai",
                "letter": report["interim_letter"], "value": report["interim"]}
    return {"kind": "none", "label": "Belum ada nilai tercatat", "letter": None, "value": None}


def course_url(key):
    return url_for("dasbor.course", key=key, kembali=request.full_path.rstrip("?") if safe_return(request.full_path) else None)


@bp.app_template_filter("wib")
def wib(stamp):
    """Cap waktu ISO (UTC, dari orbit_store.now) -> "08/12/2026 13:43 WIB", sama dengan tampilan SCELE lainnya."""
    try:
        moment = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return "—"
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(scele_agenda.WIB).strftime("%d/%m/%Y %H:%M WIB")


@bp.app_context_processor
def orbit_course_links():
    """Tautan "Ringkasan mata kuliah" untuk templat modul lain. Dihitung malas; gagal = tanpa tautan."""
    def for_record(record):
        try:
            return course_url(_key_for("kalkulator", record=record))
        except Exception:   # tautan tambahan tidak boleh merusak halaman modul lain
            return None

    def for_text(text):
        try:
            return course_url(_key_for("agenda", text=text))
        except Exception:
            return None
    return {"orbit_course_for_record": for_record, "orbit_course_for_text": for_text}


def _key_for(source, record=None, text=None):
    data = bundle()
    if source == "kalkulator":
        texts = [record["name"]]
        src = data["calc"]["snapshot"].get("courses", {}).get(record.get("source") or "")
        if src:
            texts += [src.get("name", ""), src.get("short", "")]
        match = data["reg"].resolve(*texts, link=data["links"].get(("kalkulator", record["id"])))
        return match["code"] or manual_key(record["name"])
    match = data["reg"].resolve(text, link=data["links"].get(("agenda", sources.agenda_key(text))))
    return match["code"] or manual_key(text)


# --------------------------------------------------------------------------- dasbor
@bp.get("/")  # alias; url_for memakai /dashboard (aturan di bawah didaftarkan lebih dulu)
@bp.get("")
def index():
    data = bundle()
    calc, agenda, roadmap, reg = data["calc"], data["agenda"], data["roadmap"], data["reg"]
    view = agenda["view"]
    curriculum = roadmap["curriculum"]
    rm = None
    if curriculum is not None:
        progress = roadmap["progress"]
        statuses, plan = progress["statuses"], progress["plan"]
        open_plan = sorted((c for c in plan if statuses.get(c) != "passed"),
                           key=lambda c: (plan[c]["semester"], curriculum.courses[c]["name"]))
        next_sem = plan[open_plan[0]]["semester"] if open_plan else None
        analysis = personal_analysis(curriculum, statuses, plan) if plan else None
        risks = sorted((i for i in (analysis or {}).get("items", {}).values() if i["category"] == "conflict"),
                       key=lambda i: (-len(i["reached"]), curriculum.courses[i["code"]]["name"]))[:3]
        rm = {"summary": progress_summary(curriculum, statuses), "next_semester": next_sem,
              "next": [c for c in open_plan if plan[c]["semester"] == next_sem], "risks": risks,
              "planned_open": len(open_plan), "total": len(curriculum.courses), "statuses": statuses,
              "labels": {code: course["name"] for code, course in curriculum.courses.items()}}
        cat = modul_roadmap.catalogue(curriculum, False)
        fields = []
        for fid in cat["order"]:
            base = cat["base"][fid]
            passed = sum(1 for c in base["closure"] if statuses.get(c) == "passed")
            if passed:
                fields.append({"field": cat["fields"][fid], "passed": passed, "closure": len(base["closure"])})
        rm["galaxy"] = {"installed": bool(cat["order"]), "count": len(cat["order"]),
                        "fields": sorted(fields, key=lambda f: (-f["passed"] / f["closure"], f["field"]["name"]))[:3]}
    courses = []
    for entry in data["index"].values():
        active = [t for t in entry["tasks"] if not t["done"]]
        grades = [grade_view(r, calc["reports"][r["id"]]) for r in entry["records"]]
        courses.append({"entry": entry, "active": len(active), "grades": grades,
                        "status": rm["statuses"].get(entry["code"], "unknown") if rm and entry["code"] else None,
                        "mapping": _mapping_summary(entry)})
    courses.sort(key=lambda c: (not c["entry"]["needs_review"], -c["active"], c["entry"]["name"].lower()))
    empty = not calc["courses"] and not agenda["tasks"] and not (rm and rm["summary"]["known"])
    preview = orbit_identity.guest_transfer_preview(sources.calculator)
    return render_template(
        "dasbor/index.html", profile=orbit_identity.profile(), calc=calc, view=view, week=view["weeks"][0],
        upcoming=[t for t in view["active"]][:5], rm=rm, roadmap_error=roadmap["error"], roadmap_choose=roadmap["choose"], courses=courses,
        scele=sources.scele(calc["snapshot"]), deadlines=orbit_store.last_sync(data["owner"], "tenggat"),
        empty=empty, transfer=preview, status_labels=ROADMAP_STATUS, mapping_labels=STATUS_LABELS,
        today=modul_focus.today())


def _mapping_summary(entry):
    states = [ref["match"]["status"] for ref in entry["refs"]]
    if entry["needs_review"]:
        return "ambigu"
    if entry["code"]:
        return "dikonfirmasi" if "dikonfirmasi" in states else next((s for s in ("kode", "nama", "alias") if s in states), "kode")
    if "tanpa-kurikulum" in states:
        return "tanpa-kurikulum"
    return "manual" if states and all(s == "manual" for s in states) else "tidak-terpetakan"


# --------------------------------------------------------------------------- mata kuliah terhubung
@bp.get("/matkul/<key>")
def course(key):
    data = bundle()
    reg, roadmap, calc = data["reg"], data["roadmap"], data["calc"]
    entry = data["index"].get(key)
    if entry is None:
        if key in reg.courses:
            entry = {"key": key, "code": key, "name": reg.courses[key]["name"], "refs": [], "records": [],
                     "tasks": [], "scele": [], "needs_review": False}
        else:
            abort(404)
    code = entry["code"]
    rm = None
    if code and roadmap["curriculum"] is not None:
        curriculum, derived, progress = roadmap["curriculum"], roadmap["derived"], roadmap["progress"]
        graph = curriculum.graph
        cat = modul_roadmap.catalogue(curriculum, False)
        fields = []
        for fid, name, role in course_fields(cat, code):
            args = {"bidang": fid, "matkul": code}
            if role == "pilihan":
                args["sasaran"] = code          # pilihan hanya masuk jalur bila dijadikan sasaran
            fields.append({"name": name, "role": ROLE_LABELS[role], "url": url_for("roadmap.galaxy", **args)})
        rm = {"course": curriculum.courses[code], "status": progress["statuses"].get(code, "unknown"),
              "planned": progress["plan"].get(code, {}).get("semester"),
              "evaluation": evaluate_course(curriculum, code, progress["statuses"]),
              "before": sorted(graph.before[code], key=lambda c: curriculum.courses[c]["name"]),
              "after": sorted(graph.after[code], key=lambda c: curriculum.courses[c]["name"]),
              "metrics": derived["analytics"][DEFAULT_SCOPE]["metrics"].get(code), "fields": fields,
              "names": {c: curriculum.courses[c]["name"] for c in curriculum.courses}}
    grades = [{"record": r, "report": calc["reports"][r["id"]], "grade": grade_view(r, calc["reports"][r["id"]])}
              for r in entry["records"]]
    task_view = agenda_dashboard(entry["tasks"], modul_focus.today()) if entry["tasks"] else None
    imported = orbit_store.imported_task_ids(data["owner"])
    scele_state = sources.scele(calc["snapshot"])
    query = request.args.get("cari", "").strip()[:60]
    search = [c for c in reg.search(query) if c != code] if query else []
    agenda_text = entry["tasks"][0]["course"] if entry["tasks"] else (reg.courses[code]["name"] if code else entry["name"])
    return render_template(
        "dasbor/course.html", entry=entry, rm=rm, roadmap_choose=roadmap["choose"], grades=grades, tasks=task_view, imported=imported,
        scele=scele_state, search=search, query=query, reg=reg, back=safe_return(request.args.get("kembali")),
        mapping_labels=STATUS_LABELS, matched=MATCHED, source_labels=SOURCE_LABELS, status_labels=ROADMAP_STATUS,
        agenda_text=agenda_text, done=sum(1 for t in entry["tasks"] if t["done"]),
        remaining=round(sum(t["hours"] for t in entry["tasks"] if not t["done"]), 2))


@bp.post("/tautan")
def link():
    data = bundle()
    reg = data["reg"]
    if not reg.program:
        abort(400)
    source, key, choice = request.form.get("source"), request.form.get("source_key", ""), request.form.get("code", "")
    owned = {
        "kalkulator": {r["id"]: r["name"] for r in data["calc"]["courses"]},
        "scele": {cid: s.get("name") or cid for cid, s in data["calc"]["snapshot"].get("courses", {}).items()},
        "agenda": {sources.agenda_key(t["course"]): t["course"] for t in data["agenda"]["tasks"]},
    }.get(source)
    if owned is None or key not in owned:
        abort(404)                                   # hanya catatan milik pemilik aktif yang bisa dipetakan
    label = owned[key]
    if choice == "hapus":
        orbit_store.clear_course_link(data["owner"], reg.program, source, key)
        flash(f"Konfirmasi untuk “{label}” dilepas. Orbit kembali memakai pencocokan persis otomatis.")
    elif choice == "manual":
        orbit_store.set_course_link(data["owner"], reg.program, source, key, "", label)
        flash(f"“{label}” dicatat sebagai mata kuliah manual (di luar kurikulum).")
    elif choice in reg.courses:
        orbit_store.set_course_link(data["owner"], reg.program, source, key, choice, label)
        flash(f"“{label}” dihubungkan ke {reg.courses[choice]['name']} ({choice}).")
    else:
        abort(400)
    g.pop("orbit_bundle", None)
    fresh = bundle()
    target = next((e["key"] for e in fresh["index"].values()
                   if any(r["source"] == source and r["key"] == key for r in e["refs"])), None)
    back = safe_return(request.form.get("kembali"))
    return redirect(url_for(".course", key=target, kembali=back) if target else url_for(".index"), 303)


# --------------------------------------------------------------------------- data tamu
@bp.route("/data-tamu", methods=["GET", "POST"])
def guest_data():
    if not session.get("akun"):
        return redirect(url_for("akun.login"), 303)
    if request.method == "POST":
        parts = {p for p in request.form.getlist("bagian") if p in ("roadmap", "agenda")}
        if not parts or request.form.get("setuju") != "ya":
            flash("Pilih data yang ingin disalin dan centang persetujuan.")
            return redirect(url_for(".guest_data"), 303)
        try:
            result = orbit_identity.guest_transfer(parts)
        except PermissionError as error:
            flash(str(error))
            return redirect(url_for(".guest_data"), 303)
        bits = []
        if "roadmap" in result:
            bits.append(f"{result['roadmap']} catatan Roadmap")
        if "agenda" in result:
            bits.append(f"{result['agenda']} tugas Agenda")
        flash("Disalin ke akunmu: " + ", ".join(bits) + ". Data tamu di browser ini tidak dihapus.")
        if result.get("roadmap_skipped"):
            flash("Roadmap " + ", ".join(result["roadmap_skipped"]) + " dilewati: data akunmu untuk program itu "
                  "tidak bisa dibaca, jadi tidak ditimpa.")
        return redirect(url_for(".guest_data"), 303)
    preview = orbit_identity.guest_transfer_preview(sources.calculator)
    return render_template("dasbor/guest.html", preview=preview, profile=orbit_identity.profile())


# --------------------------------------------------------------------------- SCELE
def _scele_call(http):
    token = token_aktif()
    return lambda name, **params: api(http, token, name, **params)


@bp.get("/sinkron")
def sync_page():
    data = bundle()
    owner = data["owner"]
    state = orbit_store.last_sync(owner, "tenggat")
    links = orbit_store.agenda_links(owner)
    candidates = [c for c in (state or {}).get("summary", {}).get("candidates", []) if c["external_id"] not in links]
    return render_template("dasbor/sync.html", scele=sources.scele(data["calc"]["snapshot"]), state=state,
                           candidates=candidates, links=links, types=TYPES, profile=orbit_identity.profile(),
                           tasks={t["id"]: t for t in data["agenda"]["tasks"]})


def _record(owner, ok, summary):
    with orbit_store.connect(True) as con:
        orbit_store.record_sync(con, owner, "tenggat", ok, summary)


@bp.post("/sinkron/tenggat")
def sync_deadlines():
    if not session.get("akun"):
        return redirect(url_for("akun.login"), 303)
    owner = akademik.owner()
    previous = (orbit_store.last_sync(owner, "tenggat") or {}).get("summary", {})
    keep = {"candidates": previous.get("candidates", [])}
    try:
        with requests.Session() as http:
            call = _scele_call(http)
            functions = scele_agenda.available_functions(call)
            if functions is not None and scele_agenda.CALENDAR not in functions:
                raise scele_agenda.FungsiTidakTersedia
            events, notes, complete = scele_agenda.fetch_events(call, datetime.now(timezone.utc))
    except SesiHabis:
        hapus_token()
        session.clear()
        flash("SCELE meminta login ulang. Tidak ada tugas yang berubah.")
        return redirect(url_for("akun.login"), 303)
    except scele_agenda.FungsiTidakTersedia:
        _record(owner, False, dict(keep, error="Token SCELE-mu tidak mengizinkan membaca kalender "
                                               f"({scele_agenda.CALENDAR}). Tenggat tetap bisa diisi manual di Agenda."))
        flash("SCELE tidak mengizinkan membaca kalender untuk akunmu. Tidak ada tugas yang berubah.")
        return redirect(url_for(".sync_page"), 303)
    except (SceleTidakTersedia, requests.RequestException, KeyError, ValueError, TypeError):
        _record(owner, False, dict(keep, error="SCELE belum bisa dihubungi atau jawabannya tidak dikenali."))
        flash("Tenggat belum bisa diambil dari SCELE. Tidak ada tugas yang berubah.")
        return redirect(url_for(".sync_page"), 303)
    links = orbit_store.agenda_links(owner)
    tasks = {t["id"]: t for t in modul_focus.read_tasks(owner)}
    plan = scele_agenda.plan_sync(events, links, tasks)
    stamp = orbit_store.now()
    exact = {e["external_id"]: e["due_at"] for e in events}
    with orbit_store.connect(True) as con:
        for external, _task_id, _old, new, _name, _due_at in plan["changes"]:
            con.execute("UPDATE agenda_links SET due=? WHERE owner=? AND external_id=?", (new, owner, external))
        for external in plan["seen"]:
            # Cap waktu persis selalu mengikuti SCELE, juga bila tanggal Agenda-nya tidak berubah.
            con.execute("UPDATE agenda_links SET state='ada', last_seen=?, due_at=? WHERE owner=? AND external_id=?",
                        (stamp, exact.get(external), owner, external))
        if complete:
            for external in plan["unseen"]:
                con.execute("UPDATE agenda_links SET state='tidak-terlihat' WHERE owner=? AND external_id=?", (owner, external))
        for external in plan["orphan"]:
            con.execute("UPDATE agenda_links SET state='dihapus-di-agenda' WHERE owner=? AND external_id=?", (owner, external))
        summary = {"candidates": plan["candidates"], "changes": [list(c) for c in plan["changes"]],
                   "unseen": plan["unseen"] if complete else [], "notes": notes, "complete": complete,
                   "found": len(events)}
        orbit_store.record_sync(con, owner, "tenggat", True, summary)
    if plan["changes"]:
        db = modul_focus.connect()
        try:
            for _external, task_id, _old, new, _name, _due_at in plan["changes"]:
                db.execute("UPDATE tasks SET due=? WHERE id=? AND owner=?", (new, task_id, owner))
            db.commit()
        finally:
            db.close()
    flash(f"{len(events)} tenggat ditemukan di kalender SCELE: {len(plan['candidates'])} belum ada di Agenda, "
          f"{len(plan['changes'])} tanggal diperbarui.")
    return redirect(url_for(".sync_page"), 303)


@bp.post("/sinkron/tambah")
def add_deadline():
    owner = akademik.owner()
    state = orbit_store.last_sync(owner, "tenggat") or {}
    external = request.form.get("external_id", "")
    candidate = next((c for c in state.get("summary", {}).get("candidates", []) if c["external_id"] == external), None)
    if candidate is None or external in orbit_store.agenda_links(owner):
        abort(404)
    try:
        # Nama, mata kuliah, dan tanggal dari SCELE (disimpan server); estimasi dari pengguna.
        task = validate_task({"name": candidate["name"], "course": candidate["course_name"], "due": candidate["due"],
                              "kind": request.form.get("kind"), "hours": request.form.get("hours"),
                              "difficulty": request.form.get("difficulty"), "weight": request.form.get("weight", "")})
    except ValueError as error:
        flash(str(error))
        return redirect(url_for(".sync_page", _anchor="c-" + external.replace("/", "-")), 303)
    db = modul_focus.connect()
    try:
        cur = db.execute("INSERT INTO tasks(owner,name,course,kind,due,hours,difficulty,weight) VALUES(?,?,?,?,?,?,?,?)",
                         (owner, *(task[k] for k in ("name", "course", "kind", "due", "hours", "difficulty", "weight"))))
        task_id = cur.lastrowid
        db.commit()
    finally:
        db.close()
    with orbit_store.connect(True) as con:
        con.execute("INSERT OR IGNORE INTO agenda_links (owner, external_id, task_id, scele_course, due, state, last_seen, due_at) "
                    "VALUES (?,?,?,?,?,?,?,?)", (owner, external, task_id, candidate["course_id"], candidate["due"], "ada",
                                                 orbit_store.now(), candidate.get("due_at")))
    flash(f"“{task['name']}” ditambahkan ke Agenda dengan estimasimu.")
    return redirect(url_for(".sync_page"), 303)
