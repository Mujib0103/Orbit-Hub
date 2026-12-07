/**
 * Orbit Hub — Course Roadmap controller (ES module).
 *
 * Wires the server-rendered page to the interactive graph. Academic answers
 * (relations, search ranking, shortest paths, prerequisite evaluation, plan
 * checks) always come from Python through the embedded payload or the small
 * JSON endpoints. This file only presents them and sends user actions back.
 */
import { Camera } from "./camera.js";
import { GraphView } from "./graph.js";
import { load as loadPersonal } from "../storage.js";

const dataEl = document.getElementById("rm-data");
if (dataEl) init(JSON.parse(dataEl.textContent));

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
  const toastEl = document.querySelector("[data-rm-toast]");
  const announcer = document.createElement("p");
  announcer.className = "visually-hidden";
  announcer.setAttribute("aria-live", "polite");
  root.append(announcer);
  const courses = new Map(data.courses.map((c) => [c.code, c]));
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const narrow = window.matchMedia("(max-width: 61.99rem)");
  const query = new URLSearchParams(location.search);

  const state = {
    selected: null,
    hover: null,
    mode: "all",
    path: null,
    focus: false,
    history: [],
    matches: null,
    view: query.get("tampilan") === "daftar" ? "list" : "graph",
    statuses: data.statuses,
    evaluations: data.evaluations,
    plan: data.plan,
    filters: readFilters(),
    savedCamera: null,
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
      viewport.dataset.zoom = cam.k < 0.5 ? "far" : cam.k < 1.05 ? "mid" : "near";
      viewport.style.setProperty("--gx", `${cam.x}px`);
      viewport.style.setProperty("--gy", `${cam.y}px`);
      viewport.style.setProperty("--gs", `${Math.max(8, 26 * cam.k)}px`);
    },
    onWheelHint: () => {
      const hint = $("[data-rm-hint]");
      hint.textContent = "Tahan Ctrl (⌘ di Mac) sambil menggulir untuk zoom. Gulir biasa tetap menggulir halaman.";
      hint.classList.add("is-loud");
      clearTimeout(hintTimer);
      hintTimer = setTimeout(() => hint.classList.remove("is-loud"), 2200);
    },
  });
  camera.setBounds(graph.worldBounds());
  if (matchMedia("(pointer: coarse)").matches) {
    $("[data-rm-hint]").textContent = "Geser ke samping atau pakai dua jari untuk menggeser · cubit untuk zoom · ketuk mata kuliah untuk menelusuri";
  }

  function overviewCamera(animate = false) {
    const { w } = camera.size();
    const fitK = Math.min(1, (w - 48) / graph.worldW, (viewport.clientHeight - 48) / graph.worldH);
    if (fitK >= 0.34) {
      camera.fit({ x: 0, y: 0, w: graph.worldW, h: graph.worldH }, { padding: 20, maxK: 1, animate });
    } else {
      // Small screens: start readable at the first semesters instead of a tiny overview.
      const k = 0.74;
      camera.set(-(40) * k + 8, -(40) * k + 4, k, { animate });
    }
  }

  /* ---------------------------------------------------------- highlight */
  function applyHighlight() {
    if (state.hover && !state.path && state.hover !== state.selected) {
      graph.highlight({ selected: state.hover, relations: data.relations, mode: "direct", hoverOnly: true });
    } else {
      graph.highlight({ selected: state.selected, relations: data.relations, mode: state.mode, path: state.path });
    }
    for (const row of $$(".rm-row")) {
      const rel = graph.lastRel?.get(row.dataset.code);
      if (rel && !state.hover) row.dataset.rel = rel; else delete row.dataset.rel;
      if (row.dataset.code === state.selected) row.setAttribute("aria-current", "true"); else row.removeAttribute("aria-current");
    }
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
    }
    applyHighlight();
    openPanel();
    loadDetail(code, source);
    $("[data-rm-center]").disabled = false;
    $("[data-rm-focus]").disabled = false;
    $("[data-rm-back]").hidden = state.history.length === 0;
    const c = courses.get(code);
    const rel = data.relations[code];
    announce(`Dipilih ${c.name}. ${Object.keys(rel.up).length} prasyarat, ${Object.keys(rel.down).length} lanjutan, termasuk tidak langsung.`);
    if (source !== "graph" && state.view === "graph") requestAnimationFrame(() => centerSelected(false));
    syncUrl();
  }

  function clearSelection() {
    if (state.focus) toggleFocus(false);
    state.selected = null;
    state.history = [];
    applyHighlight();
    closePanel();
    $("[data-rm-center]").disabled = true;
    $("[data-rm-focus]").disabled = true;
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

  let detailRequest;
  async function loadDetail(code, source) {
    detailRequest?.abort();
    detailRequest = new AbortController();
    $("[data-rm-crumb]").textContent = courses.get(code).name;
    panel.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(data.urls.detail.replace("__CODE__", encodeURIComponent(code)), { signal: detailRequest.signal, headers: { Accept: "text/html" } });
      if (!response.ok) throw new Error(String(response.status));
      detailBody.innerHTML = await response.text();
      detailBody.scrollTop = 0;
      panel.scrollTop = 0;
      if (narrow.matches || source === "link-keyboard") $("#rm-detail-title", panel)?.focus({ preventScroll: true });
    } catch (error) {
      if (error.name !== "AbortError") detailBody.innerHTML = '<p class="rm-empty">Detail belum bisa dimuat. Periksa apakah server Orbit masih berjalan, lalu coba lagi.</p>';
    } finally {
      panel.removeAttribute("aria-busy");
    }
  }

  function centerSelected(force = true) {
    const rect = graph.rectOf(state.selected);
    if (!rect) return;
    if (force) camera.centerOn(rect.x + rect.w / 2, rect.y + rect.h / 2, { k: Math.max(camera.k, 0.7) });
    else camera.reveal(rect, { margin: 60 });
  }

  /* ---------------------------------------------------------- focus mode */
  function fitFocus() {
    const b = graph.worldBounds();
    camera.fit(b, { padding: 56, maxK: 1 });
  }

  function toggleFocus(on = !state.focus) {
    const button = $("[data-rm-focus]");
    const note = $("[data-rm-focusnote]");
    if (on && !state.selected) return;
    if (on === state.focus) return;
    // Focus mode hides unrelated nodes; keep keyboard focus on a visible node.
    const hadNodeFocus = !!document.activeElement?.closest?.(".rm-node");
    state.focus = on;
    button.setAttribute("aria-pressed", String(on));
    if (on) {
      state.savedCamera = { x: camera.x, y: camera.y, k: camera.k };
      graph.enterFocus(state.selected);
      camera.setBounds(graph.worldBounds());
      fitFocus();
      const c = courses.get(state.selected);
      const rel = data.relations[state.selected];
      note.textContent = `Fokus: ${c.name} — ${Object.keys(rel.up).length} prasyarat di kiri, ${Object.keys(rel.down).length} lanjutan di kanan, disusun menurut kedalaman rantai. Esc untuk kembali.`;
      note.hidden = false;
    } else {
      graph.exitFocus();
      camera.setBounds(graph.worldBounds());
      const saved = state.savedCamera;
      if (saved) camera.set(saved.x, saved.y, saved.k, { animate: true });
      note.hidden = true;
    }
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
    $("[data-rm-count]").textContent = `${shown} dari ${data.courses.length} mata kuliah`;
    const active = Object.values(state.filters).some(Boolean);
    $("[data-rm-clear]").hidden = !active;
    viewport.classList.toggle("has-filter", active);
    if (fit && shown && shown < data.courses.length && state.view === "graph") fitVisible();
    syncUrl();
  }

  function fitVisible() {
    const codes = [...graph.positions.keys()].filter((code) => !graph.out.has(code));
    const rect = graph.bounds(codes.length ? codes : graph.positions.keys());
    camera.fit(rect, { padding: 48, maxK: 1 });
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
      suggest.hidden = true;
      searchInput.setAttribute("aria-expanded", "false");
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
    filterForm.reset();
    for (const select of filterForm.querySelectorAll("select")) select.value = "";
    searchInput.value = "";
    state.filters = readFilters();
    state.matches = null;
    renderSuggestions([]);
    applyFilters();
    if (state.view === "graph" && !state.selected) overviewCamera(true);
  });

  /* ---------------------------------------------------------- toolbar */
  for (const button of $$("[data-rm-mode]")) {
    button.addEventListener("click", () => {
      state.mode = button.dataset.rmMode;
      for (const b of $$("[data-rm-mode]")) { b.setAttribute("aria-checked", String(b === button)); b.tabIndex = b === button ? 0 : -1; }
      applyHighlight();
    });
  }
  $(".rm-relmode .segmented").addEventListener("keydown", (e) => {
    if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
    const buttons = $$("[data-rm-mode]");
    const i = buttons.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    const next = buttons[(i + (e.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length];
    next.focus();
    next.click();
  });

  function setView(view) {
    state.view = view;
    stage.classList.toggle("is-list", view === "list");
    for (const b of $$("[data-rm-view]")) b.setAttribute("aria-pressed", String(b.dataset.rmView === view));
    if (view === "graph") requestAnimationFrame(() => camera.set(camera.x, camera.y, camera.k));
    syncUrl();
  }
  for (const b of $$("[data-rm-view]")) b.addEventListener("click", () => setView(b.dataset.rmView));

  $("[data-rm-zoom='in']").addEventListener("click", () => camera.zoomBy(1.25));
  $("[data-rm-zoom='out']").addEventListener("click", () => camera.zoomBy(0.8));
  $("[data-rm-fit]").addEventListener("click", () => (state.focus ? fitFocus() : fitVisible()));
  $("[data-rm-reset]").addEventListener("click", () => {
    if (state.focus) toggleFocus(false);
    overviewCamera(true);
  });
  $("[data-rm-center]").addEventListener("click", () => centerSelected(true));
  $("[data-rm-focus]").addEventListener("click", () => toggleFocus());

  /* ---------------------------------------------------------- path finder */
  const pathToggle = $("[data-rm-pathtoggle]");
  const pathBox = $("#rm-pathfinder");
  const pathForm = $("[data-rm-pathform]");
  const pathResult = $("[data-rm-pathresult]");
  const pathClear = $("[data-rm-pathclear]");
  pathToggle.addEventListener("click", () => {
    const open = pathBox.hidden;
    pathBox.hidden = !open;
    pathToggle.setAttribute("aria-expanded", String(open));
    if (open) {
      if (state.selected && !pathForm.elements.dari.value) pathForm.elements.dari.value = state.selected;
      pathForm.elements[pathForm.elements.dari.value ? "ke" : "dari"].focus();
    } else {
      clearPath();
    }
  });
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
      pathClear.hidden = !state.path;
      if (state.focus) toggleFocus(false);
      applyHighlight();
      if (state.path && state.view === "graph") camera.fit(graph.bounds(state.path), { padding: 72, maxK: 1 });
    } catch (error) {
      pathResult.textContent = error.message;
    }
  });
  function clearPath() {
    state.path = null;
    pathResult.replaceChildren();
    pathClear.hidden = true;
    applyHighlight();
  }
  pathClear.addEventListener("click", clearPath);

  /* ---------------------------------------------------------- delegated links + forms */
  root.addEventListener("click", (e) => {
    const link = e.target.closest("[data-select]");
    if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return;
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
    if (result.html.detail && state.selected) {
      const scroll = panel.scrollTop;
      const bodyScroll = detailBody.scrollTop;
      const openDetails = $$("details[open] > summary", detailBody).map((s) => s.textContent);
      detailBody.innerHTML = result.html.detail;
      for (const summary of $$("details > summary", detailBody)) {
        if (openDetails.includes(summary.textContent)) summary.parentElement.open = true;
      }
      panel.scrollTop = scroll;
      detailBody.scrollTop = bodyScroll;
    }
    if (state.filters.status) applyFilters();
    if (result.message) showToast(result.message);
    checkMigration();
  }

  /* ---------------------------------------------------------- keyboard */
  viewport.addEventListener("keydown", (e) => {
    if (e.target.closest(".rm-hud")) return;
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
    if (e.key === "+" || e.key === "=") { e.preventDefault(); camera.zoomBy(1.25); }
    else if (e.key === "-" || e.key === "_") { e.preventDefault(); camera.zoomBy(0.8); }
    else if (e.key === "0") { e.preventDefault(); state.focus ? fitFocus() : fitVisible(); }
    else if (e.key === "f" || e.key === "F") { if (state.selected) { e.preventDefault(); toggleFocus(); } }
    else if (e.key === "Home") { e.preventDefault(); const first = graph.order.find((c) => !graph.out.has(c)); if (first) graph.nodes.get(first).el.focus(); }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || e.defaultPrevented) return;
    if (e.target.closest?.("input, select, textarea")) return;
    if (!viewport.contains(e.target) && !panel.contains(e.target)) return;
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
    const target = state.view === "graph"
      ? graph.nodes.get(code)?.el
      : document.querySelector(`.rm-row[data-code="${CSS.escape(code)}"] .rm-row__main`);
    target?.focus({ preventScroll: true });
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

  /* ---------------------------------------------------------- minimap */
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
    const dx = (size.w - lastSize.w) / 2;
    const dy = (size.h - lastSize.h) / 2;
    lastSize = size;
    camera.set(camera.x + dx, camera.y + dy, camera.k);
    if (state.selected && state.view === "graph") centerSelected(false);
  }).observe(viewport);

  /* ---------------------------------------------------------- URL, toast, migration */
  function syncUrl() {
    const params = new URLSearchParams();
    if (data.demo) params.set("kurikulum", "demo");
    for (const [key, value] of Object.entries(state.filters)) if (value) params.set(key, value);
    if (state.view === "list") params.set("tampilan", "daftar");
    if (state.selected) params.set("matkul", state.selected);
    const next = `${location.pathname}${params.size ? `?${params}` : ""}${location.hash}`;
    history.replaceState(null, "", next);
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
  state.filters = readFilters();
  if (state.filters.q) runSearch(state.filters.q); else applyFilters();
  setView(state.view);
  overviewCamera(false);
  if (data.selected) {
    state.selected = data.selected;
    graph.setRoving(data.selected);
    openPanel();
    $("[data-rm-crumb]").textContent = courses.get(data.selected).name;
    $("[data-rm-center]").disabled = false;
    $("[data-rm-focus]").disabled = false;
    requestAnimationFrame(() => centerSelected(true));
  }
  applyHighlight();
  root.classList.add("is-ready");
  reduced.addEventListener?.("change", () => root.classList.toggle("is-reduced", reduced.matches));
}
