"""Tests for the Stage 02 shared design foundation.

They check the contracts other modules rely on: template blocks, static
assets, fonts and licences, accessible macro output, theme loading order and
the shared course-status vocabulary. They need no browser and no network.
"""
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

from flask import render_template, render_template_string

from app import create_app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
TEMPLATES = ROOT / "templates"
FONTS = STATIC / "assets" / "fonts"


class _Assets(HTMLParser):
    """Collect <link>/<script> URLs and the head order of scripts vs. stylesheets."""

    def __init__(self):
        super().__init__()
        self.urls = []
        self.head_order = []
        self._in_head = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "head":
            self._in_head = True
        url = attrs.get("href") if tag == "link" else attrs.get("src")
        if tag in ("link", "script", "img") and url:
            self.urls.append(url)
            if self._in_head:
                kind = "style" if attrs.get("rel") == "stylesheet" else tag
                self.head_order.append((kind, url))

    def handle_endtag(self, tag):
        if tag == "head":
            self._in_head = False


class UjiFondasi(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def render(self, source, **context):
        with self.app.test_request_context("/"):
            return render_template_string(source, **context)

    # ------------------------------------------------------------ layout
    def test_kerangka_halaman_publik(self):
        html = self.client.get("/").get_data(as_text=True)
        for snippet in ('class="skip-link" href="#utama"', '<main id="utama"', 'class="site-header"',
                        'class="site-footer"', 'id="toast-region"', 'data-theme-option="sistem"',
                        'data-menu-toggle', 'aria-current="page"'):
            self.assertIn(snippet, html)
        self.assertIn("bukan layanan resmi Universitas Indonesia", html)
        # Shared chrome must not disturb the catalog contract counted by test_hub.
        self.assertNotIn("Buka fitur", html.split('id="fitur"')[0])

    def test_tema_dimuat_sebelum_css(self):
        parser = _Assets()
        parser.feed(self.client.get("/").get_data(as_text=True))
        kinds = [kind for kind, _ in parser.head_order]
        boot = next(i for i, (_, url) in enumerate(parser.head_order) if url.endswith("js/theme-boot.js"))
        self.assertLess(boot, kinds.index("style"), "theme-boot.js must run before any stylesheet")
        self.assertIn('data-tema="malam"', self.client.get("/").get_data(as_text=True))

    def test_semua_aset_halaman_tersedia(self):
        for path in ("/", "/fitur/roadmap", "/tidak-ada"):
            parser = _Assets()
            # /fitur/roadmap dialihkan ke modulnya; periksa aset halaman tujuan.
            parser.feed(self.client.get(path, follow_redirects=True).get_data(as_text=True))
            local = [u for u in parser.urls if u.startswith("/static/")]
            self.assertTrue(local)
            for url in local:
                with self.client.get(url) as res:
                    self.assertEqual(res.status_code, 200, url)

    def test_js_disajikan_sebagai_javascript(self):
        # ES modules are refused by browsers if the server labels .js as text/plain.
        for name in ("js/orbit.js", "js/theme.js", "js/ui.js", "js/storage.js", "js/theme-boot.js", "galaksi.js"):
            with self.client.get("/static/" + name) as res:
                self.assertIn("javascript", res.headers["Content-Type"], name)

    def test_blok_untuk_modul(self):
        page = """{% extends "base.html" %}
{% block judul %}Modul Uji · Orbit Hub{% endblock %}
{% block gaya %}<link rel="stylesheet" href="/static/modul-uji.css">{% endblock %}
{% block skrip %}<script type="module" src="/static/modul-uji.js"></script>{% endblock %}
{% block isi %}<section class="container">Isi modul</section>{% endblock %}"""
        html = self.render(page)
        self.assertIn("<title>Modul Uji · Orbit Hub</title>", html)
        self.assertIn("Isi modul", html)
        self.assertIn("modul-uji.css", html)
        self.assertIn("modul-uji.js", html)
        self.assertLess(html.index("galaksi.css"), html.index("modul-uji.css"), "module CSS must load after shared CSS")
        with self.app.test_request_context("/modul/uji"):
            self.assertIn("Kembali ke daftar fitur", render_template_string(page))
            tanpa = render_template_string(page.replace("{% block isi %}", "{% block kembali %}{% endblock %}{% block isi %}"))
            self.assertNotIn("Kembali ke daftar fitur", tanpa)

    # ------------------------------------------------------------ assets
    def test_url_css_mengarah_ke_berkas(self):
        for css in [*STATIC.glob("css/*.css"), STATIC / "galaksi.css"]:
            for ref in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css.read_text(encoding="utf-8")):
                if ref.startswith("data:"):
                    continue
                self.assertTrue((css.parent / ref).resolve().is_file(), f"{css.name}: {ref}")

    def test_font_woff2_dan_lisensi(self):
        fonts = sorted(FONTS.glob("*.woff2"))
        self.assertEqual(len(fonts), 4)
        for font in fonts:
            self.assertEqual(font.read_bytes()[:4], b"wOF2", font.name)
        readme = (FONTS / "README.md").read_text(encoding="utf-8")
        for family in ("InstrumentSerif", "Inter", "JetBrainsMono"):
            licence = (FONTS / f"OFL-{family}.txt").read_text(encoding="utf-8")
            self.assertIn("SIL Open Font License, Version 1.1", licence)
        for font in fonts:
            self.assertIn(font.name, readme)
        self.assertLess(sum(f.stat().st_size for f in fonts), 160 * 1024, "font budget")

    def test_tanpa_sumber_eksternal(self):
        allowed = ("http://www.w3.org/2000/svg",)
        files = [*STATIC.glob("css/*.css"), *STATIC.glob("js/*.js"), STATIC / "galaksi.css", STATIC / "galaksi.js",
                 *TEMPLATES.rglob("*.html")]
        for path in files:
            text = path.read_text(encoding="utf-8")
            for url in re.findall(r"https?://[^\s\"'()<>]+", text):
                self.assertTrue(url.startswith(allowed), f"{path.relative_to(ROOT)}: {url}")

    # ------------------------------------------------------------ macros
    def test_medan_terhubung_dan_aman(self):
        html = self.render('{% from "components/ui.html" import field %}'
                           '{{ field("sks", "SKS <b>", type="number", hint="Bantuan", error="Wajib diisi", required=True, unit="SKS", attrs={"min": "1"}) }}')
        self.assertIn('<label class="field__label" for="medan-sks">SKS &lt;b&gt;</label>', html)
        self.assertIn('id="medan-sks"', html)
        self.assertIn('aria-describedby="medan-sks-bantuan medan-sks-galat"', html)
        self.assertIn('aria-invalid="true"', html)
        self.assertIn(" required", html)
        self.assertIn('min="1"', html)
        self.assertIn('id="medan-sks-galat"', html)
        opsional = self.render('{% from "components/ui.html" import field %}{{ field("nama", "Nama") }}')
        self.assertIn("(opsional)", opsional)
        self.assertNotIn("aria-describedby", opsional)

    def test_makro_aksesibel(self):
        html = self.render("""{% from "components/ui.html" import icon_button, dialog, theme_switch, tag, alert, button %}
{{ icon_button("trash", "Hapus tugas") }}
{% call dialog("d1", "Judul dialog") %}isi{% endcall %}
{{ theme_switch() }}{{ tag("Lulus", "success") }}{{ alert("Galat", "Isi", tone="danger", role="alert") }}
{{ button("Simpan", variant="primary", busy=True) }}""")
        self.assertIn('aria-label="Hapus tugas"', html)
        self.assertIn('aria-labelledby="d1-judul"', html)
        self.assertIn('id="d1-judul"', html)
        self.assertEqual(html.count("data-theme-option="), 3)
        self.assertIn('data-tone="success">Lulus<', html)
        self.assertIn('role="alert"', html)
        self.assertIn('aria-busy="true"', html)
        self.assertIn("<!-- icon", self.render('{% from "components/icons.html" import icon %}{{ icon("tidak-ada") }}'))

    def test_galeri_komponen_dirender(self):
        with self.app.test_request_context("/_fondasi"):
            html = render_template("components/showcase.html")
        self.assertIn("Galeri komponen", html)
        self.assertNotIn("<!-- icon", html, "gallery uses an icon that does not exist")
        ids = re.findall(r'\sid="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)), "duplicate id in gallery")

    # ------------------------------------------------------------ contracts
    def test_kunci_lama_tetap_dipakai(self):
        self.assertIn('"orbit-hub.tema"', (STATIC / "js" / "theme-boot.js").read_text(encoding="utf-8"))
        self.assertIn('"orbit-hub.tersimpan"', (STATIC / "galaksi.js").read_text(encoding="utf-8"))
        storage = (STATIC / "js" / "storage.js").read_text(encoding="utf-8")
        self.assertIn('personal: "orbit-hub.personal.v1"', storage)

    def test_status_mata_kuliah_konsisten(self):
        storage = (STATIC / "js" / "storage.js").read_text(encoding="utf-8")
        found = re.search(r"COURSE_STATUSES = Object\.freeze\(\[([^\]]+)\]\)", storage)
        values = re.findall(r'"([a-z_]+)"', found.group(1))
        self.assertEqual(values, ["unknown", "not_started", "planned", "in_progress", "passed"])
        guide = (ROOT / "docs" / "FRONTEND_FOUNDATION.md").read_text(encoding="utf-8")
        for value in values:
            self.assertIn(f"`{value}`", guide)


if __name__ == "__main__":
    unittest.main()
