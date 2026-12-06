"""Flask Blueprint. Browser-specific opaque cookie + local SQLite + CSRF token."""
import sqlite3, secrets, re
from pathlib import Path
from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, request, render_template, redirect, url_for, make_response, abort
from focus_engine import TYPES, COURSES, validate, dashboard, plan, capacity_forecast

bp=Blueprint('focus',__name__,url_prefix='/modul/focus')

def today():
    return datetime.now(timezone(timedelta(hours=7))).date()

def connect():
    path=Path(current_app.instance_path); path.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path/'orbit_focus.sqlite3'); db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, course TEXT NOT NULL, kind TEXT NOT NULL, due TEXT NOT NULL, hours REAL NOT NULL, difficulty INTEGER NOT NULL, weight REAL, done INTEGER NOT NULL DEFAULT 0)')
    return db

def identity():
    token=request.cookies.get('orbit_focus_owner','')
    return token if re.fullmatch('[a-f0-9]{64}',token) else secrets.token_hex(32)

def response(body,owner,capacity=None):
    r=make_response(body); r.set_cookie('orbit_focus_owner',owner,max_age=31536000,httponly=True,samesite='Strict',secure=request.is_secure,path='/modul/focus')
    if capacity is not None: r.set_cookie('orbit_focus_capacity',str(capacity),max_age=31536000,httponly=True,samesite='Strict',secure=request.is_secure,path='/modul/focus')
    r.headers['Cache-Control']='no-store'; return r

@bp.route('/',methods=['GET','POST'])
def index():
    owner=identity(); db=connect(); error=None; edit=None; form={}
    try:
        if request.method=='POST':
            if not secrets.compare_digest(request.form.get('csrf',''),owner) or request.cookies.get('orbit_focus_owner')!=owner: abort(403)
            action=request.form.get('action'); raw=request.form.get('id','')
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
                db.commit(); return response(redirect(url_for('focus.index')),owner)
            except ValueError as exc: error=str(exc); form=request.form
        elif request.args.get('edit','').isdigit():
            edit=db.execute('SELECT * FROM tasks WHERE id=? AND owner=?',(request.args['edit'],owner)).fetchone()
            if edit is None: abort(404)
            form=dict(edit)
        tasks=[dict(r) for r in db.execute('SELECT * FROM tasks WHERE owner=?',(owner,))]
        data=dashboard(tasks,today())
        try:
            capacity=float(request.args.get('capacity',request.cookies.get('orbit_focus_capacity','3')))
            if not 0.25<=capacity<=16: raise ValueError()
        except (ValueError,AssertionError): capacity=3
        data['weeks']=capacity_forecast(data['weeks'],today(),capacity)
        chart_max=max(1,*(max(w['hours'],w['capacity']) for w in data['weeks']))
        sessions,warnings=plan(data['active'],today(),capacity)
        return response(render_template('focus.html',**data,focus_csrf=owner,types=TYPES,courses=COURSES,form=form,edit=edit,error=error,capacity=capacity,sessions=sessions,warnings=warnings,today=today(),total=len(tasks),chart_max=chart_max),owner,capacity)
    finally: db.close()
