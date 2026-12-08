/**
 * Orbit Hub — landing.js: behaviour for templates/beranda.html (Stage 03).
 *
 *   - mounts the hero scene (cosmos.js) and its pause control;
 *   - reveals sections on scroll (content stays visible if this file fails:
 *     the hiding CSS only applies after "reveal-ready" is set here);
 *   - pauses decorative CSS loops (.ambient) offscreen or on user request;
 *   - links the orbit list to the orrery rings;
 *   - drives the synthetic prerequisite map in #roadmap.
 *
 * The catalog (#fitur) keeps its own script, static/galaksi.js.
 * Nothing here reads or writes browser storage.
 */
import { mountScene } from "./cosmos.js";

const root = document.documentElement;
const body = document.body;

/* ------------------------------------------------------------- hero scene */
function initScene() {
  const sceneEl = document.querySelector(".landing-hero [data-scene]");
  const toggle = document.querySelector("[data-scene-toggle]");
  if (!sceneEl) return;
  let scene = null;
  const label = toggle?.querySelector("[data-scene-toggle-label]");
  const render = (state) => {
    if (!toggle) return;
    // The control only exists while there is motion to pause.
    toggle.hidden = state === "static" || state === "reduced";
    const paused = state === "paused";
    toggle.toggleAttribute("data-paused", paused);
    if (label) label.textContent = paused ? "Putar animasi" : "Jeda animasi";
  };
  try {
    scene = mountScene(sceneEl, { onState: render, quiet: ".landing-hero__copy" });
  } catch (error) {
    console.warn("[orbit] adegan tetap statis:", error);
    sceneEl.dataset.motion = "static";
  }
  if (!scene || !toggle) return;
  render(scene.state);
  toggle.addEventListener("click", () => {
    const paused = scene.toggle();
    if (paused) body.dataset.ambient = "paused";
    else delete body.dataset.ambient;
    document.dispatchEvent(new Event("orbit:ambientchange"));
  });
}

/* ------------------------------------------------------- reveal on scroll */
function initReveal() {
  const items = document.querySelectorAll(".reveal");
  if (!items.length) return;
  if (!("IntersectionObserver" in window)) return;
  root.classList.add("reveal-ready");
  const io = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        entry.target.classList.add("is-visible");
        io.unobserve(entry.target);
      }
    }
  }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
  items.forEach((el) => io.observe(el));
  // Jumping to an anchor or printing must never leave content hidden.
  const showAll = () => items.forEach((el) => el.classList.add("is-visible"));
  window.addEventListener("beforeprint", showAll);
  window.addEventListener("hashchange", () => {
    const target = document.getElementById(location.hash.slice(1));
    target?.querySelectorAll(".reveal").forEach((el) => el.classList.add("is-visible"));
  });
}

/* ------------------------------------------- decorative loops offscreen */
function initAmbient() {
  const hosts = new Set([...document.querySelectorAll(".ambient")].map((el) => el.closest("svg") || el));
  if (!hosts.size || !("IntersectionObserver" in window)) return;
  const io = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      entry.target.querySelectorAll(".ambient").forEach((el) => el.classList.toggle("is-offscreen", !entry.isIntersecting));
    }
  });
  hosts.forEach((host) => io.observe(host));
}

/* ------------------------------------------------------ orbit ↔ orrery */
function initOrrery() {
  const orrery = document.querySelector("[data-orrery]");
  if (!orrery) return;
  const rings = [...orrery.querySelectorAll("[data-ring]")];
  if (!rings.length) return;
  const accents = orrery.querySelectorAll("[data-ring], [data-body]");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  let visible = !("IntersectionObserver" in window);
  let active = 0;
  let hovered = null;
  let focused = null;
  let timer;

  function select(index) {
    active = index;
    const { ring, rona } = rings[index].dataset;
    orrery.dataset.rona = rona;
    for (const el of accents) {
      el.classList.toggle("is-active", (el.dataset.ring || el.dataset.body) === ring);
    }
  }

  function sync() {
    window.clearInterval(timer);
    const selected = focused ?? hovered;
    if (selected !== null) {
      select(selected);
    } else if (visible && !document.hidden && !reducedMotion.matches &&
               body.dataset.ambient !== "paused" && rings.length > 1) {
      timer = window.setInterval(() => select((active + 1) % rings.length), 3000);
    }
  }

  select(0);
  document.querySelectorAll("[data-orbit-item]").forEach((item) => {
    const index = rings.findIndex((el) => el.dataset.ring === item.dataset.orbitItem);
    if (index < 0) return;
    item.addEventListener("pointerenter", (event) => {
      if (event.pointerType === "touch") return;
      hovered = index;
      sync();
    });
    item.addEventListener("pointerleave", () => {
      hovered = null;
      sync();
    });
    item.addEventListener("focusin", () => {
      focused = index;
      sync();
    });
    item.addEventListener("focusout", (event) => {
      if (item.contains(event.relatedTarget)) return;
      focused = null;
      sync();
    });
    item.addEventListener("click", () => {
      select(index);
      sync();
    });
  });
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    }).observe(orrery);
  }
  reducedMotion.addEventListener("change", sync);
  document.addEventListener("visibilitychange", sync);
  document.addEventListener("orbit:ambientchange", sync);
  sync();
}

/* ------------------------------------------------- synthetic roadmap */
const SVG_NS = "http://www.w3.org/2000/svg";

function initRoadmap() {
  const map = document.querySelector("[data-roadmap]");
  if (!map) return;
  const board = map.querySelector(".peta__board");
  const svg = map.querySelector("[data-roadmap-edges]");
  const detail = map.querySelector("[data-roadmap-detail]");
  const nodes = new Map();
  map.querySelectorAll("[data-node]").forEach((btn) => {
    nodes.set(btn.dataset.node, {
      el: btn,
      up: btn.dataset.up.split(" ").filter(Boolean),
      down: btn.dataset.down.split(" ").filter(Boolean),
      status: btn.querySelector(".simpul__status").textContent.trim(),
    });
  });
  const edges = [];
  for (const [id, node] of nodes) for (const next of node.down) edges.push({ from: id, to: next, el: null });

  const chain = (start, key) => {
    const seen = new Set();
    const walk = (id) => nodes.get(id)?.[key].forEach((n) => { if (!seen.has(n)) { seen.add(n); walk(n); } });
    walk(start);
    return seen;
  };

  function draw() {
    const box = board.getBoundingClientRect();
    svg.setAttribute("viewBox", `0 0 ${box.width} ${box.height}`);
    for (const edge of edges) {
      const a = nodes.get(edge.from).el.getBoundingClientRect();
      const b = nodes.get(edge.to).el.getBoundingClientRect();
      const x1 = a.right - box.left;
      const y1 = a.top + a.height / 2 - box.top;
      const x2 = b.left - box.left;
      const y2 = b.top + b.height / 2 - box.top;
      const bend = Math.max(12, (x2 - x1) * 0.5);
      if (!edge.el) {
        edge.el = document.createElementNS(SVG_NS, "path");
        edge.el.setAttribute("class", "peta__edge");
        edge.pulse = document.createElementNS(SVG_NS, "path");
        edge.pulse.setAttribute("class", "peta__aliran");
        edge.pulse.setAttribute("pathLength", "100");
        svg.append(edge.el, edge.pulse);
      }
      edge.el.setAttribute("d", `M${x1} ${y1} C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`);
      edge.pulse.setAttribute("d", edge.el.getAttribute("d"));
    }
  }

  function select(id) {
    const node = nodes.get(id);
    if (!node) return;
    const ups = chain(id, "up");
    const downs = chain(id, "down");
    for (const [other, n] of nodes) {
      n.el.setAttribute("aria-pressed", String(other === id));
      if (ups.has(other)) n.el.dataset.rel = "up";
      else if (downs.has(other)) n.el.dataset.rel = "down";
      else delete n.el.dataset.rel;
    }
    for (const edge of edges) {
      if (!edge.el) continue;
      // Edges inside the prerequisite chain (into the selection) or the chain it opens.
      const upEdge = ups.has(edge.from) && (ups.has(edge.to) || edge.to === id);
      const downEdge = (edge.from === id || downs.has(edge.from)) && downs.has(edge.to);
      edge.el.classList.toggle("is-up", upEdge);
      edge.el.classList.toggle("is-down", downEdge);
      edge.pulse.classList.toggle("is-active", upEdge || downEdge);
    }
    map.dataset.selected = id;
    const list = (ids) => ids.map((x) => `<b>${x}</b> (${nodes.get(x).status})`).join(", ");
    const needs = node.up.length ? `Butuh ${list(node.up)}.` : "Tidak punya prasyarat.";
    const opens = node.down.length ? ` Membuka ${node.down.map((x) => `<b>${x}</b>`).join(", ")}.` : " Belum membuka mata kuliah lain di contoh ini.";
    detail.innerHTML = `<p><b>Mata kuliah ${id}</b> · ${node.status}</p><p>${needs}${opens}</p>`;
  }

  map.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-node]");
    if (btn) select(btn.dataset.node);
  });
  draw();
  const pressed = map.querySelector('[data-node][aria-pressed="true"]');
  select(pressed ? pressed.dataset.node : nodes.keys().next().value);
  let frame = 0;
  new ResizeObserver(() => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(draw);
  }).observe(board);
}

function run(name, fn) {
  try {
    fn();
  } catch (error) {
    console.error(`[orbit] ${name} gagal`, error);
  }
}

run("adegan", initScene);
run("reveal", initReveal);
run("ambient", initAmbient);
run("orrery", initOrrery);
run("roadmap", initRoadmap);

function initGradeExample() {
  const select = document.querySelector(".contoh-huruf");
  if (!select) return;
  const figure = select.closest("figure");
  const find = selector => figure.querySelector(selector);
  const format = n => n.toFixed(2).replace(".", ",");
  select.addEventListener("change", () => {
    const points = Number(select.value);
    const quality = 12 + 2 * points;
    const ip = quality / 5;
    const target = (3.75 * 8 - quality) / 3;
    find("[data-demo-bobot]").textContent = format(points);
    find(".gauge__number").textContent = format(ip);
    find(".gauge").setAttribute("aria-label", "IP contoh " + format(ip) + " dari 4,00. Target 3,75.");
    find(".gauge__value").style.setProperty("--value", 25 * ip);
    find(".gauge__satellite").style.setProperty("--angle", (45 * ip) + "deg");
    find(".instrumen__formula").textContent = "(3 × 4,00 + 2 × " + format(points) + ") ÷ 5 SKS = " + format(ip);
    find("[data-demo-target]").textContent = "Untuk IP 3,75 setelah 3 SKS lagi, perlu rata-rata " + format(target)
      + (target > 4 ? ". Target ini melampaui skala 4,00." : ".");
    find(".meter__fill").style.setProperty("--fill", Math.min(100, target * 25) + "%");
  });
}

function initWeekChart() {
  const chart = document.querySelector(".beban");
  if (!chart) return;
  const weeks = [...chart.querySelectorAll("[data-jam]")];
  function show(button) {
    const hours = Number(button.dataset.jam);
    for (const week of weeks) week.setAttribute("aria-pressed", String(week === button));
    const balance = 21 - hours;
    chart.nextElementSibling.textContent = "Minggu " + (weeks.indexOf(button) + 1) + " · " + hours
      + " dari 21 jam terpakai. " + (balance < 0 ? "Melebihi kapasitas " + -balance : "Tersisa " + balance) + " jam.";
  }
  for (const week of weeks) {
    week.addEventListener("click", () => show(week));
    week.addEventListener("focus", () => show(week));
    week.addEventListener("pointerenter", () => show(week));
  }
}

run("simulasi IP", initGradeExample);
run("beban mingguan", initWeekChart);
