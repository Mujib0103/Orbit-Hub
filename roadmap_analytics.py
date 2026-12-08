"""Orbit Academic Intelligence: analisis pengaruh struktural (bottleneck) Roadmap Mata Kuliah.

Pertanyaan utamanya: mata kuliah mana yang membentuk perjalanan akademikku, dan mengapa?

Dua jenis analisis sengaja dipisah:
1. Analisis STRUKTURAL: hanya graf prasyarat dari dataset. Tidak bergantung pada status siapa pun,
   tidak berhenti di mata kuliah yang sudah lulus, jadi hasilnya sama untuk semua pengguna dan
   boleh disimpan di cache per dataset.
2. Analisis PRIBADI: status dan rencana pengguna yang sedang aktif ditumpangkan di atas graf.
   Penelusurannya memakai aturan Simulation Lab (v2.1): mata kuliah yang sudah lulus dicapai tetapi
   tidak diteruskan. Hasil ini tidak pernah disimpan atau dibagi antarpengguna.

Arah sisi tetap ``prasyarat -> mata kuliah lanjutan``. Semua fungsi murni Python (tanpa Flask,
tanpa basis data, tanpa pustaka graf) supaya mudah diuji dan dijelaskan.

Definisi ukuran (V = jumlah mata kuliah dalam cakupan, E = jumlah sisi):
- Turunan langsung       : banyak mata kuliah yang langsung mencantumkan X sebagai prasyarat (out-degree).
- Jangkauan hilir        : banyak mata kuliah UNIK yang terjangkau dari X lewat satu atau lebih sisi
                           (X sendiri tidak dihitung). BFS dengan himpunan "sudah dikunjungi", O(V+E) per X.
- Turunan tidak langsung : jangkauan hilir dikurangi turunan langsung (jaraknya 2 langkah atau lebih).
- Prasyarat langsung/total: hal yang sama ke arah hulu. Mengukur kebutuhan struktural, bukan kesulitan.
- Perantara (betweenness): untuk setiap pasangan berurutan (s, t) dengan s != X != t yang memiliki jalur,
  pecahan jalur terpendek s -> t yang melewati X, dijumlahkan. Algoritma Brandes (2001) untuk graf
  berarah tanpa bobot, O(V·E), tanpa mendaftar semua jalur. Nilai ternormalisasi = nilai mentah /
  ((V-1)(V-2)) bila V > 2, dan 0 bila V <= 2 (tidak ada pasangan yang bisa dilewati).
- Kedalaman              : panjang rantai prasyarat TERPANJANG yang berakhir di X (hulu) atau dimulai dari X
                           (hilir), dalam langkah (sisi), bukan semester. Hanya bila graf asiklik:
                           urutan topologis + pemrograman dinamis, O(V+E).
- Turunan wajib/pilihan  : jangkauan hilir dipisah menurut klasifikasi di dataset.

Semua ukuran adalah sifat graf hasil ekstraksi yang belum diverifikasi. Ukuran itu tidak menyatakan
kesulitan, peluang gagal, lama studi, atau kelayakan registrasi resmi.
"""
from collections import Counter, deque
from fractions import Fraction

from roadmap_engine import STATUS_LABELS, CourseGraph, analyse_plan, evaluate_course

LEVELS = 4                 # tingkat warna di atas nol; batasnya berlipat dua (lihat heat_scale), bukan persentil
SCOPES = {"semua": "Seluruh kurikulum", "wajib": "Mata kuliah wajib saja"}
DEFAULT_SCOPE = "semua"
DEFAULT_METRIC = "jangkauan"
METRICS = {
    "jangkauan": {
        "label": "Jangkauan hilir", "unit": "turunan", "field": "down_total", "kind": "int",
        "question": "Berapa mata kuliah yang (langsung atau tidak) bergantung pada mata kuliah ini?",
        "definition": "Banyak mata kuliah unik yang terjangkau lewat rantai prasyarat, langsung maupun tidak. "
                      "Jalur ganda ke mata kuliah yang sama dihitung sekali.",
    },
    "langsung": {
        "label": "Turunan langsung", "unit": "langsung", "field": "down_direct", "kind": "int",
        "question": "Berapa mata kuliah yang langsung mencantumkannya sebagai prasyarat?",
        "definition": "Banyak mata kuliah yang mencantumkan mata kuliah ini sebagai prasyarat langsung.",
    },
    "perantara": {
        "label": "Peran penghubung", "unit": "pasangan", "field": "betweenness", "kind": "fraction",
        "question": "Seberapa sering mata kuliah ini berada di jalur ketergantungan terpendek antara mata kuliah lain?",
        "definition": "Betweenness centrality berarah (Brandes): jumlah pasangan mata kuliah yang jalur ketergantungan "
                      "terpendeknya melewati mata kuliah ini, dihitung pecahan bila ada beberapa jalur sama pendek. "
                      "Ini posisi penghubung di graf, bukan kewajiban akademik; mungkin ada jalur lain.",
    },
    "rantai": {
        "label": "Rantai hilir terpanjang", "unit": "langkah", "field": "depth_down", "kind": "int",
        "question": "Seberapa panjang rantai prasyarat yang dimulai dari mata kuliah ini?",
        "definition": "Banyak langkah pada rantai prasyarat terpanjang yang dimulai dari mata kuliah ini. "
                      "Langkah adalah sisi graf, bukan semester atau lama studi.",
    },
    "wajib": {
        "label": "Turunan wajib", "unit": "wajib", "field": "down_mandatory", "kind": "int",
        "question": "Berapa mata kuliah wajib di hilirnya?",
        "definition": "Bagian dari jangkauan hilir yang berstatus wajib di dataset. Mata kuliah pilihan tidak ikut dihitung.",
    },
    "rencana": {
        "label": "Relevansi terhadap rencana", "unit": "di rencana", "field": "plan_down", "kind": "int", "personal": True,
        "question": "Mata kuliah belum lulus mana yang paling banyak terhubung ke rencana semestermu?",
        "definition": "Untuk mata kuliah yang belum lulus: banyak mata kuliah di rencanamu (belum lulus) yang berada di "
                      "hilirnya. Penelusuran berhenti di mata kuliah yang sudah lulus, sama seperti Simulation Lab.",
    },
}


# --------------------------------------------------------------------------- angka
def fmt(value):
    """Angka untuk dibaca: bilangan bulat apa adanya, pecahan satu desimal dengan koma."""
    if value is None:
        return "–"
    if isinstance(value, int) or float(value).is_integer():
        return str(int(value))
    return f"{value:.1f}".replace(".", ",")


# --------------------------------------------------------------------------- subgraf (dipakai ulang v2.3)
def subgraph(graph, codes):
    """Subgraf terinduksi: hanya ``codes`` dan sisi asli yang kedua ujungnya ada di dalamnya."""
    keep = set(codes) & set(graph.codes)
    return CourseGraph(keep, graph.induced_edges(keep))


def prerequisite_closure(graph, targets):
    """Target ditambah semua prasyarat langsung dan tidak langsungnya (penutupan ke hulu)."""
    closure = set()
    for code in targets:
        if code in graph.after:
            closure.add(code)
            closure.update(graph.prerequisites(code))
    return closure


def reach_table(graph, forward=True):
    """{kode: {kode lain: jarak terpendek}} untuk semua sumber. O(V·(V+E)); BFS memakai himpunan dikunjungi."""
    return {code: graph.distances(code, forward) for code in graph.codes}


# --------------------------------------------------------------------------- betweenness
def betweenness(graph):
    """Betweenness centrality berarah tanpa bobot, algoritma Brandes. Hasil: {kode: Fraction mentah}.

    Untuk setiap sumber s:
      1. BFS dari s menghitung jarak, banyak jalur terpendek ``sigma`` ke setiap simpul, dan
         pendahulu setiap simpul pada jalur terpendek.
      2. Simpul diproses mundur (yang terjauh dulu). Ketergantungan
         delta[v] = jumlah atas w penerus v: sigma[v]/sigma[w] · (1 + delta[w]).
      3. delta[w] ditambahkan ke skor w (kecuali w = s).
    Pecahan (Fraction) menjaga hasil tepat, sehingga nilai seri benar-benar sama. Siklus aman karena
    BFS tidak pernah mengunjungi simpul dua kali. Simpul terisolasi dan komponen terpisah bernilai 0
    karena tidak ada jalur yang melewatinya.
    """
    score = {v: Fraction(0) for v in graph.codes}
    for s in graph.codes:
        order, preds = [], {s: []}
        sigma, dist = {s: 1}, {s: 0}
        queue = deque([s])
        while queue:
            v = queue.popleft()
            order.append(v)
            for w in graph.after[v]:
                if w not in dist:
                    dist[w] = dist[v] + 1
                    sigma[w] = 0
                    preds[w] = []
                    queue.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    preds[w].append(v)
        delta = {v: Fraction(0) for v in order}
        for w in reversed(order):
            for v in preds[w]:
                delta[v] += Fraction(sigma[v], sigma[w]) * (1 + delta[w])
            if w != s:
                score[w] += delta[w]
    return score


def normalise_betweenness(raw, n):
    """Konvensi graf berarah: bagi dengan (n-1)(n-2), banyak pasangan berurutan tanpa simpul itu sendiri."""
    if n <= 2:
        return {code: Fraction(0) for code in raw}
    pairs = (n - 1) * (n - 2)
    return {code: value / pairs for code, value in raw.items()}


# --------------------------------------------------------------------------- rantai terpanjang
def longest_chains(graph):
    """Rantai prasyarat terpanjang dengan pemrograman dinamis di atas urutan topologis. O(V+E).

    Hasil None bila graf memiliki siklus (jalur terpanjang tidak terdefinisi; tidak ada sisi yang
    dibuang diam-diam). Selain itu:
      down[v], up[v]      langkah terpanjang yang dimulai dari / berakhir di v
      down_next, up_prev  pilihan langkah berikutnya; bila seri, kode terkecil (deterministik)
      down_count, up_count banyak rantai terpanjang yang dimulai dari / berakhir di v
    Memilih kode terkecil di setiap langkah menghasilkan rantai terpanjang yang urut kamus terkecil,
    tanpa mendaftar semua rantai.
    """
    order = graph.topological_order()
    if order is None:
        return None
    down, down_next, down_count = {}, {}, {}
    for v in reversed(order):
        best, nxt, count = 0, None, 1
        for w in graph.after[v]:                         # sudah urut kode
            length = down[w] + 1
            if length > best:
                best, nxt, count = length, w, down_count[w]
            elif length == best:
                count += down_count[w]
        down[v], down_next[v], down_count[v] = best, nxt, count
    up, up_prev, up_count = {}, {}, {}
    for v in order:
        best, prev, count = 0, None, 1
        for u in graph.before[v]:
            length = up[u] + 1
            if length > best:
                best, prev, count = length, u, up_count[u]
            elif length == best:
                count += up_count[u]
        up[v], up_prev[v], up_count[v] = best, prev, count
    return {"down": down, "down_next": down_next, "down_count": down_count,
            "up": up, "up_prev": up_prev, "up_count": up_count}


def chain_from(chains, code):
    """Rantai hilir terpanjang yang dimulai dari ``code`` (termasuk ``code``)."""
    path = [code]
    while chains["down_next"][path[-1]] is not None:
        path.append(chains["down_next"][path[-1]])
    return path


def chain_to(chains, code):
    """Rantai hulu terpanjang yang berakhir di ``code`` (urut dari prasyarat paling awal)."""
    path = [code]
    while chains["up_prev"][path[-1]] is not None:
        path.append(chains["up_prev"][path[-1]])
    return path[::-1]


def chain_through(chains, code):
    """Rantai terpanjang yang melewati ``code``: hulu terpanjang + hilir terpanjang."""
    return chain_to(chains, code)[:-1] + chain_from(chains, code)


def global_chain(chains):
    """Rantai terpanjang di seluruh graf, banyak rantai lain yang sama panjang, atau None."""
    if not chains or not chains["down"]:
        return None
    longest = max(chains["down"].values())
    if longest == 0:
        return None                                       # tidak ada relasi prasyarat sama sekali
    starts = sorted(code for code, length in chains["down"].items() if length == longest)
    # Rantai yang memiliki panjang maksimum pasti dimulai dari simpul tanpa prasyarat.
    return {"path": chain_from(chains, starts[0]), "steps": longest,
            "count": sum(chains["down_count"][code] for code in starts)}


# --------------------------------------------------------------------------- analisis struktural
def structural_analysis(curriculum, scope=DEFAULT_SCOPE):
    """Semua ukuran struktural untuk satu cakupan. Tidak membaca status siapa pun.

    ``scope``: "semua" (graf penuh) atau "wajib" (subgraf terinduksi mata kuliah wajib). Nilai di
    subgraf bisa berbeda dari nilai global; itu disengaja dan ditampilkan sebagai cakupan.
    """
    courses = curriculum.courses
    if scope == "wajib":
        graph = subgraph(curriculum.graph, [code for code, c in courses.items() if not c["elective"]])
    else:
        graph = curriculum.graph
    return analyse_graph(graph, {code: courses[code]["elective"] for code in graph.codes}, scope)


def analyse_graph(graph, elective, scope=None):
    """Ukuran struktural untuk graf apa pun (kurikulum penuh, cakupan, atau subgraf bidang di v2.3)."""
    down, up = reach_table(graph, True), reach_table(graph, False)
    raw = betweenness(graph)
    n = len(graph.codes)
    norm = normalise_betweenness(raw, n)
    chains = longest_chains(graph)
    metrics = {}
    for code in graph.codes:
        reach = down[code]
        direct = len(graph.after[code])
        mandatory = sum(1 for other in reach if not elective.get(other, False))
        metrics[code] = {
            "down_direct": direct,
            "down_total": len(reach),
            "down_indirect": len(reach) - direct,
            "down_mandatory": mandatory,
            "down_elective": len(reach) - mandatory,
            "up_direct": len(graph.before[code]),
            "up_total": len(up[code]),
            "betweenness": float(raw[code]),
            "betweenness_norm": float(norm[code]),
            "depth_up": chains["up"][code] if chains else None,
            "depth_down": chains["down"][code] if chains else None,
        }
    return {"scope": scope, "graph": graph, "codes": list(graph.codes), "metrics": metrics,
            "chains": chains, "acyclic": chains is not None, "global_chain": global_chain(chains),
            "n": n, "edges": len(graph.edges), "cycle": None if chains else graph.find_cycle()}


def pathway_profile(curriculum, targets):
    """Untuk v2.3 (jalur bidang): bandingkan pengaruh global dengan pengaruh di dalam jalur.

    Jalur = target + semua prasyaratnya (penutupan ke hulu). Untuk setiap mata kuliah di jalur:
    jangkauan hilir global, berapa target yang dijangkaunya, dan ukuran yang dihitung ulang di
    dalam subgraf jalur. Tidak ada pemetaan bidang di sini; pemanggil memberikan targetnya.
    """
    graph = curriculum.graph
    targets = [code for code in dict.fromkeys(targets) if code in graph.after]
    closure = prerequisite_closure(graph, targets)
    inside = analyse_graph(subgraph(graph, closure),
                           {code: curriculum.courses[code]["elective"] for code in closure}, "jalur")
    target_set = set(targets)
    profile = {}
    for code in sorted(closure):
        reach = graph.dependents(code)
        profile[code] = {"global_down": len(reach),
                         "targets_reached": sorted(target_set & set(reach)),
                         "is_target": code in target_set,
                         "within": inside["metrics"][code]}
    return {"targets": targets, "closure": sorted(closure), "profile": profile, "analysis": inside}


# --------------------------------------------------------------------------- analisis pribadi
def personal_analysis(curriculum, statuses, plan, scope_codes=None):
    """Mata kuliah belum lulus yang terhubung ke rencana semester. Hanya membaca; tidak menyimpan apa pun.

    Untuk setiap mata kuliah X yang belum lulus (termasuk status belum diketahui):
    - rencana hilir = mata kuliah di rencana (belum lulus) yang terjangkau dari X. Penelusuran berhenti
      di mata kuliah yang sudah lulus (aturan Simulation Lab), jadi kelulusan yang ada tidak dibatalkan.
    - konflik yang diketahui = catatan peringatan analyse_plan pada mata kuliah rencana yang prasyarat
      langsungnya X (mis. direncanakan di semester yang sama atau lebih awal dari X).
    Status "belum diketahui" tidak dianggap gagal; ia ditandai "informasi belum cukup".
    """
    graph = curriculum.graph
    courses = curriculum.courses
    within = set(scope_codes) if scope_codes is not None else None
    passed = {code for code, status in statuses.items() if status == "passed"}
    open_plan = {code for code in plan if code not in passed and (within is None or code in within)}
    notes = analyse_plan(curriculum, plan, statuses)["notes"] if plan else {}
    items = {}
    for code in sorted(within if within is not None else courses):
        status = statuses.get(code, "unknown")
        if status == "passed" or not open_plan:
            continue
        dist, _ = graph.bfs_tree(code, within=within, stop=passed)
        reached = sorted((c for c in dist if c != code and c in open_plan),
                         key=lambda c: (plan[c]["semester"], dist[c], courses[c]["name"]))
        if not reached:
            continue
        conflicts = [c for c in reached if any(kind == "warning" and other == code for kind, other, _ in notes.get(c, []))]
        unknown_for = [c for c in reached if any(kind == "unknown" and other == code for kind, other, _ in notes.get(c, []))]
        evaluation = evaluate_course(curriculum, code, statuses)
        items[code] = {
            "code": code,
            "status": status,
            "status_label": STATUS_LABELS[status],
            "planned": plan.get(code, {}).get("semester"),
            "reached": reached,
            "direct": [c for c in reached if dist[c] == 1],
            "credits": sum(courses[c]["credits"] or 0 for c in reached),
            "unknown_credits": sum(courses[c]["credits"] is None for c in reached),
            "semesters": sorted({plan[c]["semester"] for c in reached}),
            "conflicts": conflicts,
            "unknown_for": unknown_for,
            "evaluation": evaluation["state"],
            "category": "conflict" if conflicts else "unknown" if status == "unknown" else "related",
        }
    return {
        "empty": not plan,
        "planned_open": len(open_plan),
        "items": items,
        "values": {code: len(items[code]["reached"]) if code in items else 0
                   for code in (within if within is not None else courses)},
        "conflicts": sum(item["category"] == "conflict" for item in items.values()),
        "unknown": sum(item["category"] == "unknown" for item in items.values()),
        "passed": passed,
    }


# --------------------------------------------------------------------------- peringkat + skala
def ranking(values, names):
    """Peringkat kompetisi (1, 2, 2, 4): nilai sama mendapat peringkat sama dan ditandai seri.

    Urutan tampilan untuk nilai seri: nama lalu kode, hanya agar stabil; itu bukan perbedaan pengaruh.
    """
    order = sorted(values, key=lambda code: (-values[code], names[code], code))
    counts = Counter(values.values())
    rows, rank, previous = [], 0, None
    for index, code in enumerate(order):
        if values[code] != previous:
            rank, previous = index + 1, values[code]
        rows.append({"code": code, "value": values[code], "rank": rank, "tied": counts[values[code]] > 1,
                     "ties": counts[values[code]] - 1})
    return rows


def heat_scale(values, kind="int", levels=LEVELS):
    """Tingkat warna 0..levels dengan batas eksplisit. 0 = tepat nol.

    Batas atas tingkat i (dari k tingkat) = maks / 2^(k-i): tingkat tertinggi berisi nilai di atas
    separuh maksimum, tingkat di bawahnya seperempat sampai separuh, dan seterusnya. Pembagian berlipat
    ini dipilih karena jumlah turunan sangat timpang (satu mata kuliah bisa jauh di atas yang lain);
    interval sama lebar akan menaruh hampir semuanya di tingkat 1. Bilangan bulat dibulatkan ke atas
    dan dibuat naik tegas (mis. maks 42 -> 1–6, 7–11, 12–21, 22–42). Ini BUKAN persentil dan bukan
    kategori risiko; hanya pembagian rentang nilai yang dicantumkan di legenda.
    """
    top = max(values.values(), default=0)
    zero = sum(1 for v in values.values() if v <= 0)
    if top <= 0:
        return {"levels": {code: 0 for code in values}, "max": 0, "uniform": True,
                "legend": [{"level": 0, "label": "0", "count": zero}]}
    if kind == "int":
        top = int(top)
        k = min(levels, top)
        highs = []
        for i in range(1, k + 1):
            high = -(-top // 2 ** (k - i))                      # ceil(top / 2^(k-i))
            highs.append(min(max(high, highs[-1] + 1 if highs else 1), top - (k - i)))
        ranges = [((highs[i - 1] + 1) if i else 1, high) for i, high in enumerate(highs)]
    else:
        k = levels
        highs = [top / 2 ** (k - i) for i in range(1, k + 1)]
        ranges = [((highs[i - 1]) if i else 0, high) for i, high in enumerate(highs)]

    def level(value):
        if value <= 0:
            return 0
        for index, (_, high) in enumerate(ranges, start=1):
            if value <= high:
                return index
        return k

    assigned = {code: level(value) for code, value in values.items()}
    counts = Counter(assigned.values())
    legend = [{"level": 0, "label": "0", "count": zero}]
    for index, (low, high) in enumerate(ranges, start=1):
        if kind == "int":
            label = str(low) if low == high else f"{low}–{high}"
        else:
            # Half-open (low, high]: "> low" so a boundary value is never listed in two bins.
            label = f"≤\u00a0{fmt(high)}" if index == 1 else f">\u00a0{fmt(low)}–{fmt(high)}"
        legend.append({"level": index, "label": label, "count": counts.get(index, 0)})
    return {"levels": assigned, "max": top, "uniform": len(set(values.values())) == 1, "legend": legend}


def metric_values(structural, personal, metric):
    """{kode: nilai} untuk satu ukuran di satu cakupan, atau None bila tidak tersedia (mis. graf bersiklus)."""
    info = METRICS[metric]
    if info.get("personal"):
        return {code: personal["values"].get(code, 0) for code in structural["codes"]}
    if info["field"].startswith("depth") and not structural["acyclic"]:
        return None
    return {code: structural["metrics"][code][info["field"]] for code in structural["codes"]}


# --------------------------------------------------------------------------- penjelasan
def explain(curriculum, structural, personal, metric, code, row, ranked):
    """Kalimat "mengapa peringkatnya begini" dari angka mesin. Tidak ada angka yang dikarang."""
    name = curriculum.courses[code]["name"]
    m = structural["metrics"][code]
    sentences = []
    if metric == "jangkauan":
        if m["down_total"]:
            sentences.append(f"{name} menjangkau {m['down_total']} mata kuliah turunan: {m['down_direct']} langsung "
                             f"dan {m['down_indirect']} lewat rantai prasyarat yang lebih panjang.")
        else:
            sentences.append(f"Tidak ada mata kuliah dalam cakupan ini yang mencantumkan {name} sebagai prasyarat, "
                             "langsung maupun tidak.")
    elif metric == "langsung":
        sentences.append(f"{m['down_direct']} mata kuliah mencantumkan {name} sebagai prasyarat langsung"
                         + (f"; {m['down_indirect']} lainnya bergantung secara tidak langsung." if m["down_indirect"] else "."))
    elif metric == "perantara":
        if m["betweenness"]:
            sentences.append(f"{name} berada di jalur ketergantungan terpendek untuk {fmt(m['betweenness'])} pasangan "
                             f"mata kuliah lain (nilai ternormalisasi {m['betweenness_norm']:.3f}). Ia menghubungkan "
                             f"{m['up_total']} prasyarat di hulu dengan {m['down_total']} turunan di hilir.")
        else:
            sentences.append(f"Tidak ada jalur terpendek antara dua mata kuliah lain yang melewati {name}"
                             + (" karena ia tidak memiliki prasyarat dalam cakupan ini." if not m["up_total"]
                                else " karena ia tidak memiliki turunan dalam cakupan ini." if not m["down_total"] else "."))
    elif metric == "rantai":
        sentences.append(f"Rantai prasyarat terpanjang yang dimulai dari {name} memiliki {m['depth_down']} langkah"
                         + (f"; rantai terpanjang yang berakhir di sini memiliki {m['depth_up']} langkah." if m["depth_up"] else "."))
    elif metric == "wajib":
        sentences.append(f"{m['down_mandatory']} dari {m['down_total']} mata kuliah turunannya berstatus wajib"
                         + (f" dan {m['down_elective']} pilihan." if m["down_elective"] else "."))
    elif metric == "rencana":
        item = personal["items"].get(code)
        if code in personal["passed"]:
            sentences.append(f"{name} sudah lulus menurut catatanmu, jadi tidak dihitung sebagai hambatan pribadi.")
        elif item:
            sentences.append(f"{len(item['reached'])} mata kuliah di rencanamu berada di hilir {name} "
                             f"({item['credits']} SKS, semester {', '.join(map(str, item['semesters']))}).")
        else:
            sentences.append(f"Tidak ada mata kuliah di rencanamu yang berada di hilir {name}.")
    if row and row["value"]:
        tie = f", seri dengan {row['ties']} mata kuliah lain" if row["tied"] else ""
        sentences.append(f"Peringkat {row['rank']} dari {ranked} menurut {METRICS[metric]['label'].lower()}{tie}.")
    return sentences


# --------------------------------------------------------------------------- satu tampilan
def build_view(curriculum, structural, personal, metric, statuses, selected=None):
    """Semua yang dibutuhkan templat dan peta untuk satu ukuran + cakupan (+ inspektur bila ada)."""
    courses = curriculum.courses
    names = {code: courses[code]["name"] for code in courses}
    info = METRICS[metric]
    values = metric_values(structural, personal, metric)
    available = values is not None
    rows = ranking(values, names) if available else []
    positive = [row for row in rows if row["value"] > 0]
    scale = heat_scale(values, info["kind"]) if available else None
    top = [row for row in positive if row["rank"] == 1]
    chain = structural["global_chain"]
    in_scope = set(structural["codes"])

    course = None
    if selected:
        row = next((r for r in rows if r["code"] == selected), None)
        chains = structural["chains"]
        course = {
            "code": selected,
            "in_scope": selected in in_scope,
            "metrics": structural["metrics"].get(selected),
            "row": row,
            "level": scale["levels"].get(selected) if scale else None,
            "explanation": explain(curriculum, structural, personal, metric, selected, row, len(rows))
            if selected in in_scope else [],
            "chain_up": chain_to(chains, selected) if chains and selected in in_scope else None,
            "chain_down": chain_from(chains, selected) if chains and selected in in_scope else None,
            "personal": personal["items"].get(selected),
            "passed": statuses.get(selected) == "passed",
            "status": statuses.get(selected, "unknown"),
            "direct_down": sorted(structural["graph"].after.get(selected, []), key=names.get) if selected in in_scope else [],
        }
        course["chain"] = (course["chain_up"][:-1] + course["chain_down"]) if course["chain_up"] else None

    personal_rows = ranking({code: len(item["reached"]) for code, item in personal["items"].items()}, names)
    return {
        "metric": metric,
        "info": info,
        "scope": structural["scope"],
        "scope_label": SCOPES.get(structural["scope"], structural["scope"]),
        "available": available,
        "rows": positive,
        "zero": [row["code"] for row in rows if row["value"] <= 0],
        "top": top,
        "ranked": len(rows),
        "scale": scale,
        "chain": chain,
        "acyclic": structural["acyclic"],
        "cycle": structural["cycle"],
        "personal": personal,
        "personal_rows": personal_rows,
        "passed_influential": sorted((code for code in personal["passed"] if code in in_scope
                                      and structural["metrics"][code]["down_total"] > 0),
                                     key=lambda c: (-structural["metrics"][c]["down_total"], names[c])),
        "course": course,
        "stats": {"courses": structural["n"], "edges": structural["edges"]},
        "graph": {
            "metric": metric,
            "label": info["label"],
            "unit": info["unit"],
            "levels": scale["levels"] if scale else {},
            "values": {code: fmt(value) for code, value in values.items()} if available else {},
            "ranks": {row["code"]: row["rank"] for row in positive},
            "scope": sorted(in_scope),
            "chain": chain["path"] if chain else [],
            "course_chain": course["chain"] if course and course["chain"] else [],
        },
    }
