/**
 * Orbit Career Galaxy — page orchestration.
 *
 * The server owns every academic fact and every URL (/galaksi?bidang=&tampilan=&sasaran=&banding=&matkul=).
 * This module only: fetches /galaksi/data for in-place navigation (sequence number + AbortController,
 * so a slow answer never overwrites a newer one), swaps the server-rendered panel/stage HTML, keeps
 * history in step, moves the camera, and draws the canvas through galaxy-render.js.
 *
 * Lifecycle: a frame is requested only when something changed; one rAF at most is pending; nothing
 * runs while the tab is hidden; camera tweens are skipped for prefers-reduced-motion and "Efek ringan";
 * all listeners hang off one AbortController (destroy()). Without canvas support the server-rendered
 * index stays visible (same links), and every control still works through plain links and forms.
 */
import { clamp, easeInOutCubic, fitDistance, lerpCamera, makeCamera, makeView, overviewLayout, pick, placeLabels,
         systemLayout } from "./galaxy-math.js";
import { createRenderer } from "./galaxy-render.js";

const LITE_KEY = "orbit-hub.galaksi.ringan";
const PRIORITY = { inti: 60, sasaran: 58, fondasi: 50, prasyarat: 40, pilihan: 30 };
const PITCH = { overview: 0.86, system: 0.52 };
const TWEEN_MS = 950;

export function initGalaxy(root, data, env = {}) {
  const win = env.window || window;
  const doc = env.document || document;
  const $ = (selector, scope = root) => scope.querySelector(selector);
  const $$ = (selector, scope = root) => [...scope.querySelectorAll(selector)];
  const life = new AbortController();
  const on = (target, type, fn, options = {}) => target.addEventListener(type, fn, { ...options, signal: life.signal });

  const stage = $("[data-gx-stage]");
  const sky = $("[data-gx-sky]");
  const canvas = $("[data-gx-canvas]");
  const content = $("[data-gx-content]");
  const panel = $("[data-gx-panel]");
  const body = $("[data-gx-body]");
  const crumbs = $("[data-gx-crumbs]");
  const views = $("[data-gx-views]");
  const stageTitle = $("[data-gx-stagetitle]");
  const hint = $("[data-gx-hint]");
  const grip = $("[data-gx-sheet]");
  const peek = $("[data-gx-peek]");
  const effects = $("[data-gx-effects]");
  const live = doc.querySelector("[data-gx-live]");
  const toastEl = doc.querySelector("[data-rm-toast]");
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const narrow = win.matchMedia("(max-width: 48rem)");
  const pagePath = new URL(data.urls.page, win.location.href).pathname;

  let scene = data.scene;
  let layout = null;
  let renderer = null;
  try {
    renderer = canvas && canvas.getContext ? createRenderer(canvas, { doc, win }) : null;
  } catch {
    renderer = null;
  }
  const st = {
    cam: makeCamera(),
    view: makeView(1, 1),
    frame: 0,
    dirty: true,
    anim: null,
    hits: [],
    hover: null,
    reveal: false,
    focus: false,
    drag: null,
    seq: 0,
    ctrl: null,
    sizes: new Map(),
    lite: readLite(),
    stats: { frames: 0, total: 0, max: 0, last: 0 },
    destroyed: false,
  };

  if (!renderer) root.classList.add("gx-nocanvas");
  root.classList.add("gx-js");
  setLite(st.lite, false);

  /* ---------------------------------------------------------- scene model */
  function buildLayout() {
    const fields = scene.fields.map((f) => ({ ...f, count: f.courses.length }));
    const positions = new Map(overviewLayout(fields).map((p) => [p.id, p]));
    const byId = new Map(fields.map((f) => {
      const p = positions.get(f.id);
      return [f.id, { ...f, pos: { x: p.x, y: p.y, z: p.z }, r: p.r }];
    }));
    let system = null;
    const active = scene.active;
    if (active && byId.has(active.field)) {
      const field = byId.get(active.field);
      const groups = { fondasi: [], inti: [], sasaran: active.targets, pilihan: active.optional, prasyarat: active.support };
      for (const [code, role] of field.courses) if (role === "fondasi" || role === "inti") groups[role].push(code);
      const sys = systemLayout(field.id, groups, { radius: field.r, tilt: field.visual.tilt });
      system = { fieldId: field.id, centre: field.pos, planetR: field.r, tilt: sys.tilt, orbits: sys.orbits, moons: sys.moons, outer: Math.max(...sys.orbits.map((o) => o.r), field.r * 2) };
    }
    const extent = Math.max(6, ...[...byId.values()].map((f) => Math.hypot(f.pos.x, f.pos.z) + f.r * 2));
    layout = { byId, system, extent };
  }

  const showsSystem = () => Boolean(layout.system) && scene.view === "galaksi";

  function targetCamera() {
    const keep = { yaw: st.cam.yaw };
    if (!showsSystem()) {
      return { tx: 0, ty: 0, tz: 0, ...keep, pitch: PITCH.overview, dist: fitDistance(layout.extent, st.fit || st.view, 0.9) };
    }
    const sys = layout.system;
    const base = { tx: sys.centre.x, ty: sys.centre.y, tz: sys.centre.z, ...keep, pitch: PITCH.system,
                   dist: fitDistance(sys.outer * 1.08, st.fit || st.view, 0.92) };
    if (st.focus && scene.selected) {
      const moon = sys.moons.find((m) => m.code === scene.selected);
      if (moon) return { ...base, tx: sys.centre.x + moon.x, ty: sys.centre.y + moon.y, tz: sys.centre.z + moon.z, dist: base.dist * 0.5 };
    }
    return base;
  }

  function animateTo(target, { instant = false } = {}) {
    if (instant || reduced.matches || st.lite || !renderer) {
      st.anim = null;
      st.cam = { ...st.cam, ...target };
    } else {
      st.anim = { from: { ...st.cam }, to: target, start: win.performance.now() };
    }
    request();
  }

  /* ---------------------------------------------------------- frames */
  function request() {
    if (!renderer || st.destroyed) return;
    if (doc.hidden || scene.view !== "galaksi") { st.dirty = true; return; }
    if (st.frame) return;
    st.frame = win.requestAnimationFrame(frame);
  }

  function frame(now) {
    st.frame = 0;
    st.dirty = false;
    if (st.anim) {
      const t = clamp((now - st.anim.start) / TWEEN_MS, 0, 1);
      st.cam = lerpCamera(st.anim.from, st.anim.to, easeInOutCubic(t));
      if (t >= 1) st.anim = null;
    }
    render();
    // Keep going while tweening; one more still frame swaps stretched sprites for sharp ones.
    if (st.anim || renderer.stale) request();
  }

  function focusSet() {
    const f = scene.focus;
    if (!f) return null;
    return { up: new Set(f.prereqs), down: new Set(f.unlocks) };
  }

  function render() {
    const t0 = win.performance.now();
    const sel = scene.selected;
    const chain = focusSet();
    const sys = showsSystem() ? layout.system : null;
    const activeId = scene.active?.field;
    const accent = accentFor(activeId);
    // Planet approach: neighbours fade out and the system's satellites fade in as the camera closes in.
    const near = sys ? approach() : 0;
    const fields = [...layout.byId.values()].map((f) => ({
      ...f,
      dim: Boolean(sys) && f.id !== activeId,
      alpha: sys && f.id !== activeId ? 0.07 + 0.55 * (1 - near) : 1,
      home: Boolean(sys) && f.id === activeId,
      hover: st.hover === `@${f.id}`,
      selected: !sys && activeId === f.id,
    }));
    if (sys) {
      for (const moon of sys.moons) {
        const course = scene.courses[moon.code] || {};
        moon.status = course.status || "unknown";
        moon.selected = moon.code === sel;
        moon.hover = st.hover === moon.code;
        moon.up = Boolean(chain?.up.has(moon.code));
        moon.down = Boolean(chain?.down.has(moon.code));
        moon.dim = st.reveal && Boolean(sel) && !moon.selected && !moon.up;
        moon.fade = near;
      }
    }
    const edges = [];
    if (sys && sel && chain) {
      const shownUp = new Set([...chain.up, sel]);
      for (const [a, b] of scene.active.edges) {
        if (st.reveal ? (shownUp.has(b) && chain.up.has(a)) : (b === sel && chain.up.has(a))) edges.push([a, b, "up"]);
        else if (a === sel && chain.down.has(b) && !st.reveal) edges.push([a, b, "down"]);
      }
    }
    st.hits = renderer.draw({
      cam: st.cam, view: st.view, fields, shared: scene.shared, showShared: !sys, overview: !sys,
      system: sys, edges, accent, moving: Boolean(st.anim || st.drag?.moved),
    });
    syncNodes();
    const ms = win.performance.now() - t0;
    st.stats.frames += 1;
    st.stats.total += ms;
    st.stats.last = ms;
    st.stats.max = Math.max(st.stats.max, ms);
  }

  /** 0 = camera at overview distance, 1 = at (or inside) the system distance. Log scale, like the tween. */
  function approach() {
    const far = fitDistance(layout.extent, st.fit || st.view, 0.9);
    const close = targetCamera().dist;
    if (far <= close) return 1;
    return clamp((Math.log(far) - Math.log(st.cam.dist)) / (Math.log(far) - Math.log(close)), 0, 1);
  }

  /** Field accent for "inti" satellites: read from CSS so both themes stay designed in one place. */
  function accentFor(fieldId) {
    if (!fieldId) return undefined;
    const field = layout.byId.get(fieldId);
    const probe = root.querySelector(`.gx-swatch[data-palette="${field.visual.palette}"]`) || null;
    const value = probe ? win.getComputedStyle(probe).backgroundColor : "";
    const m = /rgba?\((\d+)[,\s]+(\d+)[,\s]+(\d+)/.exec(value || "");
    return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : undefined;
  }

  /* ---------------------------------------------------------- DOM layer (labels = real links) */
  function measure(el) {
    const key = el.dataset.gxNode;
    let size = st.sizes.get(key);
    if (!size) {
      // Measure the full label (a planet name may currently be in its compact "tight" form).
      const tight = el.classList.contains("gx-node--tight");
      if (tight) el.classList.remove("gx-node--tight");
      size = { w: el.offsetWidth || 120, h: el.offsetHeight || 24 };
      if (tight) el.classList.add("gx-node--tight");
      st.sizes.set(key, size);
    }
    return size;
  }

  function syncNodes() {
    if (scene.view !== "galaksi") return;
    const nodes = $$("[data-gx-node]", content);
    const hitById = new Map(st.hits.map((h) => [h.id, h]));
    // Only the part of the stage the phone sheet does not cover can hold labels.
    const bounds = { x: 4, y: 4, w: st.view.w - 8, h: (st.freeH ?? st.view.h) - 8 };
    const boxes = [];
    const planets = [];
    for (const el of nodes) {
      const id = el.dataset.gxNode;
      const hit = hitById.get(id);
      if (!hit) { place(el, null); continue; }
      const size = measure(el);
      if (id.startsWith("@")) {
        planets.push({ el, hit, size });
      } else {
        const role = el.dataset.role;
        const selected = id === scene.selected;
        boxes.push({ id, ax: hit.x, ay: hit.y, w: size.w, h: size.h, side: hit.x < st.view.cx ? "left" : "right",
                     priority: selected ? 100 : st.hover === id ? 90 : el === doc.activeElement ? 95 : PRIORITY[role] || 20,
                     force: selected || el === doc.activeElement, el, hit });
      }
    }
    // Planet names sit under the planet (or above it when that collides), nearest planet first; a
    // name that still collides drops its meta line. They also block moon labels.
    const blockers = [];
    const named = [];
    const hit2 = (a, b) => a.x < b.x + b.w + 6 && b.x < a.x + a.w + 6 && a.y < b.y + b.h + 2 && b.y < a.y + a.h + 2;
    planets.sort((u, v) => u.hit.depth - v.hit.depth);
    const discs = planets.map(({ hit }) => ({ x: hit.x - hit.dia / 2, y: hit.y - hit.dia / 2, w: hit.dia, h: hit.dia }));
    for (const { el, hit, size } of planets) {
      const home = el.classList.contains("gx-node--home");
      const gap = Math.max(hit.dia / 2, 8);
      // Below, above, then beside the disc; then the same spots without the meta line. A name that
      // still collides (a nearer planet's name won) is hidden until focused, never stacked.
      // Centred names slide sideways to stay inside the stage (narrow phones).
      const slide = (x) => clamp(x, bounds.x, Math.max(bounds.x, bounds.x + bounds.w - size.w));
      const spots = (h) => [
        { x: slide(hit.x - size.w / 2), y: hit.y + gap + 8, w: size.w, h },
        { x: slide(hit.x - size.w / 2), y: hit.y - gap - 8 - h, w: size.w, h },
        { x: hit.x + gap + 10, y: hit.y - h / 2, w: size.w, h },
        { x: hit.x - gap - 10 - size.w, y: hit.y - h / 2, w: size.w, h },
      ];
      const inside = (r) => r.x >= bounds.x - 0.5 && r.y >= bounds.y && r.x + r.w <= bounds.x + bounds.w + 0.5 &&
        r.y + r.h <= bounds.y + bounds.h;
      const free = (r) => inside(r) && !named.some((n) => hit2(r, n)) && !discs.some((d) => hit2(r, d));
      // The open field's own name sits only under its planet: anywhere else it would cover satellites.
      const options = (h) => (home ? spots(h).slice(0, 1) : spots(h));
      let rect = options(size.h).find(free) || null;
      const tight = !rect;
      if (tight) rect = options(size.h * 0.6).find(free) || null;
      el.classList.toggle("gx-node--tight", tight);
      const quiet = !rect;   // even the open field's name: it is already the crumb and the panel title
      if (!rect) rect = spots(size.h * 0.6)[0];
      const visible = !(showsSystem() && !home) && rect.x > -size.w && rect.x < st.view.w && rect.y < st.view.h;
      place(el, visible ? { x: rect.x, y: rect.y, z: 1000 - Math.round(hit.depth) } : null, quiet);
      if (visible && !quiet) { named.push(rect); blockers.push(rect); }
      // Moons must not hide under the planet disc either.
      blockers.push({ x: hit.x - hit.dia * 0.42, y: hit.y - hit.dia * 0.42, w: hit.dia * 0.84, h: hit.dia * 0.84 });
    }
    const placed = placeLabels(boxes, bounds, { blockers });
    for (const box of boxes) {
      const spot = placed.get(box.id);
      place(box.el, spot.visible ? { x: spot.x, y: spot.y, z: 2000 - Math.round(box.hit.depth) } : null, !spot.visible);
    }
  }

  /** Position one link. A hidden label stays focusable (keyboard/screen readers); it shows on focus. */
  function place(el, spot, quiet = false) {
    if (!spot) {
      el.classList.add("gx-node--off");
      el.style.transform = "";
      return;
    }
    el.classList.remove("gx-node--off");
    el.classList.toggle("gx-node--quiet", quiet);
    el.style.transform = `translate(${Math.round(spot.x)}px, ${Math.round(spot.y)}px)`;
    el.style.zIndex = String(spot.z);
  }

  /* ---------------------------------------------------------- size, theme, effects */
  function resize() {
    const rect = stage.getBoundingClientRect();
    let hidden = 0;
    if (narrow.matches && !panel.hasAttribute("data-collapsed")) {
      // The sheet covers the lower part of the stage on phones; centre and fit the scene in what remains
      // (the camera never shrinks the system below 40 % of the stage; labels use the true free area).
      const sheet = panel.getBoundingClientRect();
      hidden = Math.max(0, rect.bottom - sheet.top);
    }
    const covered = Math.min(hidden, rect.height * 0.6);
    st.view = makeView(rect.width, rect.height, { offsetY: -covered / 2 });
    st.fit = { ...st.view, h: rect.height - covered };
    st.freeH = Math.max(0, rect.height - hidden);
    if (renderer) renderer.resize(rect.width, rect.height);
    st.sizes.clear();
    if (!st.anim && !st.drag) st.cam = { ...st.cam, ...targetCamera(), yaw: st.cam.yaw, pitch: st.cam.pitch };
    request();
  }

  function theme() {
    return doc.documentElement.dataset.tema === "terang" ? "terang" : "malam";
  }

  function readLite() {
    try { return win.localStorage.getItem(LITE_KEY) === "1"; } catch { return false; }
  }

  function setLite(value, save = true) {
    st.lite = value;
    root.classList.toggle("gx-lite", value);
    effects?.setAttribute("aria-pressed", String(value));
    if (save) {
      try { win.localStorage.setItem(LITE_KEY, value ? "1" : "0"); } catch { /* private mode */ }
    }
    if (renderer) {
      renderer.setLite(value);
      const rect = stage.getBoundingClientRect();
      renderer.resize(rect.width, rect.height);
    }
    request();
  }

  /* ---------------------------------------------------------- navigation */
  function announce(text) {
    if (live) live.textContent = text;
  }

  let toastTimer = 0;
  function toast(text, isError = false) {
    if (!toastEl) return;
    toastEl.textContent = text;
    toastEl.classList.toggle("is-error", isError);
    toastEl.classList.add("is-on");
    win.clearTimeout(toastTimer);
    toastTimer = win.setTimeout(() => toastEl.classList.remove("is-on"), 4200);
  }

  async function go(href, { push = true, focus = "panel" } = {}) {
    const url = new URL(href, win.location.href);
    const seq = ++st.seq;
    st.ctrl?.abort();
    const ctrl = new AbortController();
    st.ctrl = ctrl;
    root.setAttribute("aria-busy", "true");
    try {
      const response = await win.fetch(`${data.urls.data}${url.search}`, {
        headers: { Accept: "application/json" }, credentials: "same-origin", signal: ctrl.signal,
      });
      const result = await response.json().catch(() => ({}));
      if (seq !== st.seq) return;
      if (!response.ok) throw new Error(result.error || "Galaksi belum bisa dimuat.");
      apply(result, { push, focus });
    } catch (error) {
      if (error?.name === "AbortError" || seq !== st.seq) return;
      if (error?.message === "Failed to fetch") {
        win.location.assign(url.href);          // network hiccup: fall back to a full page load
        return;
      }
      toast(error.message, true);
    } finally {
      if (seq === st.seq) root.removeAttribute("aria-busy");
    }
  }

  function apply(result, { push, focus }) {
    const before = { field: scene.active?.field || null, view: scene.view, selected: scene.selected,
                     targets: (scene.active?.targets || []).join(",") };
    scene = result.scene;
    content.innerHTML = result.html.stage;
    body.innerHTML = result.html.panel;
    if (crumbs) crumbs.innerHTML = result.html.crumbs;
    if (views) views.innerHTML = result.html.views;
    doc.title = result.title;
    root.dataset.gxView = scene.view;
    if (scene.active) root.dataset.gxField = scene.active.field; else delete root.dataset.gxField;
    if (stageTitle) stageTitle.textContent = result.stageTitle || stageTitle.textContent;
    if (push && result.url !== `${win.location.pathname}${win.location.search}`) win.history.pushState(null, "", result.url);
    else if (!push) win.history.replaceState(null, "", result.url);
    const after = { field: scene.active?.field || null, selected: scene.selected };
    if (before.selected !== after.selected) { st.reveal = false; if (!after.selected) st.focus = false; }
    // Phones: a field keeps the sheet at its peek line (the satellites stay visible); opening a
    // course raises the sheet, because the inspector is what was asked for.
    if (narrow.matches && after.selected && before.selected !== after.selected && panel.hasAttribute("data-collapsed")) setSheet(true);
    st.sizes.clear();
    buildLayout();
    syncPeek();
    if (scene.view === "galaksi") {
      const moved = before.field !== after.field || before.view !== scene.view || st.focus;
      animateTo(targetCamera(), { instant: !moved && !st.anim });
    }
    afterSwap();
    restoreFocus(focus);
    announce(result.title.replace(/ · Orbit Hub$/, ""));
  }

  function restoreFocus(focus) {
    if (focus && typeof focus === "object") {
      const selector = focus.node ? `[data-gx-node="${cssEscape(focus.node)}"]` : focus.selector;
      const scope = focus.panel ? body : content;
      const el = (selector && (scope.querySelector(selector) || body.querySelector(selector))) || null;
      if (el) { el.focus({ preventScroll: true }); return; }
    }
    if (focus === "panel" || focus) {
      const title = body.querySelector("#gx-panel-title");
      body.scrollTop = 0;
      if (narrow.matches && panel.hasAttribute("data-collapsed")) setSheet(true);
      title?.focus({ preventScroll: true });
    }
  }

  function cssEscape(value) {
    return win.CSS?.escape ? win.CSS.escape(value) : String(value).replace(/["\\]/g, "\\$&");
  }

  /** Things to redo whenever server HTML was swapped in. */
  function afterSwap() {
    const path = $("[data-gx-path]", content);
    if (path) {
      path.classList.toggle("is-reveal", st.reveal);
      const sel = path.querySelector(".gx-pnode.is-sel");
      sel?.scrollIntoView?.({ block: "nearest", inline: "center" });
    }
    const prereq = body.querySelector('[data-gx-act="prereq"]');
    prereq?.setAttribute("aria-pressed", String(st.reveal));
    const focusBtn = body.querySelector('[data-gx-act="focus"]');
    focusBtn?.setAttribute("aria-pressed", String(st.focus));
    if (focusBtn && scene.view !== "galaksi") focusBtn.hidden = true;
    request();
  }

  function syncPeek() {
    const article = body.querySelector("[data-gx-peek-text]");
    if (peek) peek.textContent = article ? article.dataset.gxPeekText : "";
  }

  function setSheet(open) {
    if (!grip) return;
    panel.toggleAttribute("data-collapsed", !open);
    grip.setAttribute("aria-expanded", String(open));
    const label = grip.querySelector("[data-gx-sheetlabel]");
    if (label) label.textContent = open ? "Ciutkan panel" : "Buka panel";
    resize();
  }

  /* ---------------------------------------------------------- actions */
  function toggleReveal(force) {
    st.reveal = force === undefined ? !st.reveal : force;
    body.querySelector('[data-gx-act="prereq"]')?.setAttribute("aria-pressed", String(st.reveal));
    $("[data-gx-path]", content)?.classList.toggle("is-reveal", st.reveal);
    announce(st.reveal ? "Rantai prasyarat ditampilkan; mata kuliah lain diredupkan." : "Semua mata kuliah ditampilkan kembali.");
    request();
  }

  function toggleFocus(force) {
    if (!scene.selected || scene.view !== "galaksi") return;
    st.focus = force === undefined ? !st.focus : force;
    body.querySelector('[data-gx-act="focus"]')?.setAttribute("aria-pressed", String(st.focus));
    animateTo(targetCamera());
    announce(st.focus ? "Kamera mendekat ke mata kuliah terpilih." : "Kamera kembali ke seluruh sistem.");
  }

  function linkFor(id) {
    const el = content.querySelector(`[data-gx-node="${cssEscape(id)}"]`);
    return el ? el.href : null;
  }

  /* ---------------------------------------------------------- events */
  on(root, "click", (e) => {
    if (e.defaultPrevented || e.button > 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const act = e.target.closest?.("[data-gx-act]");
    if (act) {
      e.preventDefault();
      if (act.dataset.gxAct === "prereq") toggleReveal();
      if (act.dataset.gxAct === "focus") toggleFocus();
      return;
    }
    if (e.target.closest?.("[data-gx-effects]")) { setLite(!st.lite); return; }
    if (e.target.closest?.("[data-gx-sheet]")) { setSheet(panel.hasAttribute("data-collapsed")); return; }
    const a = e.target.closest?.("a[href]");
    if (!a || a.target) return;
    const url = new URL(a.href, win.location.href);
    if (url.origin !== win.location.origin || url.pathname !== pagePath) return;
    e.preventDefault();
    const fromStage = content.contains(a);
    go(url.href, { focus: fromStage && a.dataset.gxNode ? { node: a.dataset.gxNode } : "panel" });
  });

  on(root, "change", (e) => {
    const form = e.target.closest?.("[data-gx-targets]");
    if (!form) return;
    const params = new URLSearchParams(new win.FormData(form));
    const value = e.target.value;
    go(`${pagePath}?${params}`, { focus: { selector: `[data-gx-targets] input[value="${cssEscape(value)}"]`, panel: true } });
  });

  on(root, "submit", async (e) => {
    const targets = e.target.closest?.("[data-gx-targets]");
    if (targets) {
      e.preventDefault();
      go(`${pagePath}?${new URLSearchParams(new win.FormData(targets))}`);
      return;
    }
    const form = e.target.closest?.("[data-gx-planform]");
    if (!form) return;
    e.preventDefault();
    const fields = Object.fromEntries(new win.FormData(form));
    const payload = { aksi: fields.aksi, code: fields.code, semester: fields.semester };
    if (data.demo) payload.kurikulum = "demo";
    const button = form.querySelector("button[type=submit]");
    if (button) button.disabled = true;
    try {
      const response = await win.fetch(form.action, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": data.csrf },
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || "Rencana belum tersimpan.");
      toast(result.message || "Rencana disimpan.");
      announce(result.message || "Rencana disimpan.");
      await go(win.location.href, { push: false, focus: { selector: "[data-gx-planform] button[type=submit]", panel: true } });
    } catch (error) {
      if (button) button.disabled = false;
      toast(error.message === "Failed to fetch" ? "Koneksi ke server Orbit terputus. Rencana belum tersimpan." : error.message, true);
    }
  });

  on(win, "popstate", () => go(win.location.href, { push: false, focus: null }));

  on(doc, "keydown", (e) => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target;
    if (t && (t.closest?.("input, select, textarea") || t.closest?.("details[open]"))) return;
    if (e.key === "Escape") {
      if (st.focus) { toggleFocus(false); e.preventDefault(); return; }
      if (st.reveal) { toggleReveal(false); e.preventDefault(); return; }
      const up = scene.selected ? crumbs?.querySelector('[data-gx-go="field"]') : scene.active ? crumbs?.querySelector('[data-gx-go="galaxy"]') : null;
      if (up) { e.preventDefault(); go(up.href, { focus: "panel" }); }
      return;
    }
    if (scene.view !== "galaksi" || !renderer) return;
    const inStage = stage.contains(t) || t === doc.body;
    if (!inStage) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      animateTo({ ...st.cam, yaw: st.cam.yaw + (e.key === "ArrowLeft" ? -0.35 : 0.35) });
    } else if (e.key === "f" || e.key === "F") {
      e.preventDefault();
      toggleFocus();
    }
  });

  // Keyboard focus on a label highlights its body on the canvas too.
  on(content, "focusin", (e) => {
    const el = e.target.closest?.("[data-gx-node]");
    if (!el) return;
    st.hover = el.dataset.gxNode;
    request();
  });
  on(content, "focusout", () => { st.hover = null; request(); });

  /* pointer: drag rotates, click picks, wheel zooms */
  function local(e) {
    const rect = sky.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  }
  if (renderer) {
    on(sky, "pointerdown", (e) => {
      if (e.button > 0) return;
      const p = local(e);
      st.drag = { id: e.pointerId, x: p.x, y: p.y, yaw: st.cam.yaw, pitch: st.cam.pitch, moved: false, touch: e.pointerType === "touch" };
      sky.setPointerCapture?.(e.pointerId);
    });
    on(sky, "pointermove", (e) => {
      const p = local(e);
      if (st.drag && st.drag.id === e.pointerId) {
        const dx = p.x - st.drag.x, dy = p.y - st.drag.y;
        if (!st.drag.moved && Math.hypot(dx, dy) > 5) {
          st.drag.moved = true;
          st.anim = null;
          hint?.classList.add("is-done");
        }
        if (st.drag.moved) {
          st.cam = { ...st.cam, yaw: st.drag.yaw + dx * 0.006, pitch: clamp(st.drag.pitch + dy * 0.004, 0.18, 1.25) };
          request();
        }
        return;
      }
      if (e.pointerType === "touch") return;
      const id = pick(st.hits, p.x, p.y, 4);
      if (id !== st.hover) {
        st.hover = id;
        sky.style.cursor = id ? "pointer" : "grab";
        request();
      }
    });
    const end = (e) => {
      const drag = st.drag;
      st.drag = null;
      if (drag?.moved && renderer?.stale) request();   // sharpen sprites stretched during the drag
      if (!drag || drag.id !== e.pointerId || drag.moved || e.type === "pointercancel") return;
      const p = local(e);
      const id = pick(st.hits, p.x, p.y, drag.touch ? 14 : 4);
      if (!id) return;
      const href = linkFor(id);
      if (href) go(href, { focus: { node: id } });
    };
    on(sky, "pointerup", end);
    on(sky, "pointercancel", end);
    on(sky, "pointerleave", () => { if (!st.drag && st.hover) { st.hover = null; request(); } });
    on(sky, "wheel", (e) => {
      e.preventDefault();
      const base = targetCamera().dist;
      st.anim = null;
      st.cam = { ...st.cam, dist: clamp(st.cam.dist * Math.exp(e.deltaY * 0.0012), base * 0.4, base * 1.8) };
      request();
    }, { passive: false });
  }

  on(doc, "visibilitychange", () => {
    if (doc.hidden && st.frame) {
      win.cancelAnimationFrame(st.frame);
      st.frame = 0;
      st.dirty = true;
    } else if (!doc.hidden && st.dirty) {
      request();
    }
  });
  on(win, "orbit:theme-change", () => {
    renderer?.setTheme(theme());
    request();
  });
  on(reduced, "change", () => { if (reduced.matches && st.anim) animateTo(st.anim.to, { instant: true }); });
  on(narrow, "change", () => resize());
  // Label sizes measured before the web fonts arrive are too small; re-measure once they load.
  doc.fonts?.ready?.then(() => { if (!st.destroyed) { st.sizes.clear(); request(); } });

  let observer = null;
  if (win.ResizeObserver) {
    observer = new win.ResizeObserver(() => resize());
    observer.observe(stage);
    observer.observe(panel);
  } else {
    on(win, "resize", () => resize());
  }

  /* ---------------------------------------------------------- start */
  buildLayout();
  renderer?.setTheme(theme());
  resize();
  st.cam = { ...targetCamera(), yaw: -0.35 };
  if (!reduced.matches && !st.lite && renderer && scene.view === "galaksi") {
    // Arrival: a short, single approach from slightly farther out. Not repeated, not looping.
    // v4.0 (L-6): paint once at the final camera first, so the sharp planet sprites exist before the
    // tween. Mid-tween frames then scale those down (crisp) instead of stretching a small one up
    // (blurry for ~0.4 s until the camera stopped). The next frame overwrites this one.
    render();
    const target = { ...st.cam };
    st.cam = { ...target, dist: target.dist * 1.25, yaw: target.yaw - 0.25 };
    animateTo(target);
  }
  syncPeek();
  afterSwap();
  if (narrow.matches && !scene.active) setSheet(false);

  function destroy() {
    st.destroyed = true;
    if (st.frame) win.cancelAnimationFrame(st.frame);
    st.frame = 0;
    st.ctrl?.abort();
    observer?.disconnect();
    life.abort();
    renderer?.dispose();
  }

  const api = {
    destroy,
    go,
    get state() { return { view: scene.view, field: scene.active?.field || null, selected: scene.selected, reveal: st.reveal, focus: st.focus, lite: st.lite, pending: st.frame ? 1 : 0, animating: Boolean(st.anim) }; },
    get stats() { return { ...st.stats, sprites: renderer?.spriteCount || 0, dpr: renderer?.dpr || 0 }; },
    get camera() { return { ...st.cam }; },
    get hits() { return st.hits.map((h) => ({ ...h })); },
  };
  root.gx = api;
  return api;
}

const dataEl = typeof document !== "undefined" ? document.getElementById("gx-data") : null;
const rootEl = typeof document !== "undefined" ? document.querySelector("[data-gx-root]") : null;
if (dataEl && rootEl) {
  try {
    initGalaxy(rootEl, JSON.parse(dataEl.textContent));
  } catch (error) {
    // Fail visible but usable: the server-rendered index, pathway and panels keep working as links.
    rootEl.classList.add("gx-nocanvas");
    console.error(error);
  }
}
