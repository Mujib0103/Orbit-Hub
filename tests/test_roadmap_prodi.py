"""Uji Roadmap multi-program-studi: beberapa kurikulum terpasang, pilihan prodi per pemilik.

SCELE tidak memberi tahu program studi, jadi pemilik memilih sendiri. Semua data di sini sintetis:
kurikulum demo yang disalin dengan kode program lain, di folder instance sementara. Data asli di
``instance/`` tidak pernah dibaca (``app.instance_path`` diarahkan ke folder sementara).
"""
import contextlib
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app import create_app
import roadmap_import

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "roadmap" / "demo_curriculum.json"
DEMO_CATALOGUE = ROOT / "data" / "roadmap" / "demo_specializations.json"
PARTNER = {"semesters": [6, 7, 8], "universities": [{"id": "a", "name": "Kampus Mitra Contoh"}]}


def program_data(code, name, partner=None):
    raw = json.loads(DEMO.read_text(encoding="utf-8"))
    raw["metadata"].update(program=code, program_name=name)
    if partner:
        raw["partner_period"] = partner
    return raw


class Dasar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.instance = base / "instance"
        self.programs = self.instance / "roadmap" / "programs"
        self.programs.mkdir(parents=True)
        self.db = base / "roadmap.sqlite3"
        self.app = create_app()
        self.app.instance_path = str(self.instance)
        self.app.config.update(TESTING=True, ORBIT_ROADMAP_DB=self.db, ORBIT_DB=base / "a.db",
                               ORBIT_FOCUS_DB=base / "f.db", ORBIT_HUB_DB=base / "h.db")
        self.client = self.app.test_client()

    def install(self, code, name, partner=None, folder=None, file_name=None):
        target = (folder or self.programs) / (file_name or f"{code}.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(program_data(code, name, partner)), encoding="utf-8")
        return target

    def text(self, response):
        return response.get_data(as_text=True)

    def csrf(self, client=None):
        client = client or self.client
        client.get("/modul/roadmap/")
        with client.session_transaction() as s:
            return s["csrf"]

    def choose(self, code, client=None, **extra):
        client = client or self.client
        return client.post("/modul/roadmap/prodi", data={"csrf": self.csrf(client), "prodi": code, **extra})

    def set_status(self, code, status, client=None):
        client = client or self.client
        return client.post("/modul/roadmap/status", json={"code": code, "status": status},
                           headers={"X-CSRF-Token": self.csrf(client)})

    def rows(self, sql, *args):
        if not self.db.exists():
            return []
        with closing(sqlite3.connect(self.db)) as con:
            return con.execute(sql, args).fetchall()

    def login(self, client=None, ident=7):
        client = client or self.client
        client.get("/login")
        with client.session_transaction() as s:
            token = s["csrf"]
        with patch("akun_scele.verifikasi", return_value=({"id": ident, "nama": "Uji"}, f"token-{ident}")):
            r = client.post("/login", data={"username": "uji", "password": "uji", "csrf": token})
        self.assertEqual(r.status_code, 303)


class UjiPilihanProdi(Dasar):
    def setUp(self):
        super().setUp()
        self.install("ALFA", "Program Alfa (Contoh)")
        self.install("BETA", "Program Beta (Contoh)")

    def test_tanpa_pilihan_tampil_pemilih_dan_get_tidak_menulis(self):
        page = self.client.get("/modul/roadmap/")
        self.assertEqual(page.status_code, 200)
        html = self.text(page)
        self.assertIn("Kurikulum mana yang kamu jalani?", html)
        self.assertIn("Program Alfa (Contoh)", html)
        self.assertIn("Program Beta (Contoh)", html)
        self.assertIn("tidak membaca program studi dari SCELE", html)
        self.assertFalse(self.db.exists())                            # GET tidak membuat basis data
        self.assertIn("Kurikulum mana", self.text(self.client.get("/modul/roadmap/galaksi")))
        # API yang butuh kurikulum menolak dengan jujur, bukan memakai prodi tebakan.
        self.assertEqual(self.client.get("/modul/roadmap/cari?q=a").status_code, 404)

    def test_pilih_lalu_ganti_prodi_dengan_progres_terpisah(self):
        r = self.choose("BETA")
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["Location"].endswith("/modul/roadmap/"))
        html = self.text(self.client.get("/modul/roadmap/"))
        self.assertIn("Program Beta (Contoh)", html)
        self.assertIn('action="/modul/roadmap/prodi"', html)            # pengalih di kepala halaman
        self.assertIn('value="ALFA"', html)
        self.assertEqual(self.set_status("DEMO101", "passed").status_code, 200)
        self.choose("ALFA")
        self.assertEqual(self.set_status("DEMO102", "in_progress").status_code, 200)
        saved = {program: json.loads(statuses) for program, statuses in
                 self.rows("SELECT program, statuses FROM roadmap_progress")}
        self.assertEqual(saved, {"BETA": {"DEMO101": "passed"}, "ALFA": {"DEMO102": "in_progress"}})
        self.choose("BETA")
        payload = self.client.get("/modul/roadmap/").get_data(as_text=True)
        self.assertIn("Program Beta (Contoh)", payload)
        self.assertEqual(self.rows("SELECT program FROM roadmap_choice"), [("BETA",)])

    def test_kembali_ke_galaksi_setelah_memilih(self):
        r = self.choose("ALFA", tujuan="galaksi")
        self.assertTrue(r.headers["Location"].endswith("/modul/roadmap/galaksi"))

    def test_prodi_tak_dikenal_dan_tanpa_csrf_ditolak(self):
        r = self.choose("GAMMA")
        self.assertEqual(r.status_code, 303)
        self.assertEqual(self.rows("SELECT * FROM roadmap_choice"), [])
        self.assertEqual(self.client.post("/modul/roadmap/prodi", data={"prodi": "ALFA"}).status_code, 403)
        self.assertEqual(self.rows("SELECT * FROM roadmap_choice"), [])

    def test_pilihan_milik_pemilik_masing_masing(self):
        self.choose("ALFA")
        other = self.app.test_client()
        self.assertIn("Kurikulum mana", self.text(other.get("/modul/roadmap/")))
        self.choose("BETA", client=other)
        self.assertIn("Program Alfa (Contoh)", self.text(self.client.get("/modul/roadmap/")))
        self.assertEqual(len(self.rows("SELECT owner FROM roadmap_choice")), 2)

    def test_progres_lama_satu_prodi_menjadi_pilihan_tanpa_menebak(self):
        # Pemilik yang sudah punya progres di satu prodi (mis. sebelum ada pemilih) langsung masuk ke sana.
        self.choose("ALFA")
        self.set_status("DEMO101", "passed")
        with closing(sqlite3.connect(self.db)) as con:
            con.execute("DELETE FROM roadmap_choice")
            con.commit()
        self.assertIn("Program Alfa (Contoh)", self.text(self.client.get("/modul/roadmap/")))
        self.assertNotIn("Kurikulum mana", self.text(self.client.get("/modul/roadmap/")))
        # Progres di dua prodi tanpa pilihan: tetap ditanya, tidak ada yang ditebak.
        self.choose("BETA")
        self.set_status("DEMO101", "passed")
        with closing(sqlite3.connect(self.db)) as con:
            con.execute("DELETE FROM roadmap_choice")
            con.commit()
        self.assertIn("Kurikulum mana", self.text(self.client.get("/modul/roadmap/")))

    def test_mode_demo_tidak_terpengaruh_pilihan(self):
        html = self.text(self.client.get("/modul/roadmap/?kurikulum=demo"))
        self.assertIn("data sintetis", html)
        self.assertNotIn('action="/modul/roadmap/prodi"', html)

    def test_dasbor_meminta_pilih_prodi(self):
        html = self.text(self.client.get("/dashboard"))
        self.assertIn("pilih program studimu di Roadmap", html)
        self.assertIn("Bidang minat mengikuti program studimu", html)
        self.choose("ALFA")
        self.assertNotIn("pilih program studimu di Roadmap", self.text(self.client.get("/dashboard")))


class UjiPemasanganProdi(Dasar):
    def test_satu_prodi_tanpa_pengalih(self):
        self.install("ALFA", "Program Alfa (Contoh)")
        html = self.text(self.client.get("/modul/roadmap/"))
        self.assertIn("Program Alfa (Contoh)", html)
        self.assertNotIn('action="/modul/roadmap/prodi"', html)

    def test_berkas_tunggal_lama_tetap_dipakai_dan_folder_prodi_didahulukan(self):
        legacy = self.instance / "roadmap" / "curriculum.json"
        self.install("ALFA", "Alfa versi lama", folder=legacy.parent, file_name=legacy.name)
        self.assertIn("Alfa versi lama", self.text(self.client.get("/modul/roadmap/")))
        self.install("ALFA", "Alfa di folder prodi")
        html = self.text(self.client.get("/modul/roadmap/"))
        self.assertIn("Alfa di folder prodi", html)
        self.assertNotIn("Alfa versi lama", html)
        self.install("BETA", "Program Beta (Contoh)", folder=legacy.parent, file_name=legacy.name)
        self.assertIn("Kurikulum mana", self.text(self.client.get("/modul/roadmap/")))   # dua prodi berbeda

    def test_nama_berkas_harus_sama_dengan_kode_dan_berkas_lain_diabaikan(self):
        self.install("ALFA", "Program Alfa (Contoh)")
        self.install("BETA", "Salah tempat", file_name="GAMMA.json")
        (self.programs / "ALFA.import.json").write_text("{}", encoding="utf-8")
        html = self.text(self.client.get("/modul/roadmap/"))
        self.assertIn("Program Alfa (Contoh)", html)                       # satu prodi sah: tanpa pemilih
        self.assertNotIn("Salah tempat", html)

    def test_data_uji_dengan_berkas_tunggal_tidak_membaca_folder_prodi(self):
        self.install("ALFA", "Program Alfa (Contoh)")
        self.install("BETA", "Program Beta (Contoh)")
        self.app.config["ORBIT_ROADMAP_DATA"] = DEMO
        html = self.text(self.client.get("/modul/roadmap/"))
        self.assertNotIn("Kurikulum mana", html)
        self.assertNotIn("Program Alfa (Contoh)", html)

    def test_periode_kampus_mitra_ditampilkan_apa_adanya(self):
        self.install("KKI", "Program Kelas Internasional (Contoh)", partner=PARTNER)
        html = self.text(self.client.get("/modul/roadmap/?tampilan=rencana"))
        self.assertIn("Semester 6–8 dijalani di kampus mitra (Kampus Mitra Contoh)", html)
        self.assertIn("tidak memuat mata kuliah atau aturan kelulusan", html)


class UjiKatalogPerProdi(Dasar):
    def setUp(self):
        super().setUp()
        self.install("DEMO", "Program Demo (Contoh)")
        self.install("BETA", "Program Beta (Contoh)")
        shared = self.instance / "roadmap" / "specializations.json"
        shared.write_bytes(DEMO_CATALOGUE.read_bytes())               # katalog bersama lama milik DEMO

    def test_katalog_prodi_lain_tidak_dipinjam(self):
        self.choose("DEMO")
        self.assertIn("gx-", self.text(self.client.get("/modul/roadmap/galaksi")))
        self.assertNotIn("Katalog bidang belum dipasang", self.text(self.client.get("/modul/roadmap/galaksi")))
        self.choose("BETA")
        html = self.text(self.client.get("/modul/roadmap/galaksi"))
        self.assertIn("Katalog bidang belum dipasang", html)
        self.assertIn("--prodi BETA", html)
        self.assertNotIn("bukan BETA", html)                          # bukan galat: memang belum dipasang
        # Katalog khusus BETA dipakai begitu dipasang.
        raw = json.loads(DEMO_CATALOGUE.read_text(encoding="utf-8"))
        raw["program"] = "BETA"
        own = self.instance / "roadmap" / "specializations" / "BETA.json"
        own.parent.mkdir(parents=True)
        own.write_text(json.dumps(raw), encoding="utf-8")
        self.assertNotIn("Katalog bidang belum dipasang", self.text(self.client.get("/modul/roadmap/galaksi")))


class UjiSalinTamuPerProdi(Dasar):
    def test_data_tamu_disalin_ke_prodi_yang_sama_beserta_pilihannya(self):
        self.install("ALFA", "Program Alfa (Contoh)")
        self.install("BETA", "Program Beta (Contoh)")
        self.choose("BETA")
        self.set_status("DEMO101", "passed")
        self.login()
        self.assertIn("Kurikulum mana", self.text(self.client.get("/modul/roadmap/")))   # akun belum memilih
        page = self.text(self.client.get("/dashboard/data-tamu"))
        self.assertIn("Roadmap (Program Beta (Contoh)):</b> 1 status", page)
        with self.client.session_transaction() as s:
            token = s["csrf"]
        self.client.post("/dashboard/data-tamu", data={"csrf": token, "bagian": ["roadmap"], "setuju": "ya"})
        self.assertEqual(self.rows("SELECT program, statuses FROM roadmap_progress WHERE owner LIKE 'scele/%'"),
                         [("BETA", '{"DEMO101": "passed"}')])
        self.assertEqual(self.rows("SELECT program FROM roadmap_choice WHERE owner LIKE 'scele/%'"), [("BETA",)])
        self.assertIn("Program Beta (Contoh)", self.text(self.client.get("/modul/roadmap/")))

    def test_pilihan_akun_tidak_ditimpa_tamu(self):
        self.install("ALFA", "Program Alfa (Contoh)")
        self.install("BETA", "Program Beta (Contoh)")
        self.choose("BETA")
        self.set_status("DEMO101", "passed")
        self.login()
        self.choose("ALFA")
        with self.client.session_transaction() as s:
            token = s["csrf"]
        self.client.post("/dashboard/data-tamu", data={"csrf": token, "bagian": ["roadmap"], "setuju": "ya"})
        self.assertEqual(self.rows("SELECT program FROM roadmap_choice WHERE owner LIKE 'scele/%'"), [("ALFA",)])
        self.assertEqual(self.rows("SELECT program FROM roadmap_progress WHERE owner LIKE 'scele/%'"), [("BETA",)])


    def test_progres_tamu_di_dua_prodi_disalin_terpisah(self):
        self.install("ALFA", "Program Alfa (Contoh)")
        self.install("BETA", "Program Beta (Contoh)")
        self.choose("ALFA")
        self.set_status("DEMO101", "passed")
        self.choose("BETA")
        self.set_status("DEMO102", "in_progress")
        self.login()
        page = self.text(self.client.get("/dashboard/data-tamu"))
        self.assertIn("Roadmap (Program Alfa (Contoh)):</b> 1 status", page)
        self.assertIn("Roadmap (Program Beta (Contoh)):</b> 1 status", page)
        self.assertEqual(page.count('name="bagian" value="roadmap"'), 1)
        with self.client.session_transaction() as s:
            token = s["csrf"]
        r = self.client.post("/dashboard/data-tamu", data={"csrf": token, "bagian": ["roadmap"], "setuju": "ya"})
        self.assertEqual(r.status_code, 303)
        self.assertEqual(sorted(self.rows("SELECT program, statuses FROM roadmap_progress WHERE owner LIKE 'scele/%'")),
                         [("ALFA", '{"DEMO101": "passed"}'), ("BETA", '{"DEMO102": "in_progress"}')])
        self.assertIn("Disalin ke akunmu: 2 catatan Roadmap", self.text(self.client.get("/dashboard/data-tamu")))

class UjiImporProdi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source = self.base / "BETA-sumber.json"
        self.source.write_text(json.dumps(program_data("BETA", "Program Beta (Contoh)")), encoding="utf-8")
        for name, value in (("PROGRAMS_DIR", self.base / "programs"), ("CATALOGUES_DIR", self.base / "katalog")):
            patcher = patch.object(roadmap_import, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_import(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = roadmap_import.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def test_pasang_prodi_ke_berkas_sesuai_kode(self):
        code, _, _ = self.run_import(self.source, "--prodi", "BETA")
        self.assertEqual(code, 0)
        target = self.base / "programs" / "BETA.json"
        self.assertEqual(target.read_bytes(), self.source.read_bytes())
        self.assertEqual(json.loads((self.base / "programs" / "BETA.import.json").read_text())["file_name"],
                         self.source.name)

    def test_kode_prodi_harus_cocok_dengan_dataset(self):
        code, _, err = self.run_import(self.source, "--prodi", "ALFA")
        self.assertEqual(code, 1)
        self.assertIn("berisi program BETA, bukan ALFA", err)
        self.assertFalse((self.base / "programs").exists())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            roadmap_import.main([str(self.source), "--prodi", "../x"])

    def test_katalog_divalidasi_terhadap_prodinya(self):
        self.run_import(self.source, "--prodi", "BETA")
        code, out, _ = self.run_import("--katalog", DEMO_CATALOGUE, "--prodi", "BETA")
        self.assertEqual(code, 1)                                     # katalog DEMO bukan untuk BETA
        self.assertIn("bukan BETA", out)
        raw = json.loads(DEMO_CATALOGUE.read_text(encoding="utf-8"))
        raw["program"] = "BETA"
        own = self.base / "katalog-beta.json"
        own.write_text(json.dumps(raw), encoding="utf-8")
        code, _, _ = self.run_import("--katalog", own, "--prodi", "BETA")
        self.assertEqual(code, 0)
        self.assertEqual((self.base / "katalog" / "BETA.json").read_bytes(), own.read_bytes())



INSTALLED = ROOT / "instance" / "roadmap"
REAL_CATALOGUES = sorted((INSTALLED / "specializations").glob("*.json")) if (INSTALLED / "specializations").is_dir() else []


@unittest.skipUnless(REAL_CATALOGUES, "Katalog bidang per program studi tidak dipasang di salinan ini.")
class UjiKatalogAsliPerProdi(unittest.TestCase):
    """Katalog asli (di luar Git) harus lolos validasi penuh terhadap kurikulum programnya: setiap kode ada,
    peran sah, nama cocok, dan setiap istilah bukti ditemukan di metadata dataset."""

    def test_setiap_katalog_valid_untuk_programnya(self):
        from roadmap_engine import load_curriculum
        from roadmap_specialization import build_catalogue, read_catalogue
        checked = 0
        for path in REAL_CATALOGUES:
            if not path.stem.replace("_", "").isalnum():
                continue                                   # catatan impor (KODE.import.json)
            dataset = INSTALLED / "programs" / path.name
            if not dataset.is_file():
                continue
            with self.subTest(program=path.stem):
                curriculum = load_curriculum(dataset, ROOT / "data" / "roadmap" / "aliases.json")
                cat = build_catalogue(read_catalogue(path), curriculum)
                self.assertEqual(cat["issues"], [])
                self.assertGreater(len(cat["order"]), 0)
                for fid in cat["order"]:
                    self.assertTrue(cat["fields"][fid]["courses"], fid)
                checked += 1
        self.assertGreater(checked, 0)

if __name__ == "__main__":
    unittest.main()
