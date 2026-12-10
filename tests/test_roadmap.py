"""Uji Course Roadmap: mesin graf, validasi dataset, rute, penyimpanan, dan regresi data asli.

Uji mesin memakai kurikulum sintetis kecil. Uji regresi data asli hanya berjalan bila
dataset hasil impor tersedia (dataset tidak disimpan di Git), dan dilewati bila tidak ada.
"""
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from app import create_app
from roadmap_engine import (
    CourseGraph, CurriculumError, analyse_plan, build_curriculum, clean_plan, clean_statuses,
    evaluate_course, filter_courses, focus_layout, load_curriculum, merge_statuses, overview_layout,
    progress_summary, read_json, recorded_credits, search_courses,
)

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "data" / "roadmap" / "demo_curriculum.json"
ALIASES = ROOT / "data" / "roadmap" / "aliases.json"


def course(code, name, prerequisites=(), semester=1, credits=3, state="Wajib Fakultas", cluster=None):
    return {"code": code, "name": name, "credits": credits, "state": state, "semester": semester,
            "semester_group": "pilihan" if state == "Pilihan" else str(semester),
            "elective_cluster": cluster, "prerequisites": list(prerequisites), "academic": {}}


def raw(*courses, **extra):
    data = {"metadata": {"program": "UJI", "program_name": "Kurikulum uji", "source_url": "-"},
            "courses": {c["code"]: c for c in courses}}
    data.update(extra)
    return data


def sample():
    """A -> B -> C, D -> C (dua prasyarat), C -> E, A -> F, pilihan P (perlu B), syarat SKS di S."""
    return build_curriculum(raw(
        course("AAA101", "Algoritma Dasar", semester=1, credits=4),
        course("BBB201", "Struktur Data Lanjut", ["AAA101"], semester=2, credits=4),
        course("CCC301", "Basis Data", ["BBB201", "DDD101"], semester=3),
        course("DDD101", "Matematika Diskrét", semester=1),
        course("EEE401", "Proyek Akhir", ["CCC301"], semester=4, credits=6),
        course("FFF201", "Pemrograman Web", ["AAA101"], semester=2),
        course("PPP001", "Kecerdasan Buatan", ["BBB201"], semester=None, state="Pilihan", cluster="Data"),
        course("SSS401", "Kerja Praktik", ["10 SKS"], semester=4, credits=2),
    ), {"AAA101": ["ALDAS"]})


class UjiGraf(unittest.TestCase):
    def setUp(self):
        self.cur = sample()
        self.g = self.cur.graph

    def test_arah_prasyarat_ke_lanjutan(self):
        self.assertIn(("AAA101", "BBB201"), self.g.edges)
        self.assertNotIn(("BBB201", "AAA101"), self.g.edges)
        self.assertEqual(self.g.direct_prerequisites("CCC301"), ["BBB201", "DDD101"])
        self.assertEqual(self.g.direct_dependents("AAA101"), ["BBB201", "FFF201"])

    def test_relasi_langsung_dan_tidak_langsung(self):
        self.assertEqual(self.g.prerequisites("EEE401"), {"CCC301": 1, "BBB201": 2, "DDD101": 2, "AAA101": 3})
        self.assertEqual(self.g.dependents("AAA101"),
                         {"BBB201": 1, "FFF201": 1, "CCC301": 2, "PPP001": 2, "EEE401": 3})
        self.assertEqual(self.g.classify("CCC301", "BBB201"), "direct_prerequisite")
        self.assertEqual(self.g.classify("CCC301", "AAA101"), "indirect_prerequisite")
        self.assertEqual(self.g.classify("CCC301", "EEE401"), "direct_dependent")
        self.assertEqual(self.g.classify("CCC301", "FFF201"), "unrelated")
        self.assertEqual(self.g.classify("CCC301", "CCC301"), "self")

    def test_jalur_terpendek_dan_tanpa_jalur(self):
        self.assertEqual(self.g.shortest_path("AAA101", "EEE401"), ["AAA101", "BBB201", "CCC301", "EEE401"])
        self.assertIsNone(self.g.shortest_path("EEE401", "AAA101"))
        self.assertIsNone(self.g.shortest_path("FFF201", "EEE401"))
        self.assertTrue(self.g.reachable("DDD101", "EEE401"))
        self.assertFalse(self.g.reachable("EEE401", "DDD101"))

    def test_hitung_jalur_belah_ketupat(self):
        g = CourseGraph("ABCD", [("A", "B"), ("A", "C"), ("B", "D"), ("C", "D"), ("A", "D")])
        self.assertEqual(g.count_paths("A", "D"), (1, 3))
        g = CourseGraph("ABCD", [("A", "B"), ("A", "C"), ("B", "D"), ("C", "D")])
        self.assertEqual(g.count_paths("A", "D"), (2, 2))
        self.assertEqual(g.count_paths("D", "A"), (0, 0))

    def test_urutan_topologis_dan_siklus(self):
        order = self.g.topological_order()
        for source, target in self.g.edges:
            self.assertLess(order.index(source), order.index(target))
        loop = CourseGraph("ABC", [("A", "B"), ("B", "C"), ("C", "A")])
        self.assertIsNone(loop.topological_order())
        cycle = loop.find_cycle()
        self.assertEqual(cycle[0], cycle[-1])
        self.assertEqual(set(cycle), {"A", "B", "C"})
        # BFS tetap berhenti walau ada siklus.
        self.assertEqual(loop.dependents("A"), {"B": 1, "C": 2})
        self.assertEqual(loop.count_paths("A", "C"), (1, None))

    def test_kedalaman_terpanjang_untuk_fokus(self):
        # D -> C langsung, tetapi A -> B -> C lebih panjang: kolom fokus memakai jalur terpanjang.
        self.assertEqual(self.g.longest_depths("EEE401", forward=False),
                         {"CCC301": 1, "BBB201": 2, "DDD101": 2, "AAA101": 3})
        layout = focus_layout(self.cur, "CCC301")
        self.assertEqual(set(layout), {"CCC301", "BBB201", "DDD101", "AAA101", "EEE401"})
        layers = {code: cell[3] for code, cell in layout.items()}
        self.assertEqual(layers["CCC301"], 0)
        self.assertLess(layers["AAA101"], layers["BBB201"])
        self.assertGreater(layers["EEE401"], 0)
        for source, target in self.g.edges:
            if source in layout and target in layout:
                self.assertLess(layout[source][0], layout[target][0])


class UjiValidasiDataset(unittest.TestCase):
    def test_siklus_dilaporkan(self):
        cur = build_curriculum(raw(course("AAA101", "A", ["BBB101"]), course("BBB101", "B", ["AAA101"])))
        self.assertFalse(cur.report["acyclic"])
        self.assertTrue(any("Siklus" in e for e in cur.report["errors"]))

    def test_prasyarat_ganda_diri_sendiri_dan_kode_asing(self):
        cur = build_curriculum(raw(
            course("AAA101", "A"),
            course("BBB101", "B", ["AAA101", "AAA101", "BBB101", "ZZZ999"]),
        ))
        self.assertEqual(cur.graph.edges, [("AAA101", "BBB101")])
        report = " ".join(cur.report["errors"] + cur.report["warnings"])
        self.assertIn("lebih dari sekali", report)
        self.assertIn("dirinya sendiri", report)
        self.assertIn("ZZZ999", report)

    def test_kode_dan_kolom_tidak_valid(self):
        bad = course("bad code", "X")
        cur = build_curriculum(raw(course("AAA101", "A", credits="empat"), bad, course("CCC101", "")))
        self.assertEqual(list(cur.courses), ["AAA101"])
        self.assertIsNone(cur.courses["AAA101"]["credits"])
        with self.assertRaises(CurriculumError):
            build_curriculum({"courses": {}})
        with self.assertRaises(CurriculumError):
            build_curriculum([])

    def test_kunci_ganda_di_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "dup.json"
            path.write_text('{"metadata": {}, "courses": {"AAA101": {"code": "AAA101", "name": "A"}, '
                            '"AAA101": {"code": "AAA101", "name": "B"}}}', encoding="utf-8")
            cur = build_curriculum(read_json(path))
        self.assertTrue(any("ganda" in e for e in cur.report["errors"]))

    def test_kolom_turunan_dicek_ulang(self):
        a, b = course("AAA101", "A"), course("BBB101", "B", ["AAA101"])
        a["unlocks_direct"] = ["CCC101"]       # salah: seharusnya BBB101
        cur = build_curriculum(raw(a, b, edges=[{"from_code": "AAA101", "to_code": "BBB101"}],
                                   statistics={"direct_edges": 2}))
        self.assertFalse(cur.report["checks"]["derived_fields_match"])
        self.assertTrue(cur.report["checks"]["edges_match"])
        self.assertFalse(cur.report["checks"]["statistics_match"])

    def test_pilihan_dan_syarat_tambahan(self):
        cur = sample()
        self.assertTrue(cur.courses["PPP001"]["elective"])
        self.assertIsNone(cur.courses["PPP001"]["semester"])
        self.assertEqual(cur.courses["SSS401"]["extra_requirements"], ["10 SKS"])
        self.assertEqual(cur.courses["SSS401"]["minimum_credits"], 10)
        self.assertEqual(cur.graph.direct_prerequisites("SSS401"), [])

    def test_tata_letak_sel_unik_dan_pilihan_terpisah(self):
        for cur in (sample(), load_curriculum(DEMO, ALIASES)):
            layout = overview_layout(cur)
            cells = [(n["band"], n["col"], n["row"]) for n in layout["nodes"].values()]
            self.assertEqual(len(cells), len(set(cells)))
            self.assertEqual(set(layout["nodes"]), set(cur.courses))
            for code, node in layout["nodes"].items():
                self.assertEqual(node["band"] == "elective", cur.courses[code]["elective"])


class UjiPencarianStatusRencana(unittest.TestCase):
    def setUp(self):
        self.cur = sample()

    def test_pencarian_kode_alias_nama_dan_aksen(self):
        self.assertEqual(search_courses(self.cur, "ccc301")[0], "CCC301")
        self.assertEqual(search_courses(self.cur, "aldas")[0], "AAA101")
        self.assertEqual(search_courses(self.cur, "matematika diskret")[0], "DDD101")
        self.assertEqual(search_courses(self.cur, "basis")[0], "CCC301")
        self.assertEqual(search_courses(self.cur, "  "), [])

    def test_saringan(self):
        statuses = {"AAA101": "passed"}
        self.assertEqual(set(filter_courses(self.cur, statuses, semester="1")), {"AAA101", "DDD101"})
        self.assertEqual(filter_courses(self.cur, statuses, kind="pilihan"), ["PPP001"])
        self.assertEqual(filter_courses(self.cur, statuses, semester="pilihan"), ["PPP001"])
        self.assertEqual(filter_courses(self.cur, statuses, status="passed"), ["AAA101"])
        self.assertEqual(filter_courses(self.cur, statuses, cluster="Data"), ["PPP001"])
        self.assertEqual(filter_courses(self.cur, statuses, query="proyek"), ["EEE401"])

    def test_evaluasi_jujur(self):
        ev = lambda code, s: evaluate_course(self.cur, code, s)
        self.assertEqual(ev("AAA101", {})["state"], "no_listed")
        self.assertEqual(ev("CCC301", {})["state"], "insufficient")
        self.assertEqual(ev("CCC301", {"BBB201": "passed"})["state"], "insufficient")
        self.assertEqual(ev("CCC301", {"BBB201": "passed", "DDD101": "in_progress"})["state"], "listed_unmet")
        self.assertEqual(ev("CCC301", {"BBB201": "passed", "DDD101": "passed"})["state"], "listed_met")
        review = ev("SSS401", {"AAA101": "passed", "BBB201": "passed"})
        self.assertEqual(review["state"], "review")
        self.assertEqual(review["credits"], {"minimum": 10, "recorded": 8, "met_by_record": False})
        for code in self.cur.courses:
            self.assertFalse(ev(code, {})["verified"])

    def test_status_bersih_gabung_dan_sks(self):
        clean = clean_statuses({"AAA101": "passed", "XXX": "passed", "BBB201": "bogus", "CCC301": "unknown"}, self.cur)
        self.assertEqual(clean, {"AAA101": "passed"})
        merged, added = merge_statuses({"AAA101": "passed"}, {"AAA101": "not_started", "BBB201": "planned"})
        self.assertEqual((merged, added), ({"AAA101": "passed", "BBB201": "planned"}, 1))
        self.assertEqual(recorded_credits(self.cur, {"AAA101": "passed", "PPP001": "passed"}), 7)
        summary = progress_summary(self.cur, {"AAA101": "passed", "PPP001": "passed"})
        self.assertEqual((summary["mandatory_passed"], summary["mandatory_total"]), (1, 7))

    def test_analisis_rencana(self):
        plan = clean_plan({"BBB201": {"semester": 2, "prior": "unknown"}, "CCC301": {"semester": 2},
                           "EEE401": {"semester": 5}, "XXX": {"semester": 1}, "FFF201": {"semester": 99}}, self.cur)
        self.assertEqual(set(plan), {"BBB201", "CCC301", "EEE401"})
        result = analyse_plan(self.cur, plan, {"AAA101": "passed"}, target_credits=5)
        kinds = {code: [(k, other) for k, other, _ in notes] for code, notes in result["notes"].items()}
        self.assertIn(("ok", "AAA101"), kinds["BBB201"])
        self.assertIn(("warning", "BBB201"), kinds["CCC301"])
        self.assertIn(("unknown", "DDD101"), kinds["CCC301"])
        self.assertIn(("conditional", "CCC301"), kinds["EEE401"])
        sem2 = next(s for s in result["semesters"] if s["semester"] == 2)
        self.assertEqual((sem2["credits"], sem2["over_target"]), (7, True))


class UjiWeb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "roadmap.sqlite3"
        self.app = create_app()
        self.app.config.update(TESTING=True, ORBIT_ROADMAP_DB=self.db, ORBIT_DB=Path(self.tmp.name) / "akademik.db",
                               ORBIT_ROADMAP_DATA=Path(self.tmp.name) / "tidak-ada.json")
        self.client = self.app.test_client()

    def csrf(self, client=None):
        client = client or self.client
        with client.session_transaction() as s:
            return s["csrf"]

    def payload(self, html):
        return json.loads(re.search(r'<script type="application/json" id="rm-data">(.*?)</script>', html, re.S)[1])

    def post(self, path, client=None, **data):
        client = client or self.client
        data.setdefault("kurikulum", "demo")
        return client.post("/modul/roadmap" + path, json=data, headers={"X-CSRF-Token": self.csrf(client)})

    def test_katalog_navigasi_dan_halaman_demo(self):
        r = self.client.get("/fitur/roadmap")
        self.assertIn(r.status_code, (301, 302, 303, 307, 308))
        self.assertTrue(r.location.endswith("/modul/roadmap/"))
        page = self.client.get("/modul/roadmap/?kurikulum=demo")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('aria-current="page"', html)
        self.assertIn("bukan", html.lower())          # catatan bahwa data bukan resmi
        data = self.payload(html)
        self.assertEqual(len(data["courses"]), 12)
        self.assertEqual(page.headers["Cache-Control"], "no-store")
        self.assertIn("/modul/roadmap/", self.client.get("/kalkulator").get_data(as_text=True))

    def test_dataset_hilang_menampilkan_petunjuk_impor(self):
        page = self.client.get("/modul/roadmap/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("roadmap_import.py", page.get_data(as_text=True))
        self.assertEqual(self.client.get("/modul/roadmap/cari?q=a").status_code, 404)

    def test_get_tidak_menulis_basis_data(self):
        for path in ("/", "/?matkul=DEMO301", "/matkul/DEMO301", "/cari?q=contoh", "/jalur?dari=DEMO101&ke=DEMO401"):
            sep = "&" if "?" in path else "?"
            self.assertEqual(self.client.get(f"/modul/roadmap{path}{sep}kurikulum=demo").status_code, 200, path)
        self.assertFalse(self.db.exists())

    def test_csrf_wajib(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        r = self.client.post("/modul/roadmap/status", json={"code": "DEMO101", "status": "passed", "kurikulum": "demo"})
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/modul/roadmap/status", data={"code": "DEMO101", "status": "passed", "kurikulum": "demo"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(self.db.exists())

    def test_status_tersimpan_dan_terisolasi_per_tamu(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        r = self.post("/status", code="DEMO101", status="passed")
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(body["statuses"]["DEMO101"], "passed")
        self.assertEqual(self.payload(self.client.get("/modul/roadmap/?kurikulum=demo").text)["statuses"],
                         {"DEMO101": "passed"})
        other = self.app.test_client()
        self.assertEqual(self.payload(other.get("/modul/roadmap/?kurikulum=demo").text)["statuses"], {})
        self.post("/status", client=other, code="DEMO102", status="in_progress")
        self.assertEqual(self.payload(self.client.get("/modul/roadmap/?kurikulum=demo").text)["statuses"],
                         {"DEMO101": "passed"})
        self.assertEqual(self.post("/status", code="DEMO101", status="unknown").get_json()["statuses"], {})
        self.assertEqual(self.post("/status", code="NOPE", status="passed").status_code, 422)
        self.assertEqual(self.post("/status", code="DEMO101", status="lulus").status_code, 422)

    @patch("akademik.token_aktif", return_value="token-uji")
    def test_sesi_scele_terpisah_dari_tamu(self, _):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        self.post("/status", code="DEMO101", status="passed")
        account = self.app.test_client()
        account.get("/modul/roadmap/?kurikulum=demo")
        with account.session_transaction() as s:
            s["akun"] = {"id": 7, "nama": "Uji"}
        self.assertEqual(self.payload(account.get("/modul/roadmap/?kurikulum=demo").text)["statuses"], {})
        self.post("/status", client=account, code="DEMO201", status="planned")
        with closing(sqlite3.connect(self.db)) as con:
            owners = sorted(row[0].split("/")[0] for row in con.execute("SELECT owner FROM roadmap_progress"))
        self.assertEqual(owners, ["scele", "tamu"])

    def test_rencana_tambah_pindah_hapus_kosongkan(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        self.post("/status", code="DEMO301", status="not_started")
        state = self.post("/rencana", aksi="tambah", code="DEMO301", semester=3).get_json()
        self.assertEqual(state["statuses"]["DEMO301"], "planned")
        self.assertEqual(state["plan"]["DEMO301"], 3)
        state = self.post("/rencana", aksi="pindah", code="DEMO301", semester=4).get_json()
        self.assertEqual(state["plan"]["DEMO301"], 4)
        state = self.post("/rencana", aksi="hapus", code="DEMO301").get_json()
        self.assertNotIn("DEMO301", state["plan"])
        self.assertEqual(state["statuses"]["DEMO301"], "not_started")     # status semula dikembalikan
        self.post("/status", code="DEMO101", status="passed")
        self.post("/rencana", aksi="tambah", code="DEMO101", semester=1)
        self.post("/rencana", aksi="tambah", code="DEMO201", semester=2)
        self.assertEqual(self.post("/rencana", aksi="kosongkan").status_code, 422)
        state = self.post("/rencana", aksi="kosongkan", konfirmasi="ya").get_json()
        self.assertEqual(state["plan"], {})
        self.assertEqual(state["statuses"].get("DEMO101"), "passed")       # lulus tidak diubah
        self.assertNotIn("DEMO201", state["statuses"])
        self.assertEqual(self.post("/rencana", aksi="tambah", code="DEMO101", semester=0).status_code, 422)
        self.assertEqual(self.post("/rencana", aksi="pindah", code="DEMO402", semester=2).status_code, 422)
        self.assertEqual(self.post("/rencana", aksi="target", target=41).status_code, 422)
        self.assertIn('value="20"', self.post("/rencana", aksi="target", target=20).get_json()["html"]["plan"])

    def test_formulir_tanpa_js_dialihkan(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        r = self.client.post("/modul/roadmap/status",
                             data={"csrf": self.csrf(), "code": "DEMO101", "status": "passed", "kurikulum": "demo"})
        self.assertEqual(r.status_code, 303)
        self.assertIn("matkul=DEMO101", r.location)
        self.assertIn("kurikulum=demo", r.location)

    def test_impor_lokal_tidak_menimpa(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        self.post("/status", code="DEMO101", status="passed")
        state = self.post("/impor-lokal", statuses={"DEMO101": "not_started", "DEMO102": "passed", "X": "passed"}).get_json()
        self.assertEqual(state["statuses"], {"DEMO101": "passed", "DEMO102": "passed"})
        self.assertEqual(self.post("/impor-lokal", statuses={"X": "passed"}).status_code, 422)

    def test_cari_jalur_dan_detail(self):
        found = self.client.get("/modul/roadmap/cari?q=struktur&kurikulum=demo").get_json()
        self.assertEqual(found["results"][0]["code"], "DEMO301")
        route = self.client.get("/modul/roadmap/jalur?dari=DEMO101&ke=DEMO401&kurikulum=demo").get_json()
        self.assertEqual(route["path"], ["DEMO101", "DEMO201", "DEMO301", "DEMO401"])
        self.assertEqual(route["steps"], 3)
        back = self.client.get("/modul/roadmap/jalur?dari=DEMO401&ke=DEMO101&kurikulum=demo").get_json()
        self.assertIsNone(back["path"])
        self.assertEqual(back["reverse"], ["DEMO101", "DEMO201", "DEMO301", "DEMO401"])
        self.assertEqual(self.client.get("/modul/roadmap/jalur?dari=DEMO101&ke=X&kurikulum=demo").status_code, 400)
        detail = self.client.get("/modul/roadmap/matkul/DEMO301?kurikulum=demo")
        self.assertEqual(detail.status_code, 200)
        self.assertIn("Pemrograman Contoh 2", detail.get_data(as_text=True))
        self.assertEqual(self.client.get("/modul/roadmap/matkul/NOPE?kurikulum=demo").status_code, 404)

    def test_catatan_kalkulator_dicocokkan_persis(self):
        self.client.get("/kalkulator")
        csrf = self.csrf()
        self.client.post("/kalkulator/tambah", data={"csrf": csrf, "name": "Pemrograman Contoh 1"})
        self.client.post("/kalkulator/tambah", data={"csrf": csrf, "name": "Pemrograman"})   # tidak persis: diabaikan
        html = self.client.get("/modul/roadmap/matkul/DEMO101?kurikulum=demo").get_data(as_text=True)
        self.assertEqual(html.count("Kalkulator IP ·"), 1)
        self.assertIn("Pemrograman Contoh 1", html)
        other = self.app.test_client()          # catatan tamu lain tidak terlihat
        self.assertNotIn("Kalkulator IP ·", other.get("/modul/roadmap/matkul/DEMO101?kurikulum=demo").get_data(as_text=True))
        # Status roadmap tidak berubah otomatis dari kalkulator.
        self.assertEqual(self.payload(self.client.get("/modul/roadmap/?kurikulum=demo").text)["statuses"], {})

    def test_aset_halaman_tersedia(self):
        html = self.client.get("/modul/roadmap/?kurikulum=demo").get_data(as_text=True)
        assets = set(re.findall(r'(?:href|src)="(/static/[^"]+)"', html))
        self.assertTrue(any(a.endswith("roadmap.css") for a in assets))
        self.assertTrue(any("roadmap/main.js" in a for a in assets))
        for url in assets:
            with self.client.get(url) as res:
                self.assertEqual(res.status_code, 200, url)
        for name in ("main.js", "graph.js", "camera.js"):
            with self.client.get("/static/js/roadmap/" + name) as res:
                self.assertEqual(res.status_code, 200, name)
                self.assertIn("javascript", res.headers["Content-Type"])


class UjiRuangKerja(unittest.TestCase):
    """Roadmap v2: cangkang ruang kerja, mode Peta/Daftar/Rencana, dan alur tanpa JavaScript."""
    setUp = UjiWeb.setUp
    csrf = UjiWeb.csrf
    payload = UjiWeb.payload
    post = UjiWeb.post

    def page(self, query=""):
        response = self.client.get("/modul/roadmap/?kurikulum=demo" + query)
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_cangkang_ringkas_dengan_navigasi_modul_asli(self):
        html = self.page()
        self.assertIn('class="rm-top"', html)
        self.assertNotIn("site-header", html)                  # header publik yang melayang tidak dipakai
        self.assertIn('href="#rm-main"', html)
        self.assertIn('id="rm-main"', html)
        nav = re.search(r'<nav class="rm-top__nav"[^>]*>(.*?)</nav>', html, re.S)[1]
        # v3.0: navigasi bersama (components/app_nav.html); Agenda ditautkan langsung tanpa dua pengalihan.
        for path in ("/dashboard", "/kalkulator", "/modul/focus/", "/modul/roadmap/", "/scele"):
            self.assertIn(f'href="{path}', nav)
        self.assertEqual(nav.count('aria-current="page"'), 1)
        self.assertIn("data-theme-option", html)
        self.assertIn('class="rm-top__account" href="/login"', html)
        self.assertIn("data sintetis", html)

    def test_mode_dipilih_dari_url_dan_tautannya_menjaga_konteks(self):
        for query, view in (("", "peta"), ("&tampilan=daftar", "daftar"), ("&tampilan=rencana", "rencana"),
                            ("&tampilan=simulasi", "simulasi"), ("&tampilan=analisis", "analisis"), ("&tampilan=aneh", "peta")):
            html = self.page(query)
            self.assertIn(f'data-rm-root data-view="{view}"', html, query)
            current = re.findall(r'data-rm-mode-link="(\w+)" aria-current="page"', html)
            self.assertEqual(current, [view], query)
        html = self.page("&semester=2&matkul=DEMO301")
        links = dict((mode, href.replace("&amp;", "&")) for href, mode in
                     re.findall(r'href="([^"]+)" data-rm-mode-link="(\w+)"', html))
        self.assertEqual(set(links), {"peta", "daftar", "rencana", "simulasi", "analisis"})
        for mode, href in links.items():
            for part in ("kurikulum=demo", "semester=2", "matkul=DEMO301"):
                self.assertIn(part, href, mode)
            self.assertEqual("tampilan=" in href, mode != "peta", mode)
        self.assertNotIn("q=&", links["peta"])                  # saringan kosong tidak ikut

    def test_formulir_tanpa_js_kembali_ke_mode_asal(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        base = {"csrf": self.csrf(), "kurikulum": "demo"}
        r = self.client.post("/modul/roadmap/rencana", data=dict(base, aksi="tambah", code="DEMO101", semester="1",
                                                                  tampilan="rencana"))
        self.assertEqual(r.status_code, 303)
        self.assertIn("tampilan=rencana", r.location)
        self.assertIn("matkul=DEMO101", r.location)
        r = self.client.post("/modul/roadmap/status", data=dict(base, code="DEMO102", status="passed", tampilan="daftar"))
        self.assertIn("tampilan=daftar", r.location)
        self.assertTrue(r.location.endswith("#detail"))
        r = self.client.post("/modul/roadmap/rencana", data=dict(base, aksi="target", target="18", tampilan="x"))
        self.assertNotIn("tampilan", r.location)
        self.assertTrue(r.location.endswith("#rencana"))
        plan = self.page("&tampilan=rencana")
        self.assertIn('name="tampilan" value="rencana"', plan)
        self.assertIn('data-rm-locate="DEMO101"', plan)          # entri rencana bisa dibuka di peta

    def test_detail_memuat_tindakan_dan_tautan_rencana(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        state = self.post("/rencana", aksi="tambah", code="DEMO201", semester=3).get_json()
        detail = state["html"]["detail"]
        self.assertIn('data-rm-action="center"', detail)
        self.assertIn('data-rm-action="focus"', detail)
        self.assertIn('data-rm-action="related"', detail)
        self.assertIn('data-rm-goplan="3"', detail)
        order = [detail.index(marker) for marker in
                 ('id="rm-detail-title"', 'id="rm-status-title"', 'id="rm-up-title"', 'id="rm-ac-title"', 'id="rm-act-title"')]
        self.assertEqual(order, sorted(order))                   # identitas → status → relasi → isi → tindakan

    def test_sumber_data_ringkas_tanpa_spanduk_besar(self):
        html = self.page()
        self.assertNotIn("rm-source__lead", html)
        footer = re.search(r'<footer class="rm-foot">(.*?)</footer>', html, re.S)[1]
        self.assertIn("<details", footer)
        self.assertIn("bukan kurikulum resmi", footer)
        self.assertIn("Validasi", footer)

    def test_latar_peta_polos_dan_ukuran_simpul_konsisten(self):
        css = (ROOT / "static" / "css" / "roadmap.css").read_text(encoding="utf-8")
        graph = (ROOT / "static" / "js" / "roadmap" / "graph.js").read_text(encoding="utf-8")
        self.assertNotIn("radial-gradient", css)                 # tanpa grid titik atau tekstur
        self.assertNotIn("--gx", css)
        w, h = re.search(r"W: (\d+), H: (\d+)", graph).groups()
        self.assertIn(f"inline-size: {w}px; block-size: {h}px;", css)
        self.assertEqual(css.count("inline-size: 184px; block-size: 64px;"), 1)
        for level in ("far", "compact", "normal", "detail"):
            self.assertIn(f'"{level}"', graph)

    def test_bootstrap_js_setelah_semua_konstanta_modul(self):
        # Regresi TDZ: init() dipanggil sebelum `const normaliseView` ada → ReferenceError, peta kosong.
        lines = (ROOT / "static" / "js" / "roadmap" / "main.js").read_text(encoding="utf-8").splitlines()
        boot = [i for i, line in enumerate(lines) if re.match(r"if \(dataEl\) init\(", line)]
        self.assertEqual(len(boot), 1)
        declarations = [i for i, line in enumerate(lines) if re.match(r"(const|let|var|class) ", line)]
        self.assertTrue(all(i < boot[0] for i in declarations if not lines[i].startswith("const dataEl")))
        self.assertFalse(any(line.strip() for line in lines[boot[0] + 1:]))   # pemanggilan terakhir di modul

    def test_js_roadmap_benar_benar_berjalan(self):
        """Jalankan main.js asli di DOM tiruan (Node). Menangkap galat runtime yang lolos dari pemeriksaan sintaks."""
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js tidak tersedia")
        script = ROOT / "tests" / "js" / "roadmap_boot_smoke.mjs"
        # Halaman biasa di kelima mode, lalu halaman Simulasi dan Analisis yang sudah membawa keadaan dari server.
        cases = [("", view) for view in ("peta", "daftar", "rencana", "simulasi", "analisis")]
        cases.append(("&tampilan=simulasi&andai=DEMO101.tidak-lulus&matkul=DEMO201", "simulasi"))
        cases.append(("&tampilan=analisis&ukuran=perantara&cakupan=wajib&matkul=DEMO201", "analisis"))
        for i, (query, view) in enumerate(cases):
            html = self.page(query)
            data = re.search(r'<script type="application/json" id="rm-data">(.*?)</script>', html, re.S)[1]
            payload = Path(self.tmp.name) / f"payload{i}.json"
            payload.write_text(data, encoding="utf-8")
            run = subprocess.run([node, str(script), str(payload), view], capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, f"{view}{query}: {run.stdout}{run.stderr}")
            self.assertIn(f"OK view={view} nodes=12 edges=9", run.stdout)

    def test_halaman_dataset_hilang_memakai_cangkang(self):
        html = self.client.get("/modul/roadmap/").get_data(as_text=True)
        self.assertIn('class="rm-top"', html)
        self.assertIn("roadmap_import.py", html)
        self.assertIn("kurikulum=demo", html)


def real_dataset():
    """Dataset IK asli. Sejak finalisasi ikut Git sebagai ``instance/roadmap/programs/CS.json`` (isi sama dengan
    lokasi impor lama ``curriculum.json``), jadi uji regresi ini juga berjalan di salinan baru dan di CI."""
    candidates = [os.environ.get("ORBIT_ROADMAP_DATASET"), ROOT / "instance" / "roadmap" / "curriculum.json",
                  ROOT / "instance" / "roadmap" / "programs" / "CS.json"]
    candidates += sorted((ROOT / "orbit-spec").glob("**/*curriculum*.json")) if (ROOT / "orbit-spec").exists() else []
    for path in candidates:
        if path and Path(path).is_file():
            return Path(path)
    return None


@unittest.skipUnless(real_dataset(), "Dataset kurikulum asli belum diimpor (lihat docs/ROADMAP_MODULE.md).")
class UjiRegresiDatasetAsli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cur = load_curriculum(real_dataset(), ALIASES)

    def test_validasi_dan_statistik(self):
        report = self.cur.report
        self.assertEqual(report["errors"], [])
        self.assertTrue(report["acyclic"])
        stats = report["checks"]["statistics"]
        self.assertEqual((stats["courses"], stats["mandatory"], stats["electives"]), (70, 32, 38))
        self.assertEqual((stats["direct_edges"], stats["indirect_pairs"], stats["reachable_pairs"]), (81, 123, 204))
        for key in ("derived_fields_match", "edges_match", "statistics_match", "semester_groups_match"):
            self.assertIs(report["checks"].get(key), True, key)

    def test_ddp1_dan_ddp2(self):
        g = self.cur.graph
        self.assertEqual(g.direct_dependents("CSGE601020"),
                         ["CSCE604222", "CSCE604258", "CSCM603154", "CSGE601021", "CSGE602022", "CSGE602040"])
        self.assertEqual(len(g.direct_dependents("CSGE601021")), 5)
        self.assertEqual(g.shortest_path("CSGE601020", "CSCM603228"),
                         ["CSGE601020", "CSGE601021", "CSCM602223", "CSCM603228"])
        self.assertEqual(search_courses(self.cur, "ddp 1")[0], "CSGE601020")

    def test_tata_letak_lengkap(self):
        layout = overview_layout(self.cur)
        cells = {(n["band"], n["col"], n["row"]) for n in layout["nodes"].values()}
        self.assertEqual(len(cells), 70)


if __name__ == "__main__":
    unittest.main()
