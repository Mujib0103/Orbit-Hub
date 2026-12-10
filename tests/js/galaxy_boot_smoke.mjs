/**
 * Career Galaxy boot smoke test (Node, no dependencies, no browser).
 *
 * Runs the real static/js/roadmap/galaxy.js (+ galaxy-render.js, galaxy-math.js) against a minimal
 * fake DOM and a fake 2D context, with server payloads produced by Flask (see
 * tests/test_roadmap_specialization.py). Checks the lifecycle rules: frames only on demand, one
 * pending frame at most, nothing while hidden, camera tween ends, stale responses ignored, history,
 * inspector actions, reduced motion, canvas fallback and full cleanup on destroy().
 *
 * Not a visual test: there is no CSS or layout here. Browser QA covers looks.
 * Usage: node tests/js/galaxy_boot_smoke.mjs <bundle.json>
 */
import { readFileSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const bundle = JSON.parse(readFileSync(process.argv[2], "utf8"));
const errors = [];
const notes = [];
const ok = (cond, label) => { if (!cond) errors.push(label); };

/* ------------------------------------------------------------ fake DOM */
let listenerCount = 0;
class Target {
  constructor() { this.listeners = {}; }
  addEventListener(type, fn, opts = {}) {
    const list = (this.listeners[type] ||= []);
    const rec = { fn };
    list.push(rec);
    listenerCount += 1;
    opts.signal?.addEventListener("abort", () => {
      const i = list.indexOf(rec);
      if (i >= 0) { list.splice(i, 1); listenerCount -= 1; }
    });
  }
  removeEventListener() {}
  dispatch(type, extra = {}) {
    const event = { type, target: this, button: 0, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false,
      defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...extra };
    for (const rec of [...(this.listeners[type] || [])]) {
      try { rec.fn(event); } catch (error) { errors.push(`${type} listener: ${error.stack}`); }
    }
    return event;
  }
}

class ClassList {
  constructor() { this.set = new Set(); }
  add(...n) { n.forEach((x) => this.set.add(x)); }
  remove(...n) { n.forEach((x) => this.set.delete(x)); }
  toggle(n, f) { const on = f === undefined ? !this.set.has(n) : Boolean(f); if (on) this.set.add(n); else this.set.delete(n); return on; }
  contains(n) { return this.set.has(n); }
}

class El extends Target {
  constructor(tag = "div", attrs = {}) {
    super();
    this.tagName = tag.toUpperCase();
    this.attrs = new Map(Object.entries(attrs));
    this.dataset = {};
    this.style = {};
    this.classList = new ClassList();
    this.hidden = false;
    this.textContent = "";
    this._html = "";
    this.parsed = [];
    this.parent = null;
    this.scrollTop = 0;
    this.offsetWidth = 110;
    this.offsetHeight = 22;
  }
  get innerHTML() { return this._html; }
  set innerHTML(html) {
    this._html = html;
    this.parsed = parseLinks(html, this);
  }
  setAttribute(n, v) { this.attrs.set(n, String(v)); }
  getAttribute(n) { return this.attrs.has(n) ? this.attrs.get(n) : null; }
  hasAttribute(n) { return this.attrs.has(n); }
  removeAttribute(n) { this.attrs.delete(n); }
  toggleAttribute(n, f) { const on = f === undefined ? !this.attrs.has(n) : Boolean(f); if (on) this.attrs.set(n, ""); else this.attrs.delete(n); return on; }
  append() {}
  focus() { doc.activeElement = this; }
  scrollIntoView() {}
  closest(selector) {
    for (let el = this; el; el = el.parent) if (matches(el, selector)) return el;
    return null;
  }
  contains(other) {
    for (let el = other; el; el = el.parent) if (el === this) return true;
    return false;
  }
  getBoundingClientRect() { return { left: 0, top: 0, right: 900, bottom: 600, width: 900, height: 600 }; }
  querySelectorAll(selector) {
    const out = [];
    const walk = (el) => { for (const kid of el.parsed) { if (matches(kid, selector)) out.push(kid); walk(kid); } };
    walk(this);
    for (const kid of this.static || []) if (matches(kid, selector)) out.push(kid);
    return out;
  }
  querySelector(selector) {
    if (this.named && this.named[selector] !== undefined) return this.named[selector];
    return this.querySelectorAll(selector)[0] || null;
  }
  get href() { return new URL(this.getAttribute("href"), location.href).href; }
}

/** Tiny matcher for the selectors galaxy.js uses on server HTML. */
function matches(el, selector) {
  for (const part of selector.split(",").map((s) => s.trim())) {
    const m = /^([a-z]*)((?:\[[^\]]+\])*)(?:\s.*)?$/i.exec(part);
    if (part.startsWith("#")) { if (el.attrs.get("id") === part.slice(1)) return true; continue; }
    if (!m || part.includes(" ")) continue;
    const [, tag, attrs] = m;
    if (tag && el.tagName !== tag.toUpperCase()) continue;
    let good = Boolean(attrs);
    for (const [, name, value] of attrs.matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)) {
      if (!el.attrs.has(name) || (value !== undefined && el.attrs.get(name) !== value)) good = false;
    }
    if (good) return true;
  }
  return false;
}

/** Parse the elements galaxy.js cares about out of server HTML (links, actions, title, forms). */
function parseLinks(html, parent) {
  const out = [];
  const re = /<(a|button|h2|article|form|nav|div)\b([^>]*)>/g;
  for (const [, tag, rest] of html.matchAll(re)) {
    const attrs = {};
    for (const [, name, value] of rest.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) attrs[name] = (value ?? "").replace(/&amp;/g, "&");
    const keep = attrs["data-gx-node"] !== undefined || attrs["data-gx-act"] !== undefined || attrs.id === "gx-panel-title" ||
      attrs["data-gx-peek-text"] !== undefined || attrs["data-gx-path"] !== undefined || attrs["data-gx-go"] !== undefined ||
      attrs["data-gx-targets"] !== undefined || attrs["data-gx-planform"] !== undefined;
    if (!keep) continue;
    const el = new El(tag, attrs);
    el.parent = parent;
    for (const [k, v] of Object.entries(attrs)) {
      if (k.startsWith("data-")) el.dataset[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = v;
    }
    out.push(el);
  }
  return out;
}

/* fake canvas 2D context: every call is accepted; gradients and image data are real enough */
function fakeContext() {
  const calls = { drawImage: 0, arc: 0 };
  const gradient = { addColorStop() {} };
  const handler = {
    get(target, prop) {
      if (prop === "calls") return calls;
      if (prop === "createRadialGradient" || prop === "createLinearGradient") return () => gradient;
      if (prop === "createImageData") return (w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4) });
      if (prop in target) return target[prop];
      return (...args) => { if (prop in calls) calls[prop] += 1; return undefined; };
    },
    set(target, prop, value) { target[prop] = value; return true; },
  };
  return new Proxy({}, handler);
}

/* ------------------------------------------------------------ environment */
const location = { href: "http://127.0.0.1/modul/roadmap/galaksi?kurikulum=demo", origin: "http://127.0.0.1",
  get pathname() { return new URL(this.href).pathname; }, get search() { return new URL(this.href).search; },
  assigned: null, assign(url) { this.assigned = url; } };
const history = { pushed: [], replaced: [],
  pushState(_, __, url) { this.pushed.push(url); location.href = new URL(url, location.href).href; },
  replaceState(_, __, url) { this.replaced.push(url); location.href = new URL(url, location.href).href; } };
let rafQueue = [];
let rafId = 0;
let now = 1000;
const fetchLog = [];
let fetchMode = "immediate";
const deferred = [];

const doc = new Target();
doc.hidden = false;
doc.activeElement = null;
doc.title = "";
doc.documentElement = { dataset: { tema: "malam" } };
doc.body = new El("body");
const live = new El("p", { "data-gx-live": "" });
const toast = new El("div", { "data-rm-toast": "" });
doc.querySelector = (sel) => (sel === "[data-gx-live]" ? live : sel === "[data-rm-toast]" ? toast : null);
doc.createElement = (tag) => {
  const el = new El(tag);
  if (tag === "canvas") { el.width = 0; el.height = 0; el.getContext = () => fakeContext(); }
  return el;
};

function media(matches) {
  const t = new Target();
  t.matches = matches;
  return t;
}
const mediaState = { reduce: false, narrow: false };
const win = new Target();
Object.assign(win, {
  location, history, devicePixelRatio: 2,
  performance: { now: () => now },
  requestAnimationFrame(fn) { rafId += 1; rafQueue.push({ id: rafId, fn }); return rafId; },
  cancelAnimationFrame(id) { rafQueue = rafQueue.filter((f) => f.id !== id); },
  matchMedia(q) { return media(q.includes("reduce") ? mediaState.reduce : mediaState.narrow); },
  getComputedStyle: () => ({ backgroundColor: "rgb(183, 166, 255)" }),
  localStorage: { store: new Map(), getItem(k) { return this.store.get(k) ?? null; }, setItem(k, v) { this.store.set(k, String(v)); } },
  setTimeout: (fn) => 0, clearTimeout() {},
  CSS: { escape: (v) => String(v) },
  ResizeObserver: class { observe() {} disconnect() { this.gone = true; } },
  FormData: class { constructor() { this.entries = []; } [Symbol.iterator]() { return this.entries[Symbol.iterator](); } },
  fetch(url, init = {}) {
    fetchLog.push({ url, init });
    const search = new URL(url, location.href).search;
    const answer = bundle.responses[search] || bundle.responses[decodeURIComponent(search)];
    const response = answer
      ? { ok: answer.status === 200, status: answer.status, json: async () => answer.body }
      : { ok: false, status: 422, json: async () => ({ error: `unexpected ${search}` }) };
    if (fetchMode === "deferred") {
      return new Promise((resolve, reject) => {
        deferred.push({ resolve: () => resolve(response), reject, signal: init.signal });
        init.signal?.addEventListener("abort", () => reject(Object.assign(new Error("aborted"), { name: "AbortError" })));
      });
    }
    return Promise.resolve(response);
  },
});

function flushFrames(max = 400) {
  let n = 0;
  while (rafQueue.length && n < max) {
    const batch = rafQueue;
    rafQueue = [];
    for (const f of batch) { now += 16; f.fn(now); n += 1; }
  }
  return n;
}
const tick = () => new Promise((r) => setTimeout(r, 0));

/* ------------------------------------------------------------ page */
function buildPage(payload, { canvas = true } = {}) {
  const root = new El("div", { "data-gx-root": "" });
  root.dataset.gxView = payload.scene.view;
  const named = {};
  const mk = (sel, tag = "div", attrs = {}) => {
    const el = new El(tag, attrs);
    el.parent = root;
    named[sel] = el;
    return el;
  };
  const stage = mk("[data-gx-stage]", "section", { "data-gx-stage": "" });
  const sky = mk("[data-gx-sky]", "div", { "data-gx-sky": "" });
  sky.parent = stage;
  const cv = mk("[data-gx-canvas]", "canvas");
  cv.getContext = canvas ? () => fakeContext() : () => null;
  const content = mk("[data-gx-content]", "div", { "data-gx-content": "" });
  content.parent = stage;
  content.innerHTML = bundle.page.stage;
  const panel = mk("[data-gx-panel]", "aside", { "data-gx-panel": "" });
  const body = mk("[data-gx-body]", "div", { "data-gx-body": "" });
  body.parent = panel;
  body.innerHTML = bundle.page.panel;
  const crumbs = mk("[data-gx-crumbs]", "nav", { "data-gx-crumbs": "" });
  crumbs.innerHTML = bundle.page.crumbs;
  mk("[data-gx-views]");
  mk("[data-gx-stagetitle]", "h2");
  mk("[data-gx-hint]", "p");
  const grip = mk("[data-gx-sheet]", "button", { "data-gx-sheet": "" });
  grip.named = { "[data-gx-sheetlabel]": new El("span") };
  mk("[data-gx-peek]", "span");
  mk("[data-gx-effects]", "button", { "data-gx-effects": "" });
  root.named = named;
  root.static = Object.values(named);
  return { root, stage, sky, content, panel, body, crumbs, grip };
}

/* ------------------------------------------------------------ run */
globalThis.window = undefined;     // galaxy.js must not touch globals when an env is injected
const here = path.dirname(fileURLToPath(import.meta.url));
const { initGalaxy } = await import(pathToFileURL(path.join(here, "..", "..", "static", "js", "roadmap", "galaxy.js")).href);

async function scenario(name, fn) {
  try { await fn(); } catch (error) { errors.push(`${name}: ${error.stack}`); }
}

await scenario("boot + idle", async () => {
  const page = buildPage(bundle.page.payload);
  const before = listenerCount;
  const api = initGalaxy(page.root, bundle.page.payload, { window: win, document: doc });
  ok(page.root.classList.contains("gx-js"), "gx-js class set");
  ok(rafQueue.length === 1, `exactly one frame pending after boot (got ${rafQueue.length})`);
  const frames = flushFrames();
  ok(frames > 1 && frames < 200, `arrival tween ends (${frames} frames)`);
  ok(rafQueue.length === 0 && api.state.pending === 0 && !api.state.animating, "idle: no loop keeps running");
  // +1: the synchronous pre-paint at the final camera before the arrival tween (v4.0, L-6).
  ok(api.stats.frames === frames + 1, `stats count every render (${api.stats.frames} vs ${frames} rAF + 1 pre-paint)`);
  ok(api.stats.sprites >= 1 && api.stats.sprites <= bundle.page.payload.scene.fields.length * 2, `cached sprites (${api.stats.sprites})`);
  ok(api.hits.length === bundle.page.payload.scene.fields.length, `one hit target per planet (${api.hits.length})`);
  const nodes = page.content.querySelectorAll("[data-gx-node]");
  ok(nodes.length === api.hits.length && nodes.every((n) => n.style.transform), "every planet link is positioned over its planet");
  notes.push(`boot frames=${frames} avg=${(api.stats.total / api.stats.frames).toFixed(2)}ms`);

  // Hover twice in one frame: still a single pending frame.
  const h = api.hits[0];
  page.sky.dispatch("pointermove", { clientX: h.x, clientY: h.y, pointerId: 1, pointerType: "mouse" });
  page.sky.dispatch("pointermove", { clientX: h.x + 1, clientY: h.y, pointerId: 1, pointerType: "mouse" });
  ok(rafQueue.length === 1, `coalesced hover redraw (pending ${rafQueue.length})`);
  flushFrames();

  // Hidden tab: no frames; visible again: one frame.
  doc.hidden = true;
  doc.dispatch("visibilitychange");
  page.sky.dispatch("pointermove", { clientX: 1, clientY: 1, pointerId: 1, pointerType: "mouse" });
  ok(rafQueue.length === 0, "no frames while hidden");
  doc.hidden = false;
  doc.dispatch("visibilitychange");
  ok(rafQueue.length === 1, "one frame after becoming visible");
  flushFrames();

  // Click a planet on the canvas → fetch the field, push history, approach the planet.
  const first = api.hits[0];
  page.sky.dispatch("pointerdown", { clientX: first.x, clientY: first.y, pointerId: 2, pointerType: "mouse", button: 0 });
  page.sky.dispatch("pointerup", { clientX: first.x, clientY: first.y, pointerId: 2, pointerType: "mouse" });
  await tick(); await tick();
  ok(fetchLog.length === 1 && fetchLog[0].url.includes("/galaksi/data?") && fetchLog[0].url.includes("bidang="), "canvas pick fetches the field");
  ok(history.pushed.length === 1 && history.pushed[0].includes("bidang="), "history push on navigation");
  ok(api.state.field !== null && api.state.view === "galaksi", "field scene active");
  ok(api.state.animating, "planet approach animates");
  flushFrames();
  ok(!api.state.animating && rafQueue.length === 0, "approach ends, loop stops");
  ok(api.hits.length > bundle.page.payload.scene.fields.length, "satellites are now pickable");

  // Click a satellite link (DOM layer) → inspector.
  const moon = page.content.querySelectorAll("[data-gx-node]").find((n) => !n.dataset.gxNode.startsWith("@"));
  ok(Boolean(moon), "satellite links exist");
  page.root.dispatch("click", { target: moon });
  await tick(); await tick();
  ok(api.state.selected === moon.dataset.gxNode, "satellite selected");
  flushFrames();

  // Inspector actions.
  const prereq = page.body.querySelector('[data-gx-act="prereq"]');
  ok(Boolean(prereq), "prerequisite action rendered");
  page.root.dispatch("click", { target: prereq });
  ok(api.state.reveal, "reveal prerequisites on");
  ok(prereq.getAttribute("aria-pressed") === "true", "reveal button pressed");
  const focusBtn = page.body.querySelector('[data-gx-act="focus"]');
  page.root.dispatch("click", { target: focusBtn });
  ok(api.state.focus && api.state.animating, "focus moves the camera");
  flushFrames();
  doc.dispatch("keydown", { key: "Escape", target: doc.body });
  ok(!api.state.focus && api.state.reveal, "Escape leaves focus first");
  doc.dispatch("keydown", { key: "Escape", target: doc.body });
  ok(!api.state.reveal, "Escape then clears the reveal");
  flushFrames();
  doc.dispatch("keydown", { key: "Escape", target: doc.body });
  await tick(); await tick();
  ok(api.state.selected === null && api.state.field !== null, "Escape goes up one level (course → field)");
  flushFrames();

  // Back button.
  history.pushed.length = 0;
  location.href = new URL(bundle.page.payload.urls.page + "?kurikulum=demo", location.href).href;
  win.dispatch("popstate");
  await tick(); await tick();
  ok(api.state.field === null && history.pushed.length === 0 && history.replaced.length >= 1, "popstate restores the overview without pushing");
  flushFrames();

  // Stale responses: B answers first, then A; A must be ignored.
  fetchMode = "deferred";
  const keys = Object.keys(bundle.responses).filter((k) => k.includes("bidang=") && !k.includes("matkul") && !k.includes("tampilan"));
  const [ua, ub] = keys.slice(0, 2);
  api.go(`${location.pathname}${ua}`);
  api.go(`${location.pathname}${ub}`);
  ok(deferred.length === 2, "two requests in flight");
  deferred[1].resolve();
  await tick(); await tick();
  deferred[0].resolve();
  await tick(); await tick();
  const want = bundle.responses[ub].body.scene.active.field;
  ok(api.state.field === want, `latest request wins (${api.state.field} vs ${want})`);
  fetchMode = "immediate";
  deferred.length = 0;
  flushFrames();

  // Pathway view: no canvas frames while the canvas is hidden.
  const path = Object.keys(bundle.responses).find((k) => k.includes("tampilan=jalur"));
  await api.go(`${location.pathname}${path}`);
  ok(api.state.view === "jalur", "pathway view");
  flushFrames();
  page.sky.dispatch("pointermove", { clientX: 5, clientY: 5, pointerId: 1, pointerType: "mouse" });
  ok(rafQueue.length === 0, "no canvas frames in the pathway view");

  // Cleanup.
  api.destroy();
  ok(listenerCount === before, `all listeners removed (${listenerCount - before} left)`);
  ok(rafQueue.length === 0, "no frame pending after destroy");
  page.sky.dispatch("pointermove", { clientX: 5, clientY: 5, pointerId: 1, pointerType: "mouse" });
  ok(rafQueue.length === 0, "events after destroy do nothing");
});

await scenario("reduced motion", async () => {
  mediaState.reduce = true;
  const page = buildPage(bundle.page.payload);
  const api = initGalaxy(page.root, bundle.page.payload, { window: win, document: doc });
  ok(!api.state.animating, "no arrival tween with reduced motion");
  flushFrames();
  const key = Object.keys(bundle.responses).find((k) => k.includes("bidang=") && !k.includes("matkul") && !k.includes("tampilan"));
  await api.go(`${location.pathname}${key}`);
  ok(!api.state.animating, "camera jumps instead of tweening");
  ok(flushFrames() === 1, "a single frame draws the new scene");
  api.destroy();
  mediaState.reduce = false;
});

await scenario("lite effects", async () => {
  win.localStorage.setItem("orbit-hub.galaksi.ringan", "1");
  const page = buildPage(bundle.page.payload);
  const api = initGalaxy(page.root, bundle.page.payload, { window: win, document: doc });
  ok(api.state.lite && page.root.classList.contains("gx-lite"), "saved lite preference restored");
  flushFrames();
  ok(api.stats.dpr === 1, `lite caps the pixel ratio at 1 (got ${api.stats.dpr})`);
  page.root.dispatch("click", { target: page.root.named["[data-gx-effects]"] });
  ok(!api.state.lite && win.localStorage.getItem("orbit-hub.galaksi.ringan") === "0", "toggle saved");
  flushFrames();
  ok(api.stats.dpr === 2, "full effects use the device pixel ratio (cap 2)");
  api.destroy();
});

await scenario("canvas fallback", async () => {
  const page = buildPage(bundle.page.payload, { canvas: false });
  const api = initGalaxy(page.root, bundle.page.payload, { window: win, document: doc });
  ok(page.root.classList.contains("gx-nocanvas"), "no canvas: index stays visible");
  ok(rafQueue.length === 0, "no frames without a canvas");
  const link = page.content.querySelectorAll("[data-gx-node]")[0];
  page.root.dispatch("click", { target: link });
  await tick(); await tick();
  ok(api.state.field !== null, "links still navigate in place");
  api.destroy();
});

if (errors.length) {
  console.error(`FAILED\n- ${errors.join("\n- ")}`);
  process.exit(1);
}
console.log(`OK galaxy ${notes.join(" ")}`);
