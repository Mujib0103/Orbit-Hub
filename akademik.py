"""Halaman akademik, penyimpanan SQLite, dan sinkronisasi akun."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3

import requests
from flask import (Blueprint, abort, current_app, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)

from akun_scele import SceleTidakTersedia, formulir_valid, hapus_token, token_aktif
from data_scele import GRADE_SYNC_VERSION, SesiHabis, grade_snapshot, load_sync
from kalkulator import LETTERS, SCALE, SCHEMES, calculate, make_course, merge_grades, norm, semester, validate

bp = Blueprint("akademik", __name__)


def owner():
    account = session.get("akun")
    if account:
        return f'scele/{account["id"]}'
    key = request.cookies.get("orbit_tamu") or getattr(g, "guest_key", None)
    if not key or len(key) != 43:
        key = g.guest_key = secrets.token_urlsafe(32)
    return "tamu/" + hashlib.sha256(key.encode()).hexdigest()


@bp.before_request
def verify():
    if session.get("akun") and not token_aktif():
        session.clear()
        flash("Sesi akun berakhir. Masuk kembali untuk membuka data SCELE.")
        if request.is_json:
            return jsonify(error="Sesi berakhir. Masuk kembali sebelum menyimpan."), 401
        return redirect(url_for("akun.login"), 303)
    if request.method == "POST":
        request.max_content_length = 3 * 1024 * 1024
        if not formulir_valid():
            if request.is_json:
                return jsonify(error="Sesi formulir berakhir. Muat ulang halaman."), 403
            abort(403)
    session.setdefault("csrf", secrets.token_urlsafe(32))
    if (session.get("akun") and session.get("nilai_sync_dicoba") != GRADE_SYNC_VERSION
            and request.method == "GET" and request.endpoint in {
                "akademik.index", "akademik.editor", "akademik.dashboard"
            }):
        return refresh_grades()


@bp.after_request
def private(response):
    response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "same-origin",
                             "X-Frame-Options": "DENY"})
    if getattr(g, "guest_key", None):
        response.set_cookie("orbit_tamu", g.guest_key, max_age=365*86400, httponly=True,
                            samesite="Lax", secure=current_app.config["SESSION_COOKIE_SECURE"])
    return response


@contextmanager
def db(write=False):
    path = Path(current_app.config.get("ORBIT_DB") or Path(current_app.instance_path)/"akademik.sqlite3")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS workspace (owner TEXT PRIMARY KEY, courses TEXT NOT NULL, snapshot TEXT NOT NULL, sync_rev INTEGER NOT NULL)")
        if write:
            con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    finally:
        con.close()


def read(con, owner_key=None):
    row = con.execute("SELECT courses,snapshot,sync_rev FROM workspace WHERE owner=?", (owner_key or owner(),)).fetchone()
    if not row:
        return [], {}, 0
    courses, snapshot = json.loads(row[0]), json.loads(row[1])
    if snapshot.get("scope") != "grades":
        # Preserve only the final result that a user explicitly chose before upgrading.
        for course in courses:
            if course["mode"] == "published":
                old_rows = course_source(course, snapshot).get("grades", [])
                final = next((r["score"] for r in old_rows if r.get("total") == "course"), None)
                if final is None:
                    course["mode"] = "components"
                else:
                    course["saved_final"] = final
    for course in courses:
        old_grades = course_source(course, snapshot).get("grades", [])
        empty = {r["ref"]: r.get("name") for r in old_grades if r.get("ref") and r.get("score") is None}
        if not empty:
            continue
        kept_groups = []
        for group_ in course["groups"]:
            items = group_["items"]
            kept = []
            for item in items:
                if item.get("ref") in empty and item.get("manual") is None and not item.get("override"):
                    if not group_.get("best") and item["name"] == empty[item["ref"]]:
                        continue
                    item["ref"] = ""
                kept.append(item)
            if kept or not items or group_.get("weight") is not None:
                group_["items"] = kept
                kept_groups.append(group_)
        course["groups"] = kept_groups
    return courses, grade_snapshot(snapshot), row[2]


def write(con, courses, snapshot, rev):
    con.execute("INSERT OR REPLACE INTO workspace VALUES (?,?,?,?)",
                (owner(), json.dumps(courses, ensure_ascii=False), json.dumps(snapshot, ensure_ascii=False), rev))


def locate(courses, key):
    return next((c for c in courses if c["id"] == key), None) or abort(404)


def course_source(course, snapshot):
    return snapshot.get("courses", {}).get(course.get("source"), {})


def match(name, sources):
    matches = [k for k, v in sources.items() if norm(name) in (norm(v["name"]), norm(v["short"]))]
    return matches[0] if len(matches) == 1 else ""


def guest_courses(con):
    key = request.cookies.get("orbit_tamu", "")
    if session.get("akun") and len(key) == 43:
        return read(con, "tamu/" + hashlib.sha256(key.encode()).hexdigest())[0]
    return []


@bp.post("/kalkulator/salin-tamu")
def copy_guest():
    if not session.get("akun"):
        abort(403)
    with db(True) as con:
        courses, snapshot, rev = read(con)
        existing = {norm(c["name"]) for c in courses}
        taken = {c["source"] for c in courses if c["source"]}
        count = 0
        for c in guest_courses(con):
            if norm(c["name"]) in existing:
                continue
            src_id = match(c["name"], snapshot.get("courses", {}))
            if src_id and src_id not in taken:
                c["source"] = src_id
                taken.add(src_id)
                merge_grades(c, course_source(c, snapshot))
            courses.append(c)
            existing.add(norm(c["name"]))
            count += 1
        write(con, courses, snapshot, rev)
    flash(f"{count} mata kuliah tamu disalin. Mata kuliah dengan nama yang sama dilewati.")
    return redirect(url_for(".index"), 303)


@bp.get("/kalkulator")
def index():
    with db() as con:
        courses, snapshot, _ = read(con)
        names = {norm(c["name"]) for c in courses}
        can_copy = any(norm(c["name"]) not in names for c in guest_courses(con))
    reports = [calculate(c, course_source(c, snapshot)) for c in courses]
    return render_template("kalkulator/index.html", courses=courses, rows=zip(courses, reports),
                           can_copy=can_copy, total=semester(courses, reports), snapshot=snapshot,
                           scale=SCALE, schemes=SCHEMES, letters=LETTERS)


@bp.post("/kalkulator/tambah")
def add():
    with db(True) as con:
        courses, snapshot, rev = read(con)
        sources = snapshot.get("courses", {})
        name = request.form.get("name", "").strip()[:400]
        source = request.form.get("source") or (match(name, sources) if name else "")
        if source and source not in sources:
            abort(400)
        if not name and not source:
            flash("Isi nama mata kuliah atau pilih kelas dari SCELE.")
            return redirect(url_for(".index"), 303)
        preset = "" if request.form.get("setup") == "manual" else request.form.get("preset")
        course = make_course(name or sources[source]["name"], preset, source)
        if request.form.get("setup") == "letter":
            letter = request.form.get("letter", "")
            sks = request.form.get("sks", type=int)
            if letter not in LETTERS or sks is None or not 1 <= sks <= 100:
                flash("Pilih nilai huruf dan isi SKS antara 1 dan 100.")
                return redirect(url_for(".index", _anchor="tambah"), 303)
            course.update(mode="letter", letter=letter, sks=sks, groups=[])
        existing = next((c for c in courses if source and c["source"] == source), None)
        if existing:
            if course["mode"] == "letter":
                existing.update(mode="letter", letter=course["letter"], sks=course["sks"], revision=existing["revision"] + 1)
                write(con, courses, snapshot, rev)
            return redirect(url_for(".editor", key=existing["id"]), 303)
        if source:
            merge_grades(course, sources[source])
        course["revision"] = 1
        courses.append(course)
        write(con, courses, snapshot, rev)
    return redirect(url_for(".editor", key=course["id"]), 303)


@bp.post("/kalkulator/contoh")
def example():
    with db(True) as con:
        courses, snapshot, rev = read(con)
        if not courses:
            for name, sks, letter in [("MPK Agama",2,"B"), ("Kalkulus 1",3,"D"), ("MPK B. Inggris",2,"B+"),
                                      ("MD1",3,"C"), ("DDP1",4,"A"), ("PSD",4,"A-")]:
                c = make_course(name, "")
                c.update(sks=sks, letter=letter, mode="letter", revision=1)
                courses.append(c)
            write(con, courses, snapshot, rev)
            flash("Enam mata kuliah contoh telah dimasukkan.")
    return redirect(url_for(".index"), 303)


@bp.get("/kalkulator/<key>")
def editor(key):
    with db() as con:
        courses, snapshot, _ = read(con)
    c = locate(courses, key)
    source = course_source(c, snapshot)
    return render_template("kalkulator/editor.html", course=c, source=source, snapshot=snapshot,
                           report=calculate(c, source), letters=LETTERS)


@bp.post("/kalkulator/<key>/simpan")
def save(key):
    body = request.get_json()
    if not isinstance(body, dict):
        abort(400)
    with db(True) as con:
        courses, snapshot, rev = read(con)
        c = locate(courses, key)
        if body.get("revision") != c["revision"]:
            return jsonify(error="Data berubah di tab lain atau setelah sinkronisasi. Muat ulang untuk memakai versi terbaru."), 409
        try:
            model = validate(body)
            if model["mode"] == "published" and c.get("saved_final") is None:
                raise ValueError("Pilih nilai komponen atau nilai huruf.")
        except ValueError as e:
            return jsonify(error=str(e)), 422
        old_refs = {i["ref"] for g in c["groups"] for i in g["items"] if i["ref"]}
        new_refs = {i["ref"] for g in model["groups"] for i in g["items"] if i["ref"]}
        c["ignored"] = sorted((set(c.get("ignored", [])) | old_refs) - new_refs)
        c.update(model)
        c["revision"] += 1
        source = course_source(c, snapshot)
        report = calculate(c, source)
        write(con, courses, snapshot, rev)
    return jsonify(revision=c["revision"], result=render_template("kalkulator/result.html", report=report, course=c))


@bp.post("/kalkulator/<key>/hubungkan")
def link(key):
    with db(True) as con:
        courses, snapshot, rev = read(con)
        c = locate(courses, key)
        source = request.form.get("source")
        if not source or source not in snapshot.get("courses", {}):
            abort(400)
        if c["source"] or any(v["source"] == source for v in courses):
            flash("Kelas SCELE sudah terhubung ke mata kuliah di semester ini.")
        else:
            c["source"] = source
            merge_grades(c, snapshot["courses"][source])
            c["revision"] += 1
            write(con, courses, snapshot, rev)
    return redirect(url_for(".editor", key=key), 303)


@bp.post("/kalkulator/<key>/hapus")
def remove(key):
    with db(True) as con:
        courses, snapshot, rev = read(con)
        c = locate(courses, key)
        courses.remove(c)
        write(con, courses, snapshot, rev)
    return redirect(url_for(".index"), 303)


@bp.get("/scele")
def dashboard():
    with db() as con:
        courses, snapshot, _ = read(con)
    connected = {c["source"]: c["id"] for c in courses if c["source"]}
    return render_template("scele.html", snapshot=snapshot, connected=connected)


@bp.get("/agenda")
def agenda():
    return redirect(url_for("halaman_fitur", slug="agenda"))


@bp.post("/scele/sinkron")
def sync():
    if not session.get("akun"):
        return redirect(url_for("akun.login"), 303)
    redirect_response = refresh_grades()
    return redirect_response or redirect(url_for(".dashboard"), 303)


def refresh_grades():
    # Coba sekali per sesi saat membuka nilai. Tombol sinkron tetap bisa dipakai kapan saja.
    session["nilai_sync_dicoba"] = GRADE_SYNC_VERSION
    with db() as con:
        _, previous, before = read(con)
    try:
        fresh = load_sync(token_aktif(), session["akun"]["id"], previous)
    except SesiHabis:
        hapus_token()
        session.clear()
        flash("SCELE meminta login ulang. Data terakhir tersimpan di akunmu.")
        return redirect(url_for("akun.login"), 303)
    except (SceleTidakTersedia, requests.RequestException, KeyError, ValueError, TypeError):
        flash("Daftar kelas belum bisa diambil. Periksa koneksi dan izin Moodle mobile, lalu coba sinkron lagi.")
        return None
    with db(True) as con:
        courses, snapshot, rev = read(con)
        if before == rev:
            taken = {c["source"] for c in courses if c["source"]}
            for c in courses:
                if not c["source"]:
                    possible = match(c["name"], fresh["courses"])
                    if possible and possible not in taken:
                        taken.add(possible)
                        c["source"] = possible
                if c["source"]:
                    src = course_source(c, fresh)
                    merge_grades(c, src)
                    c["revision"] += 1
            write(con, courses, fresh, rev+1)


