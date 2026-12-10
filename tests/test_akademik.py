from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from akun_scele import SceleTidakTersedia
from app import create_app
from data_scele import gradebook, grade_snapshot, load_sync
from kalkulator import SCALE, calculate, group, make_course, merge_grades, semester, validate


def component_course(*groups):
    c = make_course("Metode", "")
    c.update(groups=list(groups), sks=4)
    return c


class UjiPerhitungan(unittest.TestCase):
    def test_potong_desimal_tanpa_memotong_kontribusi_antara(self):
        kuis, lab = group("Kuis", 20, 3), group("Lab", 80, 3)
        c = component_course(kuis, lab)
        for row, n in zip(kuis["items"], ["7,98999", "0", "0"]):
            row["manual"] = n
        for row, n in zip(lab["items"], [80, 80, 81]):
            row["manual"] = n
        c = validate(c)
        self.assertEqual(c["groups"][0]["items"][0]["manual"], 7.98)
        report = calculate(c)
        self.assertEqual([g["contribution"] for g in report["groups"]], [0.53, 64.26])
        self.assertEqual(report["final"], 64.79)
        kuis["weight"], lab["weight"] = 50, 50
        for g in (kuis, lab):
            for i in g["items"]:
                i["manual"] = 54.99
        self.assertEqual((calculate(component_course(kuis, lab))["letter"],
                          calculate(component_course(kuis, lab))["final"]), ("D", 54.99))

    def test_override_kosong_nol_dan_kembali_ke_scele(self):
        g = group("Lab", 100)
        slot = g["items"][0]
        slot.update(ref="lab/1", manual="99")
        c = component_course(g)
        src = {"grades": [{"ref": "lab/1", "score": 130}]}
        def mean():
            return calculate(validate(c), src)["groups"][0]["mean"]
        self.assertEqual(mean(), 130)
        slot.update(override=True, manual="")
        self.assertIsNone(mean())
        slot["manual"] = "0"
        self.assertEqual(mean(), 0)
        slot["manual"] = "110,578"
        src["grades"][0]["score"] = 140
        self.assertEqual(mean(), 110.57)
        slot["override"] = False
        self.assertEqual(mean(), 140)

    def test_bonus_masuk_nilai_terbaik_dan_target_c(self):
        quiz, exam = group("Kuis", 20, 3, 1), group("UAS", 80)
        c = component_course(quiz, exam)
        for slot, score in zip(quiz["items"], (100, 105.5, 98)):
            slot["manual"] = score
        r = calculate(c)
        self.assertEqual((r["interim"], r["groups"][0]["mean"], r["groups"][1]["target"]), (105.5, 105.5, 43))
        exam["items"][0]["manual"] = 70
        self.assertEqual(calculate(c)["final"], 77.1)
        exam["items"][0]["manual"] = 110
        self.assertEqual((calculate(c)["final"], calculate(c)["points"]), (100, 4))

    def test_seluruh_batas_huruf(self):
        g = group("Nilai", 100)
        c = component_course(g)
        for i, (start, letter, weight) in enumerate(SCALE):
            g["items"][0]["manual"] = start
            r = calculate(c)
            self.assertEqual((r["letter"], r["points"]), (letter, weight))
            if start:
                g["items"][0]["manual"] = start - .001
                self.assertEqual(calculate(c)["letter"], SCALE[i+1][1])

    def test_kuis_terbaik_dan_bobot_bonus(self):
        c = make_course("DDP 1", "ddp")
        for g in c["groups"]:
            for i in g["items"]:
                i["manual"] = 100
        for i in c["groups"][0]["items"][:5]:
            i["manual"] = 0
        r = calculate(c)
        self.assertEqual((r["weight"],r["groups"][0]["mean"],r["final"]), (105,100,100))
        for i in c["groups"][1]["items"]:
            i["manual"] = 10
        self.assertEqual(calculate(c)["final"], 96)

    def test_sementara_dari_slot_terisi_dan_best_k(self):
        quiz, lab, uas = group("Kuis", 20, 4, 2), group("Lab", 30, 2), group("UAS", 50)
        c = component_course(quiz, lab, uas)
        quiz["items"][0].update(ref="q1", manual=10)
        lab["items"][0]["manual"] = 0
        source = {"grades": [{"ref": "q1", "score": 80}]}
        report = calculate(c, source)
        self.assertEqual((report["interim"], report["assessed_weight"]), (32, 50))
        self.assertIsNone(report["final"])
        self.assertEqual(semester([c], [report])["estimate"], 0)
        for q, score in zip(quiz["items"][1:], [95, 90, 40]):
            q["manual"] = score
        self.assertEqual(calculate(c, source)["interim"], 37)
        for g, detail in zip(c["groups"], report["groups"]):
            self.assertIsNotNone(detail["target"])

    def test_bobot_bebas_dan_kontrak_pendek(self):
        g = group("Proyek", 140)
        c = component_course(g)
        self.assertEqual(validate(c)["groups"][0]["weight"], 140)
        self.assertIsNone(calculate(c)["interim"])
        self.assertEqual(calculate(c)["groups"][0]["target"], 40)
        g["items"][0]["manual"] = 80
        self.assertEqual(calculate(c)["final"], 100)
        g["weight"] = 25
        r = calculate(c)
        self.assertEqual(r["interim"], 80)
        self.assertIsNone(r["final"])
        self.assertEqual(r["unallocated"], {"weight": 75, "target": 47})
        c["weights_complete"] = True
        self.assertTrue(validate(c)["weights_complete"])
        self.assertEqual(calculate(c)["final"], 20)

    def test_estimasi_ip_berbobot_sks(self):
        a = component_course(group("Kuis", 50), group("Ujian", 50))
        a["groups"][0]["items"][0]["manual"] = 55
        b = make_course("Selesai", "")
        b.update(mode="letter", letter="A", sks=2)
        result = semester([a, b], [calculate(a), calculate(b)])
        self.assertEqual((result["estimate"], result["estimate_credits"], result["ip"]), (2.66, 6, 4))

    def test_dua_jenis_quiz_terbaik(self):
        c = make_course("Skema kedua", "prepost")
        for g in c["groups"]:
            for i in g["items"]:
                i["manual"] = 80
        for category in c["groups"][:2]:
            extras = group("Tambahan", count=2)["items"]
            for score in extras:
                score["manual"] = 0
            category["items"].extend(extras)
        self.assertEqual(calculate(c)["final"], 80)

    def test_rencana_mencapai_c_dengan_best_k(self):
        c = component_course(group("Kuis",40,5,3),group("UAS",60,2))
        c["groups"][0]["items"][0]["manual"] = 12
        c["groups"][0]["items"][1]["manual"] = 90
        r = calculate(c)
        self.assertIsNone(r["final"])
        self.assertEqual(r["advice"],"plan")
        for g, detail in zip(c["groups"], r["groups"]):
            for i in g["items"]:
                if i["manual"] is None:
                    i["manual"] = detail["target"]
        self.assertGreaterEqual(calculate(c)["final"],55)

    def test_aman_dan_mustahil(self):
        c = component_course(group("UTS",70), group("UAS",30))
        c["groups"][0]["items"][0]["manual"] = 0
        self.assertEqual(calculate(c)["advice"],"impossible")
        c["groups"][0]["items"][0]["manual"] = 90
        r = calculate(c)
        self.assertEqual((r["advice"],r["groups"][1]["target"]),("secured",0))

    def test_target_dengan_bonus_dan_poin_yang_sudah_terkumpul(self):
        uts, lab = group("UTS", 80), group("Lab", 20, 3, 2)
        c = component_course(uts, lab)
        uts["items"][0]["manual"] = 35
        lab["items"][0]["manual"] = 130
        r = calculate(c)
        self.assertEqual((r["minimum"], r["maximum"], r["groups"][1]["contribution"]), (41, 51, 26))
        target = r["groups"][1]["target"]
        self.assertEqual(target, 135)
        for item in lab["items"][1:]:
            item["manual"] = target
        self.assertEqual((calculate(c)["final"], calculate(c)["letter"]), (55, "C"))
        for item in lab["items"][1:]:
            item["manual"] = target - 1
        self.assertEqual(calculate(c)["letter"], "D")

    def test_semester_tabel_8_dan_status(self):
        courses = []
        for sks, letter in [(2,"B"),(3,"D"),(2,"B+"),(3,"C"),(4,"A"),(4,"A-")]:
            c = make_course(letter, "")
            c.update(mode="letter",letter=letter,sks=sks)
            courses.append(c)
        def totals():
            return semester(courses, [calculate(c) for c in courses])
        self.assertEqual(totals(), dict(ip=2.91, registered=18, passed=15, credits=18, quality=52.4, pending=0, estimate=None, estimate_credits=18))
        for letter in ("T","I","BS","E"):
            courses.append(c | dict(letter=letter,sks=2))
        self.assertEqual((totals()["credits"],totals()["passed"],totals()["registered"]), (22,15,26))

    def test_bobot_dan_best_k_belum_lengkap(self):
        g = group("Kuis",90,1,2)
        r = calculate(component_course(g))
        self.assertIsNone(r["minimum"])
        g["items"][0]["manual"] = 76
        self.assertEqual(calculate(component_course(g))["interim"], 76)
        self.assertTrue(any("aturan terbaik" in issue for issue in r["issues"]))


def moodle(http, token, fn, **args):
    if fn == "core_enrol_get_users_courses":
        return [{"id":12,"fullname":"DDP 1","shortname":"DDP1","customfields":[{"shortname":"sks","value":"4"}]}]
    if fn == "gradereport_user_get_grade_items":
        return {"usergrades":[{"userid":7,"gradeitems":[
            {"id":10,"itemtype":"category","itemname":"Kuis","iteminstance":2,"weightformatted":"40%"},
            {"id":11,"itemtype":"mod","itemmodule":"quiz","iteminstance":5,"categoryid":2,
             "itemname":"Kuis 1","graderaw":8,"grademax":10,"grademin":0,"weightformatted":"100%","feedback":"private-feedback"},
            {"id":12,"itemtype":"manual","itemname":"UAS","graderaw":None,"weightformatted":"60%"},
            {"id":13,"itemtype":"course","itemname":"Total DDP1","percentageformatted":"80%"},
            {"id":14,"itemtype":"manual","itemname":"Rahasia","gradeishidden":True,"graderaw":75}
        ]}]}
    raise AssertionError(fn)


class UjiScele(unittest.TestCase):
    @patch("data_scele.api",side_effect=moodle)
    def test_import_semua_kategori_dan_sinkron_ulang(self, _api):
        snap = load_sync("uji",7,{})
        src = snap["courses"]["12"]
        self.assertEqual(snap["warnings"],[])
        self.assertEqual(set(src), {"id","name","short","grades"})
        self.assertEqual([r["name"] for r in src["grades"]], ["Kuis 1"])
        self.assertNotIn("private-feedback",str(snap))
        self.assertEqual([c.args[2] for c in _api.call_args_list],
                         ["core_enrol_get_users_courses","gradereport_user_get_grade_items"])
        c = make_course("DDP 1","")
        merge_grades(c,src)
        self.assertEqual(len(c["groups"]), 1)
        g = c["groups"][0]
        uas = group("UAS", 60)
        c["groups"].append(uas)
        self.assertEqual((g["name"],g["weight"],uas["weight"]),("Kuis",40,60))
        ids = [i["id"] for group_ in c["groups"] for i in group_["items"]]
        merge_grades(c,src)
        self.assertEqual(ids,[i["id"] for group_ in c["groups"] for i in group_["items"]])
        g["items"][0]["manual"] = 2
        uas["items"][0]["manual"] = 60
        self.assertEqual(calculate(c,src)["final"],68)
        self.assertNotIn("Rahasia",str(src["grades"]))

    def test_angka_nol_dan_rentang(self):
        result = gradebook({"usergrades":[{"gradeitems":[{"id":1,"gradeformatted":"0,00","grademin":0,"grademax":20},
                         {"id":2,"gradeformatted":"–","percentageformatted":"–"},
                         {"id":3,"graderaw":10,"grademin":5,"grademax":15}]}]}, 7)
        self.assertEqual([r["score"] for r in result],[0,50])

    def test_bonus_scele_dari_skor_dan_persentase(self):
        rows = [{"id": 1, "graderaw": 22, "grademin": 0, "grademax": 20},
                {"id": 2, "percentageformatted": "107,5 %"}]
        grades = gradebook({"usergrades": [{"gradeitems": rows}]}, 7)
        self.assertEqual([r["score"] for r in grades], [110, 107.5])
        quiz = group("Kuis", 100)
        quiz["items"][0].update(ref=grades[0]["ref"], manual=80)
        r = calculate(component_course(quiz), {"grades": grades})
        self.assertEqual((r["groups"][0]["mean"], r["final"]), (110, 100))

    def test_poin_lab07_dan_persen_adalah_dua_nilai_berbeda(self):
        base = {"id": 7, "itemname": "Lab 07", "percentageformatted": "100.00 %"}
        for fields in [
            {"graderaw": 130, "gradeformatted": "130.00", "grademin": 0, "grademax": 130},
            {"gradeformatted": "130,00", "rangeformatted": "0–130"},
            {"gradeformatted": "130,00 / 130,00"},
            {"graderaw": 130, "percentageformatted": None, "grademax": 130},
            {"gradeformatted": "100,00 %", "rangeformatted": "0 – 130"},
        ]:
            with self.subTest(fields=fields):
                rows = gradebook({"usergrades": [{"userid": 7, "gradeitems": [base | fields]}]}, 7)
                self.assertEqual((rows[0]["score"], rows[0]["percent"]), (130, 100))
        rows = gradebook({"usergrades": [{"userid": 7, "gradeitems": [
            base | {"graderaw": 65, "grademax": 130, "percentageformatted": "50%"},
            base | {"graderaw": 8, "grademax": 10, "percentageformatted": "80%"},
        ]}]}, 7)
        self.assertEqual([r["score"] for r in rows], [65, 80])

    def test_cache_poin_lama_bisa_dibaca_saat_offline(self):
        cached = {"scope": "grades", "courses": {"1": {"name": "Uji", "grades": [
            {"ref": "a", "name": "Lab 07", "shown": "130.00", "score": 100},
            {"ref": "b", "name": "Lab 08", "shown": "125 / 130", "score": 96.15},
            {"ref": "c", "name": "Kuis", "shown": "8", "score": 80},
            {"ref": "d", "name": "Lab 09", "shown": "", "score": 100},
        ]}}}
        report = grade_snapshot(cached)
        self.assertEqual([(r["score"], r["percent"]) for r in report["courses"]["1"]["grades"]],
                         [(130, 100), (125, 96.15), (80, 80), (100, 100)])
        self.assertEqual(grade_snapshot(report), report)

    def test_hanya_nilai_terbit_dengan_bobot_kategori_utuh(self):
        rows = [{"id": 10, "itemtype": "category", "iteminstance": 3, "itemname": "Lab", "weightformatted": "10%"},
                {"id": 11, "categoryid": 3, "itemname": "Lab 1", "weightformatted": "50%", "percentageformatted": "130%"},
                {"id": 12, "categoryid": 3, "itemname": "Lab 2", "weightformatted": "50%"},
                {"id": 13, "itemmodule": "resource", "itemname": "Materi", "percentageformatted": "100%"}]
        grades = gradebook({"usergrades": [{"userid": 7, "gradeitems": rows}]}, 7)
        self.assertEqual([r["name"] for r in grades], ["Lab 1"])
        course = make_course("Eksperimen", "")
        merge_grades(course, {"grades": grades})
        self.assertEqual(course["groups"][0]["weight"], 10)

    def test_format_buku_nilai_bonus(self):
        rows = [
            {"id": 1, "gradeformatted": "110,5 %", "grademin": 0, "grademax": 20},
            {"id": 2, "gradeformatted": "26 / 20"},
            {"id": 3, "graderaw": 130, "grademin": 0, "grademax": 200},
            {"id": 4, "gradeformatted": "0 / 20"},
            {"id": 5, "gradeformatted": "–"},
            {"id": 6, "graderaw": 26, "grademax": 20},
        ]
        grades = gradebook({"usergrades": [{"gradeitems": rows}]}, 7)
        self.assertEqual([row["score"] for row in grades], [110.5, 130, 130, 0, 130])
        self.assertEqual(grades[-1]["shown"], "26 / 20")

    def test_gangguan_parsial_hanya_memakai_nilai_lama(self):
        def partial(http,token,fn,**args):
            if fn == "gradereport_user_get_grade_items":
                raise SceleTidakTersedia
            return moodle(http,token,fn,**args)
        old = {"courses":{"12":{"name":"DDP 1","activities":[{"name":"Materi sebelumnya"}],
               "grades":[{"ref":"quiz/5","name":"Kuis 1","score":70,"feedback":"private-feedback"}]}}}
        with patch("data_scele.api",side_effect=partial):
            snap = load_sync("uji",7,old)
        self.assertEqual(snap["courses"]["12"]["grades"][0]["score"],70)
        self.assertEqual(snap["warnings"],["DDP 1"])
        for private in ("activities","Materi sebelumnya","private-feedback"):
            self.assertNotIn(private,str(snap))

    def test_jenis_lain_dan_nilai_pengguna_sendiri(self):
        names = ["Kuis 01","Lab 1","UTS","UAS","Tugas proyek akhir","Presentasi"]
        rows = [{"id":i+1,"itemtype":"manual","itemname":name,"percentageformatted":"70%"} for i,name in enumerate(names)]
        rows += [{"id":100,"itemname":"rahasia","gradeishidden":1}, {"id":101,"itemname":"dikecualikan","gradeisexcluded":True}]
        result = gradebook({"usergrades":[{"userid":7,"gradeitems":rows},{"userid":9,"gradeitems":[{"id":20,"itemname":"akun lain"}]}]},7)
        self.assertEqual([r["name"] for r in result],names)
        self.assertEqual([r["category"] for r in result],["Kuis","Lab","UTS","UAS","Proyek akhir","Presentasi"])

    def test_gradebook_per_kelas_walaupun_satu_gagal(self):
        def multi(http, token, fn, **args):
            if fn == "core_enrol_get_users_courses":
                return [{"id":12,"fullname":"DDP 1"},{"id":13,"fullname":"Aljabar"}]
            if args["courseid"] == "12":
                raise SceleTidakTersedia
            return moodle(http,token,fn,**args)
        with patch("data_scele.api",side_effect=multi) as svc:
            snap = load_sync("uji",7,{})
        self.assertEqual(svc.call_count,3)
        self.assertEqual(snap["warnings"],["DDP 1"])
        self.assertEqual(snap["courses"]["13"]["grades"][0]["score"],80)


class UjiAlurWeb(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app=create_app()
        self.app.config.update(TESTING=True,ORBIT_DB=Path(self.tmp.name)/"test.db")
        self.client=self.app.test_client()

    def csrf(self,client):
        with client.session_transaction() as s:
            return s["csrf"]

    def course_data(self,page):
        return json.loads(re.search(r'<script type="application/json" id="editor-data">(.*?)</script>',page,re.S)[1])["course"]

    @patch("akun_scele.verifikasi", return_value=({"id": 7, "nama": "Uji"}, "simulasi"))
    def test_sinkron_otomatis_memulihkan_bonus_di_matkul_terhubung(self, _login):
        def login():
            self.client.get("/login")
            self.client.post("/login", data={"username": "uji", "password": "uji", "csrf": self.csrf(self.client)})

        lab6 = {"id": 66, "itemtype": "manual", "itemname": "Lab 06",
                "grademin": 0, "grademax": 100, "graderaw": None}
        def service(http, token, fn, **args):
            if fn == "core_enrol_get_users_courses":
                return [{"id": 12, "fullname": "Praktikum", "shortname": "LAB"}]
            self.assertEqual((fn, args["userid"]), ("gradereport_user_get_grade_items", 7))
            return {"usergrades": [{"userid": 7, "gradeitems": [lab6]}]}

        with patch("data_scele.api", side_effect=service) as api:
            login()
            path = self.client.post("/kalkulator/tambah", data={"csrf": self.csrf(self.client), "name": "Praktikum"}).location
            c = self.course_data(self.client.get(path).text)
            self.assertEqual(c["source"], "12")
            lab = group("Lab", 10, 7, 7)
            self.assertEqual(c["groups"], [])
            c["groups"] = [lab]
            for item_, score in zip(lab["items"], [98, 100, 100, 70, 100, 100, 55]):
                item_["manual"] = score
            resp = self.client.post(path + "/simpan", json=c, headers={"X-CSRF-Token": self.csrf(self.client)})
            self.assertIn("8,9<small>Bobot 10%", resp.json["result"])
            self.client.post("/logout", data={"csrf": self.csrf(self.client)})

            lab6["graderaw"] = 130
            login()
            self.client.get("/kalkulator")
            page = self.client.get(path).text
            self.assertEqual(api.call_count, 4)
            self.assertEqual(len(self.course_data(page)["groups"][0]["items"]), 7)
            self.assertIn("93,28<small>653 ÷ 7", page)
            self.assertIn("9,32<small>Bobot 10%", page)
            self.assertIn("130", self.client.get("/scele").text)
            self.assertEqual(api.call_count, 4)

    def test_nomor_lab_dengan_nol_di_depan(self):
        lab = group("Lab", 10, 7)
        c = component_course(lab)
        lab["items"][5]["manual"] = 100
        src = {"grades": [{"ref": "lab/6", "category": "Lab", "name": "Lab 06", "score": 130}]}
        merge_grades(c, src)
        merge_grades(c, src)
        self.assertEqual(len(lab["items"]), 7)
        self.assertEqual(lab["items"][5]["ref"], "lab/6")
        self.assertEqual(calculate(c, src)["groups"][0]["mean"], 130)

    def test_ubah_lab_enam_dari_seratus_menjadi_seratus_tiga_puluh(self):
        self.client.get("/kalkulator")
        csrf = self.csrf(self.client)
        path = self.client.post("/kalkulator/tambah", data={"csrf": csrf, "name": "Praktikum"}).location
        course = self.course_data(self.client.get(path).text)
        lab = group("Lab", 10, 7, 7)
        course["groups"] = [lab]
        for row, value in zip(lab["items"], [98, 100, 100, 70, 100, 100, 55]):
            row["manual"] = value
        for lab6, total, mean, points in [(100, 623, "89", "8,9"), (130, 653, "93,28", "9,32")]:
            lab["items"][5]["manual"] = str(lab6)
            response = self.client.post(path + "/simpan", json=course, headers={"X-CSRF-Token": csrf})
            self.assertEqual(response.status_code, 200)
            course["revision"] = response.json["revision"]
            page = self.client.get(path).text
            self.assertEqual(self.course_data(page)["groups"][0]["items"][5]["manual"], lab6)
            for html in (response.json["result"], page):
                self.assertIn(f"{mean}<small>{total} ÷ 7</small>", html)
                self.assertIn(f"{points}<small>Bobot 10%</small>", html)

    def test_nilai_huruf_langsung_saat_tambah(self):
        self.client.get("/kalkulator")
        form = {"csrf": self.csrf(self.client), "setup": "letter", "name": "Seminar",
                "sks": "3", "letter": "A-"}
        created = self.client.post("/kalkulator/tambah", data=form)
        c = self.course_data(self.client.get(created.location).text)
        self.assertEqual((c["mode"], c["letter"], c["sks"], c["groups"]), ("letter", "A-", 3, []))
        self.assertIn("3,70", self.client.get("/kalkulator").text)

    def test_simpan_bonus_desimal_lalu_buka_kembali(self):
        self.client.get("/kalkulator")
        csrf = self.csrf(self.client)
        path = self.client.post("/kalkulator/tambah", data={"csrf": csrf, "name": "Statistika"}).location
        c = self.course_data(self.client.get(path).text)
        quiz = group("Kuis", 100)
        c.update(groups=[quiz], sks=3)
        for invalid in ("-1", "NaN", "Infinity"):
            quiz["items"][0]["manual"] = invalid
            self.assertEqual(self.client.post(path + "/simpan", json=c, headers={"X-CSRF-Token": csrf}).status_code, 422)
        quiz["items"][0]["manual"] = "107,5"
        self.assertEqual(self.client.post(path + "/simpan", json=c, headers={"X-CSRF-Token": csrf}).status_code, 200)
        stored = self.course_data(self.client.get(path).text)
        self.assertEqual(stored["groups"][0]["items"][0]["manual"], 107.5)

    def test_simpan_tamu_revisi_dan_isolasi(self):
        self.client.get("/kalkulator")
        csrf=self.csrf(self.client)
        r=self.client.post("/kalkulator/tambah",data=dict(csrf=csrf,name="Kalkulus"))
        path=r.location
        c=self.course_data(self.client.get(path).text)
        c.update(mode="letter",letter="B+",sks=3)
        self.assertEqual(self.client.post(path+"/simpan",json=c).status_code,403)
        def save():
            return self.client.post(path+"/simpan",json=c,headers={"X-CSRF-Token":csrf})
        self.assertEqual(save().status_code,200)
        self.assertEqual(save().status_code,409)
        self.assertIn("3,30",self.client.get("/kalkulator").text)
        other=self.app.test_client()
        self.assertEqual(other.get(path).status_code,404)
        self.assertNotIn("Kalkulus",other.get("/kalkulator").text)

    @patch("data_scele.api",side_effect=moodle)
    @patch("akun_scele.verifikasi",return_value=({"id":7,"nama":"Contoh"},"token-simulasi"))
    def test_login_sinkron_pakai_nilai_logout(self,*_):
        self.client.get("/login")
        self.client.post("/login",data=dict(csrf=self.csrf(self.client),username="saya",password="uji"))
        csrf=self.csrf(self.client)
        for _ in range(2):
            page=self.client.post("/scele/sinkron",data={"csrf":csrf},follow_redirects=True)
            self.assertEqual(page.status_code,200)
            for expected in ("Sinkronkan nilai","Kuis 1"):
                self.assertIn(expected,page.text)
            for private in ("UAS", "Belum dinilai", "private-feedback","Cek status pengumpulan","Notifikasi","Total DDP1"):
                self.assertNotIn(private,page.text)
        agenda = self.client.get("/agenda", follow_redirects=True)
        self.assertEqual(agenda.status_code, 200)
        self.assertIn("Smart Deadline Tracker", agenda.text)
        self.assertIn("Stress Radar", agenda.text)
        self.assertEqual(self.client.get("/scele/kalender?bulan=2026-12").status_code,404)
        self.assertEqual(self.client.get("/scele/tugas/12/20").status_code,404)
        r=self.client.post("/kalkulator/tambah",data={"source":"12","csrf":csrf})
        c=self.course_data(self.client.get(r.location).text)
        self.assertIsNone(c["sks"])
        self.assertEqual(len(c["groups"]),1)
        self.assertEqual(self.client.post("/kalkulator/tambah",data={"source":"12","csrf":csrf}).location,r.location)
        self.client.post("/logout",data={"csrf":csrf})
        self.assertNotIn("Kuis 1",self.client.get("/scele").text)
        self.assertEqual(self.client.get(r.location).status_code,404)
        self.assertNotIn(b"token-simulasi",Path(self.app.config["ORBIT_DB"]).read_bytes())

    def test_cache_lama_dan_nilai_akhir_yang_pernah_dikonfirmasi(self):
        self.client.get("/kalkulator")
        csrf=self.csrf(self.client)
        new=self.client.post("/kalkulator/tambah",data=dict(csrf=csrf,name="Metode"))
        with closing(sqlite3.connect(self.app.config["ORBIT_DB"])) as db, db:
            owner,courses=db.execute("SELECT owner,courses FROM workspace").fetchone()
            cs=json.loads(courses)
            cs[0].update(source="12",sks=3,mode="published")
            old={"when":"kemarin","courses":{"12":{"id":"12","name":"Metode","short":"M","activities":["teks-lama"],
                 "grades":[{"ref":"18","name":"Kuis 1","score":65,"feedback":"catatan-lama"},
                           {"ref":"19","name":"Total","score":80,"total":"course"}]}}}
            db.execute("UPDATE workspace SET snapshot=?,courses=? WHERE owner=?",(json.dumps(old),json.dumps(cs),owner))
        page=self.client.get(new.location)
        self.assertIn("Nilai akhir tersimpan", page.text)
        self.assertNotIn("catatan-lama",page.text)
        c=self.course_data(page.text)
        self.assertEqual(c["saved_final"],80)
        self.assertIn("3,70",self.client.get("/kalkulator").text)
        resp=self.client.post(new.location+"/simpan",json=c,headers={"X-CSRF-Token":csrf})
        self.assertEqual(resp.status_code,200)
        with closing(sqlite3.connect(self.app.config["ORBIT_DB"])) as db, db:
            clean=json.loads(db.execute("SELECT snapshot FROM workspace").fetchone()[0])
        self.assertNotIn("teks-lama",str(clean))
        self.assertNotIn("catatan-lama",str(clean))
        self.assertEqual([r["name"] for r in clean["courses"]["12"]["grades"]],["Kuis 1"])
