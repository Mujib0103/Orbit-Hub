"""Penyimpanan kecil untuk data PENGHUBUNG antarmodul (v3.0).

Berkas: ``instance/orbit_hub.sqlite3`` (dapat diganti lewat konfigurasi ``ORBIT_HUB_DB``).
Basis data modul lain TIDAK diubah skemanya: nilai tetap di ``akademik.sqlite3``, tugas tetap di
``orbit_focus.sqlite3``, status Roadmap tetap di ``roadmap.sqlite3``. Berkas ini hanya menyimpan:

- ``course_links``  konfirmasi pengguna bahwa sebuah catatan (mata kuliah Kalkulator, kelas SCELE,
                    atau nama mata kuliah di Agenda) adalah mata kuliah kurikulum tertentu, atau
                    sengaja BUKAN mata kuliah kurikulum (``code`` kosong = mata kuliah manual).
- ``agenda_links``  tenggat SCELE yang sudah ditambahkan pengguna ke Agenda: id eksternal yang
                    stabil -> id tugas Agenda, agar sinkron ulang tidak membuat duplikat. ``due_at``
                    menyimpan cap waktu SCELE yang persis (UTC); ``due`` adalah tanggal Agenda.
- ``sync_log``      waktu dan ringkasan sinkronisasi terakhir per jenis (berhasil atau gagal).

Semua tabel dibuat dengan ``CREATE TABLE IF NOT EXISTS`` dan kolom baru hanya ditambahkan (idempoten, aditif).
Menghapus berkas ini hanya menghapus konfirmasi, tautan, dan log sinkron. Itu BUKAN rollback lengkap bila
pengguna sudah menyalin data tamu, memindahkan tugas Agenda lama, atau menerima tanggal dari SCELE: perubahan
itu ada di basis data modul lain (lihat docs/INTEGRASI_V3.md, bagian Cadangan dan pemulihan).
Setiap koneksi ditutup lewat ``closing``. Semua kueri memakai ``owner`` dari server, tidak dari klien.
"""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from flask import current_app

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS course_links (
        owner TEXT NOT NULL, program TEXT NOT NULL, source TEXT NOT NULL, source_key TEXT NOT NULL,
        code TEXT NOT NULL, label TEXT NOT NULL, created_at TEXT NOT NULL,
        PRIMARY KEY (owner, program, source, source_key))""",
    """CREATE TABLE IF NOT EXISTS agenda_links (
        owner TEXT NOT NULL, external_id TEXT NOT NULL, task_id INTEGER NOT NULL, scele_course TEXT NOT NULL,
        due TEXT NOT NULL, state TEXT NOT NULL, last_seen TEXT NOT NULL, due_at TEXT,
        PRIMARY KEY (owner, external_id))""",
    """CREATE TABLE IF NOT EXISTS sync_log (
        owner TEXT NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL, ok INTEGER NOT NULL, summary TEXT NOT NULL,
        last_ok TEXT, PRIMARY KEY (owner, kind))""",
)
SOURCES = ("kalkulator", "scele", "agenda")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def path():
    configured = current_app.config.get("ORBIT_HUB_DB")
    return Path(configured) if configured else Path(current_app.instance_path) / "orbit_hub.sqlite3"


@contextmanager
def connect(write=False):
    """Baca tanpa membuat berkas (GET tidak menulis); tulis dalam satu transaksi."""
    target = path()
    if not write:
        if not target.exists():
            yield None
            return
        with closing(sqlite3.connect(f"{target.as_uri()}?mode=ro", uri=True, timeout=10)) as con:
            try:
                con.execute("SELECT 1 FROM course_links LIMIT 1")
            except sqlite3.Error:
                yield None
                return
            yield con
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(target, timeout=10)) as con:
        for statement in SCHEMA:
            con.execute(statement)
        upgrade(con)
        con.execute("BEGIN IMMEDIATE")
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback()
            raise


# --------------------------------------------------------------------------- course_links
def course_links(owner, program):
    """{(source, source_key): (code, label)} untuk satu pemilik dan program."""
    with connect() as con:
        if con is None:
            return {}
        rows = con.execute("SELECT source, source_key, code, label FROM course_links WHERE owner=? AND program=?",
                           (owner, program)).fetchall()
    return {(source, key): (code, label) for source, key, code, label in rows}


def set_course_link(owner, program, source, source_key, code, label):
    if source not in SOURCES:
        raise ValueError(source)
    with connect(True) as con:
        con.execute("INSERT INTO course_links VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner, program, source, source_key) "
                    "DO UPDATE SET code=excluded.code, label=excluded.label, created_at=excluded.created_at",
                    (owner, program, source, source_key, code, label[:200], now()))


def clear_course_link(owner, program, source, source_key):
    with connect(True) as con:
        con.execute("DELETE FROM course_links WHERE owner=? AND program=? AND source=? AND source_key=?",
                    (owner, program, source, source_key))


def copy_course_links(con, source_owner, target_owner):
    """Salin konfirmasi tamu ke akun tanpa menimpa konfirmasi akun (dipakai pemindahan data tamu)."""
    con.execute("INSERT OR IGNORE INTO course_links SELECT ?, program, source, source_key, code, label, created_at "
                "FROM course_links WHERE owner=?", (target_owner, source_owner))


# --------------------------------------------------------------------------- agenda_links + sync_log
LINK_FIELDS = ("external_id", "task_id", "scele_course", "due", "state", "last_seen", "due_at")


def upgrade(con):
    """Tambahan kolom untuk berkas hub yang dibuat versi sebelumnya. Aditif dan idempoten."""
    if "due_at" not in {row[1] for row in con.execute("PRAGMA table_info(agenda_links)")}:
        con.execute("ALTER TABLE agenda_links ADD COLUMN due_at TEXT")


def agenda_links(owner):
    with connect() as con:
        if con is None:
            return {}
        columns = {row[1] for row in con.execute("PRAGMA table_info(agenda_links)")}
        fields = [f for f in LINK_FIELDS if f in columns]          # berkas lama (baca-saja) mungkin tanpa due_at
        rows = con.execute(f"SELECT {', '.join(fields)} FROM agenda_links WHERE owner=?", (owner,)).fetchall()
    return {row[0]: {**dict.fromkeys(LINK_FIELDS), **dict(zip(fields, row))} for row in rows}


def imported_task_ids(owner):
    return {link["task_id"]: link for link in agenda_links(owner).values()}


def last_sync(owner, kind):
    with connect() as con:
        if con is None:
            return None
        row = con.execute("SELECT at, ok, summary, last_ok FROM sync_log WHERE owner=? AND kind=?",
                          (owner, kind)).fetchone()
    if not row:
        return None
    return {"at": row[0], "ok": bool(row[1]), "summary": json.loads(row[2]), "last_ok": row[3]}


def record_sync(con, owner, kind, ok, summary):
    stamp = now()
    con.execute("INSERT INTO sync_log VALUES (?,?,?,?,?,?) ON CONFLICT(owner, kind) DO UPDATE SET at=excluded.at, "
                "ok=excluded.ok, summary=excluded.summary, last_ok=COALESCE(excluded.last_ok, sync_log.last_ok)",
                (owner, kind, stamp, int(ok), json.dumps(summary, ensure_ascii=False), stamp if ok else None))
