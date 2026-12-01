import unittest
from copy import deepcopy
from unittest.mock import patch

from app import create_app
from konten import FITUR


class UjiHub(unittest.TestCase):
    def setUp(self):
        self.kartu = deepcopy(FITUR)
        for item in self.kartu:
            item["tujuan"] = None
        katalog = patch("app.FITUR", self.kartu)
        katalog.start()
        self.addCleanup(katalog.stop)
        self.app = create_app()
        self.client = self.app.test_client()

    def test_katalog_dan_pengantar(self):
        html = self.client.get("/").get_data(as_text=True)
        self.assertEqual(html.count('class="kartu"'), len(self.kartu))
        self.assertEqual(len({x["slug"] for x in self.kartu}), len(self.kartu))
        for item in self.kartu:
            alamat = "/fitur/" + item["slug"]
            self.assertIn('href="' + alamat + '"', html)
            laman = self.client.get(alamat)
            self.assertEqual(laman.status_code, 200)
            self.assertIn(item["pengantar"], laman.get_data(as_text=True))
            self.assertIn("Kembali ke daftar fitur", laman.get_data(as_text=True))

    def test_tambah_satu_entri(self):
        self.kartu.append(dict(slug="catatan", judul="Catatan", ringkasan="Catat ide.", pengantar="Temukan catatan kuliah."))
        self.assertIn('/fitur/catatan', self.client.get("/").get_data(as_text=True))
        self.assertIn("Temukan catatan kuliah.", self.client.get("/fitur/catatan").get_data(as_text=True))

    def test_pasang_lepas_modul(self):
        self.kartu[1]["tujuan"] = "modul_uji"
        self.app.add_url_rule("/modul/uji", "modul_uji", lambda: "Modul siap")
        self.assertEqual(self.client.get("/").get_data(as_text=True).count("Buka fitur"), 1)
        self.assertEqual(self.client.get("/fitur/roadmap", follow_redirects=True).get_data(as_text=True), "Modul siap")
        dilepas = create_app().test_client()
        self.assertIn("Pratinjau", dilepas.get("/fitur/roadmap").get_data(as_text=True))

    def test_kosong_dan_404(self):
        self.kartu.clear()
        self.assertIn("Belum ada fitur yang ditampilkan", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.client.get("/fitur/tidak-ada").status_code, 404)

    def test_aset_tema(self):
        for berkas in ("galaksi.css", "galaksi.js", "gambar/panorama-orbit.svg"):
            with self.client.get("/static/" + berkas) as hasil:
                self.assertEqual(hasil.status_code, 200)


if __name__ == "__main__":
    unittest.main()
