"""Identitas mata kuliah bersama (v3.0): mencocokkan catatan dari berbagai modul ke kode kurikulum.

Satu mata kuliah bisa muncul dengan nama berbeda di tiap modul:
- Kalkulator IP : nama bebas ("DDP1", "Kalkulus 1"), kadang terhubung ke kelas SCELE.
- Agenda        : teks bebas, sering dari daftar bawaan ("DDP1 — Dasar-Dasar Pemrograman 1").
- SCELE         : id numerik Moodle, nama lengkap, dan nama pendek kelas.
- Roadmap       : kode kurikulum (mis. CSGE601020) dari dataset yang dipasang.

Kode kurikulum adalah identitas kanonis. Pencocokan otomatis HANYA menerima kecocokan persis setelah
normalisasi (huruf kecil, tanpa aksen dan tanda baca), per bagian teks yang dipisah tanda hubung
berspasi (" — ", " - ") atau garis tegak:

    kode   teks memuat kode kurikulum yang ada di dataset (mis. "[CSGE601020] DDP 1")
    nama   bagian teks sama persis dengan nama mata kuliah di dataset
    alias  bagian teks sama persis dengan alias di data/roadmap/aliases.json

Semua kandidat dari semua teks sebuah catatan dikumpulkan. Tepat satu kandidat = cocok. Lebih dari
satu = ``ambigu`` (pengguna harus memilih). Nol = ``tidak-terpetakan`` (mata kuliah manual tetap sah).
Tidak ada pencocokan mirip-mirip: "Kalkulus" TIDAK dianggap "Kalkulus 1". Konfirmasi pengguna
(``links``) selalu menang atas hasil otomatis, termasuk konfirmasi bahwa catatan itu BUKAN mata kuliah
kurikulum. Modul ini murni Python (tanpa Flask) sehingga mudah diuji.
"""
import hashlib
import re

from roadmap_engine import normalise

CODE = re.compile(r"\b([A-Z]{2,6}\d{3,8})\b", re.IGNORECASE)  # bentuk kode; keanggotaan di dataset yang menentukan
SPLIT = re.compile(r"\s+[—–-]\s+|\s*\|\s*")
STATUS_LABELS = {
    "kode": "Kode kurikulum",
    "nama": "Nama persis",
    "alias": "Alias terverifikasi",
    "dikonfirmasi": "Dikonfirmasi olehmu",
    "manual": "Mata kuliah manual",
    "ambigu": "Perlu konfirmasi",
    "tidak-terpetakan": "Belum terpetakan",
    "tanpa-kurikulum": "Kurikulum belum dipasang",
}
MATCHED = ("kode", "nama", "alias", "dikonfirmasi")
RANK = {"kode": 0, "nama": 1, "alias": 2}


def pieces(text):
    """Teks utuh + bagian-bagiannya, sudah dinormalisasi, tanpa duplikat dan tanpa bagian kosong."""
    raw = str(text or "").strip()
    out = [normalise(raw)] + [normalise(part) for part in SPLIT.split(raw)]
    return list(dict.fromkeys(p for p in out if p))


def manual_key(name):
    """Kunci stabil untuk mata kuliah yang tidak terpetakan: bergantung hanya pada nama ternormalisasi."""
    return "m-" + hashlib.sha1(normalise(name).encode()).hexdigest()[:12]


class CourseRegistry:
    """Indeks nama, alias, dan kode untuk satu kurikulum. ``curriculum`` boleh None (belum dipasang)."""

    def __init__(self, curriculum):
        self.curriculum = curriculum
        self.program = curriculum.program if curriculum else None
        self.courses = curriculum.courses if curriculum else {}
        self.by_text = {}
        if curriculum:
            for code, course in curriculum.courses.items():
                self.by_text.setdefault(("nama", normalise(course["name"])), set()).add(code)
                for alias in curriculum.aliases.get(code, []):
                    self.by_text.setdefault(("alias", normalise(alias)), set()).add(code)

    def candidates(self, *texts):
        """{kode: cara terbaik} dari semua teks."""
        found = {}

        def add(code, via):
            if via not in RANK:
                return
            if code not in found or RANK[via] < RANK[found[code]]:
                found[code] = via

        for text in texts:
            for token in CODE.findall(str(text or "")):
                if token.upper() in self.courses:
                    add(token.upper(), "kode")
            for piece in pieces(text):
                for via in ("nama", "alias"):
                    for code in self.by_text.get((via, piece), ()):
                        add(code, via)
        return found

    def resolve(self, *texts, link=None):
        """Hasil: {"status", "code", "candidates", "label"}.

        ``link`` = (kode, label) dari konfirmasi pengguna, atau None. Kode konfirmasi yang tidak ada lagi di
        kurikulum (dataset berganti) diabaikan dan ditandai ``stale`` agar pengguna memeriksanya lagi.
        """
        if not self.curriculum:
            return {"status": "tanpa-kurikulum", "code": None, "candidates": [], "stale": False}
        found = self.candidates(*texts)
        ordered = sorted(found, key=lambda c: (RANK[found[c]], self.courses[c]["name"], c))
        stale = False
        if link is not None:
            code = link[0]
            if code == "":
                return {"status": "manual", "code": None, "candidates": ordered, "stale": False}
            if code in self.courses:
                return {"status": "dikonfirmasi", "code": code, "candidates": ordered, "stale": False}
            stale = True
        if len(found) == 1:
            code = ordered[0]
            return {"status": found[code], "code": code, "candidates": ordered, "stale": stale}
        if found:
            return {"status": "ambigu", "code": None, "candidates": ordered, "stale": stale}
        return {"status": "tidak-terpetakan", "code": None, "candidates": [], "stale": stale}

    def search(self, query, limit=8):
        """Pilihan untuk konfirmasi manual: kode atau nama memuat kueri (hanya untuk MENAWARKAN, bukan memutuskan)."""
        q = normalise(query)
        if not q or not self.curriculum:
            return []
        hits = [code for code, course in self.courses.items()
                if q in normalise(course["name"]) or q in code.lower()
                or any(q in normalise(a) for a in self.curriculum.aliases.get(code, []))]
        return sorted(hits, key=lambda c: (self.courses[c]["semester"] or 99, self.courses[c]["name"]))[:limit]
