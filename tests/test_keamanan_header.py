"""Header keamanan v4.0 (SEC-1/SEC-2): dipasang di setiap respons tanpa menimpa header blueprint pribadi."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import create_app

ROOT = Path(__file__).resolve().parents[1]
DASAR = ("Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy",
         "Permissions-Policy")


class UjiHeaderKeamanan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.app = create_app()
        self.app.instance_path = str(base / "instance")
        self.app.config.update(TESTING=True, ORBIT_DB=base / "a.db", ORBIT_FOCUS_DB=base / "f.db",
                               ORBIT_HUB_DB=base / "h.db", ORBIT_ROADMAP_DB=base / "r.db",
                               ORBIT_ROADMAP_DATA=ROOT / "data" / "roadmap" / "demo_curriculum.json",
                               ORBIT_ROADMAP_SPECIALIZATIONS=base / "none.json")
        self.client = self.app.test_client()

    def test_setiap_jenis_respons_punya_header_dasar(self):
        for url in ("/", "/fitur/kalkulator-ip", "/login", "/kalkulator", "/scele", "/modul/focus/",
                    "/dashboard", "/modul/roadmap/?kurikulum=demo", "/static/css/tokens.css", "/tidak-ada"):
            r = self.client.get(url)
            for name in DASAR:
                self.assertIn(name, r.headers, f"{name} hilang di {url}")
            self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff", url)
            r.close()

    def test_csp_ketat_kecuali_yang_terdokumentasi(self):
        csp = dict(part.strip().split(" ", 1) for part in self.client.get("/").headers["Content-Security-Policy"].split(";"))
        self.assertEqual(csp["default-src"], "'self'")
        self.assertEqual(csp["object-src"], "'none'")
        self.assertEqual(csp["frame-ancestors"], "'none'")
        self.assertEqual(csp["form-action"], "'self'")
        self.assertEqual(csp["base-uri"], "'self'")
        for directive in ("default-src", "script-src", "style-src", "img-src", "font-src", "connect-src"):
            self.assertNotIn("http", csp[directive], directive)          # tidak ada asal eksternal
            self.assertNotIn("*", csp[directive], directive)
        self.assertNotIn("unsafe-eval", csp["script-src"])

    def test_header_blueprint_pribadi_tidak_ditimpa(self):
        r = self.client.get("/kalkulator")
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertEqual(r.headers.getlist("X-Frame-Options"), ["DENY"])  # satu nilai, bukan dobel
        self.assertEqual(len(r.headers.getlist("Content-Security-Policy")), 1)

    def test_post_csrf_gagal_tetap_berheader(self):
        r = self.client.post("/modul/roadmap/status", json={"code": "X", "status": "passed"})
        self.assertIn(r.status_code, (400, 403))
        self.assertIn("Content-Security-Policy", r.headers)

    def test_hsts_hanya_bila_https(self):
        self.assertNotIn("Strict-Transport-Security", self.client.get("/").headers)
        with patch.dict(os.environ, {"ORBIT_HTTPS": "1"}):
            app = create_app()
        app.config.update(TESTING=True)
        self.assertIn("max-age=", app.test_client().get("/").headers["Strict-Transport-Security"])


if __name__ == "__main__":
    unittest.main()
