"""Uji integrasi v3.0: identitas bersama, registri mata kuliah, dasbor, mata kuliah terhubung, dan tenggat SCELE.

Semua data sintetis (kurikulum demo + DB sementara). SCELE selalu ditiru: tidak ada kredensial asli.
"""
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
from course_registry import CourseRegistry, manual_key
from data_scele import SesiHabis
from modul_dasbor import safe_return
import requests
import scele_agenda
from roadmap_engine import load_curriculum

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "roadmap" / "demo_curriculum.json"
ALIASES = ROOT / "data" / "roadmap" / "aliases.json"
WIB = timezone(timedelta(hours=7))


def demo_curriculum():
    return load_curriculum(DEMO, ALIASES)


class Dasar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name)
        self.app = create_app()
        self.app.config.update(TESTING=True, ORBIT_DB=t / "a.db", ORBIT_FOCUS_DB=t / "f.db", ORBIT_HUB_DB=t / "h.db",
                               ORBIT_ROADMAP_DB=t / "r.db", ORBIT_ROADMAP_DATA=DEMO)
        self.client = self.app.test_client()

    # -- bantuan -------------------------------------------------------------
    def csrf(self, client=None):
        client = client or self.client
        client.get("/dashboard")
        with client.session_transaction() as s:
            return s["csrf"]

    def add_task(self, client=None, **fields):
        client = client or self.client
        data = {"action": "add", "name": "Tugas 1", "course": "Pemrograman Contoh 1", "kind": "Tugas individu",
                "due": (date.today() + timedelta(days=5)).isoformat(), "hours": "3", "difficulty": "3", "weight": ""}
        data.update(fields)
        data["csrf"] = self.csrf(client)
        return client.post("/modul/focus/", data=data)

    def add_course(self, name, client=None, letter=None):
        client = client or self.client
        data = {"csrf": self.csrf(client), "name": name, "setup": "letter" if letter else "manual"}
        if letter:
            data.update(letter=letter, sks="3")
        return client.post("/kalkulator/tambah", data=data)

    def set_status(self, code, status, client=None):
        client = client or self.client
        return client.post("/modul/roadmap/status", json={"code": code, "status": status},
                           headers={"X-CSRF-Token": self.csrf(client)})

    def statuses(self, owner_like):
        if not Path(self.app.config["ORBIT_ROADMAP_DB"]).exists():
            return []
        with closing(sqlite3.connect(self.app.config["ORBIT_ROADMAP_DB"])) as db:
            rows = db.execute("SELECT statuses FROM roadmap_progress WHERE owner LIKE ?", (owner_like,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def tasks(self, owner_like="%"):
        if not Path(self.app.config["ORBIT_FOCUS_DB"]).exists():
            return []
        with closing(sqlite3.connect(self.app.config["ORBIT_FOCUS_DB"])) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='tasks'").fetchone():
                return []
            return db.execute("SELECT owner,name,course,due,hours,difficulty,done FROM tasks WHERE owner LIKE ? ORDER BY id",
                              (owner_like,)).fetchall()

    def text(self, response):
        html = response.get_data(as_text=True)
        main = html[html.find("<main"):html.find("</main>")]
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", main))

    def login(self, client=None, ident=7, name="Uji"):
        client = client or self.client
        client.get("/login")
        with client.session_transaction() as s:
            token = s["csrf"]
        with patch("akun_scele.verifikasi", return_value=({"id": ident, "nama": name}, f"token-{ident}")):
            r = client.post("/login", data={"username": "uji", "password": "uji", "csrf": token})
        self.assertEqual(r.status_code, 303)


# =========================================================================== identitas
class UjiIdentitasBersama(Dasar):
    def test_agenda_memakai_pemilik_bersama_dan_tamu_terisolasi(self):
        self.assertEqual(self.add_task(name="Punya A").status_code, 302)
        other = self.app.test_client()
        self.assertEqual(self.add_task(other, name="Punya B").status_code, 302)
        owners = {row[0] for row in self.tasks()}
        self.assertEqual(len(owners), 2)
        self.assertTrue(all(o.startswith("tamu/") for o in owners))      # identitas akademik.owner(), bukan cookie Agenda
        self.assertIn("Punya A", self.client.get("/modul/focus/").get_data(as_text=True))
        self.assertNotIn("Punya B", self.client.get("/modul/focus/").get_data(as_text=True))
        self.assertNotIn("Punya A", self.text(other.get("/dashboard")))

    def test_pemilik_tidak_bisa_dipilih_lewat_parameter(self):
        self.add_task(name="Rahasia tamu")
        other = self.app.test_client()
        other.set_cookie("orbit_focus_owner", "a" * 64, path="/modul/focus")
        for url in ("/dashboard?owner=x", "/modul/focus/?owner=tamu/abc", "/dashboard/matkul/DEMO101?pemilik=1"):
            self.assertNotIn("Rahasia tamu", other.get(url).get_data(as_text=True))

    def test_akun_terpisah_logout_dan_sesi_habis(self):
        a, b = self.app.test_client(), self.app.test_client()
        self.login(a, 7, "Ana")
        self.login(b, 8, "Budi")
        self.add_task(a, name="Tugas Ana")
        self.add_task(b, name="Tugas Budi")
        self.assertIn("Tugas Ana", self.text(a.get("/dashboard")))
        self.assertNotIn("Tugas Budi", self.text(a.get("/dashboard")))
        self.assertEqual({r[0] for r in self.tasks("scele/%")}, {"scele/7", "scele/8"})
        # Keluar: semua modul kembali ke ruang tamu, data akun tidak terlihat lagi.
        a.post("/logout", data={"csrf": self.csrf(a)})
        for url in ("/dashboard", "/modul/focus/", "/dashboard/matkul/DEMO101"):
            self.assertNotIn("Tugas Ana", a.get(url).get_data(as_text=True), url)
        # Token server hilang (mis. server dimulai ulang): sesi dibersihkan sebelum data dibaca.
        with patch("akademik.token_aktif", return_value=None):
            r = b.get("/dashboard")
        self.assertEqual(r.status_code, 303)
        self.assertNotIn("Tugas Budi", b.get("/dashboard").get_data(as_text=True))

    def test_ganti_akun_tidak_membawa_data(self):
        self.login(ident=7)
        self.add_task(name="Milik tujuh")
        self.client.post("/logout", data={"csrf": self.csrf()})
        self.login(ident=9, name="Lain")
        self.assertNotIn("Milik tujuh", self.text(self.client.get("/dashboard")))

    def test_tugas_cookie_lama_dipindah_eksplisit_dan_idempoten(self):
        legacy = "b" * 64
        with closing(sqlite3.connect(self.app.config["ORBIT_FOCUS_DB"])) as db:
            self.client.get("/modul/focus/")                               # membuat skema
            db.execute("INSERT INTO tasks(owner,name,course,kind,due,hours,difficulty,weight) VALUES(?,?,?,?,?,?,?,?)",
                       (legacy, "Tugas lama", "Kalkulus 1", "Kuis", "2030-01-02", 1, 2, None))
            db.commit()
        self.client.set_cookie("orbit_focus_owner", legacy, path="/modul/focus")
        page = self.client.get("/modul/focus/").get_data(as_text=True)
        self.assertIn("Tugas lama", page)                                   # pratinjau, belum dipindah
        self.assertEqual(self.tasks()[0][0], legacy)
        token = self.csrf()
        r = self.client.post("/modul/focus/", data={"action": "adopt_legacy", "csrf": token})
        self.assertEqual(r.status_code, 302)
        self.assertIn("dipindah=1", r.headers["Location"])
        self.assertTrue(self.tasks()[0][0].startswith("tamu/"))
        self.client.set_cookie("orbit_focus_owner", legacy, path="/modul/focus")
        self.client.post("/modul/focus/", data={"action": "adopt_legacy", "csrf": token})
        self.assertEqual(len(self.tasks()), 1)                              # tidak ada duplikat

    def test_salin_data_tamu_eksplisit_tanpa_duplikat(self):
        self.add_task(name="Tugas tamu")
        self.assertEqual(self.set_status("DEMO101", "passed").status_code, 200)
        self.login(ident=7)
        self.add_task(name="Tugas akun")
        self.assertEqual(self.set_status("DEMO101", "in_progress").status_code, 200)   # akun sudah punya nilai berbeda
        self.assertEqual(len(self.tasks("scele/%")), 1)                       # login tidak menggabungkan otomatis
        page = self.text(self.client.get("/dashboard/data-tamu"))
        self.assertIn("Tugas tamu", page)
        self.assertIn("nilai akun dipertahankan", page)
        token = self.csrf()
        r = self.client.post("/dashboard/data-tamu", data={"csrf": token, "bagian": ["agenda", "roadmap"]})
        self.assertEqual(r.status_code, 303)
        self.assertEqual(len(self.tasks("scele/%")), 1)                       # tanpa persetujuan: tidak ada perubahan
        for _ in range(2):
            self.client.post("/dashboard/data-tamu", data={"csrf": token, "bagian": ["agenda", "roadmap"], "setuju": "ya"})
        self.assertEqual(sorted(r[1] for r in self.tasks("scele/%")), ["Tugas akun", "Tugas tamu"])
        self.assertEqual(len(self.tasks("tamu/%")), 1)                         # data tamu tidak dihapus
        self.assertEqual(self.statuses("scele/%"), [{"DEMO101": "in_progress"}])   # nilai akun tidak ditimpa

    def test_salin_tamu_melewati_baris_akun_rusak(self):
        """v4.0 (DI-1): baris Roadmap akun yang tidak terbaca tidak ditimpa oleh salinan tamu; pengguna diberi tahu."""
        self.add_task(name="Tugas tamu")
        self.assertEqual(self.set_status("DEMO101", "passed").status_code, 200)
        self.login(ident=7)
        self.assertEqual(self.set_status("DEMO102", "passed").status_code, 200)
        with closing(sqlite3.connect(self.app.config["ORBIT_ROADMAP_DB"])) as db, db:
            db.execute("UPDATE roadmap_progress SET statuses='{rusak' WHERE owner LIKE 'scele/%'")
        r = self.client.post("/dashboard/data-tamu", follow_redirects=True,
                             data={"csrf": self.csrf(), "bagian": ["agenda", "roadmap"], "setuju": "ya"})
        page = self.text(r)
        self.assertIn("dilewati", page)
        self.assertIn("tidak ditimpa", page)
        with closing(sqlite3.connect(self.app.config["ORBIT_ROADMAP_DB"])) as db:
            stored = db.execute("SELECT statuses FROM roadmap_progress WHERE owner LIKE 'scele/%'").fetchone()[0]
        self.assertEqual(stored, "{rusak")                                       # tidak ditimpa
        self.assertEqual(self.statuses("tamu/%"), [{"DEMO101": "passed"}])      # data tamu tetap
        self.assertEqual([t[1] for t in self.tasks("scele/%")], ["Tugas tamu"])  # bagian lain tetap disalin

    def test_salin_tamu_tanpa_cookie_tamu_ditolak(self):
        fresh = self.app.test_client()
        self.login(fresh)
        fresh.delete_cookie("orbit_tamu")
        r = fresh.post("/dashboard/data-tamu", data={"csrf": self.csrf(fresh), "bagian": "agenda", "setuju": "ya"})
        self.assertEqual(r.status_code, 303)
        self.assertEqual(self.tasks(), [])


# =========================================================================== registri
class UjiRegistriMataKuliah(unittest.TestCase):
    def setUp(self):
        self.reg = CourseRegistry(demo_curriculum())

    def test_kode_nama_dan_bagian_teks(self):
        self.assertEqual(self.reg.resolve("[DEMO101] catatan")["status"], "kode")
        self.assertEqual(self.reg.resolve("Pemrograman Contoh 1")["code"], "DEMO101")
        self.assertEqual(self.reg.resolve("X — Pemrograman Contoh 1")["status"], "nama")
        self.assertEqual(self.reg.resolve("pemrograman   contoh 1")["code"], "DEMO101")

    def test_tidak_ada_pencocokan_mirip(self):
        for text in ("Pemrograman Contoh", "Pemrograman Contoh 12", "Pemrog Contoh 1", "DEMO999"):
            self.assertEqual(self.reg.resolve(text)["status"], "tidak-terpetakan", text)

    def test_ambigu_dan_konfirmasi_pengguna(self):
        r = self.reg.resolve("Pemrograman Contoh 1", "Matematika Contoh 1")
        self.assertEqual((r["status"], r["code"]), ("ambigu", None))
        self.assertEqual(self.reg.resolve("apa saja", link=("DEMO102", "x"))["status"], "dikonfirmasi")
        self.assertEqual(self.reg.resolve("Pemrograman Contoh 1", link=("", "x"))["status"], "manual")
        stale = self.reg.resolve("Pemrograman Contoh 1", link=("HILANG1", "x"))
        self.assertEqual((stale["status"], stale["stale"]), ("nama", True))

    def test_alias_kurikulum_asli_dan_tanpa_kurikulum(self):
        self.assertEqual(CourseRegistry(None).resolve("DDP1")["status"], "tanpa-kurikulum")
        self.assertEqual(self.reg.resolve("DDP1")["status"], "tidak-terpetakan")   # alias CS tidak berlaku di demo

    def test_kunci_manual_stabil(self):
        self.assertEqual(manual_key("Kalkulus 1"), manual_key("  kalkulus   1 "))
        self.assertNotEqual(manual_key("Kalkulus 1"), manual_key("Kalkulus 2"))


# =========================================================================== dasbor & mata kuliah
class UjiDasborDanMataKuliah(Dasar):
    def test_tamu_baru_dan_tanpa_dataset(self):
        page = self.text(self.client.get("/dashboard"))
        self.assertIn("Kalkulator IP", page)
        self.assertNotIn("IP semester 0", page)                               # nilai kosong tidak ditampilkan sebagai nol
        self.app.config["ORBIT_ROADMAP_DATA"] = Path(self.tmp.name) / "tidak-ada.json"
        self.add_task(course="Kalkulus 1")
        r = self.client.get("/dashboard")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Kalkulus 1", self.text(r))
        self.assertEqual(self.client.get("/modul/focus/").status_code, 200)     # Agenda tidak butuh kurikulum
        self.assertEqual(self.add_course("Kalkulus 1").status_code, 303)

    def test_agregasi_lintas_modul_dan_label_sumber(self):
        self.add_task(name="Laporan", course="Pemrograman Contoh 1")
        self.add_course("Pemrograman Contoh 1", letter="A-")
        self.set_status("DEMO101", "passed")
        r = self.client.get("/dashboard/matkul/DEMO101")
        self.assertEqual(r.status_code, 200)
        page = self.text(r)
        for expected in ("Laporan", "A-", "Nilai akhir yang kamu isi", "Lulus", "Nama persis"):
            self.assertIn(expected, page)
        index = self.text(self.client.get("/dashboard"))
        self.assertIn("3,7 dari 3 SKS bernilai akhir", index)                 # A- = 3,7 dari kalkulator.semester

    def test_perkiraan_tidak_dianggap_lulus(self):
        self.add_course("Pemrograman Contoh 1", letter="A")
        self.client.get("/dashboard/matkul/DEMO101")
        self.client.get("/modul/roadmap/?matkul=DEMO101")
        self.assertEqual(self.statuses("%"), [])                              # nilai kalkulator tidak mengubah status

    def test_kunci_asing_404_dan_get_tanpa_tulis(self):
        self.assertEqual(self.client.get("/dashboard/matkul/m-000000000000").status_code, 404)
        self.assertEqual(self.client.get("/dashboard/matkul/..%2Fetc").status_code, 404)
        other = self.app.test_client()
        self.add_task(other, course="Mata Kuliah Rahasia")
        self.assertEqual(self.client.get("/dashboard/matkul/" + manual_key("Mata Kuliah Rahasia")).status_code, 404)
        for url in ("/dashboard", "/dashboard/matkul/DEMO101", "/dashboard/sinkron"):
            self.client.get(url)
        self.assertFalse(Path(self.app.config["ORBIT_HUB_DB"]).exists())      # GET tidak membuat DB hub

    def test_alamat_kembali_aman(self):
        ok = ("/dashboard", "/modul/roadmap/?matkul=DEMO101", "/kalkulator/abc", "/modul/focus/")
        bad = ("https://evil.example", "//evil.example", "/\\evil", "javascript:alert(1)", "/admin", "/dashboardx",
               "/dashboard\n/x", "http:/dashboard", "")
        for v in ok:
            self.assertEqual(safe_return(v), v)
        for v in bad:
            self.assertIsNone(safe_return(v), v)
        html = self.client.get("/dashboard/matkul/DEMO101?kembali=https://evil.example").get_data(as_text=True)
        self.assertNotRegex(html, r'href="(https?:)?//evil')               # tidak ada tautan keluar
        html = self.client.get("/dashboard/matkul/DEMO101?kembali=/modul/roadmap/?matkul%3DDEMO101").get_data(as_text=True)
        self.assertIn('href="/modul/roadmap/?matkul=DEMO101"', html)

    def test_konfirmasi_pemetaan_hanya_untuk_catatan_sendiri(self):
        self.add_task(course="Prog Contoh")
        token = self.csrf()
        from academic_sources import agenda_key
        key = agenda_key("Prog Contoh")
        r = self.client.post("/dashboard/tautan", data={"csrf": token, "source": "agenda", "source_key": key, "code": "DEMO101"})
        self.assertEqual(r.status_code, 303)
        self.assertIn("/dashboard/matkul/DEMO101", r.headers["Location"])
        self.assertIn("Dikonfirmasi olehmu", self.text(self.client.get("/dashboard/matkul/DEMO101")))
        other = self.app.test_client()
        r = other.post("/dashboard/tautan", data={"csrf": self.csrf(other), "source": "agenda", "source_key": key, "code": "DEMO102"})
        self.assertEqual(r.status_code, 404)
        r = self.client.post("/dashboard/tautan", data={"csrf": token, "source": "agenda", "source_key": key, "code": "TIDAKADA"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/dashboard/tautan", data={"source": "agenda", "source_key": key, "code": "DEMO101"})
        self.assertEqual(r.status_code, 403)                                  # tanpa CSRF
        self.client.post("/dashboard/tautan", data={"csrf": token, "source": "agenda", "source_key": key, "code": "hapus"})
        self.assertEqual(len(self.tasks()), 1)                                # pemetaan tidak pernah menghapus tugas

    def test_navigasi_bersama_dan_langit_absen_di_ruang_kerja(self):
        for url in ("/dashboard", "/modul/roadmap/", "/dashboard/matkul/DEMO101"):
            html = self.client.get(url).get_data(as_text=True)
            self.assertNotIn("langit.js", html, url)
            self.assertNotIn('id="langit-situs"', html, url)
            self.assertIn('href="/dashboard"', html, url)
        nav = self.client.get("/kalkulator").get_data(as_text=True)
        self.assertIn('href="/dashboard"', nav)


# =========================================================================== SCELE (tiruan)
def event(eid, module, instance, when, name="Tugas SCELE", course=12):
    return {"id": eid, "modulename": module, "instance": instance, "timesort": int(when.timestamp()),
            "activityname": name, "course": {"id": course, "fullname": "Pemrograman Contoh 1"}}


class UjiTenggatScele(Dasar):
    def setUp(self):
        super().setUp()
        self.login()
        self.events = [event(1, "assign", 77, datetime.now(WIB) + timedelta(days=4), "Tugas 3"),
                       event(2, "quiz", 5, datetime.now(WIB) + timedelta(days=9), "Kuis 2")]
        self.functions = [{"name": scele_agenda.CALENDAR}]

    def fake(self, _http, _token, name, **params):
        if name == scele_agenda.SITE_INFO:
            return {"functions": self.functions}
        if name == scele_agenda.CALENDAR:
            return {"events": list(self.events)}
        raise AssertionError(name)

    def sync(self, fake=None):
        with patch("modul_dasbor.api", side_effect=fake or self.fake):
            return self.client.post("/dashboard/sinkron/tenggat", data={"csrf": self.csrf()})

    def add(self, external, **extra):
        data = {"csrf": self.csrf(), "external_id": external, "kind": "Tugas individu", "hours": "4", "difficulty": "3"}
        data.update(extra)
        return self.client.post("/dashboard/sinkron/tambah", data=data)

    def test_berhasil_kandidat_lalu_ditambah_dengan_estimasi_pengguna(self):
        self.assertEqual(self.sync().status_code, 303)
        self.assertEqual(self.tasks(), [])                                    # tidak otomatis menjadi tugas
        page = self.text(self.client.get("/dashboard/sinkron"))
        self.assertIn("Tugas 3", page)
        self.assertEqual(self.add("assign/77", hours="").status_code, 303)    # estimasi wajib dari pengguna
        self.assertEqual(self.tasks(), [])
        self.assertEqual(self.add("assign/77").status_code, 303)
        self.assertEqual([r[1] for r in self.tasks()], ["Tugas 3"])
        self.assertEqual(self.add("assign/77").status_code, 404)              # tidak bisa ditambah dua kali
        self.sync()
        self.assertEqual(len(self.tasks()), 1)                                # sinkron ulang tidak menduplikasi
        self.assertIn("SCELE", self.client.get("/modul/focus/").get_data(as_text=True))
        self.assertEqual(self.add("assign/999").status_code, 404)             # id buatan klien ditolak

    def test_perubahan_tanggal_mempertahankan_isian_pengguna(self):
        self.sync()
        self.add("assign/77", hours="6", difficulty="5")
        with closing(sqlite3.connect(self.app.config["ORBIT_FOCUS_DB"])) as db:
            db.execute("UPDATE tasks SET name='Tugas 3 (versiku)', done=1")
            db.commit()
        later = datetime.now(WIB) + timedelta(days=11)
        self.events[0] = event(1, "assign", 77, later, "Tugas 3 berganti nama")
        self.sync()
        _owner, name, _course, due, hours, difficulty, done = self.tasks()[0]
        self.assertEqual((name, hours, difficulty, done), ("Tugas 3 (versiku)", 6.0, 5, 1))
        self.assertEqual(due, later.date().isoformat())

    def test_fungsi_tidak_tersedia_tidak_mengubah_apa_pun(self):
        self.sync()
        self.functions = [{"name": "core_enrol_get_users_courses"}]
        self.events = []
        self.sync()
        page = self.text(self.client.get("/dashboard/sinkron"))
        self.assertIn("tidak mengizinkan", page)
        self.assertIn("Tugas 3", page)                                        # kandidat terakhir tetap ada

    def test_galat_jaringan_dan_tanpa_daftar_fungsi(self):
        def broken(_h, _t, name, **_p):
            if name == scele_agenda.SITE_INFO:
                return {}
            raise requests.ConnectionError("mati")
        self.sync(broken)
        page = self.text(self.client.get("/dashboard/sinkron"))
        self.assertIn("gagal", page)
        self.assertNotIn("berhasil · ", page)
        self.assertEqual(self.tasks(), [])

    def test_token_habis_mengeluarkan_tanpa_perubahan(self):
        def expired(*_a, **_k):
            raise SesiHabis
        r = self.sync(expired)
        self.assertEqual(r.status_code, 303)
        self.assertIn("/login", r.headers["Location"])
        with self.client.session_transaction() as s:
            self.assertNotIn("akun", s)

    def test_hilang_dari_scele_tidak_menghapus_tugas_dan_sebagian_tidak_menandai(self):
        self.sync()
        self.add("assign/77")
        self.events = [event(i, "assign", 1000 + i, datetime.now(WIB) + timedelta(days=1), f"T{i}")
                       for i in range(100, 100 + scele_agenda.PAGE)]

        def partial(_h, _t, name, **params):
            if name == scele_agenda.SITE_INFO:
                return {"functions": self.functions}
            if params.get("aftereventid"):
                raise requests.Timeout()
            return {"events": list(self.events)}
        self.sync(partial)
        with closing(sqlite3.connect(self.app.config["ORBIT_HUB_DB"])) as db:
            self.assertEqual(db.execute("SELECT state FROM agenda_links").fetchone()[0], "ada")
        self.events = []
        self.sync()
        with closing(sqlite3.connect(self.app.config["ORBIT_HUB_DB"])) as db:
            self.assertEqual(db.execute("SELECT state FROM agenda_links").fetchone()[0], "tidak-terlihat")
        self.assertEqual(len(self.tasks()), 1)

    def test_tengah_malam_disimpan_persis_dan_terlambat_tepat(self):
        from focus_engine import dashboard
        midnight = (datetime.now(WIB) + timedelta(days=3)).replace(hour=0, minute=0, second=0, microsecond=0)
        self.events = [event(9, "assign", 90, midnight, "Tenggat tengah malam")]
        self.sync()
        exact = midnight.strftime("%d/%m/%Y 00:00 WIB")
        page = self.text(self.client.get("/dashboard/sinkron"))
        self.assertIn(exact, page)                                            # tampilan tidak digeser
        self.assertIn("akhir hari sebelumnya", page)
        self.add("assign/90")
        due = self.tasks()[0][3]
        self.assertEqual(due, (midnight.date() - timedelta(days=1)).isoformat())
        with closing(sqlite3.connect(self.app.config["ORBIT_HUB_DB"])) as db:
            stored = db.execute("SELECT due_at FROM agenda_links").fetchone()[0]
        self.assertEqual(datetime.fromisoformat(stored), midnight)            # cap waktu SCELE persis
        self.assertIn(exact, self.client.get("/modul/focus/").get_data(as_text=True))
        self.assertIn(f"akhir hari sebelumnya, {due}", self.text(self.client.get("/dashboard/sinkron")))   # setelah ditambahkan
        task = {"id": 1, "name": "x", "course": "y", "kind": "Tugas individu", "due": due, "hours": 1.0,
                "difficulty": 1, "weight": None, "done": 0}
        day_before = dashboard([task], midnight.date() - timedelta(days=1))["active"][0]
        on_day = dashboard([task], midnight.date())["active"][0]
        self.assertEqual((day_before["days"], day_before["priority_label"] != "Terlambat"), (0, True))
        self.assertEqual(on_day["priority_label"], "Terlambat")              # sejak 00:00 tenggat sudah lewat

    def test_jam_berubah_di_tanggal_sama_tetap_diperbarui(self):
        first = (datetime.now(WIB) + timedelta(days=5)).replace(hour=10, minute=0, second=0, microsecond=0)
        self.events = [event(1, "assign", 77, first, "Tugas 3")]
        self.sync()
        self.add("assign/77")
        self.events = [event(1, "assign", 77, first.replace(hour=21), "Tugas 3")]
        self.sync()
        self.assertIn(first.replace(hour=21).strftime("%d/%m/%Y 21:00 WIB"), self.text(self.client.get("/dashboard/sinkron")))

    def test_berkas_hub_lama_ditingkatkan_tanpa_kehilangan_data(self):
        with closing(sqlite3.connect(self.app.config["ORBIT_HUB_DB"])) as db:
            db.execute("CREATE TABLE agenda_links (owner TEXT NOT NULL, external_id TEXT NOT NULL, task_id INTEGER NOT NULL, "
                       "scele_course TEXT NOT NULL, due TEXT NOT NULL, state TEXT NOT NULL, last_seen TEXT NOT NULL, "
                       "PRIMARY KEY (owner, external_id))")
            db.execute("INSERT INTO agenda_links VALUES ('scele/7','assign/1',5,'12','2030-01-01','ada','x')")
            db.execute("CREATE TABLE course_links (owner TEXT, program TEXT, source TEXT, source_key TEXT, code TEXT, "
                       "label TEXT, created_at TEXT, PRIMARY KEY (owner, program, source, source_key))")
            db.execute("CREATE TABLE sync_log (owner TEXT NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL, ok INTEGER NOT NULL, "
                       "summary TEXT NOT NULL, last_ok TEXT, PRIMARY KEY (owner, kind))")   # skema kandidat v3.0 awal
            db.commit()
        self.assertIn("Tugas", self.text(self.client.get("/dashboard/sinkron")))   # baca berkas lama tanpa galat
        self.sync()                                                            # penulisan pertama menambah kolom
        with closing(sqlite3.connect(self.app.config["ORBIT_HUB_DB"])) as db:
            columns = [row[1] for row in db.execute("PRAGMA table_info(agenda_links)")]
            self.assertIn("due_at", columns)
            self.assertEqual(db.execute("SELECT task_id, due FROM agenda_links").fetchone(), (5, "2030-01-01"))
        self.sync()                                                            # idempoten

    def test_tamu_tidak_bisa_sinkron(self):
        guest = self.app.test_client()
        r = guest.post("/dashboard/sinkron/tenggat", data={"csrf": self.csrf(guest)})
        self.assertIn("/login", r.headers["Location"])


class UjiKebijakanTenggat(unittest.TestCase):
    def test_batas_tengah_malam_wib(self):
        midnight = datetime(2026, 12, 10, 0, 0, tzinfo=WIB)
        self.assertEqual(scele_agenda.due_date(midnight.timestamp()), date(2026, 12, 9))
        self.assertEqual(scele_agenda.due_date((midnight + timedelta(minutes=1)).timestamp()), date(2026, 12, 10))
        utc_evening = datetime(2026, 12, 10, 18, 30, tzinfo=timezone.utc)      # 01:30 WIB tanggal 11
        self.assertEqual(scele_agenda.due_date(utc_evening.timestamp()), date(2026, 12, 11))

    def test_normalisasi_dan_id_eksternal(self):
        item, _ = scele_agenda.normalise_event(event(3, "assign", 77, datetime(2026, 12, 20, 23, 59, tzinfo=WIB), "<b>T</b>"))
        self.assertEqual((item["external_id"], item["name"], item["kind"]), ("assign/77", "T", "Tugas individu"))
        self.assertEqual(scele_agenda.normalise_event({"id": 4, "name": "x"})[0], None)   # tanpa tanggal
        self.assertEqual(scele_agenda.normalise_event({"id": 5, "timesort": 1})[0]["external_id"], "event/5")

    def test_rencana_murni_menangani_tugas_yatim(self):
        plan = scele_agenda.plan_sync([], {"assign/1": {"task_id": 9}}, {})
        self.assertEqual(plan["orphan"], ["assign/1"])
        self.assertEqual(plan["candidates"], [])


# =========================================================================== regresi Agenda
class UjiAgendaTetapBerfungsi(Dasar):
    def test_tambah_ubah_tandai_hapus_dan_csrf(self):
        self.assertEqual(self.add_task().status_code, 302)
        with closing(sqlite3.connect(self.app.config["ORBIT_FOCUS_DB"])) as db:
            task_id = db.execute("SELECT id FROM tasks").fetchone()[0]
        token = self.csrf()
        base = {"csrf": token, "id": str(task_id)}
        edit = dict(base, action="edit", name="Diubah", course="Kalkulus 1", kind="Kuis", due="2030-01-01",
                    hours="2", difficulty="2", weight="10")
        self.assertEqual(self.client.post("/modul/focus/", data=edit).status_code, 302)
        self.assertEqual(self.tasks()[0][1:3], ("Diubah", "Kalkulus 1"))
        self.client.post("/modul/focus/", data=dict(base, action="toggle"))
        self.assertEqual(self.tasks()[0][6], 1)
        other = self.app.test_client()
        self.assertEqual(other.post("/modul/focus/", data=dict(base, csrf=self.csrf(other), action="delete")).status_code, 404)
        self.assertEqual(self.client.post("/modul/focus/", data={"action": "delete", "id": str(task_id)}).status_code, 403)
        self.client.post("/modul/focus/", data=dict(base, action="delete"))
        self.assertEqual(self.tasks(), [])

    def test_isian_awal_dari_halaman_mata_kuliah(self):
        html = self.client.get("/modul/focus/?course=Pemrograman%20Contoh%201").get_data(as_text=True)
        self.assertIn('value="Pemrograman Contoh 1"', html)


if __name__ == "__main__":
    unittest.main()
