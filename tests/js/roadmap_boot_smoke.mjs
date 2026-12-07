/**
 * Roadmap boot smoke test (Node, no dependencies, no browser).
 *
 * Runs the real static/js/roadmap/main.js module against a minimal fake DOM so
 * runtime errors that syntax checks cannot see — e.g. a Temporal Dead Zone
 * ReferenceError from calling init() before module-level constants exist —
 * fail the test suite. It then drives a few interactions (mode switches,
 * history, camera frames, node selection) to surface errors that the first
 * exception could have masked.
 *
 * This is not a visual or layout test: the fake DOM has no CSS or geometry.
 *
 * Usage: node tests/js/roadmap_boot_smoke.mjs <payload.json> [view]
 * Exit code 0 and "OK" on success; non-zero with the collected errors otherwise.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const [payloadPath, initialView = "peta"] = process.argv.slice(2);
const payloadText = readFileSync(payloadPath, "utf8");
const payload = JSON.parse(payloadText);
const errors = [];
const fail = (where, error) => errors.push(`${where}: ${error?.stack || error}`);

/* ------------------------------------------------------------ fake DOM */
class ClassList {
  constructor() { this.set = new Set(); }
  add(...names) { names.forEach((n) => this.set.add(n)); }
  remove(...names) { names.forEach((n) => this.set.delete(n)); }
  toggle(name, force) { const on = force === undefined ? !this.set.has(name) : Boolean(force); if (on) this.set.add(name); else this.set.delete(name); return on; }
  contains(name) { return this.set.has(name); }
}

class El {
  constructor(tag = "div", init = {}) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attrs = new Map();
    this.dataset = {};
    this.style = { setProperty() {} };
    this.classList = new ClassList();
    this.listeners = {};
    this.hidden = false;
    this.textContent = "";
    this.innerHTML = "";
    this.value = "";
    this.open = false;
    this.disabled = false;
    this.tabIndex = -1;
    this.scrollTop = 0;
    this.clientWidth = 1200;
    this.clientHeight = 700;
    this.firstChild = { nodeValue: "0" };
    this.cache = new Map();
    Object.assign(this, init);
  }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  removeEventListener() {}
  dispatch(type, extra = {}) {
    const event = { type, target: this, currentTarget: this, detail: 1, button: 0, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false,
      defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, stopPropagation() {}, ...extra };
    for (const fn of this.listeners[type] || []) {
      try { fn(event); } catch (error) { fail(`${type} listener`, error); }
    }
    return event;
  }
  setAttribute(name, value) { this.attrs.set(name, String(value)); }
  getAttribute(name) { return this.attrs.has(name) ? this.attrs.get(name) : null; }
  removeAttribute(name) { this.attrs.delete(name); }
  hasAttribute(name) { return this.attrs.has(name); }
  toggleAttribute(name, force) { const on = force === undefined ? !this.attrs.has(name) : Boolean(force); if (on) this.attrs.set(name, ""); else this.attrs.delete(name); return on; }
  append(...kids) { this.children.push(...kids); }
  prepend(...kids) { this.children.unshift(...kids); }
  before() {}
  replaceChildren(...kids) { this.children = kids; }
  querySelector(selector) {
    if (!this.cache.has(selector)) this.cache.set(selector, elementFor(selector));
    return this.cache.get(selector);
  }
  querySelectorAll(selector) { return lists.get(selector) || []; }
  closest(selector) { return selector.includes(".rm-node") && this.classList.contains("rm-node") ? this : null; }
  contains(other) { return other === this; }
  matches() { return false; }
  focus() { document.activeElement = this; }
  blur() {}
  select() {}
  reset() {}
  scrollIntoView() {}
  setPointerCapture() {}
  getBoundingClientRect() { return { left: 0, top: 0, right: this.clientWidth, bottom: this.clientHeight, width: this.clientWidth, height: this.clientHeight }; }
  getScreenCTM() { return null; }
  get elements() { return new Proxy({}, { get: (_, name) => (typeof name === "string" ? this.querySelector(`[name=${name}]`) : undefined) }); }
}

/** Elements returned for selectors main.js reads with querySelectorAll. */
const lists = new Map();
const views = ["peta", "daftar", "rencana"].map((v) => new El("a", { dataset: { rmModeLink: v } }));
lists.set("[data-rm-mode-link]", views);
lists.set("[data-rm-mode]", ["all", "up", "down", "direct"].map((m) => new El("button", { dataset: { rmMode: m } })));
lists.set("[data-rm-frame]", ["mandatory", "sem-1", "electives", "all"].map((f) => new El("button", { dataset: { rmFrame: f } })));

function elementFor(selector) {
  const el = new El();
  if (selector === "#rm-plan-title") el.tagName = "H2";
  return el;
}

const root = new El("div", { dataset: { rmRoot: "", view: initialView } });
const dataEl = new El("script", { textContent: payloadText });
const docListeners = {};
globalThis.document = {
  activeElement: null,
  body: new El("body"),
  getElementById: (id) => (id === "rm-data" ? dataEl : null),
  querySelector: (selector) => (selector === "[data-rm-root]" ? root : root.querySelector(selector)),
  querySelectorAll: () => [],
  createElement: (tag) => new El(tag),
  createElementNS: (_, tag) => new El(tag),
  createDocumentFragment: () => new El("fragment"),
  addEventListener: (type, fn) => { (docListeners[type] ||= []).push(fn); },
  removeEventListener() {},
};
const media = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
const windowListeners = {};
globalThis.window = {
  innerHeight: 800,
  matchMedia: media,
  addEventListener: (type, fn) => { (windowListeners[type] ||= []).push(fn); },
  removeEventListener() {},
  dispatchEvent() {},
  localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
};
globalThis.matchMedia = media;
globalThis.localStorage = window.localStorage;
let frames = [];
globalThis.requestAnimationFrame = (fn) => { frames.push(fn); return frames.length; };
globalThis.cancelAnimationFrame = () => {};
const observers = [];
globalThis.ResizeObserver = class { constructor(fn) { this.fn = fn; observers.push(this); } observe() {} disconnect() {} };
globalThis.CSS = { escape: (value) => String(value) };
globalThis.getComputedStyle = () => ({ position: "static" });
globalThis.DOMPoint = class { constructor(x, y) { this.x = x; this.y = y; } matrixTransform() { return this; } };
globalThis.CustomEvent = class { constructor(type, init) { this.type = type; this.detail = init?.detail; } };
const url = new URL("http://localhost/modul/roadmap/" + (payload.demo ? "?kurikulum=demo" : ""));
globalThis.location = { get pathname() { return url.pathname; }, get search() { return url.search; }, get hash() { return url.hash; }, get href() { return url.href; } };
const setUrl = (next) => { const u = new URL(next, url); url.pathname = u.pathname; url.search = u.search; url.hash = u.hash; };
globalThis.history = { replaceState: (_, __, next) => setUrl(next), pushState: (_, __, next) => { setUrl(next); pushes += 1; } };
let pushes = 0;
globalThis.fetch = async (target) => {
  const href = String(target);
  if (href.includes("/cari")) return { ok: true, json: async () => ({ results: [] }) };
  if (href.includes("/jalur")) return { ok: true, json: async () => ({ path: null, html: "" }) };
  return { ok: true, text: async () => "<article></article>", json: async () => ({}) };
};
process.on("uncaughtException", (error) => fail("uncaught", error));
process.on("unhandledRejection", (error) => fail("unhandled rejection", error));

const flush = (rounds = 4) => {
  for (let i = 0; i < rounds; i += 1) {
    const batch = frames;
    frames = [];
    for (const fn of batch) {
      try { fn(performance.now()); } catch (error) { fail("animation frame", error); }
    }
  }
};

/* ------------------------------------------------------------ run */
const here = path.dirname(fileURLToPath(import.meta.url));
// ROADMAP_MAIN lets QA point the harness at another copy of the module (e.g. to prove it catches a regression).
const mainUrl = pathToFileURL(process.env.ROADMAP_MAIN || path.resolve(here, "../../static/js/roadmap/main.js")).href;
try {
  await import(mainUrl);
} catch (error) {
  fail("module evaluation / init", error);
}
flush();
for (const observer of observers) {
  try { observer.fn([]); } catch (error) { fail("ResizeObserver", error); }
}
flush();

if (!root.classList.contains("is-ready")) errors.push("init did not finish: root never received .is-ready");

const nodesEl = root.querySelector("[data-rm-nodes]");
const nodes = nodesEl.children.flatMap((child) => (child.tagName === "FRAGMENT" ? child.children : [child]));
if (nodes.length !== payload.courses.length) errors.push(`expected ${payload.courses.length} course nodes, built ${nodes.length}`);
const edgeLayer = root.querySelector("[data-rm-edges]").querySelector("[data-rm-edge-layer]");
const edgePaths = edgeLayer.children.flatMap((child) => child.children).filter((child) => child.tagName === "PATH");
if (edgePaths.length !== payload.edges.length) errors.push(`expected ${payload.edges.length} edges, drew ${edgePaths.length}`);

if (!errors.length) {
  // Interactions that run code paths the first exception could hide.
  const [peta, daftar, rencana] = views;
  let previous = root.dataset.view;
  let expected = 0;
  for (const link of [daftar, rencana, peta]) {
    if (link.dataset.rmModeLink !== previous) expected += 1;
    previous = link.dataset.rmModeLink;
    link.dispatch("click");
  }
  flush();
  if (root.dataset.view !== "peta") errors.push(`mode switch ended in ${root.dataset.view}`);
  if (pushes !== expected) errors.push(`mode switches added ${pushes} history entries, expected ${expected}`);
  setUrl("?tampilan=daftar" + (payload.demo ? "&kurikulum=demo" : ""));
  (windowListeners.popstate || []).forEach((fn) => { try { fn({}); } catch (error) { fail("popstate", error); } });
  if (root.dataset.view !== "daftar") errors.push("popstate did not restore the Daftar mode");
  peta.dispatch("click");
  for (const frame of lists.get("[data-rm-frame]")) frame.dispatch("click");
  for (const mode of lists.get("[data-rm-mode]")) mode.dispatch("click");
  flush();
  const first = nodes[0];
  first.dispatch("pointerenter", { pointerType: "mouse" });
  first.dispatch("pointerleave", { pointerType: "mouse" });
  first.dispatch("click");
  flush();
  await new Promise((resolve) => setTimeout(resolve, 20));
  flush();
  if (!url.search.includes(`matkul=${first.dataset.code}`)) errors.push("selecting a node did not record ?matkul= in the URL");
  (docListeners.keydown || []).forEach((fn) => { try { fn({ key: "Escape", target: first, defaultPrevented: false, preventDefault() {} }); } catch (error) { fail("Escape", error); } });
  flush();
}

if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log(`OK view=${initialView} nodes=${nodes.length} edges=${edgePaths.length}`);
process.exit(0);
