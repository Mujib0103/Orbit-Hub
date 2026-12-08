"""Uji Orbit Academic Intelligence (v2.2): ukuran struktural, betweenness, rantai terpanjang,
analisis pribadi, skala warna, rute web, dan keamanan.

Nilai yang diharapkan untuk graf kecil diturunkan dengan tangan (lihat komentar di tiap uji).
Betweenness dan rantai terpanjang juga dibandingkan dengan implementasi brute force yang ditulis
terpisah di berkas ini (mendaftar semua jalur), jadi implementasi tidak diuji dengan dirinya sendiri.
Uji web memakai basis data sementara; tidak ada uji yang menulis ke data asli.
"""
import copy
import json
import random
import re
import sqlite3
import tempfile
import unittest
from collections import deque
from contextlib import closing
from fractions import Fraction
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from app import create_app
from roadmap_analytics import (
    LEVELS, METRICS, analyse_graph, betweenness, build_view, chain_from, chain_through, chain_to, explain,
    global_chain, heat_scale, longest_chains, metric_values, normalise_betweenness, pathway_profile,
    personal_analysis, prerequisite_closure, ranking, structural_analysis, subgraph,
)
from roadmap_engine import CourseGraph, build_curriculum, clean_plan, load_curriculum
from tests.test_roadmap import ALIASES, course, raw, real_dataset, sample

A, B, C, D, E, F, P, S = "AAA101", "BBB201", "CCC301", "DDD101", "EEE401", "FFF201", "PPP001", "SSS401"


def graph(edges, extra=()):
    codes = {code for edge in edges for code in edge} | set(extra)
    return CourseGraph(codes, edges)


def analyse(edges, extra=(), electives=()):
    g = graph(edges, extra)
    return analyse_graph(g, {code: code in electives for code in g.codes})


# --------------------------------------------------------------------------- pembanding brute force
def brute_betweenness(g):
    """Definisi langsung: daftar SEMUA jalur terpendek s -> t, bagi rata, jumlahkan per simpul perantara."""
    score = {v: Fraction(0) for v in g.codes}
    for s in g.codes:
        dist = {s: 0}
        queue = deque([s])
        while queue:
            v = queue.popleft()
            for w in g.after[v]:
                if w not in dist:
                    dist[w] = dist[v] + 1
                    queue.append(w)
        for t in dist:
            if t == s:
                continue
            paths = [[s]]
            for _ in range(dist[t]):
                paths = [p + [w] for p in paths for w in g.after[p[-1]] if dist.get(w) == len(p)]
            paths = [p for p in paths if p[-1] == t]
            for p in paths:
                for v in p[1:-1]:
                    score[v] += Fraction(1, len(paths))
    return score


def brute_longest(g):
    """Semua jalur sederhana dengan DFS (graf kecil asiklik): panjang maksimum dan banyaknya."""
    best, count = 0, 0

    def walk(path):
        nonlocal best, count
        steps = len(path) - 1
        if steps > best:
            best, count = steps, 0
        if steps == best and steps > 0 and not g.after[path[-1]] and not g.before[path[0]]:
            count += 1
        for w in g.after[path[-1]]:
            walk(path + [w])
    for code in g.codes:
        walk([code])
    return best, count


def random_graph(rng, n, p, acyclic):
    codes = [f"N{i}" for i in range(n)]
    edges = set()
    for i in range(n):
        for j in range(n):
            if i != j and (i < j or not acyclic) and rng.random() < p:
                edges.add((codes[i], codes[j]))
    return CourseGraph(codes, edges)


# --------------------------------------------------------------------------- struktural
class UjiStruktural(unittest.TestCase):
    def test_graf_kosong_dan_simpul_tunggal(self):
        empty = analyse_graph(CourseGraph([], []), {})
        self.assertEqual((empty["metrics"], empty["global_chain"], empty["n"], empty["acyclic"]), ({}, None, 0, True))
        self.assertEqual(ranking({}, {}), [])
        self.assertEqual(heat_scale({})["max"], 0)
        single = analyse([], extra=["AAA"])
        m = single["metrics"]["AAA"]
        self.assertEqual((m["down_total"], m["up_total"], m["betweenness"], m["depth_up"], m["depth_down"]), (0, 0, 0.0, 0, 0))
        self.assertIsNone(single["global_chain"])                       # tanpa relasi tidak ada rantai

    def test_rantai_lurus(self):
        # A -> B -> C -> D: A menjangkau 3 (1 langsung + 2 tidak langsung), D punya 3 prasyarat.
        result = analyse([("A", "B"), ("B", "C"), ("C", "D")])
        m = result["metrics"]
        self.assertEqual((m["A"]["down_direct"], m["A"]["down_indirect"], m["A"]["down_total"]), (1, 2, 3))
        self.assertEqual((m["D"]["up_direct"], m["D"]["up_total"]), (1, 3))
        self.assertEqual((m["A"]["depth_down"], m["D"]["depth_up"], m["B"]["depth_up"], m["B"]["depth_down"]), (3, 3, 1, 2))
        self.assertEqual(result["global_chain"], {"path": ["A", "B", "C", "D"], "steps": 3, "count": 1})

    def test_bercabang(self):
        # A -> B, A -> C, B -> D, C -> E: 2 langsung + 2 tidak langsung.
        m = analyse([("A", "B"), ("A", "C"), ("B", "D"), ("C", "E")])["metrics"]["A"]
        self.assertEqual((m["down_direct"], m["down_indirect"], m["down_total"]), (2, 2, 4))

    def test_belah_ketupat_dihitung_sekali(self):
        # A -> B -> D dan A -> C -> D: D dicapai lewat dua jalur tetapi dihitung SEKALI.
        m = analyse([("A", "B"), ("A", "C"), ("B", "D"), ("C", "D")])["metrics"]
        self.assertEqual((m["A"]["down_total"], m["A"]["down_direct"], m["A"]["down_indirect"]), (3, 2, 1))
        self.assertEqual(m["D"]["up_total"], 3)

    def test_komponen_terpisah_dan_terisolasi(self):
        m = analyse([("A", "B"), ("C", "D")], extra=["E"])["metrics"]
        self.assertEqual([m[x]["down_total"] for x in "ABCDE"], [1, 0, 1, 0, 0])
        self.assertTrue(all(m[x]["betweenness"] == 0 for x in "ABCDE"))

    def test_siklus_tidak_macet_dan_tidak_membuang_sisi(self):
        # A -> B -> C -> A, C -> D. Jangkauan tetap terdefinisi; kedalaman tidak.
        result = analyse([("A", "B"), ("B", "C"), ("C", "A"), ("C", "D")])
        m = result["metrics"]
        self.assertFalse(result["acyclic"])
        self.assertEqual(result["edges"], 4)                            # tidak ada sisi yang dibuang
        self.assertIsNotNone(result["cycle"])
        self.assertEqual(m["A"]["down_total"], 3)                       # B, C, D; A sendiri tidak dihitung
        self.assertIsNone(m["A"]["depth_down"])
        self.assertIsNone(result["global_chain"])
        self.assertIsNone(longest_chains(result["graph"]))

    def test_langsung_ditambah_tidak_langsung_sama_dengan_total(self):
        rng = random.Random(7)
        for _ in range(20):
            g = random_graph(rng, 9, 0.25, acyclic=False)
            result = analyse_graph(g, {})
            for code, m in result["metrics"].items():
                self.assertEqual(m["down_direct"] + m["down_indirect"], m["down_total"])
                self.assertEqual(m["down_total"], len(g.dependents(code)))
                self.assertEqual(m["down_direct"], len(set(g.after[code])))

    def test_wajib_dan_pilihan_dipisah(self):
        # sample(): A membuka B, F, C, E (wajib) dan P (pilihan).
        cur = sample()
        m = structural_analysis(cur)["metrics"][A]
        self.assertEqual((m["down_mandatory"], m["down_elective"], m["down_total"]), (4, 1, 5))
        inside = structural_analysis(cur, "wajib")
        self.assertNotIn(P, inside["codes"])
        self.assertEqual(inside["metrics"][B]["down_total"], 2)        # C, E; P di luar cakupan
        self.assertEqual(structural_analysis(cur)["metrics"][B]["down_total"], 3)

    def test_struktural_tidak_bergantung_status(self):
        cur = sample()
        before = structural_analysis(cur)["metrics"]
        view = build_view(cur, structural_analysis(cur), personal_analysis(cur, {A: "passed", B: "passed"}, {}),
                          "jangkauan", {A: "passed", B: "passed"})
        self.assertEqual(structural_analysis(cur)["metrics"], before)
        self.assertEqual(view["rows"][0]["code"], A)                    # yang lulus tetap berpengaruh struktural

    def test_peringkat_seri_deterministik(self):
        names = {"A": "Zeta", "B": "Alfa", "C": "Gama", "D": "Delta", "E": "Eta"}   # seri: urut nama
        rows = ranking({"A": 3, "B": 3, "C": 1, "D": 0, "E": 1}, names)
        self.assertEqual([(r["code"], r["rank"], r["tied"]) for r in rows],
                         [("B", 1, True), ("A", 1, True), ("E", 3, True), ("C", 3, True), ("D", 5, False)])
        self.assertEqual(rows[0]["ties"], 1)
        self.assertEqual(ranking({"A": 3, "B": 3, "C": 1, "D": 0, "E": 1}, names), rows)


class UjiBetweenness(unittest.TestCase):
    def raw(self, edges, extra=()):
        return betweenness(graph(edges, extra))

    def test_nilai_kecil_dihitung_tangan(self):
        # A -> B -> C: hanya pasangan (A, C) yang melewati B.
        self.assertEqual(self.raw([("A", "B"), ("B", "C")]), {"A": 0, "B": 1, "C": 0})
        # A -> B -> C -> D: B dilewati (A,C),(A,D); C dilewati (A,D),(B,D).
        self.assertEqual(self.raw([("A", "B"), ("B", "C"), ("C", "D")]), {"A": 0, "B": 2, "C": 2, "D": 0})
        # Pusat H: (A,C),(A,D),(B,C),(B,D) semuanya lewat H.
        self.assertEqual(self.raw([("A", "H"), ("B", "H"), ("H", "C"), ("H", "D")])["H"], 4)

    def test_jalur_terpendek_sama_panjang_dibagi(self):
        # A -> B -> D dan A -> C -> D: dua jalur terpendek A -> D, masing-masing setengah.
        self.assertEqual(self.raw([("A", "B"), ("A", "C"), ("B", "D"), ("C", "D")]),
                         {"A": 0, "B": Fraction(1, 2), "C": Fraction(1, 2), "D": 0})

    def test_arah_diperhitungkan(self):
        # A -> B <- C: B ujung, bukan perantara (di graf tak berarah nilainya akan 1).
        self.assertEqual(self.raw([("A", "B"), ("C", "B")])["B"], 0)
        # Jalan pintas A -> C membuat B tidak lagi di jalur terpendek.
        self.assertEqual(self.raw([("A", "B"), ("B", "C"), ("A", "C")])["B"], 0)

    def test_siklus_dan_terisolasi(self):
        # A -> B -> C -> A: (A,C) lewat B, (B,A) lewat C, (C,B) lewat A.
        self.assertEqual(self.raw([("A", "B"), ("B", "C"), ("C", "A")], extra=["Z"]), {"A": 1, "B": 1, "C": 1, "Z": 0})

    def test_normalisasi(self):
        raw = self.raw([("A", "B"), ("B", "C"), ("C", "D")])
        self.assertEqual(normalise_betweenness(raw, 4), {"A": 0, "B": Fraction(1, 3), "C": Fraction(1, 3), "D": 0})
        self.assertEqual(normalise_betweenness({"A": Fraction(0), "B": Fraction(0)}, 2), {"A": 0, "B": 0})
        self.assertEqual(normalise_betweenness({}, 0), {})
        m = analyse([("A", "B"), ("B", "C")])["metrics"]["B"]
        self.assertEqual((m["betweenness"], m["betweenness_norm"]), (1.0, 0.5))   # 1 / ((3-1)(3-2))

    def test_sama_dengan_brute_force_acak(self):
        rng = random.Random(2022)
        for index in range(40):
            g = random_graph(rng, rng.randint(2, 8), rng.choice((0.2, 0.35, 0.5)), acyclic=index % 2 == 0)
            self.assertEqual(betweenness(g), brute_betweenness(g), sorted(g.edges))


class UjiRantaiTerpanjang(unittest.TestCase):
    def test_rantai_global_dan_tie_break(self):
        # Dua rantai sepanjang 2 langkah (A-B-D, A-C-D): dipilih urutan kode terkecil, dua-duanya dihitung.
        result = analyse([("A", "B"), ("A", "C"), ("B", "D"), ("C", "D")])
        self.assertEqual(result["global_chain"], {"path": ["A", "B", "D"], "steps": 2, "count": 2})
        # Dua awal yang setara (A -> X dan B -> X): awal terkecil dipilih.
        self.assertEqual(analyse([("B", "X"), ("A", "X")])["global_chain"], {"path": ["A", "X"], "steps": 1, "count": 2})

    def test_rantai_per_mata_kuliah(self):
        # A -> B -> C -> E dan D -> E.
        chains = longest_chains(graph([("A", "B"), ("B", "C"), ("C", "E"), ("D", "E")]))
        self.assertEqual(chain_to(chains, "E"), ["A", "B", "C", "E"])
        self.assertEqual(chain_from(chains, "D"), ["D", "E"])
        self.assertEqual(chain_from(chains, "A"), ["A", "B", "C", "E"])
        self.assertEqual(chain_through(chains, "B"), ["A", "B", "C", "E"])
        self.assertEqual(chain_through(chains, "D"), ["D", "E"])
        self.assertEqual((chains["up"]["E"], chains["down"]["D"]), (3, 1))

    def test_rantai_selalu_memakai_sisi_asli(self):
        rng = random.Random(11)
        for _ in range(30):
            g = random_graph(rng, rng.randint(2, 8), 0.35, acyclic=True)
            chains = longest_chains(g)
            best, count = brute_longest(g)
            found = global_chain(chains)
            if best == 0:
                self.assertIsNone(found)
                continue
            self.assertEqual((found["steps"], found["count"]), (best, count))
            edges = set(g.edges)
            self.assertTrue(all((a, b) in edges for a, b in zip(found["path"], found["path"][1:])))
            for code in g.codes:
                path = chain_through(chains, code)
                self.assertIn(code, path)
                self.assertTrue(all((a, b) in edges for a, b in zip(path, path[1:])))

    def test_siklus_menandai_tidak_tersedia(self):
        cur = build_curriculum(raw(course("XXX101", "Satu", ["YYY101"]), course("YYY101", "Dua", ["XXX101"]),
                                   course("ZZZ101", "Tiga", ["XXX101"])))
        structural = structural_analysis(cur)
        self.assertFalse(structural["acyclic"])
        personal = personal_analysis(cur, {}, {})
        self.assertIsNone(metric_values(structural, personal, "rantai"))
        view = build_view(cur, structural, personal, "rantai", {}, "ZZZ101")
        self.assertFalse(view["available"])
        self.assertIsNone(view["course"]["chain"])
        reach = build_view(cur, structural, personal, "jangkauan", {})
        self.assertTrue(reach["available"])                             # ukuran aman-siklus tetap ada
        self.assertEqual(structural["edges"], 3)


class UjiSkala(unittest.TestCase):
    def test_semua_nol_dan_nilai_sama(self):
        zero = heat_scale({"A": 0, "B": 0})
        self.assertEqual((zero["max"], zero["uniform"], zero["legend"]), (0, True, [{"level": 0, "label": "0", "count": 2}]))
        same = heat_scale({"A": 2, "B": 2})
        self.assertTrue(same["uniform"])
        self.assertEqual(set(same["levels"].values()), {2})

    def test_batas_eksplisit_berlipat(self):
        values = {f"C{v}": v for v in (0, 1, 6, 7, 11, 12, 21, 22, 42)}
        scale = heat_scale(values)
        self.assertEqual([b["label"] for b in scale["legend"]], ["0", "1–6", "7–11", "12–21", "22–42"])
        self.assertEqual([scale["levels"][f"C{v}"] for v in (0, 1, 6, 7, 11, 12, 21, 22, 42)], [0, 1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual(sum(b["count"] for b in scale["legend"]), len(values))
        small = heat_scale({"A": 1, "B": 3})
        self.assertEqual([b["label"] for b in small["legend"]], ["0", "1", "2", "3"])
        fraction = heat_scale({"A": 41.5, "B": 0.5, "C": 0}, "fraction")
        self.assertEqual(len(fraction["legend"]), LEVELS + 1)
        self.assertEqual((fraction["levels"]["A"], fraction["levels"]["B"], fraction["levels"]["C"]), (4, 1, 0))
        self.assertEqual([b["label"] for b in fraction["legend"]], ["0", "≤\u00a05,2", ">\u00a05,2–10,4", ">\u00a010,4–20,8", ">\u00a020,8–41,5"])

    def test_setiap_nilai_tepat_satu_tingkat(self):
        rng = random.Random(3)
        for _ in range(50):
            values = {f"C{i}": rng.choice((0, rng.randint(1, 60))) for i in range(rng.randint(1, 20))}
            scale = heat_scale(values)
            self.assertEqual(sum(b["count"] for b in scale["legend"]), len(values))
            for code, value in values.items():
                level = scale["levels"][code]
                self.assertEqual(level == 0, value == 0)
                label = next(b["label"] for b in scale["legend"] if b["level"] == level)
                low, _, high = label.partition("–")
                self.assertTrue(int(low) <= value <= int(high or low), (value, label))


# --------------------------------------------------------------------------- pribadi
class UjiPribadi(unittest.TestCase):
    """sample(): A -> B -> C -> E, D -> C, A -> F, B -> P (pilihan), S butuh 10 SKS."""

    def setUp(self):
        self.cur = sample()

    def run_personal(self, statuses, plan, scope=None):
        return personal_analysis(self.cur, statuses, clean_plan(plan, self.cur), scope)

    def test_rencana_kosong_tidak_mengarang(self):
        result = self.run_personal({B: "in_progress"}, {})
        self.assertTrue(result["empty"])
        self.assertEqual(result["items"], {})
        self.assertEqual(set(result["values"].values()), {0})
        view = build_view(self.cur, structural_analysis(self.cur), result, "rencana", {})
        self.assertEqual((view["rows"], view["top"]), ([], []))

    def test_yang_lulus_bukan_hambatan_pribadi(self):
        result = self.run_personal({A: "passed"}, {C: {"semester": 3}, E: {"semester": 4}})
        self.assertNotIn(A, result["items"])
        self.assertIn(A, result["passed"])
        self.assertEqual(result["items"][B]["reached"], [C, E])
        view = build_view(self.cur, structural_analysis(self.cur), result, "rencana", {A: "passed"})
        self.assertEqual(view["passed_influential"], [A])
        self.assertTrue(any("sudah lulus" in s for s in explain(self.cur, structural_analysis(self.cur), result, "rencana", A, None, 0)))

    def test_berhenti_di_yang_lulus_seperti_simulasi(self):
        # A belum diketahui, B sudah lulus: C hanya terjangkau lewat B, jadi A tidak terhubung ke rencana.
        result = self.run_personal({B: "passed"}, {C: {"semester": 3}})
        self.assertNotIn(A, result["items"])
        self.assertIn(D, result["items"])                               # D -> C tidak melewati yang lulus

    def test_status_belum_diketahui_bukan_gagal(self):
        result = self.run_personal({A: "passed"}, {C: {"semester": 3}})
        item = result["items"][B]
        self.assertEqual((item["status"], item["category"], item["conflicts"]), ("unknown", "unknown", []))
        self.assertEqual(item["unknown_for"], [C])
        self.assertEqual(result["unknown"], 2)                         # B dan D

    def test_konflik_urutan_yang_diketahui_dipisah(self):
        # C di semester 2 padahal prasyarat langsungnya B baru di semester 3: konflik nyata.
        statuses = {A: "passed", D: "passed", B: "planned"}
        result = self.run_personal(statuses, {B: {"semester": 3}, C: {"semester": 2}})
        self.assertEqual(result["items"][B]["category"], "conflict")
        self.assertEqual(result["items"][B]["conflicts"], [C])
        # Urutan yang benar: hanya relevan, bukan konflik.
        fine = self.run_personal(statuses, {B: {"semester": 2}, C: {"semester": 3}})
        self.assertEqual((fine["items"][B]["category"], fine["conflicts"]), ("related", 0))
        # Sedang diambil: bergantung pada kelulusannya, bukan konflik.
        ongoing = self.run_personal({A: "passed", D: "passed", B: "in_progress"}, {C: {"semester": 3}})
        self.assertEqual(ongoing["items"][B]["category"], "related")

    def test_banyak_rencana_hilir_tanpa_hitung_ganda(self):
        plan = {B: {"semester": 2}, C: {"semester": 3}, P: {"semester": 3}, E: {"semester": 4}}
        item = self.run_personal({}, plan)["items"][A]
        self.assertEqual(item["reached"], [B, C, P, E])                 # C terjangkau lewat B dan D, dihitung sekali
        self.assertEqual((item["credits"], item["semesters"], item["direct"]), (4 + 3 + 3 + 6, [2, 3, 4], [B]))
        scoped = self.run_personal({}, plan, structural_analysis(self.cur, "wajib")["codes"])
        self.assertEqual(scoped["items"][A]["reached"], [B, C, E])      # P pilihan di luar cakupan

    def test_data_asli_tidak_diubah(self):
        statuses = {A: "passed", B: "in_progress", D: "not_started"}
        plan = clean_plan({C: {"semester": 3, "prior": "unknown"}, E: {"semester": 4}}, self.cur)
        before = (copy.deepcopy(statuses), copy.deepcopy(plan))
        result = personal_analysis(self.cur, statuses, plan)
        build_view(self.cur, structural_analysis(self.cur), result, "rencana", statuses, B)
        self.assertEqual((statuses, plan), before)


class UjiJalurBidang(unittest.TestCase):
    """Persiapan v2.3: analisis di dalam jalur pilihan (subgraf), dibedakan dari analisis global."""

    def test_penutupan_dan_subgraf(self):
        cur = sample()
        self.assertEqual(prerequisite_closure(cur.graph, [E]), {E, C, B, D, A})
        self.assertEqual(prerequisite_closure(cur.graph, ["TIDAKADA"]), set())
        sub = subgraph(cur.graph, {A, B, P, "TIDAKADA"})
        self.assertEqual((sub.codes, sub.edges), ([A, B, P], [(A, B), (B, P)]))

    def test_pengaruh_global_berbeda_dengan_di_jalur(self):
        cur = sample()
        profile = pathway_profile(cur, [P])
        self.assertEqual(profile["closure"], [A, B, P])
        self.assertEqual(profile["profile"][A]["global_down"], 5)       # di seluruh kurikulum
        self.assertEqual(profile["profile"][A]["within"]["down_total"], 2)   # di dalam jalur: B dan P
        self.assertEqual(profile["profile"][A]["targets_reached"], [P])
        # B: di graf penuh menjadi perantara (A,C), (A,E), (A,P); di jalur hanya (A,P).
        self.assertEqual(structural_analysis(cur)["metrics"][B]["betweenness"], 3)
        self.assertEqual(profile["profile"][B]["within"]["betweenness"], 1)


# --------------------------------------------------------------------------- web
class UjiWebAnalisis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "roadmap.sqlite3"
        self.app = create_app()
        self.app.config.update(TESTING=True, ORBIT_ROADMAP_DB=self.db, ORBIT_DB=Path(self.tmp.name) / "akademik.db",
                               ORBIT_ROADMAP_DATA=Path(self.tmp.name) / "tidak-ada.json")
        self.client = self.app.test_client()

    def csrf(self, client):
        with client.session_transaction() as s:
            return s["csrf"]

    def post(self, path, client=None, **data):
        client = client or self.client
        client.get("/modul/roadmap/?kurikulum=demo")
        data.setdefault("kurikulum", "demo")
        return client.post("/modul/roadmap" + path, json=data, headers={"X-CSRF-Token": self.csrf(client)})

    def api(self, query="", client=None):
        return (client or self.client).get(f"/modul/roadmap/analisis?kurikulum=demo&{query}")

    def rows(self):
        if not self.db.exists():
            return []
        with closing(sqlite3.connect(self.db)) as con:
            return sorted(con.execute("SELECT * FROM roadmap_progress").fetchall())

    def test_endpoint_hanya_menghitung(self):
        r = self.api("ukuran=perantara&matkul=DEMO201")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "no-store")
        data = r.get_json()
        self.assertEqual((data["metric"], data["scope"], data["selected"]), ("perantara", "semua", "DEMO201"))
        self.assertIn('data-rm-anlab data-course="DEMO201"', data["html"])
        self.assertIn(": ", data["peek"])                              # panel ciut menyebut nilai mata kuliah itu
        self.assertTrue(data["peek"].startswith("Peran penghubung · "))
        self.assertFalse(self.db.exists())                              # GET tidak membuat basis data

    def test_validasi(self):
        for query, status in (("ukuran=risiko", 422), ("cakupan=bidang", 422), ("matkul=XXX999", 422),
                              ("matkul=%3Cscript%3E", 422), ("ukuran=" + "x" * 300, 422)):
            r = self.api(query)
            self.assertEqual(r.status_code, status, query)
            self.assertIn("error", r.get_json())
        r = self.client.get("/modul/roadmap/analisis")                  # dataset asli tidak ada
        self.assertEqual(r.status_code, 404)

    def test_nilai_peta_sama_dengan_mesin(self):
        cur = load_curriculum(Path("data/roadmap/demo_curriculum.json"))
        data = self.api("").get_json()
        for code in cur.courses:
            self.assertEqual(data["graph"]["values"][code], str(len(cur.graph.dependents(code))))
        chain = data["graph"]["chain"]
        self.assertTrue(all((a, b) in set(cur.graph.edges) for a, b in zip(chain, chain[1:])))
        scoped = self.api("cakupan=wajib").get_json()["graph"]
        electives = {c for c, info in cur.courses.items() if info["elective"]}
        self.assertFalse(electives & set(scoped["levels"]))             # pilihan di luar cakupan

    def test_halaman_tanpa_js_dan_tautan_tanpa_data_pribadi(self):
        html = self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=analisis&ukuran=wajib").get_data(as_text=True)
        self.assertIn('data-rm-root data-view="analisis"', html)
        self.assertIn('<option value="wajib" selected>', html)
        self.assertIn('class="rm-anform" method="get"', html)
        panel = html.split('data-rm-an aria-labelledby', 1)[1].split('<section class="rm-sim"', 1)[0]
        allowed = {"kurikulum", "tampilan", "ukuran", "cakupan", "matkul", "andai"}
        for href in re.findall(r'href="([^"#]*\?[^"#]*)', panel):
            keys = set(parse_qs(urlsplit(href.replace("&amp;", "&")).query))
            self.assertTrue(keys <= allowed, href)
        bad = self.client.get("/modul/roadmap/?kurikulum=demo&tampilan=analisis&ukuran=aneh").get_data(as_text=True)
        self.assertIn("Ukuran analisis tidak dikenal.", bad)            # jatuh ke bawaan, dengan pemberitahuan

    def test_pribadi_terisolasi_dan_data_tidak_berubah(self):
        self.post("/rencana", aksi="tambah", code="DEMO301", semester=3)
        self.post("/rencana", aksi="tambah", code="DEMO201", semester=4)  # DEMO201 prasyarat DEMO301: urutan terbalik
        rows = self.rows()
        mine = self.api("ukuran=rencana").get_json()
        self.assertNotIn("masih kosong", mine["html"])
        self.assertIn("urutan perlu ditinjau", mine["html"])
        other = self.app.test_client()
        theirs = self.api("ukuran=rencana", client=other).get_json()
        self.assertIn("Rencana semestermu masih kosong", theirs["html"])
        self.assertNotIn("DEMO301", re.sub(r'data-code="[^"]*"|matkul=\w+|value="\w+"', "", theirs["html"]).split("Relevansi terhadap rencanamu")[1])
        self.assertEqual(theirs["graph"]["levels"], {code: 0 for code in theirs["graph"]["levels"]})
        self.assertEqual(self.api("ukuran=rencana&matkul=DEMO201").status_code, 200)
        self.assertEqual(self.rows(), rows)                             # analisis tidak menulis apa pun

    def test_inspektur_mengarah_ke_simulasi(self):
        self.post("/status", code="DEMO101", status="passed")
        data = self.api("matkul=DEMO201").get_json()
        self.assertIn('data-rm-simopen="DEMO201"', data["html"])
        self.assertIn('data-rm-simadd="DEMO201.tidak-lulus"', data["html"])
        link = re.search(r'href="([^"]+)" data-rm-simopen="DEMO201"', data["html"])[1].replace("&amp;", "&")
        query = parse_qs(urlsplit(link).query)
        self.assertEqual((query["tampilan"], query["matkul"]), (["simulasi"], ["DEMO201"]))
        passed = self.api("matkul=DEMO101").get_json()["html"]
        self.assertNotIn("data-rm-simadd", passed)                      # tidak mengandaikan ulang yang sudah lulus
        self.assertIn("bukan hambatan pribadi", passed)
        sim = self.client.get("/modul/roadmap/" + link.split("/modul/roadmap/", 1)[1])
        self.assertEqual(sim.status_code, 200)

    def test_detail_peta_membuka_analisis(self):
        html = self.client.get("/modul/roadmap/matkul/DEMO101?kurikulum=demo").get_data(as_text=True)
        self.assertIn('data-rm-anopen="DEMO101"', html)
        self.assertIn("tampilan=analisis", html)

    def test_dataset_bersiklus_tetap_terbuka(self):
        path = Path(self.tmp.name) / "siklus.json"
        path.write_text(json.dumps(raw(course("XXX101", "Satu", ["YYY101"]), course("YYY101", "Dua", ["XXX101"]),
                                       course("ZZZ101", "Tiga", ["XXX101"]))), encoding="utf-8")
        self.app.config["ORBIT_ROADMAP_DATA"] = path
        r = self.client.get("/modul/roadmap/analisis?ukuran=rantai")
        self.assertEqual(r.status_code, 200)
        self.assertIn("siklus prasyarat", r.get_json()["html"])
        self.assertEqual(self.client.get("/modul/roadmap/analisis").status_code, 200)


# --------------------------------------------------------------------------- dataset asli
def independent_reach(raw_courses):
    """Hitung ulang jangkauan hilir langsung dari kolom prerequisites mentah, tanpa CourseGraph."""
    after = {code: set() for code in raw_courses}
    for code, item in raw_courses.items():
        for prerequisite in item.get("prerequisites") or []:
            if prerequisite in raw_courses and prerequisite != code:
                after[prerequisite].add(code)
    reach = {}
    for code in raw_courses:
        seen, stack = set(), [code]
        while stack:
            for nxt in after[stack.pop()]:
                if nxt not in seen and nxt != code:
                    seen.add(nxt)
                    stack.append(nxt)
        reach[code] = seen
    return after, reach


@unittest.skipIf(real_dataset() is None, "dataset kurikulum asli tidak tersedia")
class UjiRegresiAnalitikDatasetAsli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = real_dataset()
        cls.cur = load_curriculum(cls.path, ALIASES)
        cls.structural = structural_analysis(cls.cur)
        data = json.loads(cls.path.read_text(encoding="utf-8"))
        courses = data["courses"]
        cls.raw = courses if isinstance(courses, dict) else {c["code"]: c for c in courses}

    def code_of(self, name):
        return next(code for code, c in self.cur.courses.items() if c["name"].lower() == name)

    def test_jangkauan_sama_dengan_hitung_ulang_independen(self):
        after, reach = independent_reach(self.raw)
        for code, m in self.structural["metrics"].items():
            self.assertEqual(m["down_total"], len(reach[code]), code)
            self.assertEqual(m["down_direct"], len(after[code]), code)
            mandatory = sum(1 for other in reach[code] if self.raw[other].get("state") != "Pilihan")
            self.assertEqual(m["down_mandatory"], mandatory, code)

    def test_ddp1_mencakup_ddp2(self):
        ddp1 = self.code_of("dasar-dasar pemrograman 1")
        ddp2 = self.code_of("dasar-dasar pemrograman 2")
        m = self.structural["metrics"]
        self.assertIn(ddp2, self.cur.graph.after[ddp1])
        # Semua turunan DDP2 juga turunan DDP1, ditambah DDP2 sendiri.
        self.assertGreaterEqual(m[ddp1]["down_total"], m[ddp2]["down_total"] + 1)
        self.assertTrue(set(self.cur.graph.dependents(ddp2)) < set(self.cur.graph.dependents(ddp1)))
        self.assertGreaterEqual(m[ddp1]["depth_down"], m[ddp2]["depth_down"] + 1)

    def test_betweenness_dan_rantai_sama_dengan_brute_force(self):
        self.assertEqual(betweenness(self.cur.graph), brute_betweenness(self.cur.graph))
        best, count = brute_longest(self.cur.graph)
        chain = self.structural["global_chain"]
        self.assertEqual((chain["steps"], chain["count"]), (best, count))
        edges = set(self.cur.graph.edges)
        self.assertTrue(all((a, b) in edges for a, b in zip(chain["path"], chain["path"][1:])))

    def test_tampilan_lengkap_untuk_setiap_ukuran(self):
        personal = personal_analysis(self.cur, {}, {})
        for metric in METRICS:
            view = build_view(self.cur, self.structural, personal, metric, {}, self.code_of("dasar-dasar pemrograman 1"))
            self.assertTrue(view["available"], metric)
            self.assertEqual(sum(b["count"] for b in view["scale"]["legend"]), len(self.cur.courses))


if __name__ == "__main__":
    unittest.main()
