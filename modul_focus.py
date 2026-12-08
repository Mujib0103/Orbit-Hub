"""Flask Blueprint Agenda. Identitas Orbit bersama + SQLite lokal + CSRF bersama (v3.0).

Sejak v3.0 tugas disimpan atas nama pemilik Orbit yang sama dengan Kalkulator IP dan Roadmap
(``akademik.owner()``: akun SCELE yang masuk, atau tamu browser ini). Akibatnya keluar dari akun juga
menutup tugas akun, dan CSRF memakai token sesi yang sama dengan modul akademik.

Versi sebelumnya memakai cookie terpisah ``orbit_focus_owner`` (path /modul/focus). Tugas lama itu tidak
dipindahkan diam-diam: halaman menampilkan pratinjau dan tombol "Pindahkan" (aksi ``adopt_legacy``).
Pemindahan hanya bisa dilakukan oleh browser yang memegang cookie lama tersebut, idempoten (pemindahan
kedua tidak menemukan apa pun), lalu cookie lama dihapus.
"""
import sqlite3, re
from contextlib import closing
from pathlib import Path
from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, request, render_template, redirect, session, url_for, make_response, abort
import akademik
import orbit_store
from focus_engine import TYPES, COURSES, validate, dashboard, plan, capacity_forecast

bp=Blueprint('focus',__name__,url_prefix='/modul/focus')
# Sesi kedaluwarsa, CSRF, header privat, dan cookie tamu mengikuti modul akademik (identitas bersama).
bp.before_request(akademik.verify)
bp.after_request(akademik.private)
LEGACY_COOKIE='orbit_focus_owner'

def today():
    return datetime.now(timezone(timedelta(hours=7))).date()

def db_path():
    configured=current_app.config.get('ORBIT_FOCUS_DB')
    return Path(configured) if configured else Path(current_app.instance_path)/'orbit_focus.sqlite3'

def connect():
    path=db_path(); path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path); db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, course TEXT NOT NULL, kind TEXT NOT NULL, due TEXT NOT NULL, hours REAL NOT NULL, difficulty INTEGER NOT NULL, weight REAL, done INTEGER NOT NULL DEFAULT 0)')
    return db

def read_tasks(owner):
    """Tugas milik satu pemilik, tanpa membuat berkas (dipakai juga oleh Dasbor). [] bila belum ada."""
    path=db_path()
    if not path.exists(): return []
    try:
        with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro',uri=True,timeout=10)) as db:
            db.row_factory=sqlite3.Row
            return [dict(r) for r in db.execute('SELECT * FROM tasks WHERE owner=? ORDER BY id',(owner,))]
    except sqlite3.Error:
        return []

def legacy_owner():
    """Pemilik lama dari cookie orbit_focus_owner (hanya bila formatnya sah)."""
    token=request.cookies.get(LEGACY_COOKIE,'')
    return token if re.fullmatch('[a-f0-9]{64}',token) else None

def response(body,capacity=None,forget_legacy=False):
    r=make_response(body)
    if capacity is not None: r.set_cookie('orbit_focus_capacity',str(capacity),max_age=31536000,httponly=True,samesite='Strict',secure=request.is_secure,path='/modul/focus')
    if forget_legacy: r.delete_cookie(LEGACY_COOKIE,path='/modul/focus',samesite='Strict',httponly=True,secure=request.is_secure)
    r.headers['Cache-Control']='no-store'; return r

@bp.route('/',methods=['GET','POST'])
def index():
    owner=akademik.owner(); db=connect(); error=None; edit=None; form={}
    legacy=legacy_owner()
    try:
        if request.method=='POST':
            action=request.form.get('action'); raw=request.form.get('id','')
            if action=='adopt_legacy':
                # Pindahkan SEMUA tugas lama browser ini ke pemilik Orbit sekarang. Idempoten.
                moved=db.execute('UPDATE tasks SET owner=? WHERE owner=?',(owner,legacy)).rowcount if legacy else 0
                db.commit()
                return response(redirect(url_for('focus.index',dipindah=moved)),forget_legacy=True)
            if action in ('edit','toggle','delete'):
                if not raw.isdigit(): abort(400)
                edit=db.execute('SELECT * FROM tasks WHERE id=? AND owner=?',(raw,owner)).fetchone()
                if edit is None: abort(404)
            try:
                if action in ('add','edit'):
                    form=validate(request.form)
                    vals=tuple(form[k] for k in ('name','course','kind','due','hours','difficulty','weight'))
                    if action=='add': db.execute('INSERT INTO tasks(owner,name,course,kind,due,hours,difficulty,weight) VALUES(?,?,?,?,?,?,?,?)',(owner,*vals))
                    else: db.execute('UPDATE tasks SET name=?,course=?,kind=?,due=?,hours=?,difficulty=?,weight=? WHERE id=? AND owner=?',(*vals,raw,owner))
                elif action=='toggle': db.execute('UPDATE tasks SET done=1-done WHERE id=? AND owner=?',(raw,owner))
                elif action=='delete': db.execute('DELETE FROM tasks WHERE id=? AND owner=?',(raw,owner))
                else: abort(400)
                db.commit(); return response(redirect(url_for('focus.index')))
            except ValueError as exc: error=str(exc); form=request.form
        elif request.args.get('edit','').isdigit():
            edit=db.execute('SELECT * FROM tasks WHERE id=? AND owner=?',(request.args['edit'],owner)).fetchone()
            if edit is None: abort(404)
            form=dict(edit)
        elif request.args.get('course'):
            # Prefill dari halaman mata kuliah terhubung. Teks biasa; tetap divalidasi saat disimpan.
            form={'course':request.args['course'].strip()[:120]}
        tasks=[dict(r) for r in db.execute('SELECT * FROM tasks WHERE owner=?',(owner,))]
        legacy_tasks=[dict(r) for r in db.execute('SELECT name,course,due,done FROM tasks WHERE owner=? ORDER BY due',(legacy,))] if legacy else []
        data=dashboard(tasks,today())
        try:
            capacity=float(request.args.get('capacity',request.cookies.get('orbit_focus_capacity','3')))
            if not 0.25<=capacity<=16: raise ValueError()
        except (ValueError,AssertionError): capacity=3
        data['weeks']=capacity_forecast(data['weeks'],today(),capacity)
        chart_max=max(1,*(max(w['hours'],w['capacity']) for w in data['weeks']))
        sessions,warnings=plan(data['active'],today(),capacity)
        moved=request.args.get('dipindah','')
        return response(render_template('focus.html',**data,focus_csrf=session['csrf'],types=TYPES,courses=COURSES,form=form,edit=edit,error=error,capacity=capacity,sessions=sessions,warnings=warnings,today=today(),total=len(tasks),chart_max=chart_max,
                                        imported=orbit_store.imported_task_ids(owner),legacy_tasks=legacy_tasks,moved=int(moved) if moved.isdigit() else None),
                        capacity,forget_legacy=bool(legacy) and not legacy_tasks)
    finally: db.close()
