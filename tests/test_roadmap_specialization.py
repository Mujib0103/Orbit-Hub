"""Uji Orbit Career Galaxy (v2.3): katalog bidang, jalur prasyarat, perbandingan, kemajuan pribadi,
analisis bidang, integrasi simulasi, rute web, dan keamanan.

Graf kecil memakai ``sample()`` dari test_roadmap (diturunkan dengan tangan):
    AAA101 -> BBB201 -> CCC301 -> EEE401,   DDD101 -> CCC301,   AAA101 -> FFF201,
    BBB201 -> PPP001 (pilihan),   SSS401 butuh "10 SKS" (bukan mata kuliah).
Bidang uji "data": fondasi DDD101, inti CCC301, pilihan PPP001.
Bidang uji "web" : fondasi AAA101, inti FFF201.
Uji web memakai basis data sementara dan kurikulum demo; tidak ada uji yang menulis ke data asli.
"""
import copy
import contextlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import roadmap_import
from app import create_app
from roadmap_engine import CourseGraph, build_curriculum, load_curriculum
from roadmap_simulation import make_override, simulate
from roadmap_specialization import (MAX_TARGETS, ROLE_LABELS, build_catalogue, build_pathway, clean_targets,
                                    compare_fields, course_fields, credit_total, depth_columns, field_analysis,
                                    find_evidence, load_catalogue, pathway_layout, pathway_progress, role_of,
                                    simulation_overlap)
from roadmap_analytics import structural_analysis
from tests.test_roadmap import ALIASES, course, raw, real_dataset, sample

ROOT = Path(__file__).resolve().parent.parent
DEMO_CATALOGUE = ROOT / "data" / "roadmap" / "demo_specializations.json"
DEMO_CURRICULUM = ROOT / "data" / "roadmap" / "demo_curriculum.json"
A, B, C, D, E, F, P, S = "AAA101", "BBB201", "CCC301", "DDD101", "EEE401", "FFF201", "PPP001", "SSS401"


def real_catalogue():
    """Katalog bidang untuk kurikulum IK. Sejak finalisasi ikut Git di ``instance/roadmap/`` (disetujui tim);
    ``ORBIT_ROADMAP_CATALOGUE`` dapat menunjuk berkas lain. Uji dilewati bila berkasnya tidak ada."""
    for path in (os.environ.get("ORBIT_ROADMAP_CATALOGUE"), ROOT / "instance" / "roadmap" / "specializations.json"):
        if path and Path(path).is_file():
            return Path(path)
    return None


def entry(code, role, name=None, why="Alasan kurasi yang cukup panjang untuk diuji.", evidence=()):
    item = {"kode": code, "peran": role, "alasan": why, "bukti": list(evidence)}
    if name:
        item["nama"] = name
    return item


def field(fid, *courses, name=None, **extra):
    return {"id": fid, "nama": name or fid.title(), "ringkas": "Bidang uji.", "kompetensi": ["Uji"],
            "visual": {"palet": "biru", "pola": "kisi", "cincin": 1, "miring": 10}, "matkul": list(courses), **extra}


def catalogue_for(cur, *fields, program="UJI"):
    return build_catalogue({"program": program, "bidang": list(fields)}, cur)


def sample_catalogue(cur=None):
    cur = cur or sample()
    return cur, catalogue_for(
        cur,
        field("data", entry(D, "fondasi"), entry(C, "inti"), entry(P, "pilihan")),
        field("web", entry(A, "fondasi"), entry(F, "inti")),
    )


# --------------------------------------------------------------------------- katalog
class UjiKatalog(unittest.TestCase):
    def test_katalog_valid_tanpa_catatan(self):
        _, cat = sample_catalogue()
        self.assertEqual(cat["issues"], [])
        self.assertEqual(cat["order"], ["data", "web"])
        data = cat["fields"]["data"]
        self.assertEqual(data["by_role"], {"fondasi": [D], "inti": [C], "pilihan": [P]})
        self.assertEqual(data["visual"], {"palette": "biru", "pattern": "kisi", "rings": 1, "tilt": 10})

    def test_kode_tidak_dikenal_dibuang_tanpa_pengganti(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry("ZZZ999", "inti"), entry(C, "inti")))
        self.assertEqual(set(cat["fields"]["x"]["courses"]), {C})
        self.assertEqual(cat["fields"]["x"]["missing"], ["ZZZ999"])
        self.assertTrue(any("ZZZ999" in text and "tidak diganti" in text for text in cat["issues"]))

    def test_kode_ganda_dan_peran_tidak_dikenal(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry(C, "inti"), entry(C, "fondasi"), entry(D, "wajib")))
        self.assertEqual(cat["fields"]["x"]["courses"][C]["role"], "inti")
        self.assertNotIn(D, cat["fields"]["x"]["courses"])
        self.assertEqual(len(cat["issues"]), 2)

    def test_pilihan_tidak_boleh_untuk_mata_kuliah_wajib(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry(C, "pilihan")))
        self.assertEqual(cat["fields"]["x"]["courses"], {})
        self.assertTrue(any("tidak boleh disebut pilihan" in text for text in cat["issues"]))

    def test_nama_berbeda_dicatat_sebagai_kemungkinan_ganti_nama(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry(C, "inti", name="Basis Data Lama")))
        self.assertIn(C, cat["fields"]["x"]["courses"])            # tetap dipakai, tetapi diberi catatan
        self.assertTrue(any("berbeda dengan dataset" in text for text in cat["issues"]))
        # Perbedaan spasi/kapital saja bukan ganti nama.
        cat = catalogue_for(cur, field("x", entry(C, "inti", name="  basis   DATA ")))
        self.assertEqual(cat["issues"], [])

    def test_bukti_diperiksa_di_metadata_akademik(self):
        data = raw(course(A, "Algoritma Dasar"), course(B, "Basis Data", [A], semester=2))
        data["courses"][B]["academic"] = {"topics": ["Model  relasional", "SQL"], "description": "Desain skema.",
                                          "learningOutcomes": ["Mampu menormalisasi tabel"]}
        cur = build_curriculum(data)
        self.assertEqual(find_evidence(cur.courses[B], "model relasional"), "topik")
        self.assertEqual(find_evidence(cur.courses[B], "skema"), "deskripsi")
        self.assertEqual(find_evidence(cur.courses[B], "normalisasi"), "capaian pembelajaran")
        self.assertIsNone(find_evidence(cur.courses[B], "jaringan saraf"))
        self.assertIsNone(find_evidence(cur.courses[B], "   "))
        cat = catalogue_for(cur, field("x", entry(B, "inti", evidence=["SQL", "jaringan saraf"])))
        evidence = cat["fields"]["x"]["courses"][B]["evidence"]
        self.assertEqual(evidence, [{"term": "SQL", "source": "topik"}, {"term": "jaringan saraf", "source": None}])
        self.assertEqual(len(cat["issues"]), 1)

    def test_alasan_terlalu_pendek_dan_id_tidak_sah(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry(C, "inti", why="pendek")), {"id": "Bukan ID!", "matkul": []},
                            field("x", entry(D, "fondasi")))
        self.assertEqual(cat["order"], ["x"])
        self.assertEqual(len(cat["issues"]), 3)

    def test_program_berbeda_menolak_seluruh_katalog(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry(C, "inti")), program="LAIN")
        self.assertEqual(cat["fields"], {})
        self.assertIn("bukan UJI", cat["issues"][0])

    def test_berkas_hilang_atau_rusak_tidak_fatal(self):
        cur = sample()
        with tempfile.TemporaryDirectory() as tmp:
            missing = load_catalogue(Path(tmp) / "tidak-ada.json", cur)
            self.assertEqual(missing["fields"], {})
            self.assertTrue(missing["issues"])
            self.assertEqual((missing["installed"], missing["error"]), (False, None))   # belum dipasang, bukan rusak
            broken = Path(tmp) / "rusak.json"
            broken.write_text("{bukan json", encoding="utf-8")
            result = load_catalogue(broken, cur)
            self.assertEqual(result["fields"], {})
            self.assertFalse(result["installed"])
            self.assertIn("bukan JSON", result["error"])
            self.assertNotIn(tmp, result["error"])                  # pesan bisa tampil di halaman: tanpa lokasi berkas
            wrong = Path(tmp) / "salah.json"
            wrong.write_text(json.dumps({"bidang": "bukan daftar"}), encoding="utf-8")
            self.assertEqual(load_catalogue(wrong, cur)["fields"], {})
            directory = Path(tmp) / "folder.json"
            directory.mkdir()
            self.assertFalse(load_catalogue(directory, cur)["installed"])
        self.assertTrue(catalogue_for(cur, field("x", entry(C, "inti")))["installed"])

    def test_visual_tidak_dikenal_jatuh_ke_bawaan(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry(C, "inti"), visual={"palet": "neon", "pola": "x", "cincin": "9", "miring": 99}))
        self.assertEqual(cat["fields"]["x"]["visual"], {"palette": "lavender", "pattern": "pita", "rings": 3, "tilt": 40})

    def test_course_fields(self):
        _, cat = sample_catalogue()
        self.assertEqual(course_fields(cat, D), [("data", "Data", "fondasi")])
        self.assertEqual(course_fields(cat, E), [])


class UjiKatalogTerpasang(unittest.TestCase):
    """Katalog demo (ikut Git) selalu diuji; katalog asli (lokal, instance/) diuji bila dipasang."""

    def test_katalog_demo_sintetis_dan_bersih(self):
        cur = load_curriculum(DEMO_CURRICULUM, ALIASES)
        cat = load_catalogue(DEMO_CATALOGUE, cur)
        self.assertEqual(cat["issues"], [])
        self.assertTrue(cat["synthetic"])
        codes = {code for f in cat["fields"].values() for code in f["courses"]}
        self.assertTrue(codes)
        self.assertTrue(all(code.startswith("DEMO") for code in codes))
        for f in cat["fields"].values():
            for code, item in f["courses"].items():
                self.assertIn("sintetis", item["why"])

    @unittest.skipUnless(real_catalogue(), "Katalog bidang asli belum dipasang (lihat docs/ROADMAP_MODULE.md).")
    def test_katalog_asli_tidak_memuat_teks_kurikulum_panjang(self):
        """Hanya kode, nama untuk pemeriksaan, alasan orisinal, dan istilah bukti pendek."""
        raw_cat = json.loads(real_catalogue().read_text(encoding="utf-8"))
        allowed = {"kode", "nama", "peran", "alasan", "bukti"}
        for item in raw_cat["bidang"]:
            for c in item["matkul"]:
                self.assertLessEqual(set(c), allowed)
                self.assertTrue(all(len(term) <= 60 for term in c["bukti"]), c["kode"])
                self.assertLessEqual(len(c["alasan"]), 260, c["kode"])

    @unittest.skipUnless(real_catalogue(), "Katalog bidang asli belum dipasang.")
    def test_katalog_asli_tidak_cocok_dengan_kurikulum_demo(self):
        """Kode asli tidak pernah ditampilkan di atas kurikulum demo."""
        cur = load_curriculum(DEMO_CURRICULUM, ALIASES)
        cat = load_catalogue(real_catalogue(), cur)
        self.assertEqual(cat["fields"], {})

    @unittest.skipUnless(real_dataset() and real_catalogue(), "Dataset atau katalog bidang asli belum dipasang.")
    def test_katalog_asli_valid_terhadap_dataset(self):
        cur = load_curriculum(real_dataset(), ALIASES)
        cat = load_catalogue(real_catalogue(), cur)
        self.assertEqual(cat["issues"], [])
        self.assertEqual(len(cat["order"]), 8)
        for f in cat["fields"].values():
            self.assertTrue(f["by_role"]["inti"], f["id"])
            for code in f["by_role"]["pilihan"]:
                self.assertTrue(cur.courses[code]["elective"], code)
            for code, item in f["courses"].items():
                self.assertTrue(item["evidence"], f"{f['id']}:{code} tanpa bukti")
                self.assertTrue(all(ev["source"] for ev in item["evidence"]))
            pathway = build_pathway(cur, f)
            self.assertIsNotNone(pathway["order"], f["id"])
            for a, b in pathway["edges"]:
                self.assertIn(b, cur.graph.after[a])                # tidak ada sisi buatan


# --------------------------------------------------------------------------- jalur
class UjiJalur(unittest.TestCase):
    def setUp(self):
        self.cur, self.cat = sample_catalogue()
        self.data = self.cat["fields"]["data"]

    def test_penutupan_tanpa_sasaran(self):
        pw = build_pathway(self.cur, self.data)
        self.assertEqual(pw["anchor"], [D, C])
        self.assertEqual(pw["closure"], {A, B, C, D})
        self.assertEqual(pw["support"], [A, B])                     # dihitung: bukan kurasi bidang
        self.assertEqual(pw["optional"], [P])                       # pilihan tidak ikut penutupan
        self.assertEqual(pw["shown"], {A, B, C, D, P})
        self.assertEqual(sorted(pw["edges"]), sorted([(A, B), (B, C), (D, C), (B, P)]))
        self.assertEqual(pw["outside"], {})                         # prasyarat P (BBB) sudah di jalur
        self.assertIsNone(pw["cycle"])
        self.assertEqual(pw["order"].index(A) < pw["order"].index(B) < pw["order"].index(C), True)

    def test_sasaran_menambah_penutupan_tanpa_duplikat(self):
        targets, problems = clean_targets(self.data, [P, P, C, "x" * 40, 7])
        self.assertEqual(targets, [P])
        self.assertEqual(len(problems), 3)                           # C bukan pilihan, terlalu panjang, bukan teks
        pw = build_pathway(self.cur, self.data, targets)
        self.assertEqual(pw["closure"], {A, B, C, D, P})
        self.assertEqual(pw["optional"], [])
        self.assertEqual(role_of(self.data, pw, P), "sasaran")
        self.assertEqual(role_of(self.data, pw, A), "prasyarat")
        self.assertEqual(role_of(self.data, pw, D), "fondasi")

    def test_build_pathway_mengabaikan_sasaran_bukan_pilihan(self):
        pw = build_pathway(self.cur, self.data, [C, E])
        self.assertEqual(pw["targets"], [])
        self.assertNotIn(E, pw["closure"])

    def test_batas_sasaran(self):
        electives = [f"PIL{i:03d}" for i in range(MAX_TARGETS + 3)]
        cur = build_curriculum(raw(*[course(c, f"Pilihan {c}", semester=None, state="Pilihan") for c in electives]))
        cat = catalogue_for(cur, field("x", *[entry(c, "pilihan") for c in electives]))
        targets, problems = clean_targets(cat["fields"]["x"], electives)
        self.assertEqual(len(targets), MAX_TARGETS)
        self.assertTrue(any(str(MAX_TARGETS) in p for p in problems))

    def test_prasyarat_di_luar_jalur_untuk_pilihan(self):
        cur, cat = sample_catalogue()
        web = cat["fields"]["web"]
        # Pilihan P di bidang web: prasyaratnya (BBB) tidak ada di penutupan web.
        cat2 = catalogue_for(cur, field("web", entry(A, "fondasi"), entry(F, "inti"), entry(P, "pilihan")))
        pw = build_pathway(cur, cat2["fields"]["web"])
        self.assertEqual(pw["outside"], {P: [B]})
        self.assertEqual(pw["closure"], {A, F})
        self.assertTrue(web)

    def test_syarat_tambahan_ikut_dilaporkan(self):
        cur = sample()
        cat = catalogue_for(cur, field("x", entry(S, "inti")))
        pw = build_pathway(cur, cat["fields"]["x"])
        self.assertEqual(pw["extra"], [{"code": S, "texts": ["10 SKS"], "minimum_credits": 10}])

    def test_siklus_tidak_membuang_sisi(self):
        cur = build_curriculum(raw(course("XXX101", "X", ["YYY101"]), course("YYY101", "Y", ["XXX101"], semester=2)))
        cat = catalogue_for(cur, field("x", entry("XXX101", "inti")))
        pw = build_pathway(cur, cat["fields"]["x"])
        self.assertIsNone(pw["order"])
        self.assertEqual(set(pw["cycle"]) >= {"XXX101", "YYY101"}, True)
        self.assertEqual(len(pw["edges"]), 2)
        depth = depth_columns(cur, pw)
        self.assertEqual(depth, {"XXX101": 0, "YYY101": 1})          # semester − 1 bila ada siklus

    def test_kolom_dan_tata_letak(self):
        pw = build_pathway(self.cur, self.data)
        self.assertEqual(depth_columns(self.cur, pw), {A: 0, D: 0, B: 1, C: 2, P: 2})
        lay = pathway_layout(self.cur, self.data, pw, node_w=100, node_h=40, gap_x=20, gap_y=10, pad=5)
        self.assertEqual(set(lay["nodes"]), {A, B, C, D, P})
        # Kolom 0: fondasi sebelum prasyarat pendukung (ROLE_ORDER).
        self.assertEqual((lay["nodes"][D]["row"], lay["nodes"][A]["row"]), (0, 1))
        self.assertEqual(lay["nodes"][C]["x"], 5 + 2 * 120)
        self.assertEqual(lay["width"], 5 * 2 + 3 * 120 - 20)
        for e in lay["edges"]:
            self.assertLess(lay["nodes"][e["from"]]["col"], lay["nodes"][e["to"]]["col"])
            self.assertTrue(e["d"].startswith("M"))
        self.assertEqual({(e["from"], e["to"]) for e in lay["edges"] if e["optional"]}, {(B, P)})

    def test_sks(self):
        self.assertEqual(credit_total(self.cur, [A, B, C]), (11, 0))
        data = raw(course(A, "A", credits=None), course(B, "B", credits=2))
        self.assertEqual(credit_total(build_curriculum(data), [A, B]), (2, 1))


# --------------------------------------------------------------------------- kemajuan, perbandingan
class UjiKemajuan(unittest.TestCase):
    def setUp(self):
        self.cur, self.cat = sample_catalogue()
        self.data = self.cat["fields"]["data"]

    def test_penyebut_eksplisit(self):
        pw = build_pathway(self.cur, self.data)
        statuses = {A: "passed", B: "in_progress", P: "passed"}
        prog = pathway_progress(self.cur, self.data, pw, statuses)
        groups = {g["key"]: g for g in prog["groups"]}
        self.assertEqual((groups["fondasi"]["total"], groups["fondasi"]["passed"], groups["fondasi"]["counts"]["unknown"]), (1, 0, 1))
        self.assertEqual(groups["sasaran"]["total"], 0)
        self.assertEqual((groups["prasyarat"]["passed"], groups["prasyarat"]["counts"]["in_progress"]), (1, 1))
        self.assertEqual((prog["total"], prog["passed"], prog["credits"], prog["passed_credits"]), (4, 1, 14, 4))
        self.assertEqual(prog["optional_passed"], [P])               # lulus, tetapi bukan penyebut
        self.assertEqual(prog["unknown"], 2)                         # C dan D: belum diketahui, bukan tidak lulus
        self.assertFalse(prog["empty"])

    def test_kosong_bila_tidak_ada_status(self):
        pw = build_pathway(self.cur, self.data)
        prog = pathway_progress(self.cur, self.data, pw, {A: "passed"})
        self.assertTrue(prog["empty"])                               # A bukan kurasi bidang ini
        self.assertEqual(prog["passed"], 1)


class UjiPerbandingan(unittest.TestCase):
    def test_kurasi_dan_jalur_dipisah(self):
        cur, cat = sample_catalogue()
        cmp_ = compare_fields(cur, cat["fields"]["data"], cat["fields"]["web"], statuses={A: "passed"})
        self.assertEqual(cmp_["curated"]["shared"]["codes"], [])
        self.assertEqual(cmp_["curated"]["only_a"]["codes"], [D, C, P])
        self.assertEqual(cmp_["curated"]["only_b"]["codes"], [A, F])
        self.assertEqual(cmp_["pathway"]["shared"]["codes"], [A])
        self.assertEqual((cmp_["pathway"]["shared"]["credits"], cmp_["pathway"]["shared"]["passed"]), (4, 1))
        self.assertEqual(cmp_["pathway"]["only_a"]["codes"], [D, B, C])
        self.assertEqual(cmp_["pathway"]["only_a"]["credits"], 10)
        self.assertEqual(cmp_["pathway"]["only_b"]["codes"], [F])
        self.assertEqual(cmp_["curated_union"], 5)

    def test_sasaran_hanya_berlaku_untuk_bidang_pertama(self):
        cur, cat = sample_catalogue()
        cmp_ = compare_fields(cur, cat["fields"]["data"], cat["fields"]["web"], [P])
        self.assertIn(P, cmp_["path_a"]["closure"])
        self.assertEqual(cmp_["path_b"]["targets"], [])


# --------------------------------------------------------------------------- analisis, simulasi
class UjiAnalisisBidang(unittest.TestCase):
    def test_dalam_jalur_berbeda_dari_global(self):
        cur, cat = sample_catalogue()
        data = cat["fields"]["data"]
        pw = build_pathway(cur, data)
        an = field_analysis(cur, data, pw, structural_analysis(cur)["metrics"])
        rows = {r["code"]: r for r in an["rows"]}
        # Di jalur {A,B,C,D}: A membuka B,C (2); B dan D membuka C (1); C tidak membuka apa pun.
        self.assertEqual({c: r["value"] for c, r in rows.items()}, {A: 2, B: 1, D: 1, C: 0})
        # Graf penuh: A membuka B,C,E,F,P (5); B membuka C,E,P (3); D membuka C,E (2).
        self.assertEqual((rows[A]["global"], rows[B]["global"], rows[D]["global"]), (5, 3, 2))
        self.assertEqual([r["code"] for r in an["rows"]], [A, D, B, C])     # seri diurutkan nama, bukan pengaruh
        self.assertEqual((rows[B]["rank"], rows[D]["rank"], rows[B]["tied"]), (2, 2, True))
        self.assertEqual(an["goal"], [C])
        self.assertFalse(an["goal_is_targets"])
        self.assertEqual(rows[A]["goal"], [C])
        self.assertEqual(an["max"], 2)
        an2 = field_analysis(cur, data, build_pathway(cur, data, [P]), structural_analysis(cur)["metrics"])
        self.assertEqual(an2["goal"], [P])
        self.assertTrue(an2["goal_is_targets"])

    def test_simulasi_beririsan_dengan_jalur(self):
        cur, cat = sample_catalogue()
        data = cat["fields"]["data"]
        pw = build_pathway(cur, data)
        statuses = {A: "passed", B: "passed"}
        before = copy.deepcopy(statuses)
        out = simulation_overlap(cur, statuses, {}, B, pw["shown"], simulate, make_override)
        self.assertEqual(statuses, before)                           # tidak ada yang ditulis
        self.assertIn(C, out["in_pathway"])
        self.assertNotIn(E, out["in_pathway"])                       # E terdampak tetapi di luar jalur
        self.assertTrue(set(out["in_pathway"]) <= pw["shown"])
        self.assertTrue(out["passed_kept"])
        self.assertGreaterEqual(out["total"], len(out["in_pathway"]))
        self.assertIsNone(simulation_overlap(cur, {}, {}, "TIDAK-ADA", pw["shown"], simulate, make_override))


# --------------------------------------------------------------------------- web
class UjiWebGalaksi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "roadmap.sqlite3"
        self.app = create_app()
        self.app.config.update(TESTING=True, ORBIT_ROADMAP_DB=self.db, ORBIT_DB=Path(self.tmp.name) / "akademik.db",
                               ORBIT_ROADMAP_DATA=Path(self.tmp.name) / "tidak-ada.json")
        self.client = self.app.test_client()

    def page(self, query="", client=None):
        return (client or self.client).get(f"/modul/roadmap/galaksi?kurikulum=demo&{query}")

    def data(self, query="", client=None):
        return (client or self.client).get(f"/modul/roadmap/galaksi/data?kurikulum=demo&{query}")

    def csrf(self, client):
        with client.session_transaction() as s:
            return s["csrf"]

    def rows(self):
        if not self.db.exists():
            return []
        with closing(sqlite3.connect(self.db)) as con:
            return sorted(con.execute("SELECT * FROM roadmap_progress").fetchall())

    def test_halaman_dan_tampilan(self):
        for query in ["", "bidang=contoh-pemrograman", "bidang=contoh-pemrograman&matkul=DEMO301",
                      "bidang=contoh-pemrograman&tampilan=jalur&matkul=DEMO201",
                      "bidang=contoh-pemrograman&tampilan=banding",
                      "bidang=contoh-pemrograman&tampilan=banding&banding=contoh-analitik",
                      "bidang=contoh-pemrograman&sasaran=DEMO901&sasaran=DEMO902"]:
            r = self.page(query)
            self.assertEqual(r.status_code, 200, query)
            self.assertEqual(r.headers["Cache-Control"], "no-store")
            self.assertIn('id="gx-data"', r.get_data(as_text=True))

    def test_demo_tidak_menampilkan_kode_asli(self):
        html = self.page("bidang=contoh-analitik&tampilan=jalur").get_data(as_text=True)
        self.assertIn("data sintetis", html)
        self.assertFalse(re.search(r"\bCS[A-Z]{2}\d{6}\b", html))
        payload = self.data("bidang=contoh-analitik").get_json()
        self.assertTrue(all(code.startswith("DEMO") for code in payload["scene"]["courses"]))

    def test_endpoint_data_dan_validasi(self):
        r = self.data("bidang=contoh-pemrograman&matkul=DEMO301&sasaran=DEMO901")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        body = r.get_json()
        scene = body["scene"]
        self.assertEqual((scene["active"]["field"], scene["selected"], scene["active"]["targets"]),
                         ("contoh-pemrograman", "DEMO301", ["DEMO901"]))
        # Jarak 1 dulu (urut nama: "Matematika Contoh 1" < "Pemrograman Contoh 2"), lalu jarak 2.
        self.assertEqual(scene["focus"]["prereqs"], ["DEMO102", "DEMO201", "DEMO101"])
        for key in ("panel", "stage", "crumbs", "views"):
            self.assertIn(key, body["html"])
        query = parse_qs(urlsplit(body["url"]).query)
        self.assertEqual(query, {"kurikulum": ["demo"], "bidang": ["contoh-pemrograman"], "sasaran": ["DEMO901"],
                                 "matkul": ["DEMO301"]})
        for bad in ["bidang=tidak-ada", "bidang=contoh-pemrograman&matkul=DEMO302",
                    "bidang=contoh-pemrograman&matkul=ZZZ", "bidang=contoh-pemrograman&tampilan=aneh",
                    "bidang=contoh-pemrograman&sasaran=DEMO301", "bidang=contoh-pemrograman&banding=contoh-pemrograman"]:
            r = self.data(bad)
            self.assertEqual(r.status_code, 422, bad)
            self.assertIn("error", r.get_json())

    def test_halaman_menangani_nilai_salah_dengan_anggun(self):
        r = self.page("bidang=tidak-ada&matkul=DEMO301")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Bidang tidak dikenal", r.get_data(as_text=True))

    def test_halaman_hanya_membaca(self):
        self.page("bidang=contoh-pemrograman&matkul=DEMO301&sasaran=DEMO901")
        self.data("bidang=contoh-pemrograman&matkul=DEMO301")
        self.assertEqual(self.rows(), [])

    def test_tambah_rencana_kembali_ke_galaksi(self):
        self.page("bidang=contoh-pemrograman&matkul=DEMO901")
        token = self.csrf(self.client)
        r = self.client.post("/modul/roadmap/rencana", data={
            "csrf": token, "kurikulum": "demo", "aksi": "tambah", "code": "DEMO901", "semester": "5",
            "asal": "galaksi", "bidang": "contoh-pemrograman", "sasaran": ["DEMO901", "BUKAN"]})
        self.assertEqual(r.status_code, 303)
        target = urlsplit(r.headers["Location"])
        self.assertEqual(target.path, "/modul/roadmap/galaksi")
        self.assertEqual(parse_qs(target.query), {"kurikulum": ["demo"], "bidang": ["contoh-pemrograman"],
                                                  "sasaran": ["DEMO901"], "matkul": ["DEMO901"]})
        (row,) = self.rows()
        self.assertEqual(json.loads(row[3]), {"DEMO901": {"semester": 5, "prior": "unknown"}})
        # Bidang palsu di formulir: kembali ke peta galaksi, bukan ke URL sembarang.
        r = self.client.post("/modul/roadmap/rencana", data={
            "csrf": token, "kurikulum": "demo", "aksi": "hapus", "code": "DEMO901", "asal": "galaksi",
            "bidang": "https://contoh.invalid"})
        self.assertEqual(urlsplit(r.headers["Location"]).path, "/modul/roadmap/galaksi")
        self.assertNotIn("contoh.invalid", r.headers["Location"])

    def test_rencana_tanpa_csrf_ditolak(self):
        self.page()
        r = self.client.post("/modul/roadmap/rencana", data={"kurikulum": "demo", "aksi": "tambah", "code": "DEMO901",
                                                              "semester": "5", "asal": "galaksi"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.rows(), [])

    def test_kembali_dari_simulasi(self):
        r = self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=simulasi&andai=DEMO301.tidak-lulus&matkul=DEMO301"
                            "&asal=galaksi-jalur&bidang=contoh-pemrograman&sasaran=DEMO901")
        html = r.get_data(as_text=True)
        payload = json.loads(re.search(r'<script type="application/json" id="rm-data">(.*?)</script>', html, re.S).group(1))
        back = urlsplit(payload["galaxyReturn"])
        self.assertEqual(back.path, "/modul/roadmap/galaksi")
        self.assertEqual(parse_qs(back.query), {"kurikulum": ["demo"], "bidang": ["contoh-pemrograman"],
                                                "tampilan": ["jalur"], "sasaran": ["DEMO901"], "matkul": ["DEMO301"]})
        self.assertIn('data-rm-simexit title="Buang skenario dan kembali ke Galaksi Karier"', html)
        # Tanpa asal: tidak ada jalan kembali ke galaksi.
        html = self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=simulasi").get_data(as_text=True)
        payload = json.loads(re.search(r'id="rm-data">(.*?)</script>', html, re.S).group(1))
        self.assertIsNone(payload["galaxyReturn"])

    def test_tautan_simulasi_dari_inspektur(self):
        html = self.page("bidang=contoh-pemrograman&matkul=DEMO301").get_data(as_text=True)
        link = re.search(r'href="([^"]*tampilan=simulasi[^"]*)"', html).group(1).replace("&amp;", "&")
        query = parse_qs(urlsplit(link).query)
        self.assertEqual(query["andai"], ["DEMO301.tidak-lulus"])
        self.assertEqual((query["asal"], query["bidang"]), (["galaksi"], ["contoh-pemrograman"]))

    def test_detail_roadmap_menampilkan_bidang_terkait(self):
        html = self.client.get("/modul/roadmap/matkul/DEMO301?kurikulum=demo").get_data(as_text=True)
        self.assertIn("Bidang terkait", html)
        self.assertIn("bidang=contoh-pemrograman", html)
        self.assertIn("bidang=contoh-analitik", html)
        html = self.client.get("/modul/roadmap/matkul/DEMO103?kurikulum=demo").get_data(as_text=True)
        self.assertNotIn("Bidang terkait", html)

    def test_isolasi_pengguna(self):
        other = self.app.test_client()
        self.page("bidang=contoh-pemrograman", client=other)
        token = self.csrf(other)
        other.post("/modul/roadmap/status", json={"kurikulum": "demo", "code": "DEMO101", "status": "passed"},
                   headers={"X-CSRF-Token": token})
        mine = self.data("bidang=contoh-pemrograman").get_json()
        theirs = self.data("bidang=contoh-pemrograman", client=other).get_json()
        self.assertEqual(mine["scene"]["courses"]["DEMO101"]["status"], "unknown")
        self.assertEqual(theirs["scene"]["courses"]["DEMO101"]["status"], "passed")

    def test_tanpa_dataset_asli(self):
        r = self.client.get("/modul/roadmap/galaksi")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('id="gx-data"', r.get_data(as_text=True))
        self.assertEqual(self.client.get("/modul/roadmap/galaksi/data").status_code, 404)

    def test_tautan_masuk_dari_roadmap(self):
        html = self.client.get("/modul/roadmap/?kurikulum=demo").get_data(as_text=True)
        self.assertIn('class="rm-galaxy-link" href="/modul/roadmap/galaksi?kurikulum=demo"', html)
        self.assertEqual(html.count('class="rm-modes__tab"'), 5)       # tidak ada tab keenam


# --------------------------------------------------------------------------- distribusi katalog
class UjiDistribusiKatalog(unittest.TestCase):
    """Salinan baru dan pemasangan lokal. Kurikulum demo disalin sebagai "dataset terpasang" (mode
    bukan-demo) agar uji ini tidak butuh data terbatas dan tetap berjalan di salinan baru atau CI."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.dataset = base / "curriculum.json"
        shutil.copyfile(DEMO_CURRICULUM, self.dataset)
        self.catalogue = base / "specializations.json"
        self.app = create_app()
        self.app.config.update(TESTING=True, ORBIT_ROADMAP_DB=base / "roadmap.sqlite3", ORBIT_DB=base / "akademik.db",
                               ORBIT_ROADMAP_DATA=self.dataset, ORBIT_ROADMAP_SPECIALIZATIONS=self.catalogue)
        self.client = self.app.test_client()

    def galaxy(self, query=""):
        return self.client.get(f"/modul/roadmap/galaksi?{query}")

    def test_lokasi_bawaan_di_instance(self):
        from modul_roadmap import DEMO_SPECIALIZATIONS_PATH, catalogue_path
        app = create_app()
        with app.test_request_context():
            self.assertEqual(catalogue_path(False), Path(app.instance_path) / "roadmap" / "specializations.json")
            self.assertEqual(catalogue_path(True), DEMO_SPECIALIZATIONS_PATH)
        self.assertEqual(DEMO_SPECIALIZATIONS_PATH, ROOT / "data" / "roadmap" / "demo_specializations.json")
        self.assertFalse((ROOT / "data" / "roadmap" / "specializations.json").exists())   # katalog asli bukan di data/

    def test_kurikulum_tanpa_katalog(self):
        r = self.galaxy()
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        self.assertIn("Katalog bidang belum dipasang", html)
        self.assertIn("roadmap_import.py --katalog", html)
        self.assertNotIn('role="alert"', html)                 # belum dipasang bukan galat
        self.assertNotIn('id="gx-data"', html)                 # tidak ada kanvas kosong
        self.assertNotIn('class="gx-field"', html)             # tidak ada bidang tebakan
        self.assertNotIn(self.tmp.name, html)
        self.assertIn('href="/modul/roadmap/galaksi?kurikulum=demo"', html)
        for query in ("bidang=contoh-pemrograman", "bidang=x&tampilan=jalur&matkul=DEMO301&sasaran=DEMO901"):
            self.assertIn("Katalog bidang belum dipasang", self.galaxy(query).get_data(as_text=True), query)
        r = self.client.get("/modul/roadmap/galaksi/data?bidang=contoh-pemrograman")
        self.assertEqual(r.status_code, 404)
        self.assertIn("belum dipasang", r.get_json()["error"])
        # Bagian Roadmap lain tetap bekerja, tanpa "Bidang terkait" buatan.
        for mode in ("peta", "simulasi", "analisis"):
            self.assertEqual(self.client.get(f"/modul/roadmap/?tampilan={mode}").status_code, 200, mode)
        self.assertIn('class="rm-galaxy-link"', self.client.get("/modul/roadmap/").get_data(as_text=True))
        self.assertNotIn("Bidang terkait", self.client.get("/modul/roadmap/matkul/DEMO301").get_data(as_text=True))
        # Kembali dari Simulasi ke Galaksi tetap aman.
        r = self.client.get("/modul/roadmap/?tampilan=simulasi&andai=DEMO301.tidak-lulus&asal=galaksi&bidang=x")
        self.assertEqual(r.status_code, 200)
        # Demo tetap utuh.
        self.assertIn('id="gx-data"', self.galaxy("kurikulum=demo").get_data(as_text=True))

    def test_katalog_rusak_atau_program_lain(self):
        self.catalogue.write_text("{rusak", encoding="utf-8")
        html = self.galaxy().get_data(as_text=True)
        self.assertIn('role="alert"', html)
        self.assertIn("bukan JSON", html)
        self.assertNotIn(self.tmp.name, html)
        self.assertNotIn('id="gx-data"', html)
        raw = json.loads(DEMO_CATALOGUE.read_text(encoding="utf-8"))
        raw["program"] = "LAIN"
        self.catalogue.write_text(json.dumps(raw), encoding="utf-8")
        html = self.galaxy().get_data(as_text=True)
        self.assertIn("Katalog untuk program LAIN, bukan DEMO.", html)
        self.assertNotIn('id="gx-data"', html)
        self.assertEqual(self.client.get("/modul/roadmap/galaksi/data").status_code, 404)

    def test_katalog_terpasang(self):
        shutil.copyfile(DEMO_CATALOGUE, self.catalogue)
        html = self.galaxy("bidang=contoh-pemrograman").get_data(as_text=True)
        self.assertIn('id="gx-data"', html)
        self.assertNotIn("Katalog bidang belum dipasang", html)
        self.assertEqual(self.client.get("/modul/roadmap/galaksi/data?bidang=contoh-pemrograman").status_code, 200)
        self.assertIn("Bidang terkait", self.client.get("/modul/roadmap/matkul/DEMO301").get_data(as_text=True))


class UjiImporKatalog(unittest.TestCase):
    """``roadmap_import.py --katalog``: validasi seperti aplikasi, tolak bila ada catatan, tulis atomik."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.target = self.base / "instance" / "specializations.json"

    def run_import(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = roadmap_import.main([str(a) for a in args])
        return code, out.getvalue(), err.getvalue()

    def test_pasang_katalog_valid(self):
        code, out, _ = self.run_import("--katalog", DEMO_CATALOGUE, "--kurikulum", DEMO_CURRICULUM,
                                       "--tujuan-katalog", self.target)
        self.assertEqual(code, 0)
        self.assertIn("3 bidang", out)
        self.assertEqual(self.target.read_bytes(), DEMO_CATALOGUE.read_bytes())
        record = json.loads((self.target.parent / "specializations-import.json").read_text(encoding="utf-8"))
        self.assertEqual(len(record["sha256"]), 64)
        self.assertEqual(len(record["curriculum_sha256"]), 64)
        self.assertEqual(record["fields"], 3)

    def test_periksa_tidak_menulis(self):
        code, _, _ = self.run_import("--katalog", DEMO_CATALOGUE, "--kurikulum", DEMO_CURRICULUM,
                                     "--tujuan-katalog", self.target, "--periksa")
        self.assertEqual(code, 0)
        self.assertFalse(self.target.parent.exists())

    def test_katalog_bermasalah_ditolak(self):
        raw = json.loads(DEMO_CATALOGUE.read_text(encoding="utf-8"))
        raw["bidang"][0]["matkul"][0]["kode"] = "XXX999"
        bad = self.base / "buruk.json"
        bad.write_text(json.dumps(raw), encoding="utf-8")
        code, out, err = self.run_import("--katalog", bad, "--kurikulum", DEMO_CURRICULUM, "--tujuan-katalog", self.target)
        self.assertEqual(code, 1)
        self.assertIn("XXX999", out)
        self.assertIn("ditolak", err)
        self.assertFalse(self.target.exists())
        # Dataset + katalog bersama: katalog gagal → dataset juga tidak dipasang.
        dataset_target = self.base / "instance" / "curriculum.json"
        code, _, err = self.run_import(DEMO_CURRICULUM, "--tujuan", dataset_target, "--katalog", bad,
                                       "--tujuan-katalog", self.target)
        self.assertEqual(code, 1)
        self.assertIn("Dataset juga tidak dipasang", err)
        self.assertFalse(dataset_target.exists() or self.target.exists())

    def test_katalog_untuk_program_lain_ditolak(self):
        code, out, _ = self.run_import("--katalog", DEMO_CATALOGUE, "--kurikulum", self.sample_dataset(),
                                       "--tujuan-katalog", self.target)
        self.assertEqual(code, 1)
        self.assertIn("Katalog untuk program DEMO", out)
        self.assertFalse(self.target.exists())

    def sample_dataset(self):
        path = self.base / "uji.json"
        path.write_text(json.dumps(raw(course("AAA101", "Algoritma Dasar", semester=1))), encoding="utf-8")
        return path

    def test_tanpa_kurikulum_atau_argumen(self):
        code, _, err = self.run_import("--katalog", DEMO_CATALOGUE, "--tujuan", self.base / "tidak-ada.json",
                                       "--tujuan-katalog", self.target)
        self.assertEqual(code, 1)
        self.assertIn("Impor dataset dulu", err)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            roadmap_import.main([])

    def test_dataset_dan_katalog_bersama(self):
        dataset_target = self.base / "instance" / "curriculum.json"
        code, _, _ = self.run_import(DEMO_CURRICULUM, "--tujuan", dataset_target, "--katalog", DEMO_CATALOGUE,
                                     "--tujuan-katalog", self.target)
        self.assertEqual(code, 0)
        self.assertEqual(dataset_target.read_bytes(), DEMO_CURRICULUM.read_bytes())
        self.assertEqual(self.target.read_bytes(), DEMO_CATALOGUE.read_bytes())


@unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "Bukan salinan Git.")
class UjiBatasDistribusi(unittest.TestCase):
    """Kurikulum dan katalog keempat prodi ikut Git (keputusan tim saat finalisasi) agar ``git clone`` +
    ``python app.py`` langsung bekerja. Data pribadi, basis data, dan rahasia tidak pernah ikut."""

    PROGRAMS = ("AI", "CS", "CS_KKI", "IS")
    DISTRIBUTED = tuple(f"instance/roadmap/programs/{p}.json" for p in PROGRAMS) + (
        "instance/roadmap/programs/SUMBER_README.md", "instance/roadmap/programs/validation_report.md",
        "instance/roadmap/specializations.json",                       # katalog IK (lokasi lama, dipakai catalogue_path)
        "instance/roadmap/specializations/AI.json", "instance/roadmap/specializations/CS_KKI.json",
        "instance/roadmap/specializations/IS.json")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)

    def ignored(self, path):
        return self.git("check-ignore", "-q", "--no-index", path).returncode == 0

    def test_kurikulum_dan_katalog_keempat_prodi_terdistribusi(self):
        for path in self.DISTRIBUTED:
            self.assertFalse(self.ignored(path), path)
            self.assertTrue((ROOT / path).is_file(), f"{path} tidak ada di salinan ini")
        for path in ("data/roadmap/demo_specializations.json", "data/roadmap/demo_curriculum.json",
                     "data/roadmap/aliases.json"):
            self.assertFalse(self.ignored(path), path)

    def test_data_pribadi_dan_rahasia_diabaikan(self):
        for path in ("instance/akademik.sqlite3", "instance/roadmap.sqlite3", "instance/orbit_focus.sqlite3",
                     "instance/orbit_hub.sqlite3", "instance/roadmap.sqlite3-journal", "instance/roadmap.sqlite3-wal",
                     "instance/lain.db", "instance/cadangan/apa-saja.json", "instance/sesi.json",
                     "instance/roadmap/import.json", "instance/roadmap/specializations-import.json",
                     "instance/roadmap/specializations/IS.import.json", "instance/roadmap/programs/catatan.txt",
                     "instance/roadmap/curriculum.json",                 # duplikat lama; tidak dibutuhkan
                     "data/roadmap/specializations.json", "csui_curriculum_complete.json",
                     ".env", ".env.local", ".venv/pyvenv.cfg", ".venv-1/pyvenv.cfg", "__pycache__/app.cpython-313.pyc",
                     "akademik.sqlite3", "csl"):
            self.assertTrue(self.ignored(path), path)

    def test_isi_instance_yang_tercatat_hanya_daftar_izin(self):
        tracked = self.git("ls-files").stdout.splitlines()
        if not tracked:
            self.skipTest("git ls-files kosong")
        in_instance = {path for path in tracked if path.startswith("instance/")}
        self.assertLessEqual(in_instance, set(self.DISTRIBUTED), in_instance - set(self.DISTRIBUTED))
        risky = [p for p in tracked if p.endswith((".sqlite3", ".db", ".har")) or p.startswith((".env", ".venv"))
                 or "__pycache__" in p or p == "csl"]
        self.assertEqual(risky, [])

    def test_dataset_tidak_memuat_identitas_pengguna(self):
        owner = re.compile(r"(scele|tamu)/[0-9a-f]{4,}")
        for path in self.DISTRIBUTED:
            file = ROOT / path
            if file.is_file():
                self.assertIsNone(owner.search(file.read_text(encoding="utf-8")), path)


# --------------------------------------------------------------------------- frontend (Node)
@unittest.skipUnless(shutil.which("node"), "Node.js tidak tersedia; uji frontend dilewati.")
class UjiFrontendGalaksi(unittest.TestCase):
    """Menjalankan modul JS asli di Node: geometri murni dan siklus hidup galaxy.js (DOM palsu)."""

    def run_node(self, *args):
        return subprocess.run([shutil.which("node"), *map(str, args)], capture_output=True, text=True, timeout=120,
                              cwd=ROOT)

    def test_geometri(self):
        run = self.run_node(ROOT / "tests" / "js" / "galaxy_math.mjs")
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        self.assertIn("OK", run.stdout)

    def test_boot_dan_siklus_hidup(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app()
            app.config.update(TESTING=True, ORBIT_ROADMAP_DB=Path(tmp) / "r.db", ORBIT_DB=Path(tmp) / "a.db",
                              ORBIT_ROADMAP_DATA=Path(tmp) / "tidak-ada.json")
            client = app.test_client()
            html = client.get("/modul/roadmap/galaksi?kurikulum=demo").get_data(as_text=True)
            payload = json.loads(re.search(r'id="gx-data">(.*?)</script>', html, re.S).group(1))
            # Jelajahi semua tautan Galaksi dari halaman demo (sampai 3 tingkat) agar fetch palsu bisa menjawab.
            responses, frontier = {}, ["?kurikulum=demo"]
            for _ in range(3):
                found = []
                for search in frontier:
                    if search in responses:
                        continue
                    r = client.get("/modul/roadmap/galaksi/data" + search)
                    responses[search] = {"status": r.status_code, "body": r.get_json()}
                    if r.status_code == 200:
                        text = " ".join(r.get_json()["html"].values())
                        found += [m.replace("&amp;", "&") for m in re.findall(r'href="/modul/roadmap/galaksi(\?[^"#]*)', text)]
                frontier = found
            first = responses["?kurikulum=demo"]["body"]["html"]
            bundle = Path(tmp) / "bundle.json"
            bundle.write_text(json.dumps({"page": {"payload": payload, **first}, "responses": responses}), encoding="utf-8")
            run = self.run_node(ROOT / "tests" / "js" / "galaxy_boot_smoke.mjs", bundle)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            self.assertIn("OK galaxy", run.stdout)


if __name__ == "__main__":
    unittest.main()
