"""Identitas Orbit bersama (v3.0).

Satu aturan untuk semua modul (Kalkulator IP, Roadmap, Agenda, Dasbor), didefinisikan di
``akademik.owner()`` dan TIDAK diduplikasi di sini:

    masuk dengan SCELE  ->  "scele/<id pengguna Moodle>"   (dari sesi bertanda tangan server)
    tamu                ->  "tamu/<sha256(cookie orbit_tamu)>"   (cookie httponly acak per browser)

Pemilik tidak pernah dibaca dari parameter permintaan. Keluar (``/logout``) menghapus sesi, sehingga
semua modul kembali ke ruang tamu browser itu. Sesi akun yang tokennya sudah habis dibersihkan oleh
``akademik.verify`` sebelum modul mana pun membaca data.

Data tamu TIDAK digabung otomatis ke akun. ``guest_transfer_preview`` menunjukkan apa yang akan disalin,
``guest_transfer`` menyalin hanya bagian yang dipilih pengguna (formulir POST + CSRF). Kepemilikan data tamu
dibuktikan oleh cookie ``orbit_tamu`` di browser yang sama (aturan yang sudah dipakai Kalkulator IP untuk
"Salin data tamu"). Penyalinan idempoten: menjalankannya dua kali tidak membuat duplikat, dan data akun
tidak pernah ditimpa (bila berbeda, nilai akun dipertahankan dan perbedaannya dilaporkan).
"""
from contextlib import closing
import hashlib

from flask import request, session

import akademik
import modul_focus
import modul_roadmap
import orbit_store
from roadmap_engine import normalise


def profile():
    account = session.get("akun")
    return {"kind": "akun" if account else "tamu", "name": account["nama"] if account else None,
            "scele_id": account["id"] if account else None}


def guest_owner():
    """Pemilik tamu browser ini, HANYA bila cookie tamu sudah ada (tidak membuat yang baru)."""
    key = request.cookies.get("orbit_tamu", "")
    return "tamu/" + hashlib.sha256(key.encode()).hexdigest() if len(key) == 43 else None


def _task_key(task):
    return (normalise(task["name"]), normalise(task["course"]), task["kind"], task["due"])


def guest_transfer_preview(calc_reader, curriculum):
    """Ringkasan data tamu yang bisa disalin ke akun yang sedang masuk. None bila tidak relevan."""
    if not session.get("akun"):
        return None
    guest = guest_owner()
    if not guest:
        return None
    account = akademik.owner()
    preview = {"calculator": None, "roadmap": None, "agenda": None}
    guest_calc, account_calc = calc_reader(guest), calc_reader(account)
    names = {normalise(c["name"]) for c in account_calc["courses"]}
    new = [c["name"] for c in guest_calc["courses"] if normalise(c["name"]) not in names]
    preview["calculator"] = {"new": new, "skipped": len(guest_calc["courses"]) - len(new)}
    if curriculum is not None:
        mine = modul_roadmap.read_progress(curriculum, account)
        theirs = modul_roadmap.read_progress(curriculum, guest)
        add_status = sorted(c for c in theirs["statuses"] if c not in mine["statuses"])
        conflicts = sorted(c for c, s in theirs["statuses"].items() if c in mine["statuses"] and mine["statuses"][c] != s)
        add_plan = sorted(c for c in theirs["plan"] if c not in mine["plan"])
        plan_conflicts = sorted(c for c, v in theirs["plan"].items() if c in mine["plan"] and mine["plan"][c] != v)
        preview["roadmap"] = {"statuses": add_status, "conflicts": conflicts, "plan": add_plan,
                              "plan_conflicts": plan_conflicts, "program": curriculum.program}
    guest_tasks, account_tasks = modul_focus.read_tasks(guest), modul_focus.read_tasks(account)
    existing = {_task_key(t) for t in account_tasks}
    new_tasks = [t for t in guest_tasks if _task_key(t) not in existing]
    preview["agenda"] = {"new": new_tasks, "skipped": len(guest_tasks) - len(new_tasks)}
    preview["empty"] = not (new or (preview["roadmap"] and (preview["roadmap"]["statuses"] or preview["roadmap"]["plan"]))
                            or new_tasks)
    return preview


def guest_transfer(curriculum, parts):
    """Salin bagian tamu yang DIPILIH ke akun. Hasil per bagian: jumlah yang disalin atau pesan galat."""
    if not session.get("akun"):
        raise PermissionError("Masuk dengan akun dulu.")
    guest, account = guest_owner(), akademik.owner()
    if not guest:
        raise PermissionError("Tidak ada data tamu di browser ini.")
    result = {}
    if "roadmap" in parts and curriculum is not None:
        theirs = modul_roadmap.read_progress(curriculum, guest)

        def merge(progress):
            added = 0
            for code, status in theirs["statuses"].items():
                if code not in progress["statuses"]:
                    progress["statuses"][code] = status
                    added += 1
            for code, entry in theirs["plan"].items():
                if code not in progress["plan"] and progress["statuses"].get(code) != "passed":
                    progress["plan"][code] = entry
                    added += 1
            return added

        _, result["roadmap"] = modul_roadmap.change_progress(curriculum, merge, owner=account)
    if "agenda" in parts:
        with closing(modul_focus.connect()) as db:
            mine = {_task_key(dict(r)) for r in db.execute("SELECT * FROM tasks WHERE owner=?", (account,))}
            added = 0
            for row in db.execute("SELECT * FROM tasks WHERE owner=? ORDER BY id", (guest,)).fetchall():
                task = dict(row)
                if _task_key(task) in mine:
                    continue
                db.execute("INSERT INTO tasks(owner,name,course,kind,due,hours,difficulty,weight,done) VALUES(?,?,?,?,?,?,?,?,?)",
                           (account, task["name"], task["course"], task["kind"], task["due"], task["hours"],
                            task["difficulty"], task["weight"], task["done"]))
                mine.add(_task_key(task))
                added += 1
            db.commit()
        result["agenda"] = added
    if parts & {"roadmap", "agenda"}:
        with orbit_store.connect(True) as con:
            orbit_store.copy_course_links(con, guest, account)
    return result
