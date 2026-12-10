"""Mesin graf Roadmap Mata Kuliah: validasi data, penelusuran prasyarat, dan aturan perencanaan.

Arah kanonis setiap sisi adalah ``prasyarat -> mata kuliah yang bergantung``.
Semua fungsi di sini murni Python tanpa Flask supaya mudah diuji dan dijelaskan.

Hal penting yang sengaja dijaga:
- Relasi berasal dari kolom ``prerequisites`` di dataset. Relasi itu BELUM diverifikasi
  sebagai aturan resmi, jadi hasilnya selalu "perkiraan perencanaan", bukan keputusan resmi.
- Teks yang bukan kode mata kuliah (mis. "100 SKS") disimpan sebagai syarat tambahan,
  tidak pernah diubah menjadi simpul graf.
- Status yang tidak diisi berarti ``unknown`` (belum diketahui), bukan "belum diambil".
"""
from collections import deque
import json
import re
import unicodedata

STATUSES = ("unknown", "not_started", "planned", "in_progress", "passed")
STATUS_LABELS = {
    "unknown": "Belum diketahui",
    "not_started": "Belum diambil",
    "planned": "Direncanakan",
    "in_progress": "Sedang diambil",
    "passed": "Lulus",
}
EVALUATION_LABELS = {
    "no_listed": "Tidak ada prasyarat mata kuliah tercantum",
    "listed_met": "Prasyarat tercantum tampak terpenuhi",
    "listed_unmet": "Prasyarat tercantum belum terpenuhi",
    "insufficient": "Informasi belum cukup",
    "review": "Syarat tambahan perlu ditinjau",
}
ELECTIVE_STATE = "Pilihan"
CODE_PATTERN = re.compile(r"^[A-Z0-9]{4,16}$")
CREDIT_TEXT = re.compile(r"(\d{1,3})\s*SKS", re.IGNORECASE)
MAX_PLAN_SEMESTER = 14
CORE_ROWS = 6            # simpul per kolom semester sebelum kolom dianggap padat
ELECTIVE_ROWS = 6        # simpul pilihan per kolom (di luar baris judul klaster)
FOCUS_ROWS = 9           # simpul per kolom pada tampilan fokus


class CurriculumError(ValueError):
    """Dataset tidak bisa dipakai sama sekali (bukan sekadar peringatan)."""


# --------------------------------------------------------------------------- teks
def normalise(text):
    """Huruf kecil, tanpa aksen, '&' dibaca 'dan', tanda baca menjadi spasi."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower().replace("&", " dan ")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _no_duplicate_keys(pairs):
    """object_pairs_hook untuk json: kunci ganda biasanya hilang diam-diam, di sini dicatat."""
    result, duplicates = {}, []
    for key, value in pairs:
        if key in result:
            duplicates.append(key)
        result[key] = value
    if duplicates:
        result["__duplicate_keys__"] = duplicates
    return result


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle, object_pairs_hook=_no_duplicate_keys)


# --------------------------------------------------------------------------- graf
class CourseGraph:
    """Graf berarah sederhana dengan daftar ketetanggaan maju dan mundur.

    ``after[a]``  = mata kuliah yang langsung membutuhkan a (a -> b).
    ``before[b]`` = prasyarat langsung dari b.
    Semua daftar diurutkan agar hasil penelusuran selalu sama (deterministik).
    """

    def __init__(self, codes, edges):
        self.codes = sorted(set(codes))
        self.after = {code: [] for code in self.codes}
        self.before = {code: [] for code in self.codes}
        self.edges = []
        for source, target in sorted(set(edges)):
            if source not in self.after or target not in self.after:
                raise CurriculumError(f"Sisi {source} -> {target} merujuk kode yang tidak ada.")
            if source == target:
                raise CurriculumError(f"Sisi {source} -> {target} menunjuk dirinya sendiri.")
            self.after[source].append(target)
            self.before[target].append(source)
            self.edges.append((source, target))

    # --- relasi langsung
    def direct_prerequisites(self, code):
        return list(self.before[code])

    def direct_dependents(self, code):
        return list(self.after[code])

    # --- breadth-first search
    def distances(self, start, forward=True):
        """BFS dari ``start``. Hasil: {kode: jarak terpendek} tanpa ``start`` sendiri.

        ``forward=True`` menelusuri mata kuliah yang dibuka (hilir),
        ``forward=False`` menelusuri prasyarat (hulu). Himpunan ``seen`` mencegah
        perulangan tanpa akhir walaupun dataset ternyata memiliki siklus.
        """
        neighbours = self.after if forward else self.before
        seen = {start: 0}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for nxt in neighbours[current]:
                if nxt not in seen:
                    seen[nxt] = seen[current] + 1
                    queue.append(nxt)
        del seen[start]
        return seen

    def prerequisites(self, code):
        """Semua prasyarat langsung dan tidak langsung beserta jaraknya."""
        return self.distances(code, forward=False)

    def dependents(self, code):
        """Semua mata kuliah yang (langsung atau tidak) bergantung pada ``code``."""
        return self.distances(code, forward=True)

    def reachable(self, source, target):
        return source != target and target in self.dependents(source)

    # --- analisis yang dipakai ulang (Simulasi v2.1; disiapkan untuk bottleneck v2.2 dan bidang v2.3)
    def bfs_tree(self, start, forward=True, within=None, stop=None):
        """BFS yang juga mencatat induk setiap simpul. Hasil: (jarak, induk), termasuk ``start``.

        ``within``: himpunan kode opsional; penelusuran tidak keluar dari subgraf itu.
        ``stop``:   himpunan kode yang dicapai tetapi tidak diteruskan (``start`` selalu diteruskan).
        Induk dari simpul yang pertama kali dicapai memberi SATU jalur terpendek yang
        deterministik, tanpa mendaftar semua jalur yang mungkin.
        """
        neighbours = self.after if forward else self.before
        dist, parent = {start: 0}, {start: None}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current != start and stop is not None and current in stop:
                continue
            for nxt in neighbours[current]:
                if nxt in dist or (within is not None and nxt not in within):
                    continue
                dist[nxt] = dist[current] + 1
                parent[nxt] = current
                queue.append(nxt)
        return dist, parent

    @staticmethod
    def path_in_tree(parent, target):
        """Jalur dari akar pohon BFS ke ``target`` (urut arah penelusuran), atau None."""
        if target not in parent:
            return None
        path = [target]
        while parent[path[-1]] is not None:
            path.append(parent[path[-1]])
        return path[::-1]

    def reach_union(self, sources, forward=True, within=None, stop=None):
        """Gabungan simpul yang terjangkau dari beberapa sumber, tanpa hitung ganda.

        Hasil: {kode: {"distance": jarak terkecil, "via": sumber terdekat,
                       "sources": {sumber: jarak}, "path": jalur wakil dari ``via``}}.
        Sumber hanya masuk hasil bila dijangkau dari sumber LAIN. Kompleksitas
        O(k·(V+E)) untuk k sumber; tiap simpul tercatat sekali.
        """
        result = {}
        for source in dict.fromkeys(sources):
            dist, parent = self.bfs_tree(source, forward, within, stop)
            for code, d in dist.items():
                if code == source:
                    continue
                entry = result.get(code)
                if entry is None or d < entry["distance"]:
                    previous = entry["sources"] if entry else {}
                    entry = result[code] = {"distance": d, "via": source, "sources": previous,
                                            "path": self.path_in_tree(parent, code)}
                entry["sources"][source] = d
        return result

    def induced_edges(self, codes):
        """Sisi asli yang kedua ujungnya ada di ``codes`` (subgraf terinduksi)."""
        keep = set(codes)
        return [(s, t) for s, t in self.edges if s in keep and t in keep]

    def dependency_counts(self, code):
        """Jumlah relasi langsung dan total (langsung + tidak langsung) ke hulu dan hilir."""
        up, down = self.prerequisites(code), self.dependents(code)
        return {"up_direct": sum(d == 1 for d in up.values()), "up_total": len(up),
                "down_direct": sum(d == 1 for d in down.values()), "down_total": len(down)}

    def shortest_path(self, source, target):
        """Jalur ketergantungan terpendek source -> target, atau None jika tidak ada."""
        if source == target:
            return [source]
        parent = {source: None}
        queue = deque([source])
        while queue:
            current = queue.popleft()
            for nxt in self.after[current]:
                if nxt in parent:
                    continue
                parent[nxt] = current
                if nxt == target:
                    path = [target]
                    while parent[path[-1]] is not None:
                        path.append(parent[path[-1]])
                    return path[::-1]
                queue.append(nxt)
        return None

    def count_paths(self, source, target):
        """(jumlah jalur terpendek, jumlah semua jalur). Semua jalur hanya dihitung bila graf asiklik."""
        dist = {source: 0}
        ways = {source: 1}
        queue = deque([source])
        while queue:
            current = queue.popleft()
            for nxt in self.after[current]:
                if nxt not in dist:
                    dist[nxt] = dist[current] + 1
                    ways[nxt] = 0
                    queue.append(nxt)
                if dist[nxt] == dist[current] + 1:
                    ways[nxt] += ways[current]
        shortest = ways.get(target, 0) if target != source else 1
        order = self.topological_order()
        if order is None:
            return shortest, None
        total = {code: 0 for code in self.codes}
        total[source] = 1
        for code in order:
            for nxt in self.after[code]:
                total[nxt] += total[code]
        return shortest, total[target]

    # --- struktur graf
    def find_cycle(self):
        """Cari satu siklus dengan DFS iteratif (tanpa rekursi). None jika graf asiklik."""
        state = {code: 0 for code in self.codes}       # 0 belum, 1 sedang di tumpukan, 2 selesai
        for root in self.codes:
            if state[root]:
                continue
            stack = [(root, iter(self.after[root]))]
            path = [root]
            state[root] = 1
            while stack:
                node, children = stack[-1]
                child = next(children, None)
                if child is None:
                    state[node] = 2
                    stack.pop()
                    path.pop()
                elif state[child] == 1:
                    return path[path.index(child):] + [child]
                elif state[child] == 0:
                    state[child] = 1
                    stack.append((child, iter(self.after[child])))
                    path.append(child)
        return None

    def topological_order(self):
        """Urutan Kahn: prasyarat selalu sebelum mata kuliah lanjutannya. None jika ada siklus."""
        incoming = {code: len(self.before[code]) for code in self.codes}
        ready = sorted(code for code, count in incoming.items() if count == 0)
        order = []
        while ready:
            code = ready.pop(0)
            order.append(code)
            for nxt in self.after[code]:
                incoming[nxt] -= 1
                if incoming[nxt] == 0:
                    ready.append(nxt)
                    ready.sort()
        return order if len(order) == len(self.codes) else None

    def classify(self, origin, other):
        """Hubungan ``other`` terhadap ``origin`` dari sudut pandang ``origin``."""
        if origin == other:
            return "self"
        up = self.prerequisites(origin)
        if other in up:
            return "direct_prerequisite" if up[other] == 1 else "indirect_prerequisite"
        down = self.dependents(origin)
        if other in down:
            return "direct_dependent" if down[other] == 1 else "indirect_dependent"
        return "unrelated"

    def longest_depths(self, code, forward):
        """Panjang jalur TERPANJANG dari/ke ``code`` di subgraf terkait (untuk tata letak fokus).

        Jarak terpendek dipakai untuk informasi; jarak terpanjang hanya untuk menyusun
        kolom agar setiap sisi selalu bergerak ke kanan. Bila ada siklus, kembali ke BFS.
        """
        related = self.distances(code, forward)
        order = self.topological_order()
        if order is None:
            return related
        if not forward:
            order = order[::-1]
        neighbours = self.after if forward else self.before
        depth = {code: 0}
        for node in order:
            if node not in depth:
                continue
            for nxt in neighbours[node]:
                if nxt in related:
                    depth[nxt] = max(depth.get(nxt, 0), depth[node] + 1)
        depth.pop(code)
        return depth


# --------------------------------------------------------------------------- dataset
def _text_list(value):
    return [str(item) for item in value if isinstance(item, (str, int, float)) and str(item).strip()] \
        if isinstance(value, list) else []


def is_elective(course):
    return course["state"] == ELECTIVE_STATE


class Curriculum:
    """Kurikulum yang sudah divalidasi: data mata kuliah + graf + laporan validasi."""

    def __init__(self, program, program_name, metadata, courses, graph, report, aliases):
        self.program = program
        self.program_name = program_name
        self.metadata = metadata
        self.courses = courses
        self.graph = graph
        self.report = report
        self.aliases = aliases

    @property
    def codes(self):
        return list(self.courses)

    def course(self, code):
        return self.courses.get(code)

    def search(self, query, limit=20):
        return search_courses(self, query, limit)


def _course_issue(issues, code, message):
    issues.append(f"{code}: {message}")


def build_curriculum(raw, aliases=None):
    """Validasi data mentah lalu bangun ``Curriculum``.

    Kesalahan fatal (bukan objek, tanpa mata kuliah) memunculkan ``CurriculumError``.
    Kesalahan per mata kuliah atau per sisi dicatat di ``report["errors"]`` dan
    bagian yang rusak dikeluarkan dari graf, sehingga halaman tetap bisa dibuka.
    """
    if not isinstance(raw, dict):
        raise CurriculumError("Dataset harus berupa objek JSON.")
    errors, warnings = [], []
    if raw.get("__duplicate_keys__"):
        errors.append("Kunci ganda di tingkat atas: " + ", ".join(raw["__duplicate_keys__"]))
    metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    if not metadata:
        warnings.append("Metadata sumber tidak ada.")
    for key in ("program", "program_name", "source_url"):
        if metadata and not metadata.get(key):
            warnings.append(f"Metadata '{key}' kosong.")

    source_courses = raw.get("courses")
    if isinstance(source_courses, dict):
        if source_courses.get("__duplicate_keys__"):
            errors.append("Kode mata kuliah ganda: " + ", ".join(sorted(set(source_courses["__duplicate_keys__"]))))
        entries = [(key, value) for key, value in source_courses.items() if key != "__duplicate_keys__"]
    elif isinstance(source_courses, list):
        entries = [(None, value) for value in source_courses]
    else:
        raise CurriculumError("Dataset tidak memiliki daftar 'courses'.")
    if not entries:
        raise CurriculumError("Dataset tidak memiliki mata kuliah.")

    courses = {}
    for key, item in entries:
        if not isinstance(item, dict):
            errors.append(f"Entri {key or '?'} bukan objek dan dilewati.")
            continue
        code = str(item.get("code") or key or "").strip()
        if not CODE_PATTERN.match(code):
            errors.append(f"Kode '{code}' tidak valid dan dilewati.")
            continue
        if key is not None and key != code:
            _course_issue(errors, code, f"kunci '{key}' berbeda dengan kode.")
        if code in courses:
            errors.append(f"Kode mata kuliah ganda: {code}")
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            _course_issue(errors, code, "nama kosong; dilewati.")
            continue
        credits = item.get("credits")
        if type(credits) is not int or not 0 <= credits <= 24:
            _course_issue(warnings, code, "SKS tidak valid; ditampilkan sebagai tidak diketahui.")
            credits = None
        semester = item.get("semester")
        if semester is not None and (type(semester) is not int or not 1 <= semester <= MAX_PLAN_SEMESTER):
            _course_issue(warnings, code, "semester tidak valid; dianggap tidak ditentukan.")
            semester = None
        state = str(item.get("state") or "").strip() or "Tidak diketahui"
        group = str(item.get("semester_group") or ("pilihan" if state == ELECTIVE_STATE else semester or ""))
        if state == ELECTIVE_STATE and semester is not None:
            _course_issue(warnings, code, "mata kuliah pilihan memiliki semester; semester tetap ditampilkan sebagai rekomendasi sumber.")
        if state != ELECTIVE_STATE and semester is None:
            _course_issue(warnings, code, "mata kuliah wajib tanpa semester rekomendasi.")
        if semester is not None and group != str(semester):
            _course_issue(warnings, code, f"semester_group '{group}' tidak sama dengan semester {semester}.")
        academic = item.get("academic") if isinstance(item.get("academic"), dict) else {}
        courses[code] = {
            "code": code,
            "name": name.strip(),
            "credits": credits,
            "state": state,
            "elective": state == ELECTIVE_STATE,
            "semester": semester,
            "semester_group": group,
            "cluster": item.get("elective_cluster") if isinstance(item.get("elective_cluster"), str) else None,
            "raw_prerequisites": _text_list(item.get("prerequisites")),
            "academic": {
                "description": academic.get("description") if isinstance(academic.get("description"), str) else "",
                "topics": _text_list(academic.get("topics")),
                "outcomes": _text_list(academic.get("learningOutcomes")),
                "sub_outcomes": _text_list(academic.get("sublearningOutcomes")),
                "resources": _text_list(academic.get("resources")),
            },
            "_source": item,
        }

    # Sisi langsung diturunkan dari kolom prerequisites yang berupa kode mata kuliah.
    edges = set()
    for code, course in courses.items():
        extra, seen = [], set()
        for text in course["raw_prerequisites"]:
            token = text.strip()
            if token in courses:
                if token == code:
                    _course_issue(errors, code, "menjadi prasyarat dirinya sendiri; sisi dibuang.")
                elif (token, code) in edges:
                    _course_issue(warnings, code, f"prasyarat {token} tercantum lebih dari sekali.")
                else:
                    edges.add((token, code))
            elif CODE_PATTERN.match(token) and not CREDIT_TEXT.search(token):
                _course_issue(errors, code, f"prasyarat {token} tidak ada di dataset; tidak dibuat sisi.")
                extra.append(token)
            elif token not in seen:
                extra.append(token)
            seen.add(token)
        course["extra_requirements"] = extra
        numbers = [int(match) for text in extra for match in CREDIT_TEXT.findall(text)]
        course["minimum_credits"] = max(numbers) if numbers else None

    graph = CourseGraph(courses, edges)
    cycle = graph.find_cycle()
    if cycle:
        errors.append("Siklus prasyarat ditemukan: " + " -> ".join(cycle))

    checks = _cross_check(raw, courses, graph, errors, warnings)
    program = str(metadata.get("program") or "KURIKULUM")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", program):
        program = "KURIKULUM"
    report = {"errors": errors, "warnings": warnings, "checks": checks, "acyclic": cycle is None}
    for course in courses.values():
        course.pop("_source")
    return Curriculum(program, str(metadata.get("program_name") or program), metadata, courses,
                      graph, report, clean_aliases(aliases or {}, courses))


def _cross_check(raw, courses, graph, errors, warnings):
    """Bandingkan relasi yang dihitung ulang dengan kolom turunan di dataset (jika ada)."""
    checks = {}
    mismatches = []
    for code, course in courses.items():
        source = course["_source"]
        up = graph.prerequisites(code)
        down = graph.dependents(code)
        expected = {
            "prerequisites_direct": sorted(c for c, d in up.items() if d == 1),
            "prerequisites_indirect": sorted(c for c, d in up.items() if d > 1),
            "unlocks_direct": sorted(c for c, d in down.items() if d == 1),
            "unlocks_indirect": sorted(c for c, d in down.items() if d > 1),
        }
        for field, value in expected.items():
            if field in source and sorted(_text_list(source[field])) != value:
                mismatches.append(f"{code}.{field}")
        for field, value in (("upstream_distance", up), ("downstream_distance", down)):
            if isinstance(source.get(field), dict) and source[field] != value:
                mismatches.append(f"{code}.{field}")
        if "minimum_credits" in source and source["minimum_credits"] != course["minimum_credits"]:
            mismatches.append(f"{code}.minimum_credits")
        if "extra_requirements" in source and _text_list(source["extra_requirements"]) != course["extra_requirements"]:
            mismatches.append(f"{code}.extra_requirements")
    checks["derived_fields_match"] = not mismatches
    if mismatches:
        warnings.append("Kolom turunan berbeda dari hasil hitung ulang: " + ", ".join(mismatches[:12])
                        + (" …" if len(mismatches) > 12 else ""))

    listed_edges = raw.get("edges")
    if isinstance(listed_edges, list):
        pairs = [(e.get("from_code"), e.get("to_code")) for e in listed_edges if isinstance(e, dict)]
        duplicates = len(pairs) - len(set(pairs))
        if duplicates:
            warnings.append(f"Daftar edges memuat {duplicates} sisi ganda.")
        unknown = [p for p in set(pairs) if p[0] not in courses or p[1] not in courses]
        if unknown:
            errors.append(f"Daftar edges merujuk {len(unknown)} kode yang tidak ada.")
        checks["edges_match"] = set(pairs) == set(graph.edges)
        if not checks["edges_match"]:
            warnings.append("Daftar edges berbeda dari sisi yang diturunkan dari kolom prerequisites.")

    pair_counts = [graph.dependents(code) for code in courses]
    computed = {
        "courses": len(courses),
        "mandatory": sum(not c["elective"] for c in courses.values()),
        "electives": sum(c["elective"] for c in courses.values()),
        "direct_edges": len(graph.edges),
        "indirect_pairs": sum(1 for down in pair_counts for d in down.values() if d > 1),
        "reachable_pairs": sum(len(down) for down in pair_counts),
        "courses_with_extra_requirements": sum(bool(c["extra_requirements"]) for c in courses.values()),
        "academic_records": sum(bool(c["academic"]["description"] or c["academic"]["topics"]) for c in courses.values()),
        "mandatory_credits_listed": sum(c["credits"] or 0 for c in courses.values() if not c["elective"]),
    }
    checks["statistics"] = computed
    stated = raw.get("statistics") if isinstance(raw.get("statistics"), dict) else {}
    different = [key for key, value in computed.items() if key in stated and stated[key] != value]
    checks["statistics_match"] = not different
    if different:
        warnings.append("Statistik dataset berbeda dengan hitung ulang: " + ", ".join(different))

    groups = raw.get("semester_groups")
    if isinstance(groups, dict):
        listed = {}
        for group, codes in groups.items():
            for code in codes if isinstance(codes, list) else []:
                listed.setdefault(code, []).append(str(group))
        wrong = sorted(code for code, course in courses.items() if listed.get(code) != [course["semester_group"]])
        extra = sorted(set(listed) - set(courses))
        checks["semester_groups_match"] = not wrong and not extra
        if wrong or extra:
            warnings.append("semester_groups tidak konsisten untuk: " + ", ".join((wrong + extra)[:12]))
    return checks


def clean_aliases(aliases, courses):
    """Alias pencarian hanya dipakai bila kodenya ada; alias yang dipakai dua kode dibuang."""
    owners = {}
    for code, names in aliases.items():
        if code in courses and isinstance(names, list):
            for name in names:
                if isinstance(name, str) and normalise(name):
                    owners.setdefault(normalise(name), set()).add(code)
    result = {}
    for code, names in aliases.items():
        if code in courses and isinstance(names, list):
            kept = [n for n in names if isinstance(n, str) and owners.get(normalise(n)) == {code}]
            if kept:
                result[code] = kept
    return result


def load_curriculum(path, aliases_path=None):
    raw = read_json(path)
    aliases = {}
    if aliases_path:
        try:
            alias_data = read_json(aliases_path)
        except (OSError, ValueError):
            alias_data = {}
        program = (raw.get("metadata") or {}).get("program") if isinstance(raw, dict) else None
        aliases = alias_data.get(program, {}) if isinstance(alias_data, dict) else {}
    return build_curriculum(raw, aliases)


# --------------------------------------------------------------------------- pencarian & filter
def search_courses(curriculum, query, limit=20):
    """Urutkan kode mata kuliah menurut kecocokan dengan kata kunci.

    Kode persis > alias persis > nama persis > awalan kode > awalan nama/alias >
    semua kata ada sebagai awalan kata > potongan teks. Hasil seri diurutkan menurut nama.
    """
    needle = normalise(query)
    if not needle:
        return []
    words = needle.split()
    compact = needle.replace(" ", "")
    ranked = []
    for code, course in curriculum.courses.items():
        code_n = code.lower()
        name_n = normalise(course["name"])
        alias_n = [normalise(a) for a in curriculum.aliases.get(code, [])]
        texts = [name_n] + alias_n
        tokens = {token for text in texts for token in text.split()}
        if compact == code_n:
            score = 100
        elif needle in alias_n or compact in (a.replace(" ", "") for a in alias_n):
            score = 95
        elif needle == name_n:
            score = 90
        elif code_n.startswith(compact):
            score = 80
        elif any(text.startswith(needle) for text in texts):
            score = 70
        elif all(any(token.startswith(word) for token in tokens) for word in words):
            score = 55
        elif any(needle in text for text in texts) or compact in code_n:
            score = 40
        else:
            continue
        ranked.append((-score, course["name"], code))
    ranked.sort()
    return [code for _, _, code in ranked[:limit]]


def filter_courses(curriculum, statuses, query="", semester="", kind="", cluster="", status=""):
    """Saringan daftar mata kuliah. Nilai kosong berarti tidak menyaring."""
    allowed = set(search_courses(curriculum, query, limit=len(curriculum.courses))) if normalise(query) else None
    result = []
    for code, course in curriculum.courses.items():
        if allowed is not None and code not in allowed:
            continue
        if semester == "pilihan" and not course["elective"]:
            continue
        if semester and semester != "pilihan" and str(course["semester"]) != semester:
            continue
        if kind == "wajib" and course["elective"]:
            continue
        if kind == "pilihan" and not course["elective"]:
            continue
        if cluster and course["cluster"] != cluster:
            continue
        if status and statuses.get(code, "unknown") != status:
            continue
        result.append(code)
    return result


# --------------------------------------------------------------------------- status & aturan
def clean_statuses(raw, curriculum):
    """Simpan hanya kode yang dikenal dan status yang sah; 'unknown' tidak perlu disimpan."""
    if not isinstance(raw, dict):
        return {}
    return {code: status for code, status in raw.items()
            if code in curriculum.courses and status in STATUSES and status != "unknown"}


def merge_statuses(current, incoming):
    """Gabungkan status dari sumber lain tanpa menimpa status yang sudah diisi."""
    merged = dict(current)
    added = 0
    for code, status in incoming.items():
        if merged.get(code, "unknown") == "unknown" and status != "unknown":
            merged[code] = status
            added += 1
    return merged, added


def recorded_credits(curriculum, statuses, wanted=("passed",)):
    """SKS dari mata kuliah DI DATASET dengan status tertentu. Ini batas bawah, bukan total resmi."""
    return sum(course["credits"] or 0 for code, course in curriculum.courses.items()
               if statuses.get(code, "unknown") in wanted)


def evaluate_course(curriculum, code, statuses, passed_credits=None):
    """Bandingkan prasyarat yang tercantum di sumber dengan status pribadi.

    Hasil berupa perkiraan perencanaan. Karena relasi di dataset belum diverifikasi
    sebagai aturan resmi, fungsi ini tidak pernah memutuskan "boleh mengambil" atau
    "terblokir" secara resmi. Satu prasyarat yang lulus tidak berarti semua terpenuhi.
    """
    course = curriculum.courses[code]
    prerequisites = curriculum.graph.direct_prerequisites(code)
    passed = [p for p in prerequisites if statuses.get(p, "unknown") == "passed"]
    unknown = [p for p in prerequisites if statuses.get(p, "unknown") == "unknown"]
    unmet = [p for p in prerequisites if p not in passed and p not in unknown]
    if passed_credits is None:
        passed_credits = recorded_credits(curriculum, statuses)

    if not prerequisites:
        state = "no_listed"
    elif unmet:
        state = "listed_unmet"
    elif unknown:
        state = "insufficient"
    else:
        state = "listed_met"

    credit_check = None
    if course["minimum_credits"] is not None:
        credit_check = {
            "minimum": course["minimum_credits"],
            "recorded": passed_credits,
            "met_by_record": passed_credits >= course["minimum_credits"],
        }
    needs_review = bool(course["extra_requirements"])
    if needs_review and state in ("no_listed", "listed_met"):
        state = "review"
    return {
        "state": state,
        "label": EVALUATION_LABELS[state],
        "passed": passed,
        "unknown": unknown,
        "unmet": unmet,
        "extra": list(course["extra_requirements"]),
        "credits": credit_check,
        "needs_review": needs_review,
        "verified": False,
    }


def evaluate_all(curriculum, statuses):
    credits = recorded_credits(curriculum, statuses)
    return {code: evaluate_course(curriculum, code, statuses, credits) for code in curriculum.courses}


def clean_plan(raw, curriculum):
    """Rencana = {kode: {"semester": 1..14, "prior": status sebelum direncanakan}}."""
    plan = {}
    if not isinstance(raw, dict):
        return plan
    for code, entry in raw.items():
        if code not in curriculum.courses or not isinstance(entry, dict):
            continue
        semester = entry.get("semester")
        if type(semester) is int and 1 <= semester <= MAX_PLAN_SEMESTER:
            prior = entry.get("prior") if entry.get("prior") in STATUSES else "unknown"
            plan[code] = {"semester": semester, "prior": prior}
    return plan


def analyse_plan(curriculum, plan, statuses, target_credits=None):
    """Periksa rencana semester terhadap prasyarat yang tercantum.

    Mengembalikan ringkasan per semester (SKS nyata) dan catatan per mata kuliah.
    Target SKS adalah preferensi pribadi, bukan batas resmi.
    """
    semesters = {}
    for code, entry in plan.items():
        semesters.setdefault(entry["semester"], []).append(code)
    passed_credits = recorded_credits(curriculum, statuses)
    notes = {}
    for code, entry in plan.items():
        semester = entry["semester"]
        course = curriculum.courses[code]
        items = []
        for prerequisite in curriculum.graph.direct_prerequisites(code):
            status = statuses.get(prerequisite, "unknown")
            placed = plan.get(prerequisite, {}).get("semester")
            name = curriculum.courses[prerequisite]["name"]
            if status == "passed":
                items.append(("ok", prerequisite, f"{name} sudah lulus."))
            elif placed is not None and placed < semester:
                items.append(("conditional", prerequisite, f"{name} direncanakan lebih dulu (semester {placed}); bergantung pada kelulusannya."))
            elif placed == semester:
                items.append(("warning", prerequisite, f"{name} direncanakan di semester yang sama."))
            elif placed is not None:
                items.append(("warning", prerequisite, f"{name} baru direncanakan di semester {placed}, setelah mata kuliah ini."))
            elif status == "in_progress":
                items.append(("conditional", prerequisite, f"{name} sedang diambil; bergantung pada kelulusannya."))
            elif status == "unknown":
                items.append(("unknown", prerequisite, f"Status {name} belum diketahui."))
            else:
                items.append(("warning", prerequisite, f"{name} belum lulus dan belum masuk rencana."))
        if course["extra_requirements"]:
            text = "; ".join(course["extra_requirements"])
            items.append(("review", None, f"Syarat tambahan dari sumber perlu ditinjau: {text}."))
        if course["minimum_credits"] is not None:
            before = passed_credits + sum(
                curriculum.courses[c]["credits"] or 0 for c, e in plan.items()
                if e["semester"] < semester and statuses.get(c, "unknown") != "passed")
            items.append(("review", None,
                          f"SKS lulus tercatat ditambah rencana sebelum semester ini: {before} dari {course['minimum_credits']} SKS. "
                          "SKS di luar roadmap tidak ikut terhitung."))
        notes[code] = items
    summary = []
    for semester in sorted(semesters):
        codes = sorted(semesters[semester], key=lambda c: (curriculum.courses[c]["elective"], curriculum.courses[c]["name"]))
        credits = sum(curriculum.courses[c]["credits"] or 0 for c in codes)
        summary.append({
            "semester": semester,
            "codes": codes,
            "credits": credits,
            "unknown_credits": sum(curriculum.courses[c]["credits"] is None for c in codes),
            "over_target": target_credits is not None and credits > target_credits,
            "warnings": sum(1 for c in codes for kind, *_ in notes[c] if kind in ("warning", "unknown")),
        })
    return {"semesters": summary, "notes": notes,
            "total_credits": sum(s["credits"] for s in summary), "target": target_credits}


def progress_summary(curriculum, statuses):
    counts = {status: 0 for status in STATUSES}
    for code in curriculum.courses:
        counts[statuses.get(code, "unknown")] += 1
    mandatory = [c for c in curriculum.courses.values() if not c["elective"]]
    return {
        "counts": counts,
        "known": len(curriculum.courses) - counts["unknown"],
        "passed_credits": recorded_credits(curriculum, statuses),
        "mandatory_passed": sum(statuses.get(c["code"]) == "passed" for c in mandatory),
        "mandatory_total": len(mandatory),
        "mandatory_credits": sum(c["credits"] or 0 for c in mandatory),
        "mandatory_credits_passed": sum(c["credits"] or 0 for c in mandatory if statuses.get(c["code"]) == "passed"),
    }


# --------------------------------------------------------------------------- tata letak
def _place_rows(targets, height):
    """Beri baris unik 0..height-1 yang sedekat mungkin dengan baris sasaran (sudah urut)."""
    rows = []
    for target in targets:
        rows.append(max(rows[-1] + 1 if rows else 0, int(round(target))))
    limit = max(height, len(rows))
    for index in range(len(rows) - 1, -1, -1):
        ceiling = limit - (len(rows) - index)
        if index + 1 < len(rows):
            ceiling = min(ceiling, rows[index + 1] - 1)
        rows[index] = min(rows[index], ceiling)
    return rows


def overview_layout(curriculum):
    """Tata letak deterministik: kolom semester untuk mata kuliah wajib, pita klaster untuk pilihan.

    Setiap simpul mendapat sel grid (band, col, row) yang unik sehingga simpul tidak
    mungkin bertumpuk. Urutan di dalam kolom memakai heuristik barycenter (rata-rata
    posisi tetangga) untuk mengurangi persilangan garis.
    """
    graph = curriculum.graph
    core = [c for c in curriculum.courses.values() if not c["elective"]]
    semesters = sorted({c["semester"] for c in core if c["semester"] is not None})
    columns = [[c["code"] for c in core if c["semester"] == s] for s in semesters]
    undated = [c["code"] for c in core if c["semester"] is None]
    labels = [f"Semester {s}" for s in semesters]
    if undated:
        columns.append(undated)
        labels.append("Tanpa semester")
    for column in columns:
        column.sort(key=lambda code: curriculum.courses[code]["name"])
    column_of = {code: index for index, column in enumerate(columns) for code in column}
    height = max([CORE_ROWS] + [len(column) for column in columns])

    position = {}
    def refresh():
        for column in columns:
            for index, code in enumerate(column):
                position[code] = index
    refresh()
    for _ in range(6):
        for forward in (True, False):
            order = range(1, len(columns)) if forward else range(len(columns) - 2, -1, -1)
            for index in order:
                column = columns[index]
                def centre(code):
                    near = graph.before[code] if forward else graph.after[code]
                    near = [n for n in near if n in column_of and column_of[n] != index]
                    if not near:
                        return position[code]
                    return sum(position[n] for n in near) / len(near)
                column.sort(key=lambda code: (centre(code), position[code], code))
                refresh()

    rows = {}
    for index, column in enumerate(columns):
        targets = []
        for code in column:
            near = [n for n in graph.before[code] + graph.after[code] if n in column_of and column_of[n] != index]
            targets.append(sum(rows.get(n, position[n]) for n in near) / len(near) if near else None)
        # Kolom tanpa tetangga diletakkan di tengah tinggi grid.
        offset = (height - len(column)) / 2
        filled = [t if t is not None else offset + i for i, t in enumerate(targets)]
        for i in range(1, len(filled)):
            filled[i] = max(filled[i], filled[i - 1])
        for code, row in zip(column, _place_rows(filled, height)):
            rows[code] = row
    # v4.0: geser seluruh pita ke atas bila baris teratas kosong di SEMUA kolom (kurikulum kecil atau
    # kolom yang dipusatkan meninggalkan ruang kosong di bawah kepala semester). Posisi relatif tetap.
    shift = min(rows.values(), default=0)
    if shift:
        rows = {code: row - shift for code, row in rows.items()}
    nodes = {code: {"band": "core", "col": column_of[code], "row": rows[code]} for code in column_of}
    core_rows = max([height - shift] + [r + 1 for r in rows.values()])

    # Pita pilihan: klaster disusun menurut rata-rata kolom prasyaratnya.
    clusters = {}
    for course in curriculum.courses.values():
        if course["elective"]:
            clusters.setdefault(course["cluster"] or "Tanpa klaster", []).append(course["code"])
    def anchor(code):
        near = [n for n in graph.before[code] if n in nodes]
        if not near:
            return (len(columns), height)
        return (sum(nodes[n]["col"] for n in near) / len(near), sum(nodes[n]["row"] for n in near) / len(near))
    ordered = sorted(clusters.items(), key=lambda item: (
        sum(anchor(c)[0] for c in item[1]) / len(item[1]), -len(item[1]), item[0]))
    headers = []
    col, used = 0, 0
    capacity = ELECTIVE_ROWS + 1
    for name, codes in ordered:
        codes.sort(key=lambda c: (anchor(c), curriculum.courses[c]["name"]))
        if len(codes) + 1 <= capacity - used and used:
            start_row = used
        else:
            if used:
                col += 1
            start_row = 0
        chunks = -(-len(codes) // ELECTIVE_ROWS)
        size = -(-len(codes) // chunks)
        headers.append({"label": name, "count": len(codes), "col": col, "row": start_row, "span": chunks})
        for index, code in enumerate(codes):
            chunk, slot = divmod(index, size)
            nodes[code] = {"band": "elective", "col": col + chunk, "row": start_row + 1 + slot}
        if chunks > 1:
            col += chunks - 1
            used = capacity
        else:
            used = start_row + 1 + len(codes)
    elective_cols = col + 1 if clusters else 0
    elective_rows = max([0] + [n["row"] + 1 for n in nodes.values() if n["band"] == "elective"])
    return {
        "nodes": nodes,
        "columns": labels,
        "core_rows": core_rows,
        "elective_cols": elective_cols,
        "elective_rows": elective_rows,
        "clusters": headers,
    }


def focus_layout(curriculum, code):
    """Tata letak tampilan fokus: hulu di kiri, mata kuliah terpilih di tengah, hilir di kanan.

    Kolom memakai kedalaman TERPANJANG agar setiap sisi bergerak ke kanan. Kolom yang
    terlalu tinggi dipecah menjadi beberapa sub-kolom.
    Hasil: {kode: [kolom, baris, tinggi kolom, lapisan]}; lapisan < 0 = hulu, > 0 = hilir.
    """
    graph = curriculum.graph
    up = graph.longest_depths(code, forward=False)
    down = graph.longest_depths(code, forward=True)
    layers = {}
    for other, depth in up.items():
        layers.setdefault(-depth, []).append(other)
    for other, depth in down.items():
        layers.setdefault(depth, []).append(other)
    layers[0] = [code]
    result, column = {}, 0
    for layer in sorted(layers):
        members = sorted(layers[layer], key=lambda c: (curriculum.courses[c]["elective"],
                                                       curriculum.courses[c]["semester"] or 99,
                                                       curriculum.courses[c]["name"]))
        chunks = -(-len(members) // FOCUS_ROWS)
        size = -(-len(members) // chunks)
        for index, other in enumerate(members):
            chunk, row = divmod(index, size)
            height = min(size, len(members) - chunk * size)
            result[other] = [column + chunk, row, height, layer]
        column += chunks
    return result
