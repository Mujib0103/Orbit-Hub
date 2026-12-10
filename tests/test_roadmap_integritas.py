"""Uji integritas data Roadmap v4.0 (audit DI-1..DI-4).

- Entri untuk kode yang tidak ada di kurikulum aktif tidak pernah dibuang saat menulis.
- Baris tersimpan yang tidak bisa dibaca tidak pernah ditimpa.
- Mengeluarkan dari rencana bisa diurungkan satu kali; riwayat hanya milik pemilik sendiri.
- Ekspor JSON hanya berisi data pemilik aktif.
Semua data sintetis (kurikulum demo di folder sementara). ``instance/`` asli tidak pernah dibaca.
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from app import create_app

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "roadmap" / "demo_curriculum.json"
URL = "/modul/roadmap/"


class Dasar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.db = base / "roadmap.sqlite3"
        self.data = base / "curriculum.json"
        self.data.write_text(DEMO.read_text(encoding="utf-8"), encoding="utf-8")
        self.app = create_app()
        self.app.instance_path = str(base / "instance")
        self.app.config.update(TESTING=True, ORBIT_ROADMAP_DB=self.db, ORBIT_ROADMAP_DATA=self.data,
                               ORBIT_ROADMAP_SPECIALIZATIONS=base / "none.json",
                               ORBIT_DB=base / "a.db", ORBIT_FOCUS_DB=base / "f.db", ORBIT_HUB_DB=base / "h.db")
        self.client = self.app.test_client()

    def csrf(self, client=None):
        client = client or self.client
        client.get(URL)
        with client.session_transaction() as s:
            return s["csrf"]

    def post(self, path, client=None, **body):
        client = client or self.client
        return client.post(URL + path, json=body, headers={"X-CSRF-Token": self.csrf(client)})

    def plan(self, code, semester, client=None):
        return self.post("rencana", client, aksi="tambah", code=code, semester=semester)

    def row(self):
        with closing(sqlite3.connect(self.db)) as con:
            statuses, plan = con.execute("SELECT statuses, plan FROM roadmap_progress").fetchone()
        return json.loads(statuses), json.loads(plan)

    def history(self):
        with closing(sqlite3.connect(self.db)) as con:
            return con.execute("SELECT owner, action, summary, undo FROM roadmap_history ORDER BY id").fetchall()


class UjiEntriTakDikenali(Dasar):
    def test_kode_yang_hilang_dari_kurikulum_tetap_tersimpan_setelah_perubahan(self):
        self.post("status", code="DEMO101", status="passed")
        self.plan("DEMO201", 2)
        # Kurikulum diganti: DEMO201 tidak ada lagi (mis. kodenya berubah di dataset baru).
        raw = json.loads(self.data.read_text(encoding="utf-8"))
        del raw["courses"]["DEMO201"]
        for course in raw["courses"].values():
            course["prerequisites"] = [p for p in course.get("prerequisites", []) if p != "DEMO201"]
        self.data.write_text(json.dumps(raw), encoding="utf-8")

        page = self.client.get(URL + "?tampilan=rencana").get_data(as_text=True)
        self.assertIn("catatan tersimpan", page)         # pengguna diberi tahu
        self.assertNotIn('data-code="DEMO201"', page)    # tidak ditampilkan di rencana

        self.post("status", code="DEMO102", status="in_progress")   # tulisan berikutnya
        statuses, plan = self.row()
        self.assertEqual(statuses["DEMO101"], "passed")
        self.assertEqual(statuses["DEMO102"], "in_progress")
        self.assertIn("DEMO201", statuses)              # status 'planned' lama tetap ada
        self.assertEqual(plan["DEMO201"]["semester"], 2)

        # Saat kurikulum lama dipasang lagi, data lama kembali utuh.
        self.data.write_text(DEMO.read_text(encoding="utf-8"), encoding="utf-8")
        page = self.client.get(URL + "?tampilan=rencana").get_data(as_text=True)
        self.assertNotIn("catatan tersimpan", page)
        self.assertIn('data-code="DEMO201"', page)

    def test_baris_rusak_tidak_ditimpa(self):
        self.post("status", code="DEMO101", status="passed")
        with closing(sqlite3.connect(self.db)) as con:
            con.execute("UPDATE roadmap_progress SET plan='{rusak'")
            con.commit()
        response = self.post("status", code="DEMO102", status="passed")
        self.assertEqual(response.status_code, 409)
        self.assertIn("tidak menimpanya", response.get_json()["error"])
        with closing(sqlite3.connect(self.db)) as con:
            statuses, plan = con.execute("SELECT statuses, plan FROM roadmap_progress").fetchone()
        self.assertEqual(plan, "{rusak")
        self.assertEqual(json.loads(statuses), {"DEMO101": "passed"})
        # Formulir tanpa JS: dialihkan dengan pesan, tetap tanpa tulis.
        response = self.client.post(URL + "status", data={"csrf": self.csrf(), "code": "DEMO102", "status": "passed"})
        self.assertEqual(response.status_code, 303)
        self.assertIn("tidak bisa dibaca", self.client.get(URL).get_data(as_text=True))


class UjiUrungkan(Dasar):
    def test_kosongkan_lalu_urungkan_mengembalikan_rencana_dan_status(self):
        self.post("status", code="DEMO101", status="in_progress")
        self.plan("DEMO101", 1)
        self.plan("DEMO201", 2)          # unknown -> planned
        self.plan("DEMO202", 2)
        self.post("status", code="DEMO202", status="passed")
        response = self.post("rencana", aksi="kosongkan", konfirmasi="ya")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Urungkan langkah terakhir", response.get_json()["html"]["plan"])
        statuses, plan = self.row()
        self.assertEqual(plan, {})
        self.assertNotIn("DEMO201", statuses)

        response = self.post("rencana", aksi="urungkan")
        self.assertEqual(response.status_code, 200)
        self.assertIn("3 mata kuliah dikembalikan", response.get_json()["message"])
        statuses, plan = self.row()
        self.assertEqual({c: e["semester"] for c, e in plan.items()}, {"DEMO101": 1, "DEMO201": 2, "DEMO202": 2})
        self.assertEqual(statuses, {"DEMO101": "in_progress", "DEMO201": "planned", "DEMO202": "passed"})
        # Hanya sekali.
        self.assertEqual(self.post("rencana", aksi="urungkan").status_code, 422)

    def test_urungkan_tidak_menimpa_status_yang_diubah_setelahnya(self):
        self.plan("DEMO201", 2)
        self.post("rencana", aksi="hapus", code="DEMO201")
        self.assertEqual(self.history()[-1][1], "rencana-hapus")
        # Langkah terakhir bukan lagi pengeluaran: tidak bisa diurungkan.
        self.post("status", code="DEMO201", status="passed")
        self.assertEqual(self.post("rencana", aksi="urungkan").status_code, 422)
        statuses, plan = self.row()
        self.assertEqual(statuses["DEMO201"], "passed")
        self.assertEqual(plan, {})

    def test_urungkan_milik_pemilik_lain_tidak_bisa(self):
        self.plan("DEMO201", 2)
        self.post("rencana", aksi="kosongkan", konfirmasi="ya")
        other = self.app.test_client()
        self.assertEqual(self.post("rencana", other, aksi="urungkan").status_code, 422)
        self.assertEqual(self.row()[1], {})

    def test_konfirmasi_tetap_wajib_di_server_dan_formulir_menyebut_jumlah(self):
        self.plan("DEMO201", 2)
        self.assertEqual(self.post("rencana", aksi="kosongkan").status_code, 422)
        page = self.client.get(URL + "?tampilan=rencana").get_data(as_text=True)
        self.assertIn('data-rm-confirm="Keluarkan 1 mata kuliah dari rencana?', page)


class UjiRiwayatDanEkspor(Dasar):
    def test_riwayat_tercatat_terbatas_dan_hanya_terlihat_pemiliknya(self):
        for _ in range(3):
            self.post("status", code="DEMO101", status="passed")
        rows = self.history()
        self.assertEqual([r[1] for r in rows], ["status"] * 3)
        self.assertTrue(all(r[3] is None for r in rows))
        page = self.client.get(URL + "?tampilan=rencana").get_data(as_text=True)
        self.assertIn("Riwayat perubahan", page)
        other = self.app.test_client()
        self.assertNotIn("Riwayat perubahan", other.get(URL + "?tampilan=rencana").get_data(as_text=True))

    def test_riwayat_dipangkas(self):
        import modul_roadmap
        for i in range(modul_roadmap.HISTORY_KEEP + 5):
            self.post("status", code="DEMO101", status="passed" if i % 2 else "in_progress")
        self.assertEqual(len(self.history()), modul_roadmap.HISTORY_KEEP)

    def test_ekspor_hanya_data_sendiri_dan_tanpa_tulis(self):
        self.post("status", code="DEMO101", status="passed")
        self.plan("DEMO201", 2)
        before = self.db.stat().st_mtime_ns
        response = self.client.get(URL + "ekspor")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        body = response.get_json()
        self.assertEqual(body["format"], "orbit-hub.roadmap-progress.v1")
        self.assertEqual(body["statuses"]["DEMO101"], "passed")
        self.assertEqual(body["plan"]["DEMO201"]["semester"], 2)
        self.assertEqual(self.db.stat().st_mtime_ns, before)
        other = self.app.test_client().get(URL + "ekspor").get_json()
        self.assertEqual(other["statuses"], {})
        self.assertEqual(other["plan"], {})


if __name__ == "__main__":
    unittest.main()
