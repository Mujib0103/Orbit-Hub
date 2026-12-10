/**
 * Orbit Hub — Course Roadmap controller (ES module).
 *
 * Wires the server-rendered workspace to the interactive graph. Academic
 * answers (relations, search ranking, shortest paths, prerequisite evaluation,
 * plan checks) always come from Python through the embedded payload or the
 * small JSON endpoints. This file only presents them and sends user actions back.
 *
 * Workspace modes (Peta / Daftar / Rencana / Simulasi) are real links (?tampilan=…),
 * so they work without JavaScript. Here they switch in place, keep the selection
 * and the camera, and add a browser-history entry.
 *
 * Simulasi reuses the same graph canvas. Its temporary scenario lives only in the
 * URL (?andai=…) and in memory (simulation.js); it is never saved.
 *
 * Analisis (Orbit Academic Intelligence) also reuses the canvas: a heat layer for one
 * structural or personal metric, computed in Python (analysis.js asks /analisis).
 * Only the metric, scope and course travel in the URL (?ukuran=, ?cakupan=, ?matkul=).
 */
import { Camera } from "./camera.js";
import { GraphView, zoomLevel } from "./graph.js";
import { SimulationLab, tokenCode } from "./simulation.js";
import { AnalysisLab } from "./analysis.js";
import { load as loadPersonal } from "../storage.js";

const VIEWS = ["peta", "daftar", "rencana", "simulasi", "analisis"];
const GRAPH_VIEWS = ["peta", "simulasi", "analisis"];
// Modes whose side panel (lab) replaces the course detail panel and draws its own graph layer.
const LAYER_VIEWS = ["simulasi", "analisis"];
const normaliseView = (value) => (value === "list" ? "daftar" : VIEWS.includes(value) ? value : "peta");

function init(data) {
  const root = document.querySelector("[data-rm-root]");
  const $ = (selector, scope = root) => scope.querySelector(selector);
  const $$ = (selector, scope = root) => [...scope.querySelectorAll(selector)];
  const viewport = $("[data-rm-viewport]");
  const world = $("[data-rm-world]");
  const stage = $("[data-rm-stage]");
  const panel = $("[data-rm-panel]");
  const detailBody = $("[data-rm-detail]");
  const filterForm = $("[data-rm-filters]");
  const searchInput = $("#rm-q");
  const suggest = $("#rm-suggest");
  const hint = $("[data-rm-hint]");
  const filterNote = $("[data-rm-filternote]");
  const toastEl = document.querySelector("[data-rm-toast]");
  const announcer = document.createElement("p");
  announcer.className = "visually-hidden";
  announcer.setAttribute("aria-live", "polite");
  root.append(announcer);
  const courses = new Map(data.courses.map((c) => [c.code, c]));
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const narrow = window.matchMedia("(max-width: 48rem)");
  const locked = window.matchMedia("(min-height: 34rem)");

  const state = {
    selected: null,
    hover: null,
    mode: "all",
    path: null,
    focus: false,
    history: [],
    matches: null,
    view: normaliseView(root.dataset.view),
    statuses: data.statuses,
    evaluations: data.evaluations,
    plan: data.plan,
    filters: readFilters(),
    savedCamera: null,
    cameraReady: false,
    detailFor: null,      // course whose detail HTML the panel currently holds
    simReturn: null,      // {view, selected, camera} to restore when leaving the simulation
    // Opened from Career Galaxy (?asal=galaksi…): the server-validated way back. Used while no
    // in-page simReturn exists; the origin parameters stay in the URL so a reload keeps it.
    galaxyReturn: data.galaxyReturn || null,
    galaxyParams: data.galaxyReturn
      ? [...new URLSearchParams(location.search)].filter(([key]) => ["asal", "bidang", "sasaran"].includes(key))
      : [],
    chain: null,          // Analisis: {kind: "global" | "course", for: code} chain highlighted on the map
  };

  /* ---------------------------------------------------------- graph + camera */
  let camera;
  const graph = new GraphView({
    data,
    world,
    nodesEl: $("[data-rm-nodes]"),
    guidesEl: $("[data-rm-guides]"),
    edgeSvg: $("[data-rm-edges]"),
    minimap: $("[data-rm-minisvg]"),
    ruler: $("[data-rm-ruler]"),
    onSelect: (code) => select(code, { source: "graph" }),
    onHover: (code) => {
      // The simulation and analysis layers are the highlight there; hover previews would hide them.
      if (viewport.classList.contains("is-dragging") || LAYER_VIEWS.includes(state.view)) return;
      state.hover = code;
      applyHighlight();
    },
  });
  graph.onFocusNode = (code) => {
    graph.setRoving(code);
    camera?.reveal(graph.rectOf(code));
  };
  const zoomLabel = $("[data-rm-zoomlevel]");
  let hintTimer = 0;
  camera = new Camera(viewport, world, {
    onChange: (cam) => {
      graph.updateMinimapView(cam);
      graph.updateRuler(cam);
      zoomLabel.textContent = `${Math.round(cam.k * 100)}%`;
      const level = zoomLevel(cam.k);
      if (viewport.dataset.zoom !== level) {
        viewport.dataset.zoom = level;
        graph.setZoom(level);
      }
    },
    onWheelHint: () => {
      hint.textContent = "Tahan Ctrl (⌘ di Mac) sambil menggulir untuk zoom. Gulir biasa tetap menggulir halaman.";
      hint.classList.remove("is-quiet");
      hint.classList.add("is-loud");
      clearTimeout(hintTimer);
      hintTimer = setTimeout(() => hint.classList.remove("is-loud"), 2200);
    },
    wheelPans: () => locked.matches,
    onUserMove: () => quietHint(),
  });
  camera.setBounds(graph.worldBounds());

  /* ---------------------------------------------------------- simulation lab */
  // Declared before any function below can run applyHighlight() or openArea(), which read it.
  const lab = new SimulationLab({
    root,
    data,
    hooks: {
      onResult: (result, info) => simulationResult(result, info),
      onBack: () => simulationBack(),
      onExit: () => exitSimulation(),
      onFrame: () => frameSimulation(true),
      onCenter: () => flashSelected(),
      onDetail: (code) => { setView("peta"); select(code, { source: "link" }); },
    },
  });
  // Same rule as the lab above: declared before anything can call applyHighlight() or openArea().
  const an = new AnalysisLab({
    root,
    data,
    hooks: {
      onResult: (result, info) => analysisResult(result, info),
      onBack: () => analysisBack(),
      onExit: () => exitAnalysis(),
      onFrame: () => frameAnalysisRelated(),
      onCenter: () => flashSelected(),
      onChain: (kind) => toggleChain(kind),
      onDetail: (code) => { setView("peta"); select(code, { source: "link" }); },
    },
  });
  if (matchMedia("(pointer: coarse)").matches) {
    hint.textContent = locked.matches ? "Geser dengan satu jari · cubit untuk zoom · ketuk mata kuliah untuk menelusuri" : "Geser ke samping atau pakai dua jari · cubit untuk zoom";
  } else if (locked.matches) {
    hint.textContent = "Seret atau gulir untuk menggeser · Ctrl + gulir untuk zoom · klik mata kuliah untuk menelusuri";
  }
  let hintQuiet = false;
  function quietHint() {
    if (hintQuiet) return;
    hintQuiet = true;
    setTimeout(() => hint.classList.add("is-quiet"), 1200);
  }

  const canvasVisible = () => GRAPH_VIEWS.includes(state.view) && viewport.clientWidth > 0 && viewport.clientHeight > 0;

  /** Default framing: the mandatory curriculum, readable — never a tiny whole-map fit. */
  function overviewCamera(animate = false) {
    if (!canvasVisible()) return;
    state.cameraReady = true;
    const rect = graph.frame("mandatory");
    const { w, h } = camera.size();
    const pad = 20;
    const fitK = Math.min(1, (w - pad * 2) / rect.w, (h - pad * 2) / rect.h);
    if (fitK >= 0.5) {
      camera.fit(rect, { padding: pad, maxK: 1, animate });
    } else {
      // Narrow screens: start legible at the first semesters instead of shrinking everything.
      const k = Math.max(0.5, Math.min(0.78, (h - pad * 2) / rect.h));
      camera.set(-rect.x * k + 12, -rect.y * k + 10, k, { animate });
    }
  }

  function fitFrame(name, animate = true) {
    if (!canvasVisible()) return;
    if (state.focus) toggleFocus(false);
    if (name === "mandatory") { overviewCamera(animate); return; }
    const rect = graph.frame(name);
    camera.fit(rect, { padding: name === "all" ? 16 : 28, maxK: name.startsWith("sem-") ? 1.05 : 1, animate });
    quietHint();
  }

  /* ---------------------------------------------------------- highlight */
  function applyHighlight() {
    if (state.view === "simulasi") {
      graph.clearAnalysis();
      graph.showSimulation(lab.result?.graph, { selected: state.selected, labels: data.toneLabels });
      updateFilterNote();
      return;
    }
    if (state.view === "analisis") {
      graph.clearSimulation();
      graph.showAnalysis(an.result?.graph, { selected: state.selected, chain: chainPath() });
      syncAnalysisPanel();
      updateFilterNote();
      return;
    }
    graph.clearAnalysis();
    graph.clearSimulation();
    if (state.hover && !state.path && state.hover !== state.selected) {
      graph.highlight({ selected: state.hover, anchor: state.selected, relations: data.relations, mode: "direct", hoverOnly: true });
    } else {
      graph.highlight({ selected: state.selected, relations: data.relations, mode: state.mode, path: state.path });
    }
    const rel = state.hover && state.hover !== state.selected ? null : graph.lastRel;
    for (const row of $$(".rm-row")) {
      const value = rel?.get(row.dataset.code);
      if (value && value !== "sel") row.dataset.rel = value; else delete row.dataset.rel;
      if (row.dataset.code === state.selected) row.setAttribute("aria-current", "true"); else row.removeAttribute("aria-current");
    }
    for (const item of $$(".rm-plan-item")) item.classList.toggle("is-current", item.dataset.code === state.selected);
    updateFilterNote();
  }

  function refreshStatuses() {
    graph.updateNodeText(state.statuses, state.evaluations, data.statusLabels, data.evaluationLabels, data.relations);
    for (const row of $$(".rm-row")) {
      const code = row.dataset.code;
      const status = state.statuses[code] || "unknown";
      const icon = row.querySelector(".rm-status");
      icon.dataset.status = status;
      icon.querySelector("use").setAttribute("href", `#rm-st-${status}`);
      icon.querySelector(".visually-hidden").textContent = data.statusLabels[status];
      const evaluation = row.querySelector(".rm-row__eval");
      evaluation.dataset.state = state.evaluations[code];
      evaluation.textContent = data.evaluationLabels[state.evaluations[code]];
    }
  }

  /* ---------------------------------------------------------- selection + panel */
  function select(code, { source = "link", push = true } = {}) {
    if (!courses.has(code)) return;
    if (push && state.selected && state.selected !== code) state.history.push(state.selected);
    state.history = state.history.slice(-30);
    state.selected = code;
    state.path = null;
    state.hover = null;
    graph.setRoving(code);
    if (state.view === "simulasi") {
      // In Simulasi a selection opens the impact inspector, computed by the server.
      applyHighlight();
      lab.run({ course: code, reason: "select", keyboard: source === "link-keyboard" });
      if (source !== "graph" || narrow.matches) requestAnimationFrame(() => centerSelected(false));
      syncUrl();
      return;
    }
    if (state.view === "analisis") {
      // In Analisis a selection opens the analytical inspector, computed by the server.
      if (state.chain?.kind === "course") state.chain = null;
      applyHighlight();
      an.run({ course: code, reason: "select", keyboard: source === "link-keyboard" });
      if (source !== "graph" || narrow.matches) requestAnimationFrame(() => centerSelected(false));
      syncUrl();
      return;
    }
    if (state.focus) {
      graph.enterFocus(code);
      camera.setBounds(graph.worldBounds());
      fitFocus();
      describeFocus();
    }
    applyHighlight();
    openPanel();
    loadDetail(code, source);
    $("[data-rm-back]").hidden = state.history.length === 0;
    const c = courses.get(code);
    const rel = data.relations[code];
    announce(`Dipilih ${c.name}. ${Object.keys(rel.up).length} prasyarat, ${Object.keys(rel.down).length} lanjutan, termasuk tidak langsung.`);
    if (source !== "graph" && state.view === "peta") requestAnimationFrame(() => centerSelected(false));
    else if (source === "graph" && narrow.matches) requestAnimationFrame(() => centerSelected(false));
    syncUrl();
  }

  function clearSelection() {
    if (state.focus) toggleFocus(false);
    state.selected = null;
    state.history = [];
    applyHighlight();
    closePanel();
    syncUrl();
  }

  function openPanel() {
    panel.removeAttribute("data-empty");
    stage.classList.add("has-panel");
  }

  function closePanel() {
    stage.classList.remove("has-panel");
    panel.setAttribute("data-empty", "");
  }

  function syncDetailActions() {
    for (const b of $$("[data-rm-action='focus']", panel)) b.setAttribute("aria-pressed", String(state.focus));
  }

  let detailRequest;
  async function loadDetail(code, source) {
    detailRequest?.abort();
    detailRequest = new AbortController();
    $("[data-rm-crumb]").textContent = courses.get(code).name;
    panel.setAttribute("aria-busy", "true");
    state.detailFor = null;
    try {
      const url = data.urls.detail.replace("__CODE__", encodeURIComponent(code));
      const response = await fetch(url, { signal: detailRequest.signal, headers: { Accept: "text/html" } });
      if (!response.ok) throw new Error(String(response.status));
      detailBody.innerHTML = await response.text();
      state.detailFor = code;
      syncDetailActions();
      panel.scrollTop = 0;
      if (narrow.matches || source === "link-keyboard") $("#rm-detail-title", panel)?.focus({ preventScroll: true });
    } catch (error) {
      if (error.name !== "AbortError") detailBody.innerHTML = '<p class="rm-empty">Detail belum bisa dimuat. Periksa apakah server Orbit masih berjalan, lalu coba lagi.</p>';
    } finally {
      panel.removeAttribute("aria-busy");
    }
  }

  /** The part of the canvas not covered by an overlaying inspector (tablet drawer, phone sheet). */
  function openArea() {
    const v = viewport.getBoundingClientRect();
    const area = { left: 0, top: 0, right: v.width, bottom: v.height };
    const cover = (el) => {
      const position = getComputedStyle(el).position;
      if (position === "static" || position === "relative") return;
      const p = el.getBoundingClientRect();
      if (!p.width || !p.height) return;
      if (position === "fixed") area.bottom = Math.max(120, Math.min(area.bottom, p.top - v.top));
      else if (p.left > v.left + v.width / 2 && p.left < v.right) area.right = Math.max(160, Math.min(area.right, p.left - v.left));
    };
    if (state.view === "simulasi") cover(lab.el);
    else if (state.view === "analisis") cover(an.el);
    else if (stage.classList.contains("has-panel")) cover(panel);
    return area;
  }

  function centerSelected(force = true) {
    if (!canvasVisible()) return;
    const rect = graph.rectOf(state.selected);
    if (!rect) return;
    const area = openArea();
    const k = force ? Math.max(camera.k, 0.8) : camera.k;
    const cx = (area.left + area.right) / 2;
    const cy = (area.top + area.bottom) / 2;
    const left = camera.x + rect.x * camera.k;
    const top = camera.y + rect.y * camera.k;
    const inside = left > area.left + 24 && top > area.top + 24 && left + rect.w * camera.k < area.right - 24 && top + rect.h * camera.k < area.bottom - 24;
    if (!force && inside) return;
    camera.set(cx - (rect.x + rect.w / 2) * k, cy - (rect.y + rect.h / 2) * k, k, { animate: true });
  }

  /** Fit mode "related": the selected course plus the relations currently highlighted (respects Sorot). */
  function frameRelated() {
    if (!canvasVisible() || !state.selected) return;
    const codes = [...(graph.lastRel?.keys() || [])].filter((code) => graph.positions.has(code));
    if (!codes.includes(state.selected)) codes.push(state.selected);
    const rect = graph.bounds(codes);
    const area = openArea();
    const pad = 48;
    const k = Math.min(1, (area.right - area.left - pad * 2) / rect.w, (area.bottom - area.top - pad * 2) / rect.h);
    if (k < 0.32) { centerSelected(true); return; }
    const cx = (area.left + area.right) / 2;
    const cy = (area.top + area.bottom) / 2;
    camera.set(cx - (rect.x + rect.w / 2) * k, cy - (rect.y + rect.h / 2) * k, k, { animate: true });
  }

  /* ---------------------------------------------------------- focus mode */
  function fitFocus() {
    camera.fit(graph.worldBounds(), { padding: 56, maxK: 1 });
  }

  function describeFocus() {
    const note = $("[data-rm-focusnote]");
    const c = courses.get(state.selected);
    const rel = data.relations[state.selected];
    note.textContent = `Rantai ${c.name}: ${Object.keys(rel.up).length} prasyarat di kiri, ${Object.keys(rel.down).length} lanjutan di kanan, disusun menurut kedalaman. Esc untuk kembali ke peta.`;
    note.hidden = false;
  }

  function toggleFocus(on = !state.focus) {
    if (on && !state.selected) return;
    if (on && LAYER_VIEWS.includes(state.view)) return;   // focus layout and the lab layers do not mix
    if (on === state.focus) return;
    if (on && state.view !== "peta") setView("peta");
    // Focus mode hides unrelated nodes; keep keyboard focus on a visible node.
    const hadNodeFocus = !!document.activeElement?.closest?.(".rm-node");
    state.focus = on;
    if (on) {
      state.savedCamera = { x: camera.x, y: camera.y, k: camera.k };
      graph.enterFocus(state.selected);
      camera.setBounds(graph.worldBounds());
      fitFocus();
      describeFocus();
    } else {
      graph.exitFocus();
      camera.setBounds(graph.worldBounds());
      const saved = state.savedCamera;
      if (saved) camera.set(saved.x, saved.y, saved.k, { animate: true });
      $("[data-rm-focusnote]").hidden = true;
    }
    syncDetailActions();
    applyHighlight();
    if (hadNodeFocus && state.selected) {
      graph.setRoving(state.selected);
      graph.nodes.get(state.selected)?.el.focus({ preventScroll: true });
    }
  }

  /* ---------------------------------------------------------- filters + search */
  function readFilters() {
    const form = document.querySelector("[data-rm-filters]");
    const value = (name) => form.elements[name]?.value || "";
    return { q: value("q").trim(), semester: value("semester"), jenis: value("jenis"), klaster: value("klaster"), status: value("status") };
  }

  function passes(c) {
    const f = state.filters;
    if (f.semester === "pilihan" && !c.elective) return false;
    if (f.semester && f.semester !== "pilihan" && String(c.semester) !== f.semester) return false;
    if (f.jenis === "wajib" && c.elective) return false;
    if (f.jenis === "pilihan" && !c.elective) return false;
    if (f.klaster && c.cluster !== f.klaster) return false;
    if (f.status && (state.statuses[c.code] || "unknown") !== f.status) return false;
    if (state.matches && !state.matches.has(c.code)) return false;
    return true;
  }

  function applyFilters({ fit = false } = {}) {
    const out = new Set();
    for (const c of data.courses) if (!passes(c)) out.add(c.code);
    graph.setFiltered(out);
    let shown = 0;
    for (const row of $$(".rm-row")) {
      const hide = out.has(row.dataset.code);
      row.hidden = hide;
      if (!hide) shown += 1;
    }
    for (const group of $$("[data-rm-group]")) group.hidden = !group.querySelector(".rm-row:not([hidden])");
    $("[data-rm-listempty]").hidden = shown > 0;
    for (const count of $$("[data-rm-count]")) count.textContent = `${shown} dari ${data.courses.length} mata kuliah`;
    state.shown = shown;
    const active = Object.values(state.filters).some(Boolean);
    const panelFilters = ["semester", "jenis", "klaster", "status"].filter((key) => state.filters[key]).length;
    $("[data-rm-clear]").hidden = !active;
    const badge = $("[data-rm-filtercount]");
    badge.textContent = String(panelFilters);
    badge.hidden = panelFilters === 0;
    $(".rm-filterpop").toggleAttribute("data-active", panelFilters > 0);
    if (fit && shown && shown < data.courses.length && canvasVisible()) fitVisible();
    updateFilterNote();
    syncUrl();
  }

  /** Make filtered states visible on the map, including related courses the filter hides. */
  function updateFilterNote() {
    const active = Object.values(state.filters).some(Boolean);
    if (!active) { filterNote.hidden = true; return; }
    let hiddenRelated = 0;
    if (LAYER_VIEWS.includes(state.view)) {
      hiddenRelated = [...(graph.lastRel?.keys() || [])].filter((code) => graph.out.has(code)).length;
    } else if (state.selected) {
      const rel = data.relations[state.selected];
      const codes = [...(state.mode !== "down" ? Object.entries(rel.up) : []), ...(state.mode !== "up" ? Object.entries(rel.down) : [])]
        .filter(([, d]) => state.mode !== "direct" || d === 1).map(([code]) => code);
      hiddenRelated = codes.filter((code) => graph.out.has(code)).length;
    }
    const text = document.createElement("span");
    if (hiddenRelated) {
      text.append(state.view === "simulasi"
        ? `${hiddenRelated} mata kuliah dalam hasil simulasi diredupkan oleh saringan.`
        : state.view === "analisis"
          ? `${hiddenRelated} mata kuliah bernilai di atas 0 diredupkan oleh saringan.`
          : `${hiddenRelated} mata kuliah terkait diredupkan oleh saringan.`);
    } else {
      const strong = document.createElement("b");
      strong.textContent = `${state.shown ?? data.courses.length} dari ${data.courses.length}`;
      text.append("Saringan aktif · ", strong, " mata kuliah disorot.");
    }
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = hiddenRelated ? "Tampilkan semua" : "Hapus saringan";
    button.addEventListener("click", () => clearFilters({ restoreFocus: true }));
    filterNote.replaceChildren(text, button);
    filterNote.hidden = false;
  }

  function fitVisible() {
    if (!canvasVisible()) return;
    const codes = [...graph.positions.keys()].filter((code) => !graph.out.has(code));
    const rect = graph.bounds(codes.length ? codes : graph.positions.keys());
    camera.fit(rect, { padding: 48, maxK: 1 });
  }

  function clearFilters({ restoreFocus = false } = {}) {
    filterForm.reset();
    for (const s of filterForm.querySelectorAll("select")) s.value = "";
    searchInput.value = "";
    state.filters = readFilters();
    state.matches = null;
    renderSuggestions([]);
    applyFilters();
    if (canvasVisible() && !state.selected) overviewCamera(true);
    if (restoreFocus) (state.selected ? graph.nodes.get(state.selected)?.el : viewport)?.focus({ preventScroll: true });
  }

  let searchTimer = 0;
  let searchRequest;
  let suggestions = [];
  let activeSuggestion = -1;
  async function runSearch(text) {
    searchRequest?.abort();
    if (!text.trim()) {
      state.matches = null;
      renderSuggestions([]);
      applyFilters();
      return;
    }
    searchRequest = new AbortController();
    try {
      const url = new URL(data.urls.search, location.href);
      url.searchParams.set("q", text);
      const response = await fetch(url, { signal: searchRequest.signal });
      const result = await response.json();
      state.matches = new Set(result.results.map((r) => r.code));
      renderSuggestions(result.results.slice(0, 8));
      applyFilters({ fit: true });
    } catch (error) {
      if (error.name !== "AbortError") showToast("Pencarian belum bisa dijalankan. Periksa server Orbit.");
    }
  }

  function renderSuggestions(items) {
    suggestions = items;
    activeSuggestion = -1;
    suggest.replaceChildren(...items.map((item, i) => {
      const li = document.createElement("li");
      li.id = `rm-sg-${i}`;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", "false");
      li.dataset.code = item.code;
      const name = document.createElement("span");
      name.textContent = item.name;
      const code = document.createElement("small");
      code.textContent = item.code;
      li.append(name, code);
      li.addEventListener("pointerdown", (e) => { e.preventDefault(); chooseSuggestion(i); });
      return li;
    }));
    const open = items.length > 0 && document.activeElement === searchInput;
    suggest.hidden = !open;
    searchInput.setAttribute("aria-expanded", String(open));
    searchInput.removeAttribute("aria-activedescendant");
  }

  function chooseSuggestion(i) {
    const item = suggestions[i];
    if (!item) return;
    suggest.hidden = true;
    searchInput.setAttribute("aria-expanded", "false");
    select(item.code, { source: "link" });
  }

  searchInput.addEventListener("input", () => {
    state.filters.q = searchInput.value.trim();
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => runSearch(searchInput.value), 140);
  });
  searchInput.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!suggestions.length) return;
      e.preventDefault();
      suggest.hidden = false;
      searchInput.setAttribute("aria-expanded", "true");
      activeSuggestion = (activeSuggestion + (e.key === "ArrowDown" ? 1 : -1) + suggestions.length) % suggestions.length;
      [...suggest.children].forEach((li, i) => li.setAttribute("aria-selected", String(i === activeSuggestion)));
      searchInput.setAttribute("aria-activedescendant", `rm-sg-${activeSuggestion}`);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (activeSuggestion >= 0) chooseSuggestion(activeSuggestion);
      else if (suggestions.length === 1) chooseSuggestion(0);
    } else if (e.key === "Escape") {
      if (!suggest.hidden) { e.preventDefault(); suggest.hidden = true; searchInput.setAttribute("aria-expanded", "false"); }
    }
  });
  searchInput.addEventListener("blur", () => setTimeout(() => {
    suggest.hidden = true;
    searchInput.setAttribute("aria-expanded", "false");
  }, 120));
  searchInput.addEventListener("focus", () => {
    if (suggestions.length) { suggest.hidden = false; searchInput.setAttribute("aria-expanded", "true"); }
  });

  filterForm.addEventListener("change", (e) => {
    if (e.target === searchInput) return;
    state.filters = { ...readFilters(), q: state.filters.q };
    applyFilters({ fit: true });
  });
  filterForm.addEventListener("submit", (e) => e.preventDefault());
  $("[data-rm-clear]").addEventListener("click", (e) => {
    e.preventDefault();
    clearFilters();
  });

  /* ---------------------------------------------------------- workspace modes */
  /**
   * simCourse: when entering Simulasi, open this course's impact inspector ("" = overview).
   * simReason: the lab request reason for that entry ("enter" by default, "edit" after a shortcut).
   */
  function setView(view, { push = true, focusTab = false, simCourse, simReason = "enter", anCourse } = {}) {
    view = normaliseView(view);
    const previous = state.view;
    const changed = view !== previous;
    if (changed && view === "simulasi") {
      // Remember where the user came from; "Keluar" returns there (an analysis keeps its metric and scope).
      state.simReturn = { view: previous, selected: state.selected, camera: state.cameraReady ? { x: camera.x, y: camera.y, k: camera.k } : null };
      if (simCourse !== undefined) {
        state.selected = courses.has(simCourse) ? simCourse : null;
        if (state.selected) graph.setRoving(state.selected);
      }
    }
    if (changed && previous === "simulasi") state.galaxyReturn = null;   // left the lab another way
    if (changed && view === "analisis" && anCourse !== undefined) {
      state.selected = courses.has(anCourse) ? anCourse : null;
      if (state.selected) graph.setRoving(state.selected);
    }
    state.view = view;
    root.dataset.view = view;
    for (const link of $$("[data-rm-mode-link]")) {
      if (link.dataset.rmModeLink === view) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
    }
    if (view !== "peta" && state.focus) toggleFocus(false);
    if (changed && (LAYER_VIEWS.includes(view) || LAYER_VIEWS.includes(previous))) {
      state.path = null;
      state.hover = null;
      applyHighlight();
      if (view === "simulasi") {
        if (lab.dirty || lab.shown === null || lab.shown !== (state.selected || "")) {
          lab.run({ course: state.selected || "", reason: simReason });
        }
      } else if (view === "analisis") {
        if (an.dirty || an.shown === null || an.shown !== (state.selected || "")) {
          an.run({ course: state.selected || "", reason: "enter" });
        }
      } else if (state.selected) {
        openPanel();
        if (state.detailFor !== state.selected) loadDetail(state.selected, "link");
      }
    }
    if (GRAPH_VIEWS.includes(view)) {
      requestAnimationFrame(() => {
        if (!state.cameraReady && !state.focus) {
          overviewCamera(false);
          if (state.selected) centerSelected(true);
        } else {
          camera.set(camera.x, camera.y, camera.k);
        }
      });
    }
    if (changed) {
      for (const pop of $$("[data-rm-pop][open]")) pop.open = false;
      syncUrl({ push });
    }
    if (focusTab) $(`[data-rm-mode-link="${view}"]`)?.focus();
  }
  for (const link of $$("[data-rm-mode-link]")) {
    link.addEventListener("click", (e) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.button > 0) return;
      e.preventDefault();
      setView(link.dataset.rmModeLink);
    });
  }
  window.addEventListener("popstate", () => {
    const params = new URLSearchParams(location.search);
    lab.setTokens(params.getAll("andai"));
    const code = params.get("matkul");
    const view = normaliseView(params.get("tampilan"));
    if (view === "analisis") an.setChoice({ metric: params.get("ukuran"), scope: params.get("cakupan") });
    if (view === "analisis" && state.view === "analisis") {
      state.selected = code && courses.has(code) ? code : null;
      if (state.selected) graph.setRoving(state.selected);
      if (an.dirty || an.shown !== (state.selected || "")) an.run({ course: state.selected || "", reason: "refresh" });
      applyHighlight();
      return;
    }
    if (view === "analisis") state.selected = code && courses.has(code) ? code : null;
    if (view === "simulasi" && state.view === "simulasi") {
      // Same mode: the URL may carry another scenario or another inspected course.
      state.selected = code && courses.has(code) ? code : null;
      if (state.selected) graph.setRoving(state.selected);
      if (lab.dirty || lab.shown !== (state.selected || "")) lab.run({ course: state.selected || "", reason: "refresh" });
      applyHighlight();
      return;
    }
    if (view === "simulasi") state.selected = code && courses.has(code) ? code : null;
    setView(view, { push: false });
    if (LAYER_VIEWS.includes(view)) return;
    if (code && courses.has(code) && code !== state.selected) select(code, { push: false });
    else if (!code && state.selected) clearSelection();
  });

  /* ---------------------------------------------------------- map toolbar */
  for (const button of $$("[data-rm-mode]")) {
    button.addEventListener("click", () => {
      state.mode = button.dataset.rmMode;
      for (const b of $$("[data-rm-mode]")) { b.setAttribute("aria-checked", String(b === button)); b.tabIndex = b === button ? 0 : -1; }
      applyHighlight();
    });
  }
  $(".rm-relmode").addEventListener("keydown", (e) => {
    if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
    const buttons = $$("[data-rm-mode]");
    const i = buttons.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    const next = buttons[(i + (e.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length];
    next.focus();
    next.click();
  });
  for (const b of $$("[data-rm-frame]")) b.addEventListener("click", () => fitFrame(b.dataset.rmFrame));

  $("[data-rm-zoom='in']").addEventListener("click", () => camera.zoomBy(1.25));
  $("[data-rm-zoom='out']").addEventListener("click", () => camera.zoomBy(0.8));
  $("[data-rm-fit]").addEventListener("click", () => (state.focus ? fitFocus() : fitVisible()));

  const minimapBox = $("[data-rm-minimap]");
  const miniToggle = $("[data-rm-minitoggle]");
  function setMinimap(open) {
    minimapBox.hidden = !open;
    miniToggle.setAttribute("aria-expanded", String(open));
    if (open) graph.updateMinimapView(camera);
  }
  miniToggle.addEventListener("click", () => setMinimap(minimapBox.hidden));
  setMinimap(!narrow.matches && window.innerHeight >= 640);

  /* ---------------------------------------------------------- inspector actions */
  panel.addEventListener("click", (e) => {
    const action = e.target.closest("[data-rm-action]");
    if (!action || !state.selected) return;
    if (action.dataset.rmAction === "center") {
      if (state.view !== "peta") setView("peta");
      flashSelected();
    } else if (action.dataset.rmAction === "related") {
      if (state.view !== "peta") setView("peta");
      if (state.path) clearPath();
      requestAnimationFrame(() => (state.focus ? fitFocus() : frameRelated()));
    } else if (action.dataset.rmAction === "focus") {
      toggleFocus();
    }
  });

  /* ---------------------------------------------------------- path finder */
  const pathToggle = $("[data-rm-pathtoggle]");
  const pathBox = $("#rm-pathfinder");
  const pathForm = $("[data-rm-pathform]");
  const pathResult = $("[data-rm-pathresult]");
  const pathActions = $("[data-rm-pathactions]");
  function setPathOpen(open) {
    pathBox.hidden = !open;
    pathToggle.setAttribute("aria-expanded", String(open));
    if (open) {
      if (state.selected && !pathForm.elements.dari.value) pathForm.elements.dari.value = state.selected;
      pathForm.elements[pathForm.elements.dari.value ? "ke" : "dari"].focus();
    } else {
      clearPath();
    }
  }
  pathToggle.addEventListener("click", () => setPathOpen(pathBox.hidden));
  $("[data-rm-pathclose]").addEventListener("click", () => { setPathOpen(false); pathToggle.focus(); });
  $("[data-rm-swap]").addEventListener("click", () => {
    const { dari, ke } = pathForm.elements;
    [dari.value, ke.value] = [ke.value, dari.value];
  });
  pathForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = new URL(data.urls.path, location.href);
    url.searchParams.set("dari", pathForm.elements.dari.value);
    url.searchParams.set("ke", pathForm.elements.ke.value);
    try {
      const response = await fetch(url);
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Jalur gagal dihitung.");
      pathResult.innerHTML = result.html;
      state.path = result.path && result.path.length > 1 ? result.path : null;
      pathActions.hidden = !state.path;
      if (state.focus) toggleFocus(false);
      applyHighlight();
      fitPath();
    } catch (error) {
      pathResult.textContent = error.message;
    }
  });
  function fitPath() {
    if (state.path && canvasVisible()) camera.fit(graph.bounds(state.path), { padding: 80, maxK: 1 });
  }
  function clearPath() {
    state.path = null;
    pathResult.replaceChildren();
    pathActions.hidden = true;
    applyHighlight();
  }
  $("[data-rm-pathfit]").addEventListener("click", fitPath);
  $("[data-rm-pathclear]").addEventListener("click", () => { clearPath(); pathForm.elements.dari.focus(); });

  /* ---------------------------------------------------------- delegated links + forms */
  root.addEventListener("click", (e) => {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    const simAdd = e.target.closest("[data-rm-simadd]");
    if (simAdd) {
      // Planner and suggestion shortcuts: add one assumption, never change the real plan.
      e.preventDefault();
      addAssumption(simAdd.dataset.rmSimadd, { stay: lab.el.contains(simAdd) });
      return;
    }
    const simOpen = e.target.closest("[data-rm-simopen]");
    if (simOpen) {
      e.preventDefault();
      setView("simulasi", { simCourse: simOpen.dataset.rmSimopen });
      return;
    }
    const anOpen = e.target.closest("[data-rm-anopen]");
    if (anOpen) {
      e.preventDefault();
      setView("analisis", { anCourse: anOpen.dataset.rmAnopen });
      return;
    }
    const goMode = e.target.closest("[data-rm-gomode]");
    if (goMode) {
      e.preventDefault();
      setView(goMode.dataset.rmGomode, { focusTab: true });
      return;
    }
    const locate = e.target.closest("[data-rm-locate]");
    if (locate) {
      e.preventDefault();
      const code = locate.dataset.rmLocate;
      setView("peta");
      if (state.selected !== code) select(code, { source: "locate" });
      requestAnimationFrame(() => requestAnimationFrame(() => {
        centerSelected(true);
        graph.nodes.get(code)?.el.focus({ preventScroll: true });
      }));
      return;
    }
    const plan = e.target.closest("[data-rm-goplan]");
    if (plan) {
      e.preventDefault();
      setView("rencana");
      const column = $(`.rm-sem[data-semester="${CSS.escape(plan.dataset.rmGoplan)}"]`);
      for (const other of $$(".rm-sem.is-target")) other.classList.remove("is-target");
      if (column) {
        column.classList.add("is-target");
        column.scrollIntoView({ block: "nearest", inline: "center", behavior: reduced.matches ? "auto" : "smooth" });
        column.focus({ preventScroll: true });
        setTimeout(() => column.classList.remove("is-target"), 1800);
      }
      return;
    }
    const link = e.target.closest("[data-select]");
    if (!link) return;
    e.preventDefault();
    select(link.dataset.select, { source: e.detail === 0 ? "link-keyboard" : "link" });
  });

  function focusKey(element) {
    if (!element) return null;
    const item = element.closest("[data-code]");
    return { name: element.getAttribute("name"), value: element.getAttribute("value"), code: item?.dataset.code, inPlan: Boolean(element.closest("[data-rm-plan]")) };
  }

  function restoreFocus(key) {
    if (!key) return;
    const scope = key.inPlan ? $("[data-rm-plan]") : panel;
    let target = null;
    if (key.name && key.value != null) target = scope.querySelector(`[name="${CSS.escape(key.name)}"][value="${CSS.escape(key.value)}"]`);
    if (key.inPlan && key.code) {
      const item = scope.querySelector(`.rm-plan-item[data-code="${CSS.escape(key.code)}"]`);
      target = item?.querySelector(`[name="${CSS.escape(key.name || "")}"][value="${CSS.escape(key.value || "")}"]:not(:disabled)`) || item?.querySelector("a");
    }
    (target || scope.querySelector("h2, h3"))?.focus({ preventScroll: false });
  }

  root.addEventListener("submit", async (e) => {
    const form = e.target.closest("[data-rm-form]");
    if (!form) return;
    e.preventDefault();
    // Langkah yang mengosongkan banyak data meminta konfirmasi sekali lagi (teks dari server, berisi jumlah).
    if (form.dataset.rmConfirm && !window.confirm(form.dataset.rmConfirm)) return;
    const body = Object.fromEntries(new FormData(form, e.submitter));
    delete body.csrf;
    delete body.tampilan;
    if (data.demo) body.kurikulum = "demo";
    const key = focusKey(e.submitter || document.activeElement);
    form.querySelectorAll("button").forEach((b) => { b.disabled = true; });
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": data.csrf },
        body: JSON.stringify(body),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || "Perubahan belum tersimpan.");
      applyState(result);
      restoreFocus(key);
    } catch (error) {
      form.querySelectorAll("button").forEach((b) => { b.disabled = false; });
      showToast(error.message === "Failed to fetch" ? "Koneksi ke server Orbit terputus. Perubahan belum tersimpan." : error.message, true);
    }
  });

  function applyState(result) {
    state.statuses = result.statuses;
    state.evaluations = result.evaluations;
    state.plan = result.plan;
    refreshStatuses();
    if (result.html.stats) $("#rm-stats").innerHTML = result.html.stats;
    if (result.html.plan) $("[data-rm-plan]").innerHTML = result.html.plan;
    const planned = Object.keys(state.plan).length;
    const count = $("[data-rm-plancount]");
    count.firstChild.nodeValue = String(planned);
    count.hidden = planned === 0;
    if (result.html.detail && state.selected) {
      const scroll = panel.scrollTop;
      const openDetails = $$("details[open] > summary", detailBody).map((s) => s.textContent);
      detailBody.innerHTML = result.html.detail;
      for (const summary of $$("details > summary", detailBody)) {
        if (openDetails.includes(summary.textContent)) summary.parentElement.open = true;
      }
      syncDetailActions();
      panel.scrollTop = scroll;
    }
    applyHighlight();
    if (state.filters.status) applyFilters();
    if (result.message) showToast(result.message);
    // Real records or the plan changed: any scenario must be recomputed from the new baseline.
    lab.markDirty();
    if (state.view === "simulasi" && lab.tokens.length) lab.run({ reason: "recheck" });
    // Structural analysis does not depend on records, but personal relevance does.
    an.markDirty();
    if (state.view === "analisis") an.run({ reason: "recheck" });
    checkMigration();
  }

  /* ---------------------------------------------------------- keyboard */
  viewport.addEventListener("keydown", (e) => {
    const code = e.target.closest(".rm-node")?.dataset.code;
    if (code && e.key.startsWith("Arrow")) {
      e.preventDefault();
      const next = graph.neighbour(code, e.key);
      if (next) {
        graph.setRoving(next);
        graph.nodes.get(next).el.focus({ preventScroll: true });
      }
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "+" || e.key === "=") { e.preventDefault(); camera.zoomBy(1.25); }
    else if (e.key === "-" || e.key === "_") { e.preventDefault(); camera.zoomBy(0.8); }
    else if (e.key === "0") { e.preventDefault(); state.focus ? fitFocus() : fitVisible(); }
    else if (e.key === "f" || e.key === "F") { if (state.selected) { e.preventDefault(); toggleFocus(); } }
    else if (e.key === "Home") { e.preventDefault(); const first = graph.order.find((c) => !graph.out.has(c)); if (first) graph.nodes.get(first).el.focus(); }
  });

  document.addEventListener("keydown", (e) => {
    const typing = e.target.closest?.("input, select, textarea, [contenteditable='true']");
    if (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      searchInput.focus();
      searchInput.select();
      return;
    }
    if (e.key !== "Escape" || e.defaultPrevented) return;
    const pop = e.target.closest?.("[data-rm-pop][open]") || $("[data-rm-pop][open]");
    if (pop) {
      pop.open = false;
      pop.querySelector("summary")?.focus();
      return;
    }
    if (typing) return;
    if (pathBox.contains(e.target)) { setPathOpen(false); pathToggle.focus(); return; }
    if (!viewport.contains(e.target) && !panel.contains(e.target) && !stage.contains(e.target)) return;
    if (state.view === "simulasi") {
      // Esc steps back one level: inspector → overview. It never discards the scenario.
      if (state.selected) simulationBack({ fromGraph: viewport.contains(e.target) });
      return;
    }
    if (state.view === "analisis") {
      // Esc steps back one level: inspector → overview, then a highlighted chain is cleared.
      if (state.selected) analysisBack({ fromGraph: viewport.contains(e.target) });
      else if (state.chain) toggleChain(state.chain.kind);
      return;
    }
    if (state.path) { clearPath(); return; }
    if (state.focus) { toggleFocus(false); return; }
    if (state.selected) {
      const code = state.selected;
      clearSelection();
      returnFocus(code);
    }
  });

  /** After the panel closes, put keyboard focus back on the course it was opened from. */
  function returnFocus(code) {
    if (!code) return;
    let target = null;
    if (GRAPH_VIEWS.includes(state.view)) target = graph.nodes.get(code)?.el;
    else if (state.view === "daftar") target = $(`.rm-row[data-code="${CSS.escape(code)}"] .rm-row__main`);
    else target = $(`.rm-plan-item[data-code="${CSS.escape(code)}"] .rm-plan-item__name`) || $("#rm-plan-title");
    if (target && target.matches("h2")) target.tabIndex = -1;
    (target || $("#rm-main"))?.focus({ preventScroll: true });
  }

  $("[data-rm-close]").addEventListener("click", () => {
    const code = state.selected;
    clearSelection();
    returnFocus(code);
  });
  $("[data-rm-back]").addEventListener("click", () => {
    const previous = state.history.pop();
    if (previous) select(previous, { push: false });
    $("[data-rm-back]").hidden = state.history.length === 0;
  });

  /* ---------------------------------------------------------- popovers */
  for (const pop of $$("[data-rm-pop]")) {
    pop.addEventListener("toggle", () => {
      if (!pop.open) return;
      for (const other of $$("[data-rm-pop][open]")) if (other !== pop) other.open = false;
    });
  }
  document.addEventListener("pointerdown", (e) => {
    for (const pop of $$("[data-rm-pop][open]")) if (!pop.contains(e.target)) pop.open = false;
  });

  /* ---------------------------------------------------------- minimap drag */
  const mini = $("[data-rm-minisvg]");
  let miniDrag = false;
  const miniMove = (e) => {
    const ctm = mini.getScreenCTM();
    if (!ctm) return;
    const point = new DOMPoint(e.clientX, e.clientY).matrixTransform(ctm.inverse());
    camera.centerOn(point.x, point.y, { animate: false });
  };
  mini.addEventListener("pointerdown", (e) => { miniDrag = true; mini.setPointerCapture(e.pointerId); miniMove(e); e.preventDefault(); });
  mini.addEventListener("pointermove", (e) => { if (miniDrag) miniMove(e); });
  mini.addEventListener("pointerup", () => { miniDrag = false; });
  mini.addEventListener("pointercancel", () => { miniDrag = false; });

  /* ---------------------------------------------------------- resize */
  let lastSize = camera.size();
  new ResizeObserver(() => {
    const size = camera.size();
    if (!size.w || !size.h) return;
    if (!state.cameraReady) { overviewCamera(false); lastSize = size; return; }
    const dx = (size.w - lastSize.w) / 2;
    const dy = (size.h - lastSize.h) / 2;
    lastSize = size;
    camera.set(camera.x + dx, camera.y + dy, camera.k);
  }).observe(viewport);

  /* ---------------------------------------------------------- URL, toast, migration */
  function syncUrl({ push = false } = {}) {
    const params = new URLSearchParams();
    if (data.demo) params.set("kurikulum", "demo");
    for (const [key, value] of Object.entries(state.filters)) if (value) params.set(key, value);
    if (state.selected) params.set("matkul", state.selected);
    if (state.view !== "peta") params.set("tampilan", state.view);
    if (state.view === "analisis") for (const [key, value] of an.params()) params.set(key, value);
    // The scenario travels in the URL (shareable, back/forward), never in storage.
    for (const token of lab.tokens) params.append("andai", token);
    if (state.view === "simulasi" && !state.simReturn && state.galaxyReturn) {
      for (const [key, value] of state.galaxyParams) params.append(key, value);
    }
    syncScenarioLinks();
    const next = `${location.pathname}${params.size ? `?${params}` : ""}`;
    if (next === `${location.pathname}${location.search}`) return;
    if (push) history.pushState(null, "", next); else history.replaceState(null, "", next);
  }

  /** Keep the mode tabs (real links) and the scenario badge in step with the current scenario. */
  function syncScenarioLinks() {
    const count = $("[data-rm-simcount]");
    count.firstChild.nodeValue = String(lab.tokens.length);
    count.hidden = lab.tokens.length === 0;
    for (const link of $$("[data-rm-mode-link]")) {
      const url = new URL(link.href, location.href);
      url.searchParams.delete("andai");
      for (const token of lab.tokens) url.searchParams.append("andai", token);
      if (link.dataset.rmModeLink === "analisis") {
        url.searchParams.delete("ukuran");
        url.searchParams.delete("cakupan");
        for (const [key, value] of an.params()) url.searchParams.set(key, value);
      }
      link.href = `${url.pathname}${url.search}`;
    }
  }

  /* ---------------------------------------------------------- analysis glue */
  /** The chain to draw: the global longest chain, or the one through the inspected course. */
  function chainPath() {
    if (!state.chain || !an.result?.graph) return null;
    const path = state.chain.kind === "global" ? an.result.graph.chain : an.result.graph.course_chain;
    return path?.length > 1 ? path : null;
  }

  /** Graph → panel synchronisation: mark the selected course in the ranking, reflect the chain toggle. */
  function syncAnalysisPanel() {
    for (const item of $$("[data-rm-anlab] li[data-code]", an.el)) {
      if (item.dataset.code === state.selected) item.setAttribute("aria-current", "true"); else item.removeAttribute("aria-current");
    }
    for (const button of $$("[data-rm-anchain]", an.el)) {
      button.setAttribute("aria-pressed", String(state.chain?.kind === button.dataset.rmAnchain && Boolean(chainPath())));
    }
  }

  function analysisResult(result, { reason }) {
    if (result.course && courses.has(result.course)) state.selected = result.course;
    else if (!result.course && reason !== "select") state.selected = null;
    // A course chain belongs to one course; a new inspector starts without it.
    if (state.chain?.kind === "course" && state.chain.for !== (result.course || null)) state.chain = null;
    applyHighlight();
    // Choosing another metric or scope gets its own history entry, so Back returns to the previous one.
    syncUrl({ push: reason === "metric" || reason === "scope" });
    if (reason === "metric" || reason === "scope") announce(`Analisis diperbarui: ${result.peek}.`);
    else if (reason === "recheck") announce("Analisis dihitung ulang dari data pribadimu yang terbaru.");
    else if (reason === "select" && state.selected) {
      const label = graph.nodes.get(state.selected)?.anLabel;
      announce(`${courses.get(state.selected).name}: ${label || "di luar cakupan analisis"}.`);
    }
  }

  /** Inspector → overview, keeping metric and scope. Focus returns to where the user was. */
  function analysisBack({ fromGraph = false } = {}) {
    const code = state.selected;
    state.selected = null;
    if (state.chain?.kind === "course") state.chain = null;
    applyHighlight();
    an.run({ course: "", reason: "back", focusCode: code, moveFocus: !fromGraph });
    if (fromGraph && code) graph.nodes.get(code)?.el.focus({ preventScroll: true });
    syncUrl();
  }

  /** Back to the normal map. Selection and camera stay; nothing is discarded because nothing was changed. */
  function exitAnalysis() {
    setView("peta", { focusTab: true });
    announce("Kembali ke peta.");
  }

  function toggleChain(kind) {
    const on = !(state.chain?.kind === kind);
    state.chain = on ? { kind, for: kind === "course" ? state.selected : null } : null;
    const path = chainPath();
    if (on && !path) { state.chain = null; return; }
    applyHighlight();
    if (on) fitCodes(path);
    announce(on ? `Rantai ${path.length} mata kuliah disorot di peta, ${path.length - 1} langkah.` : "Sorotan rantai dihapus.");
  }

  /** "Bingkai relasinya": the inspected course with its prerequisites and successors (from Python's relations). */
  function frameAnalysisRelated() {
    if (!state.selected) return;
    const rel = data.relations[state.selected];
    fitCodes([state.selected, ...Object.keys(rel.up), ...Object.keys(rel.down)]);
  }

  /* ---------------------------------------------------------- simulation glue */
  function addAssumption(token, { stay = false } = {}) {
    const code = tokenCode(token);
    if (!courses.has(code)) return;
    const known = lab.tokens.some((t) => tokenCode(t) === code);
    if (!known && lab.tokens.length >= (data.maxInputs || 12)) {
      showToast(`Skenario dibatasi ${data.maxInputs || 12} andaian. Hapus salah satu dulu.`, true);
      return;
    }
    const course = stay ? "" : code;
    if (state.view !== "simulasi") {
      lab.tokens = lab.withToken(token);
      lab.markDirty();
      setView("simulasi", { simCourse: course, simReason: "edit" });
      return;
    }
    state.selected = course || null;
    if (course) graph.setRoving(course);
    applyHighlight();
    lab.run({ tokens: lab.withToken(token), course, reason: "edit" });
  }

  function simulationResult(result, { reason, changed }) {
    if (result.course && courses.has(result.course)) state.selected = result.course;
    else if (!result.course && reason !== "select") state.selected = null;
    applyHighlight();
    // Scenario edits get their own history entry, so Back undoes them one at a time.
    syncUrl({ push: reason === "edit" || reason === "remove" || reason === "reset" });
    const s = result.summary;
    if (changed) showToast("Data pribadimu berubah sejak simulasi dibuka. Hasil dihitung ulang dari data terbaru.");
    if (reason !== "select" && reason !== "back" && !state.selected) requestAnimationFrame(() => frameSimulation(false));
    if (reason === "edit" || reason === "remove" || reason === "reset" || reason === "recheck") {
      announce(lab.tokens.length
        ? `Simulasi diperbarui. ${s.related_total} mata kuliah berpotensi terdampak, ${s.plan_review} rencana perlu ditinjau.`
        : "Skenario kosong. Belum ada andaian.");
    } else if (reason === "select" && state.selected) {
      const c = courses.get(state.selected);
      const tone = graph.lastRel.get(state.selected);
      announce(`Dampak simulasi untuk ${c.name}: ${tone ? data.toneLabels[tone.slice(4)] : "tidak ada perubahan persyaratan yang diketahui"}.`);
    }
  }

  /** Inspector → overview, keeping the scenario. Focus returns to where the user was. */
  function simulationBack({ fromGraph = false } = {}) {
    const code = state.selected;
    state.selected = null;
    applyHighlight();
    lab.run({ course: "", reason: "back", focusCode: code, moveFocus: !fromGraph });
    if (fromGraph && code) graph.nodes.get(code)?.el.focus({ preventScroll: true });
    syncUrl();
  }

  /** Keluar: discard the scenario and restore the mode, selection and camera from before. */
  function exitSimulation() {
    if (!state.simReturn && state.galaxyReturn) {
      lab.discard();
      location.assign(state.galaxyReturn);
      return;
    }
    const back = state.simReturn || { view: "peta", selected: null, camera: null };
    state.simReturn = null;
    lab.discard();
    state.selected = back.selected && courses.has(back.selected) ? back.selected : null;
    const view = back.view === "simulasi" ? "peta" : back.view;
    setView(view, { push: true });
    if (!state.selected) closePanel();
    applyHighlight();
    if (back.camera && GRAPH_VIEWS.includes(view)) camera.set(back.camera.x, back.camera.y, back.camera.k, { animate: true });
    syncUrl();
    announce("Simulasi ditutup. Skenario dibuang; data pribadimu tidak berubah.");
    $(`[data-rm-mode-link="${view}"]`)?.focus();
  }

  /** Frame the scenario and its affected courses; only when asked, or when none of them is on screen. */
  function frameSimulation(force) {
    if (!canvasVisible()) return;
    const codes = [...(graph.lastRel?.keys() || [])].filter((code) => graph.positions.has(code));
    if (!codes.length) return;
    const area = openArea();
    if (!force) {
      const onScreen = codes.some((code) => {
        const r = graph.rectOf(code);
        const left = camera.x + r.x * camera.k;
        const top = camera.y + r.y * camera.k;
        return left + r.w * camera.k > area.left && left < area.right && top + r.h * camera.k > area.top && top < area.bottom;
      });
      if (onScreen) return;
    }
    fitCodes(codes, area);
  }

  /** Fit a set of courses into the part of the canvas no panel covers. */
  function fitCodes(list, area = openArea()) {
    if (!canvasVisible()) return;
    const codes = list.filter((code) => graph.positions.has(code));
    if (!codes.length) return;
    const rect = graph.bounds(codes);
    const pad = 48;
    // The sticky semester ruler can cover the top band of the canvas; keep framed courses below it.
    const top = area.top + Math.max(graph.ruler?.offsetHeight || 0, 36);
    const width = area.right - area.left - pad * 2;
    const height = area.bottom - top - pad * 2;
    const k = Math.max(0.4, Math.min(1, width / rect.w, height / rect.h));
    // Too big even at minimum zoom: anchor at the top-left (prerequisites come first) instead of centring,
    // so the start of the set stays on screen rather than being cut on every side.
    const x = rect.w * k > width ? area.left + pad - rect.x * k : (area.left + area.right) / 2 - (rect.x + rect.w / 2) * k;
    const y = rect.h * k > height ? top + pad - rect.y * k : (top + area.bottom) / 2 - (rect.y + rect.h / 2) * k;
    camera.set(x, y, k, { animate: true });
    quietHint();
  }

  function flashSelected() {
    requestAnimationFrame(() => {
      centerSelected(true);
      graph.nodes.get(state.selected)?.el.classList.remove("is-flash");
      requestAnimationFrame(() => graph.nodes.get(state.selected)?.el.classList.add("is-flash"));
    });
  }

  document.addEventListener("visibilitychange", () => {
    // Records may have changed in another tab; the server compares baselines (?dasar=).
    if (document.visibilityState === "visible" && state.view === "simulasi" && lab.tokens.length) {
      lab.run({ reason: "recheck", onlyIfChanged: true });
    }
  });

  let toastTimer = 0;
  function showToast(message, error = false) {
    toastEl.textContent = message;
    toastEl.classList.toggle("is-error", error);
    toastEl.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("is-on"), error ? 6000 : 3200);
  }
  function announce(text) {
    announcer.textContent = "";
    requestAnimationFrame(() => { announcer.textContent = text; });
  }

  let localStatuses = {};
  function checkMigration() {
    const banner = $("[data-rm-migrate]");
    const candidates = Object.entries(localStatuses).filter(([code, status]) =>
      courses.has(code) && status !== "unknown" && !state.statuses[code]);
    banner.hidden = candidates.length === 0;
    $("[data-rm-migrate-count]").textContent = String(candidates.length);
  }
  if (!data.demo) {
    const personal = loadPersonal();
    if (personal.ok) localStatuses = personal.state.roadmap.course_statuses || {};
    checkMigration();
    $("[data-rm-migrate-go]").addEventListener("click", async () => {
      try {
        const response = await fetch(data.urls.importLocal, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": data.csrf },
          body: JSON.stringify({ statuses: localStatuses }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error);
        applyState(result);
      } catch (error) {
        showToast(error.message || "Status lokal belum bisa ditambahkan.", true);
      }
    });
  }

  /* ---------------------------------------------------------- start */
  refreshStatuses();
  // Restore the server-side selection first, so the URL rewrites below keep ?matkul=.
  if (data.selected) {
    state.selected = data.selected;
    graph.setRoving(data.selected);
    if (!LAYER_VIEWS.includes(state.view)) {
      openPanel();
      state.detailFor = data.selected;   // the server rendered this course's detail
      syncDetailActions();
      $("[data-rm-crumb]").textContent = courses.get(data.selected).name;
    }
  }
  state.filters = readFilters();
  if (state.filters.q) runSearch(state.filters.q); else applyFilters();
  setView(state.view, { push: false });
  // Hash anchors (#detail, #rencana) only serve the no-JS redirects.
  if (location.hash) history.replaceState(null, "", `${location.pathname}${location.search}`);
  overviewCamera(false);
  applyHighlight();
  if (data.selected) requestAnimationFrame(() => centerSelected(true));
  else if (state.view === "simulasi") requestAnimationFrame(() => frameSimulation(false));
  if (state.view === "simulasi" && lab.dirty) lab.run({ course: state.selected || "", reason: "enter" });
  if (state.view === "analisis" && !an.result) an.run({ course: state.selected || "", reason: "enter" });
  syncScenarioLinks();
  root.classList.add("is-ready");
}

/* ---------------------------------------------------------- bootstrap
   Must stay the LAST statement of this module: `init` is hoisted, but the
   module-level `const`s above (VIEWS, normaliseView) are not initialised until
   their line runs. Calling init() earlier throws a TDZ ReferenceError. */
const dataEl = document.getElementById("rm-data");
if (dataEl) init(JSON.parse(dataEl.textContent));
