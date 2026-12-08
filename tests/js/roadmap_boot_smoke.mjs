/**
 * Roadmap boot smoke test (Node, no dependencies, no browser).
 *
 * Runs the real static/js/roadmap/main.js module against a minimal fake DOM so
 * runtime errors that syntax checks cannot see — e.g. a Temporal Dead Zone
 * ReferenceError from calling init() before module-level constants exist —
 * fail the test suite. It then drives a few interactions (mode switches,
 * history, camera frames, node selection, the Simulation Lab, the analysis mode) to surface
 * errors that the first exception could have masked.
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
  get firstElementChild() { return this.children[0] || null; }
  matches() { return false; }
  focus() { document.activeElement = this; }
  remove() {}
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
const views = ["peta", "daftar", "rencana", "simulasi", "analisis"].map((v) => new El("a", { dataset: { rmModeLink: v }, href: `/modul/roadmap/?tampilan=${v}` }));
lists.set("[data-rm-mode-link]", views);
lists.set("[data-rm-mode]", ["all", "up", "down", "direct"].map((m) => new El("button", { dataset: { rmMode: m } })));
lists.set("[data-rm-frame]", ["mandatory", "sem-1", "electives", "all"].map((f) => new El("button", { dataset: { rmFrame: f } })));

function elementFor(selector) {
  const el = new El();
  if (selector === "#rm-plan-title") el.tagName = "H2";
  return el;
}

const root = new El("div", { dataset: { rmRoot: "", view: initialView } });
// Keyboard handlers ask whether the event came from the canvas; every fake node lives there.
root.querySelector("[data-rm-viewport]").contains = () => true;
root.cache.set("[data-rm-pop][open]", null);           // no popover is open, so Esc reaches the canvas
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
// main.js and simulation.js only read named fields from the fake forms used below.
globalThis.FormData = class { constructor(form) { this.values = form?.values || {}; } get(name) { return this.values[name] ?? null; } };
globalThis.CustomEvent = class { constructor(type, init) { this.type = type; this.detail = init?.detail; } };
const url = new URL("http://localhost/modul/roadmap/" + (payload.demo ? "?kurikulum=demo" : ""));
globalThis.location = { get pathname() { return url.pathname; }, get search() { return url.search; }, get hash() { return url.hash; }, get href() { return url.href; } };
const setUrl = (next) => { const u = new URL(next, url); url.pathname = u.pathname; url.search = u.search; url.hash = u.hash; };
globalThis.history = { replaceState: (_, __, next) => setUrl(next), pushState: (_, __, next) => { setUrl(next); pushes += 1; } };
let pushes = 0;
const simRequests = [];
/** A tiny stand-in for GET /simulasi: echoes the scenario, marks its courses, uses only real edges. */
function fakeSimulation(href) {
  const u = new URL(href);
  const tokens = u.searchParams.getAll("andai");
  const nodes = {};
  for (const token of tokens) nodes[token.split(".")[0]] = { tone: "scenario", kind: token.split(".")[1], rel: "source", inert: false, tag: "Andaian" };
  const edges = payload.edges.slice(0, 1).map(([s, t]) => [s, t, "neg", true]);
  if (edges.length) nodes[edges[0][1]] ||= { tone: "related", rel: "direct", tag: "Langsung" };
  return { scenario: tokens, notes: [], baseline: "abc123", baseline_changed: false,
    summary: { inputs: tokens.length, related_total: Object.keys(nodes).length, plan_review: 0 },
    graph: { nodes, edges, paths: {}, focus: Object.keys(nodes) }, selected: u.searchParams.get("matkul"), html: "<div></div>" };
}
const anRequests = [];
/** A tiny stand-in for GET /analisis: levels for every course, the first real edge as the chain. */
function fakeAnalysis(href) {
  const u = new URL(href);
  const levels = {};
  const values = {};
  payload.courses.forEach((c, i) => { levels[c.code] = i % 5; values[c.code] = String(i % 5); });
  const chain = payload.edges.length ? payload.edges[0].slice(0, 2) : [];
  return { metric: u.searchParams.get("ukuran") || "jangkauan", scope: u.searchParams.get("cakupan") || "semua",
    selected: u.searchParams.get("matkul"), peek: "Jangkauan hilir · #1",
    graph: { metric: "jangkauan", label: "Jangkauan hilir", unit: "turunan", levels, values, ranks: {}, chain, course_chain: chain },
    html: "<div></div>" };
}
globalThis.fetch = async (target) => {
  const href = String(target);
  if (href.includes("/analisis")) {
    anRequests.push(href);
    return { ok: true, json: async () => fakeAnalysis(href) };
  }
  if (href.includes("/simulasi")) {
    simRequests.push(href);
    return { ok: true, json: async () => fakeSimulation(href) };
  }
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
  const [peta, daftar, rencana, simulasi, analisis] = views;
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

  /* Simulation Lab: enter, add, select, back, remove, history, exit. */
  const settle = async () => { for (let i = 0; i < 3; i += 1) { flush(); await new Promise((resolve) => setTimeout(resolve, 5)); } flush(); };
  const lab = root.querySelector("[data-rm-sim]");
  /** A fake event target whose closest() answers only the given selectors. */
  const target = (matches, extra = {}) => Object.assign(new El("button"), extra, { closest: (selector) => matches[selector] || null });
  const code = nodes[0].dataset.code;
  const second = nodes[1].dataset.code;
  const before = simRequests.length;
  simulasi.dispatch("click");
  await settle();
  if (root.dataset.view !== "simulasi") errors.push("the Simulasi tab did not switch modes");
  const addForm = { values: { tambah: code, andaian: "tidak-lulus", ke_semester: "" }, querySelector: () => null, closest() { return this; } };
  lab.dispatch("submit", { target: target({ "[data-rm-simform]": addForm }) });
  await settle();
  if (simRequests.length <= before) errors.push("adding an assumption did not ask the server");
  if (!url.search.includes(`andai=${code}.tidak-lulus`)) errors.push(`the scenario is not in the URL: ${url.search}`);
  if (!nodes[0].dataset.sim) errors.push("the scenario course was not painted on the graph");
  root.dispatch("click", { target: target({ "[data-rm-simadd]": new El("a", { dataset: { rmSimadd: `${second}.lulus` } }) }) });
  await settle();
  if (!url.search.includes(`andai=${second}.lulus`)) errors.push("a planner shortcut did not add its assumption");
  nodes[1].dispatch("click");
  await settle();
  if (!simRequests.at(-1).includes(`matkul=${second}`)) errors.push("selecting in Simulasi did not open the impact inspector");
  (docListeners.keydown || []).forEach((fn) => { try { fn({ key: "Escape", target: nodes[1], defaultPrevented: false, preventDefault() {} }); } catch (error) { fail("Escape (sim)", error); } });
  await settle();
  if (url.search.includes("matkul=")) errors.push("Esc in Simulasi did not return to the overview");
  if (!url.search.includes("andai=")) errors.push("Esc in Simulasi discarded the scenario");
  lab.dispatch("click", { target: target({ "[data-rm-simremove]": new El("button", { dataset: { rmSimremove: second } }) }) });
  await settle();
  if (url.search.includes(`${second}.lulus`)) errors.push("removing an assumption left it in the URL");
  for (const selector of ["[data-rm-simfocus]", "[data-rm-simcenter]", "[data-rm-simcollapse]", "[data-rm-simcollapse]"]) {
    lab.dispatch("click", { target: target({ [selector]: new El("button") }) });
  }
  setUrl(`?tampilan=simulasi&andai=${code}.lulus${payload.demo ? "&kurikulum=demo" : ""}`);
  (windowListeners.popstate || []).forEach((fn) => { try { fn({}); } catch (error) { fail("popstate (sim)", error); } });
  await settle();
  if (!simRequests.at(-1).includes(`andai=${code}.lulus`)) errors.push("history navigation did not recompute the scenario from the URL");
  daftar.dispatch("click");
  await settle();
  if (!url.search.includes("andai=")) errors.push("switching modes dropped the scenario");
  simulasi.dispatch("click");
  await settle();
  lab.dispatch("click", { target: target({ "[data-rm-simexit]": new El("a") }) });
  await settle();
  if (root.dataset.view === "simulasi") errors.push("Keluar did not leave Simulasi");
  if (url.search.includes("andai=")) errors.push("Keluar did not discard the scenario");
  if (nodes.some((n) => n.dataset.sim)) errors.push("simulation marks stayed on the graph after Keluar");

  /* Analysis mode: enter, metric + scope, select, chain, Esc, Simulasikan and back, history, exit. */
  const panel = root.querySelector("[data-rm-an]");
  const keyEsc = (from, label) => (docListeners.keydown || []).forEach((fn) => {
    try { fn({ key: "Escape", target: from, defaultPrevented: false, preventDefault() {} }); } catch (error) { fail(label, error); }
  });
  analisis.dispatch("click");
  await settle();
  if (root.dataset.view !== "analisis") errors.push("the Analisis tab did not switch modes");
  if (!anRequests.length) errors.push("entering Analisis never asked the server");   // a current result is reused
  if (nodes[1].dataset.heat !== "1") errors.push(`the heat layer was not painted (data-heat=${nodes[1].dataset.heat})`);
  if (!nodes[1].getAttribute("aria-label")?.includes("Analisis:")) errors.push("heat level is not written into the node's accessible name");
  const pushesBefore = pushes;
  const metricForm = { elements: { ukuran: { value: "langsung" } }, querySelector: () => ({ value: "semua" }), closest() { return this; } };
  panel.dispatch("change", { target: target({ "[data-rm-anform]": metricForm }, { name: "ukuran" }) });
  await settle();
  if (!url.search.includes("ukuran=langsung") || url.search.includes("cakupan=")) errors.push(`metric and scope are not reflected in the URL: ${url.search}`);
  if (pushes <= pushesBefore) errors.push("changing the metric did not add a history entry");
  if (!anRequests.at(-1).includes("ukuran=langsung")) errors.push("changing the metric did not ask the server");
  nodes[1].dispatch("click");
  await settle();
  if (!anRequests.at(-1).includes(`matkul=${second}`)) errors.push("selecting in Analisis did not open the analytical inspector");
  panel.dispatch("click", { target: target({ "[data-rm-anchain]": new El("button", { dataset: { rmAnchain: "course" } }) }) });
  flush();
  if (!nodes.some((n) => n.dataset.chainstep === "1")) errors.push("tracing a chain did not number its courses on the graph");
  for (const selector of ["[data-rm-ancenter]", "[data-rm-anframe]", "[data-rm-ancollapse]", "[data-rm-ancollapse]"]) {
    panel.dispatch("click", { target: target({ [selector]: new El("button") }) });
  }
  keyEsc(nodes[1], "Escape (analisis)");
  await settle();
  if (url.search.includes("matkul=")) errors.push("Esc in Analisis did not return to the overview");
  if (nodes.some((n) => n.dataset.chainstep)) errors.push("a course chain stayed on the graph after leaving its inspector");
  panel.dispatch("click", { target: target({ "[data-rm-anchain]": new El("button", { dataset: { rmAnchain: "global" } }) }) });
  flush();
  if (!nodes.some((n) => n.dataset.chainstep)) errors.push("the global chain was not highlighted");
  keyEsc(nodes[0], "Escape (chain)");
  flush();
  if (nodes.some((n) => n.dataset.chainstep)) errors.push("Esc did not clear the highlighted chain");
  // Analisis -> Simulasikan -> Keluar returns to Analisis with the same metric.
  root.dispatch("click", { target: target({ "[data-rm-simopen]": new El("a", { dataset: { rmSimopen: code } }) }) });
  await settle();
  if (root.dataset.view !== "simulasi") errors.push("Simulasikan from Analisis did not open the Simulation Lab");
  if (nodes.some((n) => n.dataset.heat)) errors.push("heat marks stayed on the graph in Simulasi");
  lab.dispatch("click", { target: target({ "[data-rm-simexit]": new El("a") }) });
  await settle();
  if (root.dataset.view !== "analisis") errors.push(`Keluar from a simulation opened from Analisis went to ${root.dataset.view}`);
  if (!url.search.includes("ukuran=langsung")) errors.push("returning to Analisis lost the metric");
  setUrl(`?tampilan=analisis&ukuran=rantai${payload.demo ? "&kurikulum=demo" : ""}`);
  (windowListeners.popstate || []).forEach((fn) => { try { fn({}); } catch (error) { fail("popstate (analisis)", error); } });
  await settle();
  if (!anRequests.at(-1).includes("ukuran=rantai")) errors.push("history navigation did not restore the metric from the URL");
  root.dispatch("click", { target: target({ "[data-rm-anopen]": new El("a", { dataset: { rmAnopen: code } }) }) });
  panel.dispatch("click", { target: target({ "[data-rm-anexit]": new El("a") }) });
  await settle();
  if (root.dataset.view !== "peta") errors.push("the Peta button did not leave Analisis");
  if (nodes.some((n) => n.dataset.heat)) errors.push("heat marks stayed on the graph after leaving Analisis");
  root.dispatch("click", { target: target({ "[data-rm-anopen]": new El("a", { dataset: { rmAnopen: second } }) }) });
  await settle();
  if (root.dataset.view !== "analisis" || !anRequests.at(-1).includes(`matkul=${second}`)) errors.push("Pengaruh in the detail panel did not open that course's analysis");
  root.dispatch("click", { target: target({ "[data-rm-gomode]": new El("a", { dataset: { rmGomode: "rencana" } }) }) });
  flush();
  if (root.dataset.view !== "rencana") errors.push("Buka Rencana did not open the Rencana mode");
}

if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log(`OK view=${initialView} nodes=${nodes.length} edges=${edgePaths.length}`);
process.exit(0);
