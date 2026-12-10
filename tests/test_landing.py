"""Tests for the Stage 03 landing narrative, orbital scene and isolated entry page.

They guard the promises the page makes rather than its pixels: every link
leads somewhere real, illustrations say they are illustrations, planned
integrations are never shown as available, the catalog contract survives,
decorative motion can be paused and is skipped for reduced motion, and the
onboarding page writes only through static/js/storage.js. No browser needed.
"""
import re
import unittest
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from flask import render_template

from app import create_app
from konten import FITUR

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"


class _Page(HTMLParser):
    """Collect ids, hrefs, asset URLs, form controls and the text of the scene."""

    def __init__(self):
        super().__init__()
        self.ids, self.hrefs, self.assets, self.inputs = [], [], [], []
        self.scene_depth = 0
        self.scene_text = []
        self.h1 = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag == "a" and a.get("href"):
            self.hrefs.append(a["href"])
        if tag in ("link", "script") and (a.get("href") or a.get("src")):
            self.assets.append(a.get("href") or a.get("src"))
        if tag in ("input", "select", "textarea"):
            self.inputs.append(a)
        if tag == "h1":
            self.h1 += 1
        if self.scene_depth or "data-scene" in a:
            if tag not in ("circle", "ellipse", "rect", "stop", "path", "canvas"):
                self.scene_depth += 1

    def handle_endtag(self, tag):
        if self.scene_depth and tag not in ("circle", "ellipse", "rect", "stop", "path", "canvas"):
            self.scene_depth -= 1

    def handle_data(self, data):
        if self.scene_depth and data.strip():
            self.scene_text.append(data.strip())


def parse(html):
    page = _Page()
    page.feed(html)
    return page


class UjiLanding(unittest.TestCase):
    def setUp(self):
        self.kartu = deepcopy(FITUR)
        for item in self.kartu:
            item["tujuan"] = None
        katalog = patch("app.FITUR", self.kartu)
        katalog.start()
        self.addCleanup(katalog.stop)
        self.app = create_app()
        self.client = self.app.test_client()

    def html(self, path="/"):
        return self.client.get(path).get_data(as_text=True)

    # ------------------------------------------------------------ narrative
    def test_urutan_narasi(self):
        html = self.html()
        order = ["judul-utama", 'id="orbit"', 'id="nilai"', 'id="roadmap"', 'id="planner"',
                 'id="fitur"', 'id="faq"', 'id="judul-penutup"']
        positions = [html.index(marker) for marker in order]
        # The "Ruang pribadi" section is hidden on purpose (team design decision): it must not be rendered,
        # not even as an HTML comment, and nothing may link to it.
        self.assertNotIn('id="ruang"', html)
        self.assertNotIn("Yang sudah ada, dan yang belum", html)
        self.assertEqual(positions, sorted(positions), "sections out of order")
        self.assertEqual(parse(html).h1, 1)
        self.assertIn("Setiap semester", html)
        self.assertIn('<em class="keyword">lintasan.</em>', html)

    def test_semua_tautan_menuju_tujuan_nyata(self):
        html = self.html()
        page = parse(html)
        ids = set(page.ids)
        for href in page.hrefs:
            if href.startswith("#"):
                self.assertIn(href[1:], ids, href)
            elif href.startswith("/#"):
                self.assertIn(href[2:], ids, href)
            else:
                self.assertTrue(href.startswith("/"), f"external or relative link: {href}")
                self.assertEqual(self.client.get(href).status_code, 200, href)
        # The entry page is not routed yet (app.py belongs to the routing owner).
        self.assertNotIn("/mulai", html)

    def test_aset_halaman_tersedia(self):
        for url in parse(self.html()).assets:
            with self.client.get(url) as res:
                self.assertEqual(res.status_code, 200, url)

    def test_ilustrasi_diberi_label(self):
        html = self.html()
        for label in ("Ilustrasi", "skala contoh", "Data sintetis", "bukan kurikulum resmi",
                      "bukan penilaian kesehatan mental", "Angka contoh"):
            self.assertIn(label, html)
        # The worked example is internally consistent: (3×4 + 2×3) / 5 = 3.60, and
        # reaching 3.75 over 8 credits needs (30 − 18) / 3 = 4.00.
        self.assertIn("(3 × 4,00 + 2 × 3,00) ÷ 5 SKS = <b>3,60</b>", html)
        self.assertAlmostEqual((3 * 4 + 2 * 3) / 5, 3.60)
        self.assertAlmostEqual((3.75 * 8 - 18) / 3, 4.00)
        self.assertAlmostEqual(28 / 21, 1.333, places=3)

    def test_integrasi_rencana_tidak_tampil_tersedia(self):
        html = self.html()
        # The status board left the landing page with the hidden "ruang" section. Whatever status rows remain
        # (now or later), planned or unverified integrations must never be presented as available.
        rows = re.findall(r'<tr><th scope="row">(.*?)</th><td>(.*?)</td></tr>', html, re.S)
        status = {re.sub(r"<span.*", "", name).strip(): cell for name, cell in rows}
        planned = ("Masuk dengan SSO UI", "Data SLCM", "Ulasan komunitas per angkatan")
        for name in planned:
            if name in status:
                self.assertNotIn("Tersedia", status[name], name)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
        for name in ("SSO UI", "SLCM"):
            for m in re.finditer(re.escape(name), text):
                self.assertNotRegex(text[m.start():m.end() + 40], r"\bTersedia\b", name)
        for unsafe in ('type="password"', 'type="email"', "Buat akun", "Coba demo", "Daftar sekarang"):
            self.assertNotIn(unsafe, html)

    # ------------------------------------------------------------ catalog
    def test_teks_kalkulator_di_grade_simulator_dan_kartu(self):
        html = self.html()
        copy = "Hitung IP dari SKS dan nilai tiap mata kuliah. Lihat nilai yang masih perlu kamu kejar."
        simulator = html.split('data-orbit-item="kalkulator-ip"', 1)[1].split("</li>", 1)[0]
        card = html.split('data-slug="kalkulator-ip"', 1)[1].split("</article>", 1)[0]
        self.assertIn(f'<p class="lintasan__text">{copy}</p>', simulator)
        self.assertIn(f"<p>{copy}</p>", card)

    def test_kontrak_katalog_dengan_modul_tersedia(self):
        self.kartu[0]["tujuan"] = "modul_uji"
        self.app.add_url_rule("/modul/uji", "modul_uji", lambda: "Modul siap")
        html = self.html()
        self.assertEqual(html.count("Buka fitur"), 1, "only _kartu.html may say 'Buka fitur'")
        self.assertIn("Buka modul", html)
        self.assertIn("1 siap dipakai", html)
        for snippet in ('id="jumlah"', 'id="kosong"', 'id="lihat-semua"', 'id="kabar"', 'data-filter="tersimpan"'):
            self.assertIn(snippet, html)

    def test_katalog_kosong_dan_entri_tambahan(self):
        self.kartu.append(dict(slug="catatan", judul="Catatan", ringkasan="Catat ide.", pengantar="Temukan catatan kuliah."))
        html = self.html()
        self.assertIn('data-orbit-item="catatan"', html)
        self.assertEqual(html.count('class="kartu"'), len(self.kartu))
        self.kartu.clear()
        kosong = self.html()
        self.assertIn("Belum ada fitur yang ditampilkan", kosong)
        self.assertNotIn("data-ring=", kosong)
        self.assertNotIn("modul di katalog", kosong)

    # ------------------------------------------------------------ scene and motion
    def test_adegan_dekoratif_dan_bisa_dijeda(self):
        html = self.html()
        page = parse(html)
        self.assertIn('data-scene="horizon"', html)
        self.assertRegex(html, r'<div class="scene scene--horizon" id="langit-utama"[^>]*aria-hidden="true"')
        self.assertEqual(page.scene_text, [], "the scene must not carry text content")
        periods = [float(p) for p in re.findall(r'data-period="([\d.]+)"', html)]
        self.assertTrue(periods)
        self.assertTrue(all(18 <= p <= 45 for p in periods), periods)
        toggle = re.search(r"<button[^>]*data-scene-toggle[^>]*>", html).group(0)
        self.assertIn('aria-controls="langit-utama"', toggle)
        self.assertIn("hidden", toggle, "shown by JavaScript only when there is motion to pause")

    def test_gerak_menghormati_preferensi(self):
        cosmos = (STATIC / "js" / "cosmos.js").read_text(encoding="utf-8")
        for needle in ("prefers-reduced-motion: reduce", "visibilitychange", "IntersectionObserver",
                       "cancelAnimationFrame", "pagehide", "ResizeObserver", "destroy()"):
            self.assertIn(needle, cosmos)
        self.assertEqual(cosmos.count("requestAnimationFrame(tick)"), 2, "one loop: start + reschedule")
        css = (STATIC / "css" / "landing.css").read_text(encoding="utf-8") + (STATIC / "css" / "scene.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)
        # Content is never hidden unless the script that reveals it is running.
        self.assertNotRegex(css, r"(?m)^\s*\.reveal\s*\{[^}]*opacity:\s*0")
        self.assertIn(".reveal-ready .reveal", css)
        self.assertIn('root.classList.add("reveal-ready")', (STATIC / "js" / "landing.js").read_text(encoding="utf-8"))

    def test_skrip_halaman_tidak_menyentuh_penyimpanan_langsung(self):
        for name in ("cosmos.js", "landing.js", "onboarding.js"):
            source = (STATIC / "js" / name).read_text(encoding="utf-8")
            access = re.search(r"\b(?:local|session)Storage\s*[.\[]", source)
            self.assertIsNone(access, f"{name} touches browser storage directly")


class UjiMasuk(unittest.TestCase):
    """templates/personal/mulai.html is built but not routed (route contract in the guide)."""

    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        with self.app.test_request_context("/mulai"):
            self.html = render_template("personal/mulai.html")
        self.page = parse(self.html)

    def test_tanpa_kredensial(self):
        types = [a.get("type", "text") for a in self.page.inputs]
        self.assertNotIn("password", types)
        self.assertNotIn("email", types)
        names = {a.get("name") for a in self.page.inputs}
        self.assertTrue({"display_name", "program", "cohort", "term", "capacity_mode"} <= names, names)
        for unsafe in ("kata sandi\"", "Lupa kata sandi", "Daftar sekarang", "demo"):
            self.assertNotIn(unsafe, self.html)

    def test_aset_dan_tautan(self):
        for url in self.page.assets:
            with self.client.get(url) as res:
                self.assertEqual(res.status_code, 200, url)
        for href in self.page.hrefs:
            if href.startswith("#"):
                self.assertIn(href[1:], self.page.ids, href)
                continue
            self.assertTrue(href.startswith("/"), href)
            self.assertEqual(self.client.get(href).status_code, 200, href)
        order = [u for u in self.page.assets]
        self.assertLess(next(i for i, u in enumerate(order) if u.endswith("theme-boot.js")),
                        next(i for i, u in enumerate(order) if u.endswith(".css")))
        self.assertIn('class="skip-link" href="#utama"', self.html)
        self.assertIn("no-js-only", self.html)
        self.assertEqual(self.page.h1, 1)

    def test_onboarding_memakai_kontrak_penyimpanan(self):
        source = (STATIC / "js" / "onboarding.js").read_text(encoding="utf-8")
        storage = (STATIC / "js" / "storage.js").read_text(encoding="utf-8")
        self.assertIn('from "./storage.js"', source)
        statuses = re.search(r"ONBOARDING_STATUSES = Object\.freeze\(\[([^\]]+)\]\)", storage).group(1)
        for status in ("in_progress", "completed", "skipped"):
            self.assertIn(f'"{status}"', statuses)
            self.assertIn(f'status: "{status}"', source)
        profile_keys = re.search(r"PROFILE_KEYS = \[([^\]]+)\]", storage)
        keys = re.findall(r'"([a-z_]+)"', profile_keys.group(1)) if profile_keys else []
        for key in ("display_name", "program", "cohort", "term"):
            self.assertIn(key, keys or storage)
            self.assertIn(f"doc.profile.{key}", source)
        self.assertNotIn("curriculum_version =", source, "no official curriculum data to write")


if __name__ == "__main__":
    unittest.main()
