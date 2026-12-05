"""Uji alur login SCELE dengan respons simulasi, tanpa akses ke layanan kampus."""
import unittest
from unittest.mock import Mock, patch

import requests

from app import create_app
from akun_scele import SCELE, SceleTidakTersedia, kirim


def respons(json_data, status=200, **headers):
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers)
    result.json = Mock(return_value=json_data)
    result._content = b"{}"
    result._content_consumed = True
    return result


class UjiLogin(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()
        self.client.get("/login")
        with self.client.session_transaction() as sesi:
            self.csrf = sesi["csrf"]
        self.form = {"username": "mahasiswa", "password": "contoh-saja", "csrf": self.csrf}

    @patch("akun_scele.requests.Session.post")
    def test_masuk_dan_keluar(self, post):
        post.side_effect = [respons({"token": "token-pengujian"}), respons({"userid": 7, "fullname": "Nama Contoh"})]
        r = self.client.post("/login", data=self.form, follow_redirects=True)
        self.assertIn("Nama Contoh", r.get_data(as_text=True))
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        mint, verify = post.call_args_list
        self.assertEqual(mint.args[0], SCELE + "/login/token.php")
        self.assertEqual(verify.args[0], SCELE + "/webservice/rest/server.php")
        self.assertEqual(mint.kwargs["data"]["service"], "moodle_mobile_app")
        self.assertEqual(verify.kwargs["data"]["wsfunction"], "core_webservice_get_site_info")
        self.assertEqual(verify.kwargs["data"]["wstoken"], "token-pengujian")
        with self.client.session_transaction() as sesi:
            self.assertEqual(sesi["akun"], {"id": 7, "nama": "Nama Contoh"})
            self.assertNotIn("token-pengujian", str(dict(sesi)))
            self.assertNotIn(self.form["password"], str(dict(sesi)))
            csrf = sesi["csrf"]
        self.assertNotEqual(csrf, self.csrf)
        self.assertIn("Akun saya", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.client.post("/logout", data={"csrf": self.csrf}).status_code, 400)
        self.assertEqual(self.client.post("/logout", data={"csrf": csrf}).status_code, 303)
        self.assertNotIn("Akun saya", self.client.get("/").get_data(as_text=True))

    @patch("akun_scele.requests.Session.post")
    def test_penolakan_dan_gangguan(self, post):
        for responses, status in [
            ([respons({"errorcode": "invalidlogin"})], 401),
            ([requests.Timeout()], 503),
            ([respons({"token": "token-uji"}), respons({"exception": "gagal"})], 503),
            ([respons({"token": "token-uji"}), respons({"userid": 0})], 503),
        ]:
            with self.subTest(status=status):
                post.side_effect = responses
                r = self.client.post("/login", data=self.form)
                self.assertEqual(r.status_code, status)
                self.assertNotIn(self.form["password"], r.get_data(as_text=True))
                with self.client.session_transaction() as sesi:
                    self.assertNotIn("akun", sesi)

    @patch("akun_scele.requests.Session.post")
    def test_formulir_tidak_sah(self, post):
        for perubahan in [{"csrf": ""}, {"csrf": "é"}, {"password": ""}, {"username": "  "}]:
            self.assertEqual(self.client.post("/login", data=self.form | perubahan).status_code, 400)
        post.assert_not_called()

    def test_batas_percobaan(self):
        for _ in range(10):
            self.client.post("/login", data={})
        r = self.client.post("/login", data={})
        self.assertEqual(r.status_code, 429)
        self.assertIn("Tunggu satu menit", r.get_data(as_text=True))

    def test_redirect_ke_host_lain_ditolak(self):
        http = Mock()
        http.post.return_value = respons({}, 307, Location="https://example.invalid/masuk")
        with self.assertRaises(SceleTidakTersedia):
            kirim(http, "/login/token.php", self.form)
        self.assertEqual(http.post.call_count, 1)


if __name__ == "__main__":
    unittest.main()
