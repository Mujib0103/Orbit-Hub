/**
 * Orbit Hub — Course Roadmap controller (ES module).
 *
 * Wires the server-rendered workspace to the interactive graph. Academic
 * answers (relations, search ranking, shortest paths, prerequisite evaluation,
 * plan checks) always come from Python through the embedded payload or the
 * small JSON endpoints. This file only presents them and sends user actions back.
 *
 * Workspace modes (Peta / Daftar / Rencana) are real links (?tampilan=…), so
 * they work without JavaScript. Here they switch in place, keep the selection
 * and the camera, and add a browser-history entry.
 */
import { Camera } from "./camera.js";
import { GraphView, zoomLevel } from "./graph.js";
import { load as loadPersonal } from "../storage.js";

const VIEWS = ["peta", "daftar", "rencana"];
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
      if (viewport.classList.contains("is-dragging")) return;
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

  const canvasVisible = () => state.view === "peta" && viewport.clientWidth > 0 && viewport.clientHeight > 0;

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
    try {
      const url = data.urls.detail.replace("__CODE__", encodeURIComponent(code));
      const response = await fetch(url, { signal: detailRequest.signal, headers: { Accept: "text/html" } });
      if (!response.ok) throw new Error(String(response.status));
      detailBody.innerHTML = await response.text();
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
    if (stage.classList.contains("has-panel") && getComputedStyle(panel).position !== "static") {
      const p = panel.getBoundingClientRect();
      if (getComputedStyle(panel).position === "fixed") area.bottom = Math.max(120, Math.min(area.bottom, p.top - v.top));
      else if (p.left > v.left + v.width / 2 && p.left < v.right) area.right = Math.max(160, p.left - v.left);
    }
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
    if (fit && shown && shown < data.courses.length && state.view === "peta") fitVisible();
    updateFilterNote();
    syncUrl();
  }

  /** Make filtered states visible on the map, including related courses the filter hides. */
  function updateFilterNote() {
    const active = Object.values(state.filters).some(Boolean);
    if (!active) { filterNote.hidden = true; return; }
    let hiddenRelated = 0;
    if (state.selected) {
      const rel = data.relations[state.selected];
      const codes = [...(state.mode !== "down" ? Object.entries(rel.up) : []), ...(state.mode !== "up" ? Object.entries(rel.down) : [])]
        .filter(([, d]) => state.mode !== "direct" || d === 1).map(([code]) => code);
      hiddenRelated = codes.filter((code) => graph.out.has(code)).length;
    }
    const text = document.createElement("span");
    if (hiddenRelated) {
      text.append(`${hiddenRelated} mata kuliah terkait diredupkan oleh saringan.`);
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
    if (state.view === "peta" && !state.selected) overviewCamera(true);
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
  function setView(view, { push = true, focusTab = false } = {}) {
    view = normaliseView(view);
    const changed = view !== state.view;
    state.view = view;
    root.dataset.view = view;
    for (const link of $$("[data-rm-mode-link]")) {
      if (link.dataset.rmModeLink === view) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
    }
    if (view !== "peta" && state.focus) toggleFocus(false);
    if (view === "peta") {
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
    setView(params.get("tampilan"), { push: false });
    const code = params.get("matkul");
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
      requestAnimationFrame(() => {
        centerSelected(true);
        graph.nodes.get(state.selected)?.el.classList.remove("is-flash");
        requestAnimationFrame(() => graph.nodes.get(state.selected)?.el.classList.add("is-flash"));
      });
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
    if (state.view === "peta") target = graph.nodes.get(code)?.el;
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
    const next = `${location.pathname}${params.size ? `?${params}` : ""}`;
    if (next === `${location.pathname}${location.search}`) return;
    if (push) history.pushState(null, "", next); else history.replaceState(null, "", next);
  }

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
    openPanel();
    syncDetailActions();
    $("[data-rm-crumb]").textContent = courses.get(data.selected).name;
  }
  state.filters = readFilters();
  if (state.filters.q) runSearch(state.filters.q); else applyFilters();
  setView(state.view, { push: false });
  // Hash anchors (#detail, #rencana) only serve the no-JS redirects.
  if (location.hash) history.replaceState(null, "", `${location.pathname}${location.search}`);
  overviewCamera(false);
  if (data.selected) requestAnimationFrame(() => centerSelected(true));
  applyHighlight();
  root.classList.add("is-ready");
}

/* ---------------------------------------------------------- bootstrap
   Must stay the LAST statement of this module: `init` is hoisted, but the
   module-level `const`s above (VIEWS, normaliseView) are not initialised until
   their line runs. Calling init() earlier throws a TDZ ReferenceError. */
const dataEl = document.getElementById("rm-data");
if (dataEl) init(JSON.parse(dataEl.textContent));
