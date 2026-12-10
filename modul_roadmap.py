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
import re
import sqlite3

from flask import (Blueprint, abort, current_app, flash, jsonify, redirect, render_template,
                   request, session, url_for)

import akademik
from kalkulator import calculate
from roadmap_engine import (EVALUATION_LABELS, MAX_PLAN_SEMESTER, STATUS_LABELS, STATUSES, CurriculumError,
                            analyse_plan, clean_plan, clean_statuses, evaluate_all,
                            evaluate_course, filter_courses, focus_layout, load_curriculum,
                            merge_statuses, normalise, overview_layout, progress_summary,
                            read_json, search_courses)
from roadmap_simulation import (MAX_INPUTS, POSTPONE, SLUGS, TONE_LABELS, make_override, parse_scenario,
                                replace_override, simulate, suggestions)
from roadmap_analytics import (DEFAULT_METRIC, DEFAULT_SCOPE, METRICS, SCOPES, build_view, fmt, personal_analysis,
                               structural_analysis)
from roadmap_specialization import (MAX_TARGETS, ROLE_HINTS, ROLE_LABELS, ROLES, build_pathway, clean_targets,
                                    compare_fields, course_fields, credit_total, field_analysis, load_catalogue,
                                    pathway_layout, pathway_progress, role_of, simulation_overlap)

bp = Blueprint("roadmap", __name__, url_prefix="/modul/roadmap")
# Sesi SCELE yang kedaluwarsa, CSRF, header privat, dan cookie tamu mengikuti modul akademik.
bp.before_request(akademik.verify)
bp.after_request(akademik.private)

DATA_DIR = Path(__file__).resolve().parent / "data" / "roadmap"
DEMO_PATH = DATA_DIR / "demo_curriculum.json"
ALIASES_PATH = DATA_DIR / "aliases.json"
# Katalog bidang sintetis untuk kurikulum demo (ikut Git). Katalog untuk kurikulum asli memuat label
# turunan dataset, jadi ia dipasang per komputer di instance/ seperti datasetnya (lihat catalogue_path).
DEMO_SPECIALIZATIONS_PATH = DATA_DIR / "demo_specializations.json"
# Career Galaxy: tampilan galaksi (kanvas), jalur (graf SVG dari server), dan banding (dua bidang).
GALAXY_VIEWS = ("galaksi", "jalur", "banding")
# Asal yang boleh diminta untuk "kembali ke Galaksi" dari Simulasi atau formulir rencana.
GALAXY_ORIGINS = {"galaksi": "galaksi", "galaksi-jalur": "jalur"}
SCHEMA = """CREATE TABLE IF NOT EXISTS roadmap_progress (
    owner TEXT NOT NULL,
    program TEXT NOT NULL,
    statuses TEXT NOT NULL,
    plan TEXT NOT NULL,
    settings TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (owner, program))"""
# Program studi yang dipilih sendiri oleh pemilik (SCELE tidak memberi tahu program studi).
CHOICE_SCHEMA = """CREATE TABLE IF NOT EXISTS roadmap_choice (
    owner TEXT PRIMARY KEY,
    program TEXT NOT NULL,
    updated_at TEXT NOT NULL)"""
# Riwayat perubahan progres milik pemilik itu sendiri (v4.0). Hanya ditambah, tidak pernah mengubah
# roadmap_progress. Kolom ``undo`` hanya terisi bila perubahan mengeluarkan mata kuliah dari rencana,
# sehingga langkah itu bisa diurungkan satu kali. Dibatasi HISTORY_KEEP baris per pemilik dan program.
HISTORY_SCHEMA = """CREATE TABLE IF NOT EXISTS roadmap_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner TEXT NOT NULL,
    program TEXT NOT NULL,
    at TEXT NOT NULL,
    action TEXT NOT NULL,
    summary TEXT NOT NULL,
    undo TEXT)"""
HISTORY_KEEP = 50
HISTORY_SHOWN = 8
PROGRAM_CODE = re.compile(r"[A-Za-z0-9_-]{1,32}")   # sama dengan roadmap_engine
STORED_CODE = re.compile(r"[^\x00-\x1f]{1,64}")      # kode tersimpan yang dipertahankan walau tidak dikenali


class StoredProgressError(Exception):
    """Baris progres tersimpan tidak bisa dibaca. Menulis sekarang akan menimpanya, jadi penulisan ditolak."""
_cache = {}
# Mode ruang kerja. Dibawa lewat ?tampilan= agar tautan, riwayat browser, dan formulir
# tanpa JavaScript kembali ke mode yang sama. Nilai lain jatuh ke Peta.
WORKSPACES = ("peta", "daftar", "rencana", "simulasi", "analisis")
FILTER_KEYS = ("q", "semester", "jenis", "klaster", "status")


def workspace_mode(value):
    return value if value in WORKSPACES else "peta"


# --------------------------------------------------------------------------- skenario simulasi
def scenario_from_request(curriculum):
    """Skenario andaikan dari URL (``?andai=KODE.tidak-lulus``) atau formulir tanpa JS.

    Skenario tidak pernah disimpan di server: ia hidup di URL, sehingga muat ulang, tombol
    Kembali, dan tautan tetap bekerja tanpa tabel atau migrasi baru. Selalu divalidasi.
    """
    raw = request.form.getlist("andai") if request.method == "POST" else request.args.getlist("andai")
    return parse_scenario(raw, curriculum)


def current_filters():
    return {key: value for key in FILTER_KEYS if (value := request.args.get(key, "").strip()[:80])}


def sim_link(demo, tokens, **extra):
    """URL mode Simulasi dengan skenario tertentu; saringan aktif ikut dibawa."""
    args = dict(current_filters(), **({"kurikulum": "demo"} if demo else {}))
    args.update(extra)
    return url_for("roadmap.index", **args, tampilan="simulasi", andai=list(tokens) or None)


# --------------------------------------------------------------------------- data kurikulum
def dataset_path():
    """Berkas kurikulum tunggal (cara pemasangan lama, satu program studi)."""
    configured = current_app.config.get("ORBIT_ROADMAP_DATA")
    return Path(configured) if configured else Path(current_app.instance_path) / "roadmap" / "curriculum.json"


def programs_dir():
    """Folder kurikulum per program studi: ``instance/roadmap/programs/<KODE>.json`` (ikut Git untuk AI, CS, CS_KKI, IS).

    Bila ``ORBIT_ROADMAP_DATA`` diatur (uji, QA) tanpa ``ORBIT_ROADMAP_PROGRAMS``, aplikasi memakai
    berkas tunggal itu saja, sehingga data asli di ``instance/`` tidak pernah ikut terbaca.
    """
    configured = current_app.config.get("ORBIT_ROADMAP_PROGRAMS")
    if configured:
        return Path(configured)
    if current_app.config.get("ORBIT_ROADMAP_DATA"):
        return None
    return Path(current_app.instance_path) / "roadmap" / "programs"


def describe(path):
    """Ringkasan metadata satu berkas kurikulum, disimpan sampai berkasnya berubah.

    Hanya membaca metadata (bukan graf penuh), jadi daftar program studi tetap murah dibangun.
    """
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return None
    key = f"meta:{path}"
    cached = _cache.get(key)
    if cached and cached[0] == stamp:
        return cached[1]
    try:
        raw = read_json(path)
        if not isinstance(raw, dict):
            raise ValueError("isi berkas bukan objek JSON")
        meta = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
        # Aturan yang sama dengan roadmap_engine.build_curriculum, agar kode di sini cocok dengan
        # ``Curriculum.program`` yang dipakai sebagai kunci progres.
        code = str(meta.get("program") or "KURIKULUM")
        if not PROGRAM_CODE.fullmatch(code):
            code = "KURIKULUM"
        info = {"code": code, "name": str(meta.get("program_name") or code), "path": path,
                "courses": len(raw.get("courses") or ()), "partner": partner_period(raw), "error": None}
    except (OSError, ValueError, CurriculumError) as error:
        info = {"code": None, "name": path.name, "path": path, "courses": 0, "partner": None, "error": str(error)}
    _cache[key] = (stamp, info)
    return info


def partner_period(raw):
    """Periode kampus mitra (mis. IK KKI) apa adanya dari dataset: semester dan nama kampus. Bukan
    semester kosong: dataset tidak memuat mata kuliah atau aturan kelulusan untuk periode itu."""
    period = raw.get("partner_period")
    if not isinstance(period, dict):
        return None
    semesters = [s for s in period.get("semesters") or () if type(s) is int]
    names = [u["name"] for u in period.get("universities") or ()
             if isinstance(u, dict) and isinstance(u.get("name"), str)]
    return {"semesters": semesters, "universities": names} if semesters or names else None


def installed_programs():
    """({kode: ringkasan}, [masalah]) untuk semua kurikulum yang terpasang, urut nama program.

    Berkas di folder program harus bernama sama dengan kode programnya (``IS.json`` berisi IS);
    berkas lain di folder itu (catatan impor, README) diabaikan. Berkas tunggal lama ikut dipakai
    bila programnya belum ada di folder, jadi pemasangan satu program tetap bekerja seperti dulu.
    """
    found, problems = {}, []
    folder = programs_dir()
    if folder is not None and folder.is_dir():
        for path in sorted(folder.glob("*.json")):
            if not PROGRAM_CODE.fullmatch(path.stem):
                continue
            info = describe(path)
            if info is None:
                continue
            if info["error"]:
                problems.append(f"{path.name}: {info['error']}")
            elif info["code"] != path.stem:
                problems.append(f"{path.name} berisi program {info['code']}; nama berkas harus sama dengan kode program.")
            else:
                found[info["code"]] = info
    single = describe(dataset_path())
    if single and single["error"]:
        problems.append(single["error"] if not found else f"{dataset_path().name}: {single['error']}")
    elif single and single["code"] not in found:
        found[single["code"]] = single
    return dict(sorted(found.items(), key=lambda item: item[1]["name"].lower())), problems


def owner_programs(owner):
    """(pilihan tersimpan atau None, {program yang punya progres}) milik pemilik ini. Hanya membaca."""
    path = store_path()
    if not path.exists():
        return None, set()
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
            tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            choice = (con.execute("SELECT program FROM roadmap_choice WHERE owner=?", (owner,)).fetchone()
                      if "roadmap_choice" in tables else None)
            saved = ({row[0] for row in con.execute("SELECT program FROM roadmap_progress WHERE owner=?", (owner,))}
                     if "roadmap_progress" in tables else set())
    except sqlite3.Error:
        return None, set()
    return (choice[0] if choice else None), saved


def active_program(programs, owner=None):
    """Kode program studi aktif untuk pemilik ini, atau None bila ia perlu memilih dulu.

    SCELE tidak memberi tahu program studi, jadi Orbit tidak menebaknya dari akun. Urutan:
    satu-satunya program yang terpasang; pilihan tersimpan; satu-satunya program tempat pemilik
    ini sudah punya progres (data miliknya sendiri, mis. dari sebelum ada pilihan prodi).
    """
    if not programs:
        return None
    if len(programs) == 1:
        return next(iter(programs))
    choice, saved = owner_programs(owner or akademik.owner())
    if choice in programs:
        return choice
    saved = [code for code in programs if code in saved]
    return saved[0] if len(saved) == 1 else None


def save_choice(owner, program):
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as con:
        con.execute(CHOICE_SCHEMA)
        con.execute("INSERT INTO roadmap_choice VALUES (?,?,?) ON CONFLICT(owner) DO UPDATE SET "
                    "program=excluded.program, updated_at=excluded.updated_at",
                    (owner, program, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        con.commit()


def adopt_choice(source, target):
    """Salin pilihan program ``source`` ke ``target`` bila ``target`` belum memilih. True bila disalin."""
    choice, _ = owner_programs(source)
    if not choice or owner_programs(target)[0]:
        return False
    save_choice(target, choice)
    return True


def needs_choice(owner=None):
    """True bila beberapa program terpasang dan pemilik ini belum punya program aktif."""
    programs, _ = installed_programs()
    return len(programs) > 1 and active_program(programs, owner) is None


def wants_demo():
    source = request.get_json(silent=True) if request.is_json else None
    value = (source or {}).get("kurikulum") if isinstance(source, dict) else None
    return (value or request.values.get("kurikulum")) == "demo"


def load(demo, owner=None):
    """(kurikulum, data turunan, pesan galat) untuk program studi aktif milik pemilik ini.

    (None, None, None) berarti belum ada kurikulum, ATAU beberapa program terpasang dan pemilik
    belum memilih (lihat ``needs_choice``). Hasil disimpan di memori sampai berkasnya berubah.
    """
    if demo:
        return load_path(DEMO_PATH)
    programs, problems = installed_programs()
    code = active_program(programs, owner)
    if code is None:
        return None, None, ("; ".join(problems) or None) if not programs else None
    return load_path(programs[code]["path"])


def load_path(path):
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
        # Analisis struktural hanya bergantung pada dataset, jadi aman disimpan bersama cache berkas ini.
        # Analisis pribadi TIDAK disimpan di sini: ia dihitung per permintaan dari data pemilik aktif.
        "analytics": {scope: structural_analysis(curriculum, scope) for scope in SCOPES},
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


def kept_entries(raw, curriculum):
    """Entri tersimpan untuk kode yang TIDAK ada di kurikulum aktif (mis. setelah berkas kurikulum diganti).

    Entri ini tidak ditampilkan dan tidak dihitung, tetapi ditulis kembali apa adanya pada setiap perubahan,
    sehingga mengganti dataset tidak pernah menghapus progres lama secara diam-diam (temuan audit v4 DI-1).
    """
    if not isinstance(raw, dict):
        return {}
    return {code: value for code, value in raw.items()
            if isinstance(code, str) and STORED_CODE.fullmatch(code) and code not in curriculum.courses}


def parse_row(row, curriculum):
    """Baris tersimpan -> progres bersih + ``kept`` (entri tak dikenali) + ``corrupt`` (JSON tak terbaca)."""
    if not row:
        return {"statuses": {}, "plan": {}, "settings": clean_settings({}),
                "kept": {"statuses": {}, "plan": {}}, "corrupt": False}
    try:
        statuses, plan, settings = (json.loads(value) for value in row)
        corrupt = not (isinstance(statuses, dict) and isinstance(plan, dict) and isinstance(settings, dict))
    except (TypeError, ValueError):
        statuses, plan, settings, corrupt = {}, {}, {}, True
    return {"statuses": clean_statuses(statuses, curriculum), "plan": clean_plan(plan, curriculum),
            "settings": clean_settings(settings),
            "kept": {"statuses": kept_entries(statuses, curriculum), "plan": kept_entries(plan, curriculum)},
            "corrupt": corrupt}


def read_progress(curriculum, owner=None):
    """Baca tanpa menulis apa pun: GET tidak membuat berkas atau tabel.

    ``owner`` hanya diisi oleh layanan server (mis. pemindahan data tamu v3.0), tidak pernah dari klien.
    """
    path = store_path()
    if not path.exists():
        return parse_row(None, curriculum)
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
            row = con.execute("SELECT statuses, plan, settings FROM roadmap_progress WHERE owner=? AND program=?",
                              (owner or akademik.owner(), curriculum.program)).fetchone()
    except sqlite3.Error:
        row = None
    return parse_row(row, curriculum)


def removal_undo(before, progress):
    """Catatan untuk mengurungkan pengeluaran dari rencana: entri yang hilang + status yang ikut berubah."""
    removed = {code: entry for code, entry in before["plan"].items() if code not in progress["plan"]}
    if not removed:
        return None
    changed = {code: [before["statuses"].get(code, "unknown"), progress["statuses"].get(code, "unknown")]
               for code in removed
               if before["statuses"].get(code, "unknown") != progress["statuses"].get(code, "unknown")}
    return {"plan": removed, "statuses": changed}


def change_progress(curriculum, mutate, owner=None, action="ubah"):
    """Baca, ubah, dan tulis dalam satu transaksi. Koneksi selalu ditutup. ``owner``: lihat read_progress.

    v4.0: entri yang tidak dikenali kurikulum aktif ditulis kembali apa adanya; baris yang tidak bisa dibaca
    tidak pernah ditimpa (StoredProgressError); setiap perubahan dicatat di roadmap_history milik pemilik.
    """
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    owner = owner or akademik.owner()
    with closing(sqlite3.connect(path, timeout=10)) as con:
        con.execute(SCHEMA)
        con.execute(HISTORY_SCHEMA)
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT statuses, plan, settings FROM roadmap_progress WHERE owner=? AND program=?",
                          (owner, curriculum.program)).fetchone()
        progress = parse_row(row, curriculum)
        if progress["corrupt"]:
            con.rollback()
            raise StoredProgressError
        before = {"statuses": dict(progress["statuses"]), "plan": dict(progress["plan"])}
        message = mutate(progress)
        kept = progress["kept"]
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        con.execute(
            "INSERT INTO roadmap_progress VALUES (?,?,?,?,?,?) ON CONFLICT(owner, program) DO UPDATE SET "
            "statuses=excluded.statuses, plan=excluded.plan, settings=excluded.settings, updated_at=excluded.updated_at",
            (owner, curriculum.program, json.dumps({**kept["statuses"], **progress["statuses"]}),
             json.dumps({**kept["plan"], **progress["plan"]}), json.dumps(progress["settings"]), stamp))
        undo = removal_undo(before, progress)
        con.execute("INSERT INTO roadmap_history(owner, program, at, action, summary, undo) VALUES (?,?,?,?,?,?)",
                    (owner, curriculum.program, stamp, action, str(message)[:200],
                     json.dumps(undo) if undo else None))
        con.execute("DELETE FROM roadmap_history WHERE owner=? AND program=? AND id NOT IN "
                    "(SELECT id FROM roadmap_history WHERE owner=? AND program=? ORDER BY id DESC LIMIT ?)",
                    (owner, curriculum.program, owner, curriculum.program, HISTORY_KEEP))
        con.commit()
    return progress, message


def read_history(curriculum, owner=None, limit=HISTORY_SHOWN):
    """Riwayat terbaru milik pemilik aktif (hanya baca). ``undo`` = id baris yang bisa diurungkan, atau None."""
    path = store_path()
    if not path.exists():
        return {"items": [], "undo": None}
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
            rows = con.execute("SELECT id, at, action, summary, undo FROM roadmap_history WHERE owner=? AND program=? "
                               "ORDER BY id DESC LIMIT ?", (owner or akademik.owner(), curriculum.program, limit)).fetchall()
    except sqlite3.Error:
        return {"items": [], "undo": None}
    items = [{"id": r[0], "at": r[1], "action": r[2], "summary": r[3]} for r in rows]
    # Hanya langkah TERAKHIR yang bisa diurungkan, dan hanya bila langkah itu mengeluarkan dari rencana.
    return {"items": items, "undo": rows[0][0] if rows and rows[0][4] else None}


def undo_removal(curriculum, owner=None):
    """Kembalikan entri rencana dari langkah terakhir. Status hanya dikembalikan bila belum diubah lagi."""
    path = store_path()
    owner = owner or akademik.owner()
    if not path.exists():
        return None
    with closing(sqlite3.connect(path, timeout=10)) as con:
        try:
            row = con.execute("SELECT id, undo FROM roadmap_history WHERE owner=? AND program=? ORDER BY id DESC LIMIT 1",
                              (owner, curriculum.program)).fetchone()
        except sqlite3.Error:
            return None
    if not row or not row[1]:
        return None
    try:
        record = json.loads(row[1])
        removed, changed = dict(record["plan"]), dict(record["statuses"])
    except (TypeError, ValueError, KeyError):
        return None

    def apply(progress):
        restored = 0
        for code, entry in clean_plan(removed, curriculum).items():
            if code in progress["plan"]:
                continue
            progress["plan"][code] = entry
            restored += 1
            was, became = (changed.get(code) or [None, None])[:2]
            if was and progress["statuses"].get(code, "unknown") == became:
                if was == "unknown":
                    progress["statuses"].pop(code, None)
                elif was in STATUSES:
                    progress["statuses"][code] = was
        return f"{restored} mata kuliah dikembalikan ke rencana."
    progress, message = change_progress(curriculum, apply, owner, action="urungkan")
    # Langkah yang sudah diurungkan tidak bisa diurungkan lagi.
    with closing(sqlite3.connect(path, timeout=10)) as con:
        con.execute("UPDATE roadmap_history SET undo=NULL WHERE id=?", (row[0],))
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
def course_view(curriculum, derived, code, progress, demo=False):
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
        # Bidang Career Galaxy yang mengkurasi mata kuliah ini (bukan peminatan resmi).
        "fields": course_fields(catalogue(curriculum, demo), code),
        "field_roles": ROLE_LABELS,
    }


def common_context(curriculum, progress, demo):
    tokens = [override.token for override in scenario_from_request(curriculum)[0]]
    programs = {} if demo else installed_programs()[0]
    return {
        "scenario_tokens": tokens,
        "sim_url": lambda tokens=tokens, **extra: sim_link(demo, tokens, **extra),
        "max_inputs": MAX_INPUTS,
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
        # Program studi yang terpasang, untuk pengalih prodi di kepala halaman (tidak di mode demo).
        "programs": programs,
        "partner": programs.get(curriculum.program, {}).get("partner"),
        # v4.0: riwayat + urungkan satu langkah, dan entri tersimpan yang tidak dikenali kurikulum ini.
        "history": read_history(curriculum),
        "history_keep": HISTORY_KEEP,
        "kept_count": len(progress.get("kept", {}).get("statuses", {})) + len(progress.get("kept", {}).get("plan", {})),
        "stored_unreadable": progress.get("corrupt", False),
    }


def state_payload(curriculum, derived, progress, demo, code=None, message=None):
    """Jawaban JSON setelah perubahan: status, evaluasi, dan potongan HTML yang diperbarui."""
    context = common_context(curriculum, progress, demo)
    evaluations = evaluate_all(curriculum, progress["statuses"])
    html = {"plan": render_template("roadmap/_plan.html", **context),
            "stats": render_template("roadmap/_stats.html", **context)}
    if code:
        html["detail"] = render_template("roadmap/_detail.html", **context,
                                         view=course_view(curriculum, derived, code, progress, demo))
    return {
        "statuses": progress["statuses"],
        "evaluations": {c: e["state"] for c, e in evaluations.items()},
        "plan": {c: e["semester"] for c, e in progress["plan"].items()},
        "message": message,
        "html": html,
    }


def simulation_view(curriculum, progress, demo, selected=None):
    """Konteks Orbit Simulation Lab untuk templat dan endpoint JSON. Hanya membaca data asli."""
    overrides, problems, notes = scenario_from_request(curriculum)
    statuses, plan = progress["statuses"], progress["plan"]
    result = simulate(curriculum, statuses, plan, overrides, progress["settings"]["target_credits"])
    tokens = [override.token for override in overrides]
    current = next((o for o in overrides if o.code == selected), None)
    planned = plan.get(selected, {}).get("semester") if selected else None
    course_semester = curriculum.courses[selected]["semester"] if selected else None
    builder = {
        "code": selected or "",
        "slug": SLUGS[current.kind] if current else "tidak-lulus",
        "semester": current.semester if current and current.kind == POSTPONE
        else min(MAX_PLAN_SEMESTER, (planned or course_semester or 1) + 1),
        "editing": current is not None,
    }
    given = request.args.get("dasar", "")
    return {
        "result": result,
        "tokens": tokens,
        "problems": problems,
        "notes": notes,
        "builder": builder,
        "course": {"code": selected, "item": result["impacts"].get(selected),
                   "counts": curriculum.graph.dependency_counts(selected),
                   "blocked": selected in result["blocked"]} if selected else None,
        "suggestions": [] if overrides else suggestions(curriculum, statuses, plan),
        "baseline_changed": bool(given) and given != result["baseline"],
        "tone_labels": TONE_LABELS,
        "filters": current_filters(),
        "course_groups": grouped_codes(curriculum, curriculum.codes),
    }


def analysis_choice():
    """Ukuran dan cakupan dari URL (``?ukuran=``, ``?cakupan=``). Nilai tak dikenal dilaporkan, lalu jatuh ke bawaan."""
    metric = request.args.get("ukuran") or DEFAULT_METRIC
    scope = request.args.get("cakupan") or DEFAULT_SCOPE
    problems = []
    if metric not in METRICS:
        problems.append("Ukuran analisis tidak dikenal.")
        metric = DEFAULT_METRIC
    if scope not in SCOPES:
        problems.append("Cakupan analisis tidak dikenal.")
        scope = DEFAULT_SCOPE
    return metric, scope, problems


def analysis_link(demo, metric, scope, **extra):
    """URL mode Analisis. Hanya ukuran, cakupan, dan mata kuliah: tidak pernah status atau rencana."""
    args = dict(current_filters(), **({"kurikulum": "demo"} if demo else {}))
    if metric != DEFAULT_METRIC:
        args["ukuran"] = metric
    if scope != DEFAULT_SCOPE:
        args["cakupan"] = scope
    args.update(extra)
    return url_for("roadmap.index", **args, tampilan="analisis")


def analysis_view(curriculum, derived, progress, demo, selected=None):
    """Konteks Orbit Academic Intelligence. Struktural dari cache dataset; pribadi dihitung sekarang."""
    metric, scope, problems = analysis_choice()
    structural = derived["analytics"][scope]
    personal = personal_analysis(curriculum, progress["statuses"], progress["plan"],
                                 None if scope == DEFAULT_SCOPE else structural["codes"])
    view = build_view(curriculum, structural, personal, metric, progress["statuses"], selected)
    view.update(problems=problems, metrics=METRICS, scopes=SCOPES, filters=current_filters(), fmt=fmt,
                url=lambda metric=metric, scope=scope, **extra: analysis_link(demo, metric, scope, **extra))
    return view


def client_payload(curriculum, derived, progress, demo, selected, sim=None, an=None, galaxy_return=None):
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
            "simulate": url_for(".simulation", **base),
            "analyse": url_for(".analysis", **base),
            "status": url_for(".status"),
            "plan": url_for(".plan"),
            "importLocal": url_for(".import_local"),
            "galaxy": url_for(".galaxy", **base),
        },
        "galaxyReturn": galaxy_return,
        "scenario": sim["tokens"] if sim else [o.token for o in scenario_from_request(curriculum)[0]],
        "simulation": {"graph": sim["result"]["graph"], "baseline": sim["result"]["baseline"],
                       "summary": sim["result"]["summary"], "course": selected} if sim else None,
        "maxInputs": MAX_INPUTS,
        "toneLabels": TONE_LABELS,
        "analysis": {"graph": an["graph"], "metric": an["metric"], "scope": an["scope"], "course": selected,
                     "peek": analysis_peek(curriculum, an)} if an else None,
        "analysisDefaults": {"metric": DEFAULT_METRIC, "scope": DEFAULT_SCOPE},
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


def analysis_peek(curriculum, an):
    """Satu baris untuk panel yang diciutkan (ponsel/tablet)."""
    if not an["available"]:
        return an["info"]["label"]
    course = an.get("course")
    if course and course["in_scope"]:
        # Inspecting one course: tell a collapsed-sheet reader that course's own value.
        name = curriculum.courses[course["code"]]["name"]
        return f"{an['info']['label']} · {name}: {fmt(course['row']['value'])} {an['info']['unit']}"
    if not an["top"]:
        return f"{an['info']['label']} · semua 0"
    first = curriculum.courses[an["top"][0]["code"]]["name"]
    more = f" +{len(an['top']) - 1}" if len(an["top"]) > 1 else ""
    return f"{an['info']['label']} · #1 {first}{more}"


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


# --------------------------------------------------------------------------- Career Galaxy (v2.3)
def catalogue_path(demo, program=None):
    """Demo: katalog sintetis di repositori. Asli (ikut Git untuk keempat prodi; prodi baru dipasang dengan ``roadmap_import.py``):
    ``instance/roadmap/specializations/<PROGRAM>.json`` per program studi, atau berkas bersama lama
    ``instance/roadmap/specializations.json``. ``ORBIT_ROADMAP_SPECIALIZATIONS`` mengganti keduanya."""
    if demo:
        return DEMO_SPECIALIZATIONS_PATH
    configured = current_app.config.get("ORBIT_ROADMAP_SPECIALIZATIONS")
    if configured:
        return Path(configured)
    base = Path(current_app.instance_path) / "roadmap"
    if program and PROGRAM_CODE.fullmatch(program) and (base / "specializations" / f"{program}.json").is_file():
        return base / "specializations" / f"{program}.json"
    return base / "specializations.json"


def catalogue(curriculum, demo):
    """Katalog bidang yang sudah divalidasi terhadap kurikulum ini.

    Disimpan sampai berkas katalog berubah atau kurikulum dimuat ulang. Isinya hanya struktur
    (kurasi + validasi), tidak pernah status pribadi, jadi aman dibagi antarpengguna di memori.
    Mode demo selalu memakai katalog sintetis, sehingga kode asli tidak pernah tampil di sana.
    """
    path = catalogue_path(demo, curriculum.program)
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        stamp = None
    key = f"catalogue:{path}:{curriculum.program}"
    cached = _cache.get(key)
    if cached and cached[0] == stamp and cached[1] is curriculum:
        return cached[2]
    result = load_catalogue(path, curriculum)
    shared = not demo and not current_app.config.get("ORBIT_ROADMAP_SPECIALIZATIONS") \
        and path.name == "specializations.json"
    if shared and result["program"] != curriculum.program:
        # Berkas bersama lama disusun untuk program lain (mis. IK): bagi program ini katalognya
        # memang belum dipasang. Bidang program lain tidak pernah dipinjam, walau kodenya sama.
        result = load_catalogue(path.parent / "specializations" / f"{curriculum.program}.json", curriculum)
    result["base"] = {fid: build_pathway(curriculum, field) for fid, field in result["fields"].items()}
    _cache[key] = (stamp, curriculum, result)
    return result


def catalogue_problem(cat):
    """Alasan katalog tidak bisa dipakai, untuk ditampilkan. None bila berkasnya memang belum dipasang."""
    if not cat["installed"]:
        return cat["error"]
    shown = cat["issues"][:3]
    more = len(cat["issues"]) - len(shown)
    return " ".join(shown + ([f"…dan {more} catatan lain."] if more > 0 else [])) or "Katalog tidak memuat bidang."


def galaxy_link(demo, field=None, view="galaksi", course=None, targets=(), compare=None, anchor=None):
    """URL kanonis Galaksi. Hanya bidang, tampilan, sasaran, pembanding, dan mata kuliah: tidak ada data pribadi."""
    args = {"kurikulum": "demo"} if demo else {}
    if field:
        args["bidang"] = field
        if view != "galaksi":
            args["tampilan"] = view
        if targets:
            args["sasaran"] = list(targets)
        if compare:
            args["banding"] = compare
        if course:
            args["matkul"] = course
    return url_for("roadmap.galaxy", **args, _anchor=anchor)


def galaxy_state(curriculum, cat, source):
    """Baca status Galaksi dari ``source`` (query string atau formulir) dan validasi semuanya.

    Nilai yang tidak dikenal tidak pernah diganti dengan nilai lain: ia diabaikan dan dicatat di
    ``problems``. ``invalid`` menandai nilai yang tidak mungkin berasal dari antarmuka (untuk 422).
    """
    problems, invalid = [], False
    fid = source.get("bidang") or None
    if fid and fid not in cat["fields"]:
        problems.append("Bidang tidak dikenal. Peta galaksi ditampilkan.")
        fid, invalid = None, True
    field = cat["fields"].get(fid) if fid else None
    view = source.get("tampilan") or "galaksi"
    if view not in GALAXY_VIEWS:
        problems.append("Tampilan tidak dikenal.")
        view, invalid = "galaksi", True
    if not field:
        view = "galaksi"
    raw_targets = source.getlist("sasaran") if hasattr(source, "getlist") else []
    targets = []
    if field:
        targets, more = clean_targets(field, raw_targets)
        problems += more
        invalid = invalid or bool(more)
    elif raw_targets:
        problems.append("Sasaran hanya berlaku di dalam sebuah bidang.")
    other = source.get("banding") or None
    if other and (not field or other not in cat["fields"] or other == fid):
        problems.append("Bidang pembanding tidak dikenal atau sama dengan bidang yang dibuka.")
        other, invalid = None, True
    pathway = build_pathway(curriculum, field, targets) if field else None
    code = source.get("matkul") or None
    if code and code not in curriculum.courses:
        problems.append("Mata kuliah tidak dikenal.")
        code, invalid = None, True
    elif code and not field:
        code = None
    elif code and code not in pathway["shown"]:
        problems.append(f"{curriculum.courses[code]['name']} tidak termasuk jalur bidang {field['name']}.")
        code, invalid = None, True
    return {"field": field, "fid": fid, "view": view, "targets": targets, "other": other, "code": code,
            "pathway": pathway, "problems": problems, "invalid": invalid}


def galaxy_back(curriculum, demo, source, code=None):
    """URL kembali ke Galaksi dari Simulasi atau formulir rencana, atau None. Divalidasi ulang."""
    origin = GALAXY_ORIGINS.get(source.get("asal") or "")
    if not origin:
        return None
    cat = catalogue(curriculum, demo)
    fid = source.get("bidang")
    if fid not in cat["fields"]:
        return galaxy_link(demo)
    field = cat["fields"][fid]
    targets, _ = clean_targets(field, source.getlist("sasaran") if hasattr(source, "getlist") else [])
    code = code or source.get("matkul")
    if code not in build_pathway(curriculum, field, targets)["shown"]:
        code = None
    return galaxy_link(demo, fid, origin, code, targets)


def sort_codes(curriculum, codes):
    return sorted(codes, key=lambda c: (curriculum.courses[c]["semester"] or 99, curriculum.courses[c]["name"], c))


def galaxy_inspector(curriculum, progress, cat, field, pathway, analysis, code, demo, link):
    """Panel satu mata kuliah di dalam satu bidang. Peran, alasan kurasi, bukti, dan relasi graf."""
    statuses, graph = progress["statuses"], curriculum.graph
    entry = field["courses"].get(code)
    role = role_of(field, pathway, code)
    chain = graph.prerequisites(code)
    row = next((r for r in analysis["rows"] if r["code"] == code), None)
    tokens = [f"{code}.tidak-lulus"]
    sim_args = {"matkul": code, "asal": "galaksi" if link.view == "galaksi" else "galaksi-jalur",
                "bidang": field["id"], "sasaran": pathway["targets"] or None}
    in_targets = code in pathway["targets"]
    toggled = [c for c in pathway["targets"] if c != code] if in_targets else pathway["targets"] + [code]
    return {
        "code": code,
        "course": curriculum.courses[code],
        "role": role,
        "role_label": ROLE_LABELS[role],
        "role_hint": ROLE_HINTS[role],
        "curated": entry,
        "status": statuses.get(code, "unknown"),
        "evaluation": evaluate_course(curriculum, code, statuses),
        "prereq_direct": sort_codes(curriculum, graph.before[code]),
        "prereq_chain": sorted(chain, key=lambda c: (chain[c], curriculum.courses[c]["name"])),
        "chain_depth": chain,
        "unlocks": sort_codes(curriculum, set(graph.after[code]) & pathway["shown"]),
        "outside": sort_codes(curriculum, pathway["outside"].get(code, [])),
        "other_fields": [f for f in course_fields(cat, code) if f[0] != field["id"]],
        "row": row,
        "ranked": len(analysis["rows"]),
        "sim": simulation_overlap(curriculum, statuses, progress["plan"], code, pathway["shown"], simulate,
                                  make_override),
        "sim_url": sim_link(demo, tokens, **sim_args),
        "roadmap_url": url_for("roadmap.index", **({"kurikulum": "demo"} if demo else {}), matkul=code,
                               _anchor="detail"),
        "analysis_url": url_for("roadmap.index", **({"kurikulum": "demo"} if demo else {}), tampilan="analisis",
                                matkul=code),
        "planned": progress["plan"].get(code),
        "is_target": in_targets,
        "can_target": code in field["by_role"]["pilihan"] and (in_targets or len(pathway["targets"]) < MAX_TARGETS),
        "target_url": link(targets=toggled, course=code),
    }


class GalaxyLink:
    """Pembuat URL Galaksi yang berangkat dari status sekarang: ``link(course=None)`` dsb."""

    def __init__(self, demo, state):
        self.demo = demo
        self.view = state["view"]
        self.base = {"field": state["fid"], "view": state["view"], "course": state["code"],
                     "targets": state["targets"], "compare": state["other"]}

    def __call__(self, anchor=None, **change):
        args = dict(self.base, **change)
        return galaxy_link(self.demo, anchor=anchor, **args)


def galaxy_view(curriculum, derived, progress, demo, cat, state):
    """Konteks Galaksi untuk templat dan endpoint JSON. Struktur dari cache; status pribadi dihitung sekarang."""
    statuses = progress["statuses"]
    link = GalaxyLink(demo, state)
    overview = []
    for fid in cat["order"]:
        field = cat["fields"][fid]
        base = cat["base"][fid]
        passed = sum(1 for c in base["closure"] if statuses.get(c) == "passed")
        overview.append({"field": field, "counts": {role: len(field["by_role"][role]) for role in ROLES},
                         "closure": len(base["closure"]), "passed": passed,
                         "credits": credit_total(curriculum, sorted(base["closure"]))})
    view = {"cat": cat, "state": state, "overview": overview, "link": link, "role_labels": ROLE_LABELS,
            "role_hints": ROLE_HINTS, "max_targets": MAX_TARGETS, "fmt": fmt, "field": state["field"],
            "pathway": state["pathway"], "code": state["code"], "mode": state["view"]}
    field, pathway = state["field"], state["pathway"]
    if field:
        analysis = field_analysis(curriculum, field, pathway, derived["analytics"][DEFAULT_SCOPE]["metrics"])
        view.update(
            layout=(layout := pathway_layout(curriculum, field, pathway, node_w=224, gap_x=48)),
            # Urutan DOM = kolom lalu baris, sehingga Tab mengikuti arah prasyarat → lanjutan.
            path_order=sorted(layout["nodes"], key=lambda c: (layout["nodes"][c]["col"], layout["nodes"][c]["row"])),
            progress=pathway_progress(curriculum, field, pathway, statuses),
            analysis=analysis,
            credits=credit_total(curriculum, sorted(pathway["closure"])),
            ordered={role: field["by_role"][role] for role in ROLES},
            others=[cat["fields"][fid] for fid in cat["order"] if fid != field["id"]],
        )
        if state["other"]:
            view["comparison"] = compare_fields(curriculum, field, cat["fields"][state["other"]], pathway["targets"],
                                                (), statuses)
        if state["code"]:
            view["inspector"] = galaxy_inspector(curriculum, progress, cat, field, pathway, analysis, state["code"],
                                                 demo, link)
    return view


def galaxy_scene(curriculum, progress, cat, view):
    """Data adegan untuk kanvas. Hanya kode, nama, peran, dan status pemilik aktif (respons no-store)."""
    statuses = progress["statuses"]
    shared = []
    order = cat["order"]
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            count = len(set(cat["fields"][a]["courses"]) & set(cat["fields"][b]["courses"]))
            if count:
                shared.append([a, b, count])
    codes = {code for field in cat["fields"].values() for code in field["courses"]}
    state, pathway = view["state"], view["pathway"]
    if pathway:
        codes |= pathway["shown"]
    focus = None
    if state["code"]:
        inspector = view["inspector"]
        focus = {"code": state["code"], "prereqs": [c for c in inspector["prereq_chain"] if c in pathway["shown"]],
                 "unlocks": inspector["unlocks"]}
    return {
        "fields": [{
            "id": item["field"]["id"], "name": item["field"]["name"], "nameEn": item["field"]["name_en"],
            "visual": item["field"]["visual"], "counts": item["counts"], "closure": item["closure"],
            "passed": item["passed"], "courses": [[c, item["field"]["courses"][c]["role"]]
                                                  for role in ROLES for c in item["field"]["by_role"][role]],
        } for item in view["overview"]],
        "shared": shared,
        "courses": {code: {"name": curriculum.courses[code]["name"], "credits": curriculum.courses[code]["credits"],
                           "elective": curriculum.courses[code]["elective"],
                           "status": statuses.get(code, "unknown")} for code in sort_codes(curriculum, codes)},
        "active": {
            "field": state["fid"], "targets": pathway["targets"], "support": pathway["support"],
            "optional": pathway["optional"], "closure": sort_codes(curriculum, pathway["closure"]),
            "edges": pathway["edges"],
        } if pathway else None,
        "view": state["view"],
        "compare": state["other"],
        "selected": state["code"],
        "focus": focus,
        "statusLabels": STATUS_LABELS,
        "roleLabels": ROLE_LABELS,
    }


def galaxy_stage_title(view):
    field = view["field"]
    if not field:
        return "Galaksi bidang"
    return {"galaksi": f"Sistem {field['name']}", "jalur": f"Jalur {field['name']}"}.get(view["mode"], "Perbandingan bidang")


def galaxy_title(curriculum, view):
    state = view["state"]
    parts = ["Galaksi Karier"]
    if state["field"]:
        parts.insert(0, state["field"]["name"])
    if state["code"]:
        parts.insert(0, curriculum.courses[state["code"]]["name"])
    return " · ".join(parts + ["Orbit Hub"])


# --------------------------------------------------------------------------- rute
def unavailable(error, destination="index"):
    """Halaman saat kurikulum belum bisa dibuka: pilih program studi, atau cara memasang dataset."""
    if needs_choice():
        programs, _ = installed_programs()
        return render_template("roadmap/choose.html", programs=programs, destination=destination), 200
    return render_template("roadmap/missing.html", error=error, dataset=dataset_path().name), 200


@bp.post("/prodi")
def choose_program():
    """Simpan program studi pilihan pemilik aktif. Progres tiap program tetap terpisah."""
    programs, _ = installed_programs()
    code = request.form.get("prodi", "")
    if code not in programs:
        flash("Program studi itu tidak terpasang di komputer ini.")
        return redirect(url_for(".index"), 303)
    owner = akademik.owner()
    changed = active_program(programs, owner) != code
    save_choice(owner, code)
    if changed:
        flash(f"Roadmap sekarang memakai kurikulum {programs[code]['name']}. "
              "Status dan rencana program studi lain tetap tersimpan terpisah.")
    return redirect(url_for(".galaxy" if request.form.get("tujuan") == "galaksi" else ".index"), 303)


@bp.get("/")
def index():
    demo = request.args.get("kurikulum") == "demo"
    curriculum, derived, error = load(demo)
    if curriculum is None:
        return unavailable(error)
    if "tambah" in request.args:
        return add_to_scenario(curriculum, demo)
    progress = read_progress(curriculum)
    filters = {key: request.args.get(key, "").strip()[:80] for key in FILTER_KEYS}
    if filters["status"] not in STATUSES:
        filters["status"] = ""
    codes = filter_courses(curriculum, progress["statuses"], filters["q"], filters["semester"],
                           filters["jenis"], filters["klaster"], filters["status"])
    selected = request.args.get("matkul")
    if selected not in curriculum.courses:
        selected = None
    context = common_context(curriculum, progress, demo)
    simulating = context["workspace"] == "simulasi"
    analysing = context["workspace"] == "analisis"
    sim = simulation_view(curriculum, progress, demo, selected) if simulating else None
    an = analysis_view(curriculum, derived, progress, demo, selected) if analysing else None
    # Simulasi yang dibuka dari Galaksi: "Keluar" kembali ke bidang dan mata kuliah asalnya.
    galaxy_return = galaxy_back(curriculum, demo, request.args) if simulating else None
    return render_template(
        "roadmap/index.html", **context,
        filters=filters, groups=grouped_codes(curriculum, curriculum.codes), matching=set(codes), shown=len(codes),
        clusters=sorted({c["cluster"] for c in curriculum.courses.values() if c["cluster"]}),
        semesters=sorted({c["semester"] for c in curriculum.courses.values() if c["semester"] and not c["elective"]}),
        evaluations=evaluate_all(curriculum, progress["statuses"]), relations=derived["relations"],
        view=course_view(curriculum, derived, selected, progress, demo) if selected and not (simulating or analysing) else None,
        sim=sim, an=an, galaxy_return=galaxy_return,
        payload=client_payload(curriculum, derived, progress, demo, selected, sim, an, galaxy_return))


def add_to_scenario(curriculum, demo):
    """Formulir simulasi tanpa JavaScript (GET): tambah atau ganti satu andaian, lalu alihkan ke
    URL kanonis. Tidak ada yang disimpan; hanya URL yang berubah."""
    overrides, problems, _ = scenario_from_request(curriculum)
    code = request.args.get("tambah", "")
    new, problem = make_override(curriculum, code, request.args.get("andaian", ""), request.args.get("ke_semester"))
    if new and len(replace_override(overrides, new)) > MAX_INPUTS:
        new, problem = None, f"Skenario dibatasi {MAX_INPUTS} masukan. Hapus salah satu andaian dulu."
    for text in problems + ([problem] if problem else []):
        flash(text)
    tokens = [o.token for o in (replace_override(overrides, new) if new else overrides)]
    extra = {"matkul": code} if code in curriculum.courses else {}
    return redirect(sim_link(demo, tokens, **extra), 303)


@bp.get("/simulasi")
def simulation():
    """Endpoint hitung saja untuk Orbit Simulation Lab. Tidak menulis apa pun.

    Memakai GET karena tidak mengubah keadaan (seperti /jalur dan /cari). Data pribadi dibaca
    dari pemilik yang sedang aktif (``akademik.owner``), tidak pernah dari parameter permintaan.
    """
    demo = wants_demo()
    curriculum, _, error = load(demo)
    if curriculum is None:
        return jsonify(error="Kurikulum belum tersedia, jadi simulasi tidak bisa dihitung."), 404
    selected = request.args.get("matkul")
    if selected is not None and selected not in curriculum.courses:
        return jsonify(error="Mata kuliah tidak dikenal."), 422
    progress = read_progress(curriculum)
    sim = simulation_view(curriculum, progress, demo, selected)
    if sim["problems"]:
        return jsonify(error="Skenario tidak valid.", problems=sim["problems"]), 422
    context = common_context(curriculum, progress, demo)
    html = render_template("roadmap/_sim.html", **context, sim=sim)
    result = sim["result"]
    return jsonify(scenario=sim["tokens"], notes=sim["notes"], baseline=result["baseline"],
                   baseline_changed=sim["baseline_changed"], summary=result["summary"], graph=result["graph"],
                   selected=selected, html=html)


@bp.get("/analisis")
def analysis():
    """Endpoint hitung saja untuk Orbit Academic Intelligence. Tidak menulis apa pun.

    Ukuran struktural berasal dari cache per dataset (sama untuk semua pengguna). Bagian pribadi
    dihitung untuk pemilik yang sedang aktif (``akademik.owner``), tidak pernah dari parameter, dan
    jawabannya ``Cache-Control: no-store`` (lihat ``akademik.private``).
    """
    demo = wants_demo()
    curriculum, derived, _ = load(demo)
    if curriculum is None:
        return jsonify(error="Kurikulum belum tersedia, jadi analisis tidak bisa dihitung."), 404
    selected = request.args.get("matkul")
    if selected is not None and selected not in curriculum.courses:
        return jsonify(error="Mata kuliah tidak dikenal."), 422
    problems = analysis_choice()[2]
    if problems:
        return jsonify(error="Permintaan analisis tidak valid.", problems=problems), 422
    progress = read_progress(curriculum)
    an = analysis_view(curriculum, derived, progress, demo, selected)
    html = render_template("roadmap/_analysis.html", **common_context(curriculum, progress, demo), an=an)
    return jsonify(metric=an["metric"], scope=an["scope"], selected=selected, graph=an["graph"],
                   peek=analysis_peek(curriculum, an), html=html)


def galaxy_payload(curriculum, progress, demo, view):
    return {
        "demo": demo,
        "csrf": session.get("csrf"),
        "urls": {"data": url_for(".galaxy_data"), "page": url_for(".galaxy"), "plan": url_for(".plan")},
        "maxTargets": MAX_TARGETS,
        "scene": galaxy_scene(curriculum, progress, view["cat"], view),
    }


@bp.get("/galaksi")
def galaxy():
    """Orbit Career Galaxy: bidang minat sebagai planet, mata kuliah sebagai satelit. Hanya membaca data."""
    demo = request.args.get("kurikulum") == "demo"
    curriculum, derived, error = load(demo)
    if curriculum is None:
        return unavailable(error, "galaksi")
    progress = read_progress(curriculum)
    cat = catalogue(curriculum, demo)
    if not cat["order"]:
        # Kurikulum ada, katalognya belum (atau tak satu bidang pun lolos validasi): jelaskan cara
        # memasangnya. Tidak ada bidang tebakan dan tidak ada kanvas kosong.
        return render_template("roadmap/galaxy_setup.html", **common_context(curriculum, progress, demo),
                               error=catalogue_problem(cat),
                               catalogue_file=catalogue_path(demo, curriculum.program).name), 200
    view = galaxy_view(curriculum, derived, progress, demo, cat, galaxy_state(curriculum, cat, request.args))
    return render_template("roadmap/galaxy.html", **common_context(curriculum, progress, demo), gx=view,
                           page_title=galaxy_title(curriculum, view), stage_title=galaxy_stage_title(view),
                           payload=galaxy_payload(curriculum, progress, demo, view))


@bp.get("/galaksi/data")
def galaxy_data():
    """Adegan + panel untuk navigasi di tempat. Input yang mustahil dari antarmuka ditolak (422)."""
    curriculum, derived = required_curriculum()
    demo = wants_demo()
    progress = read_progress(curriculum)
    cat = catalogue(curriculum, demo)
    if not cat["order"]:
        return jsonify(error=catalogue_problem(cat) or "Katalog bidang belum dipasang."), 404
    state = galaxy_state(curriculum, cat, request.args)
    if state["invalid"]:
        return jsonify(error=" ".join(state["problems"])), 422
    view = galaxy_view(curriculum, derived, progress, demo, cat, state)
    context = dict(common_context(curriculum, progress, demo), gx=view)
    return jsonify(
        scene=galaxy_payload(curriculum, progress, demo, view)["scene"],
        html={"panel": render_template("roadmap/_galaxy_panel.html", **context),
              "stage": render_template("roadmap/_galaxy_stage.html", **context),
              "crumbs": render_template("roadmap/_galaxy_crumbs.html", **context),
              "views": render_template("roadmap/_galaxy_views.html", **context)},
        url=view["link"](), title=galaxy_title(curriculum, view), stageTitle=galaxy_stage_title(view))


@bp.get("/matkul/<code>")
def detail(code):
    curriculum, derived = required_curriculum()
    if code not in curriculum.courses:
        abort(404)
    progress = read_progress(curriculum)
    return render_template("roadmap/_detail.html", **common_context(curriculum, progress, wants_demo()),
                           view=course_view(curriculum, derived, code, progress, wants_demo()))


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
    back = galaxy_back(curriculum, demo, request.form, code)
    if back:
        return redirect(back, 303)     # formulir dari Galaksi kembali ke bidang dan mata kuliah yang sama
    args = {"kurikulum": "demo"} if demo else {}
    if code:
        args["matkul"] = code
    mode = workspace_mode(request.form.get("tampilan"))
    if mode != "peta":
        args["tampilan"] = mode
    tokens = [override.token for override in scenario_from_request(curriculum)[0]]
    if tokens:
        args["andai"] = tokens        # skenario yang sedang diparkir ikut kembali, tetap tidak disimpan
    return redirect(url_for(".index", **args, _anchor="detail" if code else "rencana"), 303)


def bad_request(message):
    if request.is_json:
        return jsonify(error=message), 422
    abort(400)


@bp.errorhandler(StoredProgressError)
def stored_progress_unreadable(_error):
    message = ("Data Roadmap tersimpan untuk program ini tidak bisa dibaca, jadi Orbit tidak menimpanya. "
               "Tidak ada perubahan yang disimpan.")
    if request.is_json:
        return jsonify(error=message), 409
    flash(message)
    return redirect(url_for(".index", **({"kurikulum": "demo"} if wants_demo() else {})), 303)


@bp.get("/ekspor")
def export():
    """Unduh progres Roadmap milik pemilik aktif untuk program aktif (JSON). Hanya baca."""
    curriculum, _ = required_curriculum()
    progress = read_progress(curriculum)
    body = {"format": "orbit-hub.roadmap-progress.v1", "program": curriculum.program,
            "program_name": curriculum.program_name, "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "statuses": progress["statuses"], "plan": progress["plan"],
            "target_credits": progress["settings"]["target_credits"],
            # Entri untuk kode yang tidak ada di kurikulum aktif ikut diekspor apa adanya.
            "not_in_current_curriculum": progress["kept"]}
    response = current_app.response_class(json.dumps(body, ensure_ascii=False, indent=2), mimetype="application/json")
    name = f"orbit-roadmap-{curriculum.program}{'-demo' if wants_demo() else ''}.json"
    response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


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
    progress, message = change_progress(curriculum, apply, action="status")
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
    elif action not in ("tambah", "pindah", "hapus", "kosongkan", "urungkan"):
        return bad_request("Aksi rencana tidak dikenal.")
    if action == "kosongkan" and data.get("konfirmasi") not in ("ya", True):
        return bad_request("Konfirmasi dulu sebelum mengosongkan rencana.")
    if action == "urungkan":
        done = undo_removal(curriculum)
        if done is None:
            return bad_request("Tidak ada langkah yang bisa diurungkan.")
        return respond(curriculum, derived, done[0], None, done[1])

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
            return f"{curriculum.courses[code]['name']} dikeluarkan dari rencana. Bisa diurungkan."
        if action == "kosongkan":
            for other in list(plan_):
                remove_from_plan(progress, other)
            return "Rencana dikosongkan. Status lulus dan sedang diambil tidak diubah. Bisa diurungkan."
        if action == "target":
            progress["settings"]["target_credits"] = target
            return "Target SKS disimpan sebagai preferensi pribadi." if target else "Target SKS dihapus."
        raise ValueError
    try:
        progress, message = change_progress(curriculum, apply, action=f"rencana-{action}")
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
    progress, message = change_progress(curriculum, apply, action="impor")
    return respond(curriculum, derived, progress, None, message)
