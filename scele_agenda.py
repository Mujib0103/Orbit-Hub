"""Tenggat SCELE -> Agenda (v3.0). Opsional, atas permintaan pengguna, tanpa sinkron latar.

Yang SUDAH terverifikasi di Orbit sebelum v3.0: login Moodle mobile, ``core_enrol_get_users_courses``,
``gradereport_user_get_grade_items`` (nilai). Kalender BELUM pernah diverifikasi untuk SCELE, jadi modul ini
memeriksanya per pengguna saat dipakai: ``core_webservice_get_site_info`` mengembalikan daftar fungsi yang
boleh dipanggil token itu. Bila ``core_calendar_get_action_events_by_timesort`` tidak ada di daftar, impor
dihentikan dengan pesan jelas dan Agenda manual tetap berjalan. Tidak ada keberhasilan yang dikarang.

Kebijakan data (tertulis agar bisa diuji):
- Id eksternal stabil: ``<modul>/<instance>`` (mis. ``assign/77``), cadangan ``event/<id>``.
- Tenggat BARU tidak langsung menjadi tugas. Pengguna menambahkannya satu per satu dan mengisi estimasi
  jam serta kesulitan sendiri (Orbit tidak mengarang estimasi).
- Untuk tenggat yang sudah ditambahkan, SCELE berwenang atas TANGGAL tenggat: perubahan tanggal diterapkan
  ke tugas dan dilaporkan. Nama, estimasi, kesulitan, bobot, dan status selesai milik pengguna dan tidak
  pernah ditimpa.
- Aktivitas yang tidak muncul lagi (sudah dikumpulkan, disembunyikan, atau dihapus) TIDAK menghapus tugas;
  tautannya ditandai "tidak terlihat".
- Galat jaringan / fungsi tidak tersedia / token habis: tidak ada perubahan apa pun; daftar kandidat terakhir
  yang berhasil tetap disimpan. Pengambilan sebagian (halaman berikutnya gagal) tidak menandai apa pun
  sebagai tidak terlihat.
- Waktu: cap waktu SCELE disimpan PERSIS (``due_at``, UTC) di orbit_hub dan selalu ditampilkan apa adanya
  dalam WIB (mis. "10/12/2026 00:00 WIB"). Agenda hanya menyimpan tanggal dan menganggap tugas terlambat bila
  tanggalnya < hari ini. Karena itu tenggat tepat 00:00 WIB disimpan sebagai tanggal HARI SEBELUMNYA: pada
  hari itu tugas masih "hari ini", dan sejak 00:00 tugas terlambat, sama dengan SCELE. Bila disimpan sebagai
  tanggal 10, Agenda akan menganggapnya belum terlambat sepanjang tanggal 10 padahal tenggat sudah lewat.
  Konvensi ini hanya untuk perhitungan Agenda; tampilan tenggat SCELE tidak pernah digeser.
"""
from datetime import datetime, timedelta, timezone

from data_scele import plain

WIB = timezone(timedelta(hours=7))
CALENDAR = "core_calendar_get_action_events_by_timesort"
SITE_INFO = "core_webservice_get_site_info"
PAGE = 50
MAX_PAGES = 4
WINDOW_DAYS = 60
KINDS = {"assign": "Tugas individu", "quiz": "Kuis", "workshop": "Tugas kelompok", "lesson": "Lainnya"}


class FungsiTidakTersedia(Exception):
    """Token SCELE pengguna tidak diizinkan memanggil fungsi kalender."""


def available_functions(call):
    """Nama fungsi yang boleh dipanggil token, atau None bila SCELE tidak melaporkannya."""
    info = call(SITE_INFO)
    functions = info.get("functions") if isinstance(info, dict) else None
    if not isinstance(functions, list):
        return None
    return {f.get("name") for f in functions if isinstance(f, dict) and isinstance(f.get("name"), str)}


def due_date(timestamp):
    """Tanggal untuk perhitungan Agenda (00:00 WIB tepat = akhir hari sebelumnya). Bukan untuk ditampilkan."""
    moment = datetime.fromtimestamp(int(timestamp), WIB)
    return (moment - timedelta(seconds=1)).date() if (moment.hour, moment.minute, moment.second) == (0, 0, 0) else moment.date()


def normalise_event(raw):
    """Event Moodle -> kandidat Agenda, atau (None, alasan) bila tidak bisa dipakai."""
    if not isinstance(raw, dict):
        return None, "format tidak dikenal"
    module, instance = raw.get("modulename"), raw.get("instance")
    if module and instance:
        external = f"{plain(module)}/{int(instance)}"
    elif raw.get("id"):
        external = f"event/{int(raw['id'])}"
    else:
        return None, "tanpa id"
    stamp = raw.get("timesort") or raw.get("timestart")
    name = plain(raw.get("activityname") or raw.get("name") or "")[:120] or "Aktivitas SCELE"
    if not stamp:
        return None, f"{name}: tanpa tanggal tenggat"
    course = raw.get("course") if isinstance(raw.get("course"), dict) else {}
    course_id = str(course.get("id") or raw.get("courseid") or "")
    moment = datetime.fromtimestamp(int(stamp), WIB)
    return {"external_id": external, "name": name, "course_id": course_id,
            "due_at": datetime.fromtimestamp(int(stamp), timezone.utc).isoformat(timespec="seconds"),
            "midnight": (moment.hour, moment.minute, moment.second) == (0, 0, 0),
            "course_name": plain(course.get("fullname") or course.get("shortname") or "")[:120] or "Kelas SCELE",
            "module": plain(module or ""), "kind": KINDS.get(module, "Lainnya"),
            "due": due_date(stamp).isoformat(), "due_text": moment.strftime("%d/%m/%Y %H:%M WIB")}, None


def fetch_events(call, now):
    """(kandidat, catatan, lengkap?) untuk jendela [hari ini, +WINDOW_DAYS]. Melempar galat bila halaman pertama gagal."""
    start = int(datetime.combine(now.astimezone(WIB).date(), datetime.min.time(), WIB).timestamp())
    end = start + WINDOW_DAYS * 86400
    events, notes, after, complete = [], [], None, True
    for page in range(MAX_PAGES):
        params = {"timesortfrom": start, "timesortto": end, "limitnum": PAGE}
        if after:
            params["aftereventid"] = after
        try:
            result = call(CALENDAR, **params)
        except Exception:
            if page == 0:
                raise
            complete = False
            notes.append("Sebagian tenggat belum terambil; coba lagi nanti.")
            break
        batch = result.get("events", []) if isinstance(result, dict) else []
        for raw in batch:
            item, why = normalise_event(raw)
            if item:
                events.append(item)
            else:
                notes.append(why)
        if len(batch) < PAGE:
            break
        after = batch[-1].get("id")
        if not after:
            break
    else:
        complete = False
        notes.append(f"Lebih dari {PAGE * MAX_PAGES} tenggat; hanya yang terdekat yang diambil.")
    unique = {}
    for item in events:
        unique.setdefault(item["external_id"], item)
    return list(unique.values()), notes, complete


def plan_sync(events, links, tasks):
    """Bandingkan hasil SCELE dengan tautan yang ada. Murni: tidak menulis apa pun.

    ``links``: {external_id: tautan}; ``tasks``: {task_id: tugas milik pemilik}. Hasil:
    candidates (belum ditambahkan), changes [(link, tugas, tanggal Agenda lama, tanggal Agenda baru, nama,
    cap waktu SCELE baru)], seen, unseen, orphan. Cap waktu persis untuk semua yang terlihat ada di ``events``.
    """
    by_id = {e["external_id"]: e for e in events}
    candidates = [e for e in events if e["external_id"] not in links]
    changes, seen, unseen, orphan = [], [], [], []
    for external, link in links.items():
        task = tasks.get(link["task_id"])
        if task is None:
            # Tugas sudah dihapus pengguna di Agenda: tautan dipertahankan agar tenggat ini tidak
            # ditawarkan lagi, dan tugasnya tidak dibuat ulang.
            orphan.append(external)
            continue
        event = by_id.get(external)
        if event is None:
            unseen.append(external)
            continue
        seen.append(external)
        if event["due"] != task["due"]:
            changes.append((external, link["task_id"], task["due"], event["due"], task["name"], event.get("due_at")))
    return {"candidates": sorted(candidates, key=lambda e: (e["due"], e["name"])), "changes": changes,
            "seen": seen, "unseen": unseen, "orphan": orphan}
