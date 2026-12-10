"""Adapter BACA antarmodul (v3.0). Setiap fungsi memakai sumber yang berwenang dan perhitungannya sendiri.

| Data                        | Sumber berwenang                        | Perhitungan dipakai ulang                  |
|-----------------------------|-----------------------------------------|--------------------------------------------|
| Nilai, IP semester          | akademik.sqlite3 (Kalkulator IP)        | akademik.read, kalkulator.calculate/semester|
| Nilai SCELE + waktu sinkron | snapshot di akademik.sqlite3            | data_scele (lewat akademik.read)           |
| Tugas, prioritas, beban     | orbit_focus.sqlite3 (Agenda)            | focus_engine.dashboard                     |
| Status, rencana, analisis   | roadmap.sqlite3 + dataset kurikulum     | modul_roadmap (cache struktural)           |
| Konfirmasi pemetaan         | orbit_hub.sqlite3 (orbit_store)         | course_registry                            |

Tidak ada data yang disalin ke tempat lain hanya untuk ditampilkan. Semua pembacaan read-only dan
tidak membuat berkas. Pemilik (``owner``) selalu berasal dari server (``akademik.owner()``).
"""
from contextlib import closing
from pathlib import Path
import sqlite3

from flask import current_app, session

import akademik
import modul_focus
import modul_roadmap
import orbit_store
from akun_scele import token_aktif
from course_registry import CourseRegistry, manual_key
from focus_engine import dashboard as agenda_dashboard
from kalkulator import calculate, semester
from roadmap_engine import normalise

_registry = {}


# --------------------------------------------------------------------------- per modul
def calculator(owner):
    """Mata kuliah Kalkulator IP + laporan per mata kuliah + ringkasan semester dari kalkulator.semester."""
    path = Path(current_app.config.get("ORBIT_DB") or Path(current_app.instance_path) / "akademik.sqlite3")
    courses, snapshot = [], {}
    if path.exists():
        try:
            with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
                con.execute("SELECT 1 FROM workspace LIMIT 1")
                courses, snapshot, _ = akademik.read(con, owner)
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            courses, snapshot = [], {}
    reports = [calculate(c, akademik.course_source(c, snapshot)) for c in courses]
    return {"courses": courses, "reports": dict(zip((c["id"] for c in courses), reports)),
            "summary": semester(courses, reports) if courses else None, "snapshot": snapshot or {}}


def agenda(owner):
    """Tugas Agenda + hasil focus_engine.dashboard (definisi prioritas dan beban yang sama dengan Agenda)."""
    tasks = modul_focus.read_tasks(owner)
    return {"tasks": tasks, "view": agenda_dashboard(tasks, modul_focus.today())}


def roadmap():
    """Kurikulum ASLI (bukan demo) dari program studi aktif + status/rencana pemilik aktif, atau None.

    ``choose`` True: beberapa program studi terpasang dan pemilik belum memilih di Roadmap.
    """
    curriculum, derived, error = modul_roadmap.load(False)
    if curriculum is None:
        return {"curriculum": None, "derived": None, "progress": None, "error": error,
                "choose": modul_roadmap.needs_choice()}
    return {"curriculum": curriculum, "derived": derived, "progress": modul_roadmap.read_progress(curriculum),
            "error": None, "choose": False}


def scele(snapshot):
    """Keadaan SCELE yang JUJUR: terhubung = sesi akun + token aktif di memori server; waktu dari snapshot."""
    account = session.get("akun")
    courses = (snapshot or {}).get("courses", {})
    return {"account": account, "connected": bool(account) and token_aktif() is not None,
            "when": (snapshot or {}).get("when") or None, "warnings": list((snapshot or {}).get("warnings", [])),
            "courses": courses}


def registry(curriculum):
    """Indeks struktural per objek kurikulum (aman dibagi antarpengguna: tidak berisi data pribadi)."""
    key = id(curriculum)
    cached = _registry.get(key)
    if cached is None or cached[0] is not curriculum:
        _registry.clear()
        cached = _registry[key] = (curriculum, CourseRegistry(curriculum))
    return cached[1]


# --------------------------------------------------------------------------- indeks mata kuliah lintas modul
def agenda_key(text):
    return normalise(text)


def course_index(owner, calc, tasks, reg, links):
    """Kelompokkan catatan semua modul per mata kuliah kanonis.

    Hasil: {kunci: entri}. Kunci = kode kurikulum bila cocok/dikonfirmasi, selain itu ``m-<hash nama>``
    (mata kuliah manual atau belum terpetakan; tetap ditampilkan, tidak pernah dibuang).
    Setiap entri mencatat sumber aslinya (``refs``) beserta status pemetaan masing-masing.
    """
    snapshot = calc["snapshot"]
    scele_courses = snapshot.get("courses", {})
    entries = {}

    def entry(match, name):
        key = match["code"] or manual_key(name)
        item = entries.setdefault(key, {"key": key, "code": match["code"], "name": None, "refs": [],
                                         "records": [], "tasks": [], "scele": []})
        if match["code"]:
            item["name"] = reg.courses[match["code"]]["name"]
        elif not item["name"]:
            item["name"] = name
        return item

    linked_scele = set()
    for record in calc["courses"]:
        texts = [record["name"]]
        src = scele_courses.get(record.get("source") or "")
        if src:
            texts += [src.get("name", ""), src.get("short", "")]
            linked_scele.add(record["source"])
        match = reg.resolve(*texts, link=links.get(("kalkulator", record["id"])))
        item = entry(match, record["name"])
        item["records"].append(record)
        item["refs"].append({"source": "kalkulator", "key": record["id"], "label": record["name"], "match": match})
        if src:
            item["scele"].append(dict(src, sync=True))
    for cid, src in scele_courses.items():
        if cid in linked_scele:
            continue
        match = reg.resolve(src.get("name", ""), src.get("short", ""), link=links.get(("scele", cid)))
        item = entry(match, src.get("name") or src.get("short") or cid)
        item["scele"].append(dict(src, sync=False))
        item["refs"].append({"source": "scele", "key": cid, "label": src.get("name") or cid, "match": match})
    seen_agenda = {}
    for task in tasks:
        text = task["course"]
        match = reg.resolve(text, link=links.get(("agenda", agenda_key(text))))
        item = entry(match, text)
        item["tasks"].append(task)
        if (item["key"], agenda_key(text)) not in seen_agenda:
            seen_agenda[(item["key"], agenda_key(text))] = True
            item["refs"].append({"source": "agenda", "key": agenda_key(text), "label": text, "match": match})
    for item in entries.values():
        states = {ref["match"]["status"] for ref in item["refs"]}
        item["needs_review"] = bool(states & {"ambigu"}) or any(ref["match"].get("stale") for ref in item["refs"])
    return entries


def personal_links(owner, reg):
    return orbit_store.course_links(owner, reg.program) if reg.program else {}
