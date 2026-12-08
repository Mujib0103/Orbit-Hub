"""Uji Orbit Simulation Lab (v2.1): skenario andaikan, dampak, perbandingan, rute, dan keamanan.

Mesin diuji dengan kurikulum sintetis kecil yang sama dengan tests/test_roadmap.py.
Tidak ada uji yang menulis ke data asli; uji web memakai basis data sementara.
"""
import copy
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from app import create_app
from roadmap_engine import CourseGraph, build_curriculum, clean_plan, load_curriculum
from roadmap_simulation import (
    COMPLETE, MAX_INPUTS, NOT_PASSED, POSTPONE, TONE_LABELS, Override, apply_scenario, baseline_fingerprint,
    make_override, parse_scenario, replace_override, simulate, suggestions,
)
from tests.test_roadmap import ALIASES, course, raw, real_dataset, sample

A, B, C, D, E, F, P, S = "AAA101", "BBB201", "CCC301", "DDD101", "EEE401", "FFF201", "PPP001", "SSS401"


def run(cur, statuses=None, plan=None, *tokens):
    statuses = statuses or {}
    plan = clean_plan(plan or {}, cur)
    overrides, problems, _ = parse_scenario(list(tokens), cur)
    assert not problems, problems
    return simulate(cur, statuses, plan, overrides)


class UjiSkenario(unittest.TestCase):
    """Lapisan 3: masukan skenario dibaca ketat dan dapat ditebak."""

    def setUp(self):
        self.cur = sample()

    def test_token_sah_dan_urutan_dipertahankan(self):
        overrides, problems, notes = parse_scenario([f"{B}.tidak-lulus", f"{A}.tunda-3", f"{D}.lulus"], self.cur)
        self.assertEqual((problems, notes), ([], []))
        self.assertEqual([(o.code, o.kind, o.semester) for o in overrides],
                         [(B, NOT_PASSED, None), (A, POSTPONE, 3), (D, COMPLETE, None)])
        self.assertEqual([o.token for o in overrides], [f"{B}.tidak-lulus", f"{A}.tunda-3", f"{D}.lulus"])

    def test_masukan_tidak_sah_dibuang_dengan_alasan(self):
        tokens = ["XXX999.lulus", f"{A}.gagal", f"{A}.tunda-0", f"{A}.tunda-15", "<script>", f"{A}.lulus" + "x" * 40, 7]
        overrides, problems, _ = parse_scenario(tokens, self.cur)
        self.assertEqual((overrides, len(problems)), ([], 1))              # bukan daftar teks → ditolak utuh
        overrides, problems, _ = parse_scenario(tokens[:-1], self.cur)
        self.assertEqual(overrides, [])
        self.assertEqual(len(problems), 6)
        self.assertTrue(any("XXX999" in p for p in problems))
        self.assertTrue(any("1–14" in p for p in problems))
        self.assertEqual(parse_scenario(None, self.cur), ([], [], []))
        self.assertEqual(parse_scenario("AAA101.lulus", self.cur)[1], ["Skenario harus berupa daftar teks."])

    def test_ganda_diganti_yang_terakhir_di_posisi_pertama(self):
        overrides, problems, notes = parse_scenario([f"{A}.tidak-lulus", f"{D}.lulus", f"{A}.tunda-4"], self.cur)
        self.assertEqual(problems, [])
        self.assertEqual([o.token for o in overrides], [f"{A}.tunda-4", f"{D}.lulus"])
        self.assertEqual(len(notes), 1)
        self.assertIn("diganti", notes[0])
        _, _, notes = parse_scenario([f"{A}.lulus", f"{A}.lulus"], self.cur)
        self.assertEqual(notes, [])                                        # ulangan identik tidak perlu catatan

    def test_batas_jumlah_masukan(self):
        codes = sorted(self.cur.courses)
        tokens = [f"{codes[i % len(codes)]}.lulus" for i in range(MAX_INPUTS + 3)]
        _, problems, _ = parse_scenario(tokens, self.cur)
        self.assertTrue(any(f"dibatasi {MAX_INPUTS}" in p for p in problems))

    def test_make_dan_replace_override(self):
        self.assertEqual(make_override(self.cur, A, "tunda", "x")[1], "Pilih semester tujuan penundaan.")
        self.assertEqual(make_override(self.cur, A, "hapus")[1], "Jenis andaian tidak dikenal.")
        self.assertEqual(make_override(self.cur, "NOPE", "lulus")[1], "Pilih mata kuliah dari daftar.")
        first = [Override(A, NOT_PASSED), Override(D, COMPLETE)]
        replaced = replace_override(first, Override(A, COMPLETE))
        self.assertEqual([o.token for o in replaced], [f"{A}.lulus", f"{D}.lulus"])
        self.assertEqual([o.token for o in first], [f"{A}.tidak-lulus", f"{D}.lulus"])   # daftar asli tidak berubah
        self.assertEqual(replace_override(first, Override(B, POSTPONE, 4))[-1].token, f"{B}.tunda-4")

    def test_sidik_dasar_berubah_bila_data_asli_berubah(self):
        one = baseline_fingerprint({A: "passed"}, {})
        self.assertEqual(one, baseline_fingerprint({A: "passed"}, {}))
        self.assertNotEqual(one, baseline_fingerprint({A: "in_progress"}, {}))
        self.assertNotEqual(one, baseline_fingerprint({A: "passed"}, {B: {"semester": 2, "prior": "unknown"}}))


class UjiDampak(unittest.TestCase):
    """Lapisan 4: dampak dihitung di Python, satu kali per mata kuliah, dengan alasan."""

    def setUp(self):
        self.cur = sample()

    def test_tidak_lulus_langsung_dan_tidak_langsung(self):
        result = run(self.cur, {A: "in_progress"}, None, f"{A}.tidak-lulus")
        impacts = result["impacts"]
        self.assertEqual(impacts[A]["tone"], "scenario")
        self.assertEqual({c for c, i in impacts.items() if i["relation"] == "direct"}, {B, F})
        self.assertEqual({c for c, i in impacts.items() if i["relation"] == "indirect"}, {C, E, P})
        self.assertNotIn(D, impacts)                                       # prasyarat lain C tidak ikut
        self.assertEqual(impacts[E]["distance"], 3)
        self.assertEqual(impacts[E]["path"], [A, B, C, E])
        self.assertEqual(impacts[B]["tone"], "related")                    # in_progress → tetap belum terpenuhi
        self.assertIn("Berpotensi terdampak", impacts[E]["reason"])
        s = result["summary"]
        self.assertEqual((s["direct"], s["indirect_only"], s["related_total"], s["inputs"], s["effective"]), (2, 3, 5, 1, 1))
        self.assertEqual(result["groups"]["direct"], [B, F] if self.cur.courses[B]["name"] < self.cur.courses[F]["name"] else [F, B])

    def test_tidak_lulus_dari_status_belum_diketahui_menjadi_belum_terpenuhi(self):
        impacts = run(self.cur, {}, None, f"{A}.tidak-lulus")["impacts"]
        self.assertEqual(impacts[B]["tone"], "unmet")                      # insufficient → listed_unmet
        self.assertEqual(impacts[B]["tone_label"], "Prasyarat yang diketahui belum terpenuhi")
        self.assertEqual(impacts[B]["requirement"]["direction"], "worse")
        self.assertEqual(impacts[C]["tone"], "related")                    # C sudah tidak terpenuhi karena B

    def test_mata_kuliah_lulus_tidak_dibatalkan_dan_tidak_diteruskan(self):
        statuses = {A: "passed", B: "passed"}
        result = run(self.cur, statuses, None, f"{A}.tidak-lulus")
        impacts = result["impacts"]
        self.assertEqual(impacts[B]["tone"], "kept")
        self.assertEqual(impacts[B]["tone_label"], TONE_LABELS["kept"])
        self.assertEqual(impacts[F]["tone"], "unmet")
        self.assertEqual(impacts[F]["requirement"]["newly_unmet"], [A])
        for blocked in (C, E, P):
            self.assertNotIn(blocked, impacts)                             # jalur hanya lewat B yang sudah lulus
            self.assertIn(blocked, result["blocked"])
        self.assertIn("catatanmu menandainya lulus", impacts[A]["scenario"]["note"].lower())
        self.assertEqual(result["summary"]["kept"], 1)
        self.assertEqual(result["summary"]["blocked"], 3)
        edges = {(s, t) for s, t, *_ in result["graph"]["edges"]}
        self.assertIn((A, B), edges)
        self.assertNotIn((B, C), edges)

    def test_andaikan_lulus_memenuhi_prasyarat_dan_sisi_positif(self):
        result = run(self.cur, {D: "passed"}, None, f"{B}.lulus")
        impacts = result["impacts"]
        self.assertEqual(impacts[C]["tone"], "satisfied")
        self.assertEqual(impacts[C]["requirement"]["newly_met"], [B])
        self.assertEqual(impacts[C]["requirement"]["after"], "listed_met")
        self.assertNotIn("masih ada syarat lain", impacts[C]["brief"])
        self.assertTrue(all(tone == "pos" for *_, tone, _ in result["graph"]["edges"]))
        self.assertEqual(result["graph"]["nodes"][B]["tag"], "Andai lulus")
        self.assertIn("bukan jaminan", impacts[C]["reason"])

    def test_banyak_prasyarat_sebagian_tetap_perlu_diperiksa(self):
        impacts = run(self.cur, {}, None, f"{B}.lulus")["impacts"]          # D belum diketahui
        self.assertEqual(impacts[C]["requirement"]["newly_met"], [B])
        self.assertEqual(impacts[C]["requirement"]["after"], "insufficient")
        self.assertEqual(impacts[C]["requirement"]["unknown"], [D])
        self.assertIn("masih ada syarat lain", impacts[C]["brief"])

    def test_tunda_memicu_tinjauan_rencana_tanpa_mengurangi_sks(self):
        plan = {A: {"semester": 1}, B: {"semester": 2}}
        result = run(self.cur, {}, plan, f"{A}.tunda-3")
        impacts = result["impacts"]
        self.assertEqual(impacts[B]["tone"], "conflict")
        self.assertTrue(impacts[B]["plan"]["review"])
        self.assertEqual(impacts[B]["tone_label"], "Rencana perlu ditinjau")
        self.assertIn("tidak menjadwalkan ulang", impacts[B]["reason"])
        self.assertEqual(result["groups"]["review"], [B])
        self.assertEqual((result["summary"]["plan_review"], result["summary"]["plan_review_credits"]), (1, 4))
        rows = {r["label"]: r for r in result["comparison"]}
        self.assertEqual((rows["SKS dalam rencana"]["before"], rows["SKS dalam rencana"]["after"]), (8, 8))
        self.assertEqual(rows["SKS dalam rencana"]["delta"], 0)            # tidak ada SKS yang dikurangi otomatis
        self.assertEqual((rows["SKS rencana semester 1"]["before"], rows["SKS rencana semester 1"]["after"]), (4, 0))
        self.assertEqual(rows["SKS rencana semester 3"]["after"], 4)
        self.assertGreater(rows["Catatan rencana yang perlu dicek"]["delta"], 0)
        self.assertEqual(result["graph"]["nodes"][A]["tag"], "Tunda → S3")

    def test_tunda_yang_tidak_berlaku_dicatat_tanpa_efek(self):
        plan = clean_plan({A: {"semester": 3}}, self.cur)
        cases = [({}, {}, f"{A}.tunda-4", "Belum ada di rencanamu"),
                 ({A: "passed"}, plan, f"{A}.tunda-4", "Sudah lulus"),
                 ({}, plan, f"{A}.tunda-2", "bukan penundaan"),
                 ({A: "passed"}, {}, f"{A}.lulus", "sudah menandainya lulus")]
        for statuses, current, token, phrase in cases:
            overrides, _, _ = parse_scenario([token], self.cur)
            result = simulate(self.cur, statuses, current, overrides)
            item = result["impacts"][A]
            self.assertFalse(item["scenario"]["effective"], token)
            self.assertIn(phrase, item["reason"], token)
            self.assertTrue(result["graph"]["nodes"][A]["inert"], token)
            self.assertEqual(result["summary"]["effective"], 0, token)
            self.assertEqual(result["summary"]["related_total"], 0, token)

    def test_tunda_yang_sedang_diambil_menjadi_direncanakan(self):
        plan = clean_plan({A: {"semester": 1}}, self.cur)
        overrides, _, _ = parse_scenario([f"{A}.tunda-2"], self.cur)
        hyp_statuses, hyp_plan, effects = apply_scenario(self.cur, {A: "in_progress"}, plan, overrides)
        self.assertEqual(hyp_statuses[A], "planned")
        self.assertEqual(hyp_plan[A]["semester"], 2)
        self.assertEqual((effects[0]["planned"], effects[0]["planned_after"]), (1, 2))

    def test_gabungan_tidak_menghitung_ganda(self):
        result = run(self.cur, {}, None, f"{A}.tidak-lulus", f"{D}.tidak-lulus")
        impacts = result["impacts"]
        self.assertEqual(impacts[C]["sources"], [{"code": D, "distance": 1, "label": "Andaikan tidak lulus"},
                                                 {"code": A, "distance": 2, "label": "Andaikan tidak lulus"}])
        self.assertEqual((impacts[C]["relation"], impacts[C]["via"]), ("direct", D))
        codes = [code for group in result["groups"].values() for code in group]
        self.assertEqual(len(codes), len(set(codes)))                     # satu kelompok per mata kuliah
        self.assertEqual(result["summary"]["related_total"], len([c for c in impacts if c not in (A, D)]))

    def test_gabungan_bertentangan_dan_masukan_di_hilir_masukan_lain(self):
        result = run(self.cur, {}, None, f"{A}.lulus", f"{B}.tidak-lulus")
        impacts = result["impacts"]
        self.assertEqual((impacts[A]["tone"], impacts[B]["tone"]), ("scenario", "scenario"))
        self.assertEqual(impacts[F]["tone"], "satisfied")
        edge_tone = {(s, t): tone for s, t, tone, _ in result["graph"]["edges"]}
        self.assertEqual(edge_tone[(A, F)], "pos")
        self.assertEqual(edge_tone[(B, C)], "neg")
        self.assertEqual(result["summary"]["inputs"], 2)

    def test_syarat_sks_minimum_ikut_dievaluasi_ulang(self):
        result = run(self.cur, {B: "passed", D: "passed"}, None, f"{A}.lulus")    # 7 → 11 SKS tercatat
        item = result["impacts"][S]
        self.assertTrue(item["requirement"]["credits_changed"])
        self.assertEqual(item["tone"], "satisfied")
        self.assertIsNone(item["relation"])                                # bukan lewat sisi graf
        rows = {r["label"]: r for r in result["comparison"]}
        self.assertEqual((rows["SKS lulus tercatat di roadmap"]["before"], rows["SKS lulus tercatat di roadmap"]["after"]), (7, 11))

    def test_teks_syarat_tambahan_tetap_ditampilkan(self):
        cur = build_curriculum(raw(
            course("AAA101", "Dasar", semester=1),
            course("BBB201", "Lanjut", ["AAA101", "Persetujuan dosen pembimbing"], semester=2),
        ))
        item = run(cur, {}, None, "AAA101.lulus")["impacts"]["BBB201"]
        self.assertTrue(item["requirement"]["extra"])
        self.assertNotEqual(item["requirement"]["after"], "listed_met")   # teks tambahan tidak dianggap terpenuhi

    def test_hasil_tidak_mengubah_data_asli(self):
        statuses = {A: "passed", B: "in_progress", D: "unknown"}
        plan = clean_plan({B: {"semester": 2}, C: {"semester": 3}}, self.cur)
        frozen = (copy.deepcopy(statuses), copy.deepcopy(plan))
        overrides, _, _ = parse_scenario([f"{A}.tidak-lulus", f"{B}.tunda-4", f"{C}.lulus"], self.cur)
        simulate(self.cur, statuses, plan, overrides, target_credits=10)
        apply_scenario(self.cur, statuses, plan, overrides)
        self.assertEqual((statuses, plan), frozen)

    def test_peta_hanya_memakai_sisi_asli(self):
        result = run(self.cur, {}, None, f"{A}.tidak-lulus", f"{D}.lulus")
        real = set(self.cur.graph.edges)
        self.assertTrue({(s, t) for s, t, *_ in result["graph"]["edges"]} <= real)
        for path in result["graph"]["paths"].values():
            self.assertTrue(all((path[i], path[i + 1]) in real for i in range(len(path) - 1)))
        self.assertEqual(set(result["graph"]["focus"]), {A, D} | set(result["graph"]["paths"]))

    def test_skenario_kosong(self):
        result = run(self.cur, {A: "passed"}, None)
        self.assertEqual((result["impacts"], result["graph"]["edges"], result["summary"]["related_total"]), ({}, [], 0))
        self.assertTrue(all(row["delta"] == 0 for row in result["comparison"]))

    def test_saran_awal_dari_data_asli(self):
        plan = clean_plan({F: {"semester": 2}}, self.cur)
        picks = suggestions(self.cur, {B: "in_progress", A: "passed"}, plan)
        self.assertEqual([o.token for o in picks][:2], [f"{B}.tidak-lulus", f"{F}.tunda-3"])
        self.assertNotIn(A, [o.code for o in picks])                       # yang lulus tidak disarankan
        self.assertNotIn(B, [o.code for o in suggestions(self.cur, {B: "in_progress"}, {}, exclude=[B])])
        self.assertEqual(len(suggestions(self.cur, {}, {}, limit=2)), 2)


class UjiGrafPakaiUlang(unittest.TestCase):
    """Antarmuka graf untuk v2.2 (bottleneck) dan v2.3 (Career Galaxy)."""

    def setUp(self):
        self.g = sample().graph

    def test_bfs_tree_jalur_dan_berhenti(self):
        dist, parent = self.g.bfs_tree(A)
        self.assertEqual(dist[E], 3)
        self.assertEqual(CourseGraph.path_in_tree(parent, E), [A, B, C, E])
        self.assertIsNone(CourseGraph.path_in_tree(parent, D))
        dist, _ = self.g.bfs_tree(A, stop={B})
        self.assertIn(B, dist)
        self.assertNotIn(C, dist)
        dist, _ = self.g.bfs_tree(E, forward=False, within={E, C, D})
        self.assertEqual(set(dist), {E, C, D})

    def test_reach_union_dan_hitungan(self):
        reach = self.g.reach_union([A, D, A])
        self.assertEqual(reach[C]["sources"], {D: 1, A: 2})
        self.assertNotIn(A, reach)
        self.assertEqual(set(self.g.induced_edges({A, B, C})), {(A, B), (B, C)})
        self.assertEqual(self.g.dependency_counts(B), {"up_direct": 1, "up_total": 1, "down_direct": 2, "down_total": 3})

    def test_aman_terhadap_siklus(self):
        g = CourseGraph(["X", "Y", "Z"], [("X", "Y"), ("Y", "Z"), ("Z", "X")])
        dist, parent = g.bfs_tree("X")
        self.assertEqual(dist, {"X": 0, "Y": 1, "Z": 2})
        reach = g.reach_union(["X", "Y"])
        self.assertEqual(set(reach), {"X", "Y", "Z"})                     # setiap simpul sekali
        self.assertEqual(reach["X"]["sources"], {"Y": 2})


class UjiWebSimulasi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "roadmap.sqlite3"
        self.app = create_app()
        self.app.config.update(TESTING=True, ORBIT_ROADMAP_DB=self.db, ORBIT_DB=Path(self.tmp.name) / "akademik.db",
                               ORBIT_ROADMAP_DATA=Path(self.tmp.name) / "tidak-ada.json")
        self.client = self.app.test_client()

    def csrf(self, client=None):
        with (client or self.client).session_transaction() as s:
            return s["csrf"]

    def post(self, path, client=None, **data):
        client = client or self.client
        data.setdefault("kurikulum", "demo")
        return client.post("/modul/roadmap" + path, json=data, headers={"X-CSRF-Token": self.csrf(client)})

    def sim(self, query, client=None):
        return (client or self.client).get(f"/modul/roadmap/simulasi?kurikulum=demo&{query}")

    def rows(self):
        if not self.db.exists():
            return []
        with closing(sqlite3.connect(self.db)) as con:
            return sorted(con.execute("SELECT * FROM roadmap_progress").fetchall())

    def test_endpoint_hanya_menghitung(self):
        r = self.sim("andai=DEMO101.tidak-lulus&andai=DEMO201.lulus")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        body = r.get_json()
        self.assertEqual(body["scenario"], ["DEMO101.tidak-lulus", "DEMO201.lulus"])
        self.assertIn("graph", body)
        self.assertIn("rm-lab", body["html"])
        self.assertFalse(self.db.exists())                                 # tidak ada tulisan sama sekali
        self.assertEqual(self.client.post("/modul/roadmap/simulasi?kurikulum=demo").status_code, 405)

    def test_validasi_masukan(self):
        self.assertEqual(self.sim("andai=NOPE01.lulus").status_code, 422)
        self.assertEqual(self.sim("andai=DEMO101.gagal").status_code, 422)
        self.assertEqual(self.sim("andai=DEMO101.tunda-99").status_code, 422)
        self.assertEqual(self.sim("matkul=NOPE01").status_code, 422)
        many = "&".join(f"andai=DEMO101.lulus" for _ in range(MAX_INPUTS + 1))
        r = self.sim(many)
        self.assertEqual(r.status_code, 422)
        self.assertTrue(any(f"dibatasi {MAX_INPUTS}" in p for p in r.get_json()["problems"]))
        body = self.sim("andai=DEMO101.tidak-lulus&andai=DEMO101.lulus").get_json()
        self.assertEqual(body["scenario"], ["DEMO101.lulus"])
        self.assertTrue(body["notes"])

    def test_dataset_hilang_404(self):
        self.assertEqual(self.client.get("/modul/roadmap/simulasi?andai=DEMO101.lulus").status_code, 404)

    def test_catatan_asli_tidak_berubah(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        self.post("/status", code="DEMO101", status="passed")
        self.post("/rencana", aksi="tambah", code="DEMO201", semester=2)
        before = self.rows()
        page_before = self.client.get("/modul/roadmap/?kurikulum=demo").text
        self.sim("andai=DEMO101.tidak-lulus&andai=DEMO201.tunda-5")
        self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=simulasi&andai=DEMO101.tidak-lulus&andai=DEMO201.tunda-5")
        self.client.get("/modul/roadmap/?kurikulum=demo&tambah=DEMO301&andaian=lulus")
        self.assertEqual(self.rows(), before)
        state = re.search(r'id="rm-data">(.*?)</script>', self.client.get("/modul/roadmap/?kurikulum=demo").text, re.S)[1]
        self.assertIn('"DEMO101": "passed"', state)
        self.assertIn('"DEMO201": 2', state)
        self.assertEqual(page_before.count('data-status="passed"'),
                         self.client.get("/modul/roadmap/?kurikulum=demo").text.count('data-status="passed"'))

    def test_pemilik_dari_sesi_dan_dasar_basi(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        self.post("/status", code="DEMO101", status="passed")
        mine = self.sim("andai=DEMO101.tidak-lulus").get_json()
        other = self.app.test_client()
        other.get("/modul/roadmap/?kurikulum=demo")
        theirs = self.sim("andai=DEMO101.tidak-lulus&owner=tamu/x&pemilik=x", client=other).get_json()
        self.assertNotEqual(mine["baseline"], theirs["baseline"])          # data tamu lain tidak terbaca
        self.assertFalse(self.sim(f"andai=DEMO101.lulus&dasar={mine['baseline']}").get_json()["baseline_changed"])
        self.post("/status", code="DEMO102", status="in_progress")
        self.assertTrue(self.sim(f"andai=DEMO101.lulus&dasar={mine['baseline']}").get_json()["baseline_changed"])

    def test_halaman_simulasi_dan_formulir_tanpa_js(self):
        r = self.client.get("/modul/roadmap/?kurikulum=demo&tambah=DEMO101&andaian=tidak-lulus&ke_semester=")
        self.assertEqual(r.status_code, 303)
        query = parse_qs(urlsplit(r.location).query)
        self.assertEqual((query["andai"], query["tampilan"], query["matkul"]), (["DEMO101.tidak-lulus"], ["simulasi"], ["DEMO101"]))
        r = self.client.get(r.location + "&tambah=DEMO101&andaian=tunda&ke_semester=")
        self.assertEqual(r.status_code, 303)                               # semester kosong: ditolak dengan pesan
        self.assertEqual(parse_qs(urlsplit(r.location).query)["andai"], ["DEMO101.tidak-lulus"])
        html = self.client.get(r.location).text
        self.assertIn("Pilih semester tujuan penundaan.", html)
        self.assertIn('data-rm-root data-view="simulasi"', html)
        self.assertIn('id="rm-simcourse-title"', html)
        self.assertIn("data-rm-simcount", html)
        exit_href = re.search(r'href="([^"]+)" data-rm-simexit', html)[1]
        self.assertNotIn("andai", exit_href)                               # Keluar membuang skenario
        for href, mode in re.findall(r'href="([^"]+)" data-rm-mode-link="(\w+)"', html):
            self.assertIn("andai=DEMO101.tidak-lulus", href.replace("&amp;", "&"), mode)

    def test_bahasa_hati_hati_dan_tanpa_skor_risiko(self):
        html = self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=simulasi&andai=DEMO101.tidak-lulus").text
        self.assertIn("Berpotensi terdampak", html)
        lowered = html.lower()
        for banned in ("skor risiko", "risk score", "pasti gagal", "terblokir resmi", "tidak boleh mengambil"):
            self.assertNotIn(banned, lowered)
        empty = self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=simulasi").text
        self.assertIn("rm-lab", empty)

    def test_pintu_masuk_dari_detail_dan_rencana(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        self.post("/rencana", aksi="tambah", code="DEMO201", semester=3)
        detail = self.client.get("/modul/roadmap/matkul/DEMO201?kurikulum=demo").text
        self.assertIn('data-rm-simopen="DEMO201"', detail)
        plan = self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=rencana").text
        self.assertIn('data-rm-simadd="DEMO201.tunda-4"', plan)

    def test_sesi_scele_tidak_melihat_rencana_tamu(self):
        self.client.get("/modul/roadmap/?kurikulum=demo")
        self.post("/rencana", aksi="tambah", code="DEMO201", semester=3)
        guest = self.sim("andai=DEMO201.tunda-4").get_json()
        self.assertEqual(guest["summary"]["effective"], 1)
        account = self.app.test_client()
        account.get("/modul/roadmap/?kurikulum=demo")
        with account.session_transaction() as s:
            s["akun"] = {"id": 7, "nama": "Uji"}
        from unittest.mock import patch
        with patch("akademik.token_aktif", return_value="token-uji"):
            body = self.sim("andai=DEMO201.tunda-4", client=account).get_json()
        self.assertEqual(body["summary"]["effective"], 0)                  # tidak ada di rencana akun ini


@unittest.skipUnless(real_dataset(), "Dataset kurikulum asli belum diimpor (lihat docs/ROADMAP_MODULE.md).")
class UjiRegresiSimulasiDatasetAsli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cur = load_curriculum(real_dataset(), ALIASES)

    def code_of(self, name):
        return next(code for code, c in self.cur.courses.items() if c["name"].lower() == name)

    def test_ddp2_tidak_lulus_sesuai_penelusuran_graf(self):
        ddp1 = self.code_of("dasar-dasar pemrograman 1")
        ddp2 = self.code_of("dasar-dasar pemrograman 2")
        overrides, _, _ = parse_scenario([f"{ddp2}.tidak-lulus"], self.cur)
        result = simulate(self.cur, {ddp1: "passed", ddp2: "in_progress"}, {}, overrides)
        downstream = self.cur.graph.dependents(ddp2)
        self.assertEqual(result["summary"]["related_total"], len(downstream))
        self.assertEqual(result["summary"]["direct"], sum(d == 1 for d in downstream.values()))
        self.assertNotIn(ddp1, result["impacts"])                          # hulu tidak tersentuh
        self.assertEqual(set(result["graph"]["focus"]), {ddp2} | set(downstream))

    def test_ddp1_tidak_lulus_berhenti_di_ddp2_yang_lulus(self):
        ddp1 = self.code_of("dasar-dasar pemrograman 1")
        ddp2 = self.code_of("dasar-dasar pemrograman 2")
        overrides, _, _ = parse_scenario([f"{ddp1}.tidak-lulus"], self.cur)
        result = simulate(self.cur, {ddp1: "passed", ddp2: "passed"}, {}, overrides)
        self.assertEqual(result["impacts"][ddp2]["tone"], "kept")
        only_via_ddp2 = set(self.cur.graph.dependents(ddp2)) - set(self.cur.graph.bfs_tree(ddp1, stop={ddp2})[0])
        self.assertTrue(only_via_ddp2 <= set(result["blocked"]))


if __name__ == "__main__":
    unittest.main()
