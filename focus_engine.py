"""Pure Python calculations. Scores are heuristics, not mental-health measures."""
from datetime import date, timedelta
from collections import Counter
import math

TYPES = {'Lab':1.1,'TP':1.3,'Kuis':1.0,'Tugas individu':1.0,'Tugas kelompok':1.3,'Proyek':1.4,'Praktikum':1.1,'UTS':1.5,'UAS':1.6,'Lainnya':1.0}
COURSES = ['DDP1 — Dasar-Dasar Pemrograman 1','DDP2 — Dasar-Dasar Pemrograman 2','MD1 — Matematika Diskret 1','MD2 — Matematika Diskret 2','PSD — Pengantar Sistem Digital','Kalkulus 1','Kalkulus 2','POK — Pengantar Organisasi Komputer','PBP — Pemrograman Berbasis Platform','SDA — Struktur Data & Algoritma','Aljabar Linier','Sistem Operasi','Statistika & Probabilitas','Basis Data','Manajemen Bisnis','Komunikasi Bisnis dan Teknis','Dasar-Dasar Arsitektur Komputer','Prinsip-Prinsip Sistem Informasi','MPKT','MPK Agama','MPK Bahasa Inggris']

def validate(form):
    name, course = str(form.get('name','')).strip(), str(form.get('course','')).strip()
    kind = form.get('kind')
    if not name or not course or len(name)>120 or len(course)>120 or kind not in TYPES:
        raise ValueError('Isi nama tugas, mata kuliah, dan jenis tugas dengan benar (maksimal 120 karakter).')
    try:
        due = date.fromisoformat(form['due']); hours=float(form['hours']); difficulty=int(form['difficulty'])
        weight=float(form['weight']) if form.get('weight','') != '' else None
        if not math.isfinite(hours) or not 0.25 <= hours <= 200 or not 1 <= difficulty <= 5 or (weight is not None and (not math.isfinite(weight) or not 0 <= weight <= 100)):
            raise ValueError()
    except (ValueError, TypeError, KeyError, OverflowError):
        raise ValueError('Periksa tanggal, estimasi (0,25–200 jam), kesulitan (1–5), dan bobot (0–100%).') from None
    return dict(name=name,course=course,kind=kind,due=due.isoformat(),hours=hours,difficulty=difficulty,weight=weight)

def priority(t,today):
    days=(date.fromisoformat(t['due'])-today).days
    # Unknown grade weight is excluded and remaining factors normalized.
    score=40/(max(0,days)+1)+25*t['difficulty']/5+20*min(t['hours']/10,1)
    if t['weight'] is None: score=score/85*100
    else: score+=15*min(t['weight']/30,1)
    return round(score,2)

def workload(t):
    return t['hours']*t['difficulty']/3*TYPES[t['kind']]

def level(n):
    return 'Ringan' if n<12 else 'Sedang' if n<22 else 'Berat' if n<34 else 'Sangat berat'

def dashboard(tasks,today):
    active=[]
    for t in tasks:
        if t['done']: continue
        days=(date.fromisoformat(t['due'])-today).days
        score=priority(t,today)
        label="Terlambat" if days<0 else "Tinggi" if score>=55 else "Sedang" if score>=40 else "Rendah"
        active.append(dict(t,days=days,score=score,priority_label=label))
    active.sort(key=lambda t:(t['days']>=0,-t['score'],t['due'],t['id']))
    monday=today-timedelta(days=today.weekday()); weeks=[]
    for i in range(8):
        start=monday+timedelta(weeks=i); end=start+timedelta(days=6)
        group=[t for t in active if start<=date.fromisoformat(t['due'])<=end and t['days']>=0]
        load=sum(map(workload,group)); weeks.append(dict(start=start,end=end,load=round(load,1),level=level(load),hours=round(sum(t['hours'] for t in group),1),count=len(group)))
    collisions=sorted((d,n) for d,n in Counter(t['due'] for t in active if t['days']>=0).items() if n>=2)
    return dict(active=active,weeks=weeks,collisions=collisions,overdue=sum(t['days']<0 for t in active),soon=sum(0<=t['days']<=2 for t in active),completed=[t for t in tasks if t['done']])

def plan(active,today,capacity):
    """Earliest-deadline allocation, daily capacity shared across all tasks.
    Date-only deadline: schedule BEFORE due date, not on due date.
    """
    slots={today+timedelta(days=i):capacity for i in range(56)}; sessions=[]; warnings=[]
    for t in sorted(active,key=lambda t:(t['due'],-t['score'],t['id'])):
        remaining=t['hours']; due=date.fromisoformat(t['due'])
        if due>today+timedelta(days=56): continue
        for day,free in slots.items():
            if day>=due or remaining<=1e-8: break
            amount=min(free,remaining)
            if amount>1e-8:
                sessions.append(dict(day=day.isoformat(),name=t['name'],course=t['course'],hours=round(amount,2)))
                slots[day]-=amount; remaining-=amount
        if remaining>1e-8: warnings.append(f"{t['name']}: {remaining:.2f} jam belum teralokasi sebelum deadline.")
    return sorted(sessions,key=lambda s:s['day']),warnings


def capacity_forecast(weeks, today, daily_hours):
    """Compare deadline-bucket hours with remaining calendar-day capacity.
    Not a schedule or guarantee; the separate planner checks individual deadlines.
    """
    if not math.isfinite(daily_hours) or not 0.25 <= daily_hours <= 16:
        raise ValueError('Kapasitas harian harus 0,25–16 jam.')
    result=[]
    for week in weeks:
        days=max(0,(week['end']-max(today,week['start'])).days+1)
        capacity=days*daily_hours
        hours=week['hours']
        percent=hours/capacity*100 if capacity else None
        result.append(dict(week,days=days,capacity=capacity,percent=round(percent,1) if percent is not None else None,excess=round(max(0,hours-capacity),2),over=hours>capacity))
    return result
