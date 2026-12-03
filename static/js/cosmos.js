/**
 * Orbit Hub — cosmos.js: the orbital scene engine (Stage 03).
 *
 *   import { mountScene } from "./cosmos.js";
 *   const scene = mountScene(document.querySelector("[data-scene]"));
 *   scene.toggle();   // user pause / resume
 *   scene.destroy();  // stop and remove every listener
 *
 * It upgrades the static markup of templates/components/scene.html:
 *   - a deterministic starfield (seeded PRNG) in three depth layers, drawn
 *     once per layout into canvases that move only by CSS transform;
 *   - a planet shaded per pixel (lighting, Fresnel rim, warped latitude
 *     bands, atmosphere), rendered once per layout in ~8 ms slices so it never
 *     blocks input; the CSS/SVG planet stays until it is ready;
 *   - satellites with fading trails moving along the SVG orbit ellipses.
 *
 * Motion budget: one requestAnimationFrame loop, running only while the scene
 * is on screen, the tab is visible, the user has not paused it and the OS
 * does not ask for reduced motion. Otherwise one static frame is drawn.
 * Nothing here writes to storage or touches content.
 */

const TAU = Math.PI * 2;
const reduceQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
const fineQuery = window.matchMedia("(hover: hover) and (pointer: fine)");

/* ---------------------------------------------------------------- random */
function mulberry32(seed) {
  let a = seed >>> 0;
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Smooth 2D value noise on a 256-cell lattice, deterministic per seed. */
function makeNoise(seed) {
  const rand = mulberry32(seed * 7919 + 13);
  const values = new Float32Array(256);
  const perm = new Uint8Array(512);
  for (let i = 0; i < 256; i += 1) {
    values[i] = rand();
    perm[i] = i;
  }
  for (let i = 255; i > 0; i -= 1) {
    const j = Math.floor(rand() * (i + 1));
    const tmp = perm[i];
    perm[i] = perm[j];
    perm[j] = tmp;
  }
  for (let i = 0; i < 256; i += 1) perm[i + 256] = perm[i];
  const at = (x, y) => values[perm[(perm[x & 255] + y) & 511]];
  const noise = (x, y) => {
    const xi = Math.floor(x);
    const yi = Math.floor(y);
    const xf = x - xi;
    const yf = y - yi;
    const u = xf * xf * (3 - 2 * xf);
    const v = yf * yf * (3 - 2 * yf);
    const a = at(xi, yi);
    const b = at(xi + 1, yi);
    const c = at(xi, yi + 1);
    const d = at(xi + 1, yi + 1);
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
  };
  return (x, y) => (noise(x, y) * 0.57 + noise(x * 2.03, y * 2.03) * 0.29 + noise(x * 4.1, y * 4.1) * 0.14);
}

const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
const mix = (a, b, t) => a + (b - a) * t;
const norm = (x, y, z) => {
  const l = Math.hypot(x, y, z) || 1;
  return [x / l, y / l, z / l];
};
const smooth = (e0, e1, x) => {
  const t = clamp((x - e0) / (e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
};

/* --------------------------------------------------------------- palettes */
const PALETTES = {
  malam: {
    stars: [[255, 255, 255], [222, 214, 255], [186, 228, 255], [255, 240, 222]],
    starWeights: [0.5, 0.3, 0.14, 0.06],
    alpha: [0.28, 0.95],
    glow: true,
    markers: false,
    grid: null,
    satellite: { accent: [222, 214, 255], cyan: [150, 226, 250] },
    head: [255, 255, 255],
    composite: "lighter",
    planet: {
      deep: [9, 8, 26], body: [30, 23, 84], lit: [96, 76, 206], band: [58, 44, 150],
      rim: [200, 186, 255], rim2: [150, 228, 252], halo: [140, 114, 255], halo2: [120, 206, 250],
      haloA: 0.8, rimGain: 1.15, line: null, texture: 0.18,
    },
  },
  terang: {
    stars: [[48, 36, 116], [86, 64, 174], [21, 108, 134]],
    starWeights: [0.55, 0.3, 0.15],
    alpha: [0.14, 0.55],
    glow: false,
    markers: true,
    grid: "rgba(86, 64, 174, 0.075)",
    satellite: { accent: [86, 64, 174], cyan: [21, 108, 134] },
    head: [60, 42, 140],
    composite: "source-over",
    planet: {
      deep: [184, 170, 230], body: [222, 214, 245], lit: [255, 255, 255], band: [200, 188, 240],
      rim: [255, 255, 255], rim2: [214, 240, 248], halo: [168, 148, 240], halo2: [150, 212, 236],
      haloA: 0.5, rimGain: 0.55, line: [86, 64, 174], texture: 0.22,
    },
  },
};

function pickWeighted(rand, items, weights) {
  let r = rand();
  for (let i = 0; i < items.length; i += 1) {
    r -= weights[i];
    if (r <= 0) return items[i];
  }
  return items[items.length - 1];
}

function lowPowerDevice() {
  const cores = navigator.hardwareConcurrency || 8;
  const memory = navigator.deviceMemory || 8;
  return cores <= 4 || memory <= 4 || !fineQuery.matches;
}

/* ============================================================== the scene */
export function mountScene(root, { onState, quiet = null } = {}) {
  if (!root || root.dataset.mounted) return null;
  root.dataset.mounted = "";

  const kind = root.dataset.scene === "sphere" ? "sphere" : "horizon";
  const seed = Number(root.dataset.seed) || 7;
  const starfield = root.querySelector("[data-starfield]");
  const planetCanvas = root.querySelector("[data-planet]");
  const fxCanvas = root.querySelector("[data-fx]");
  const lowPower = lowPowerDevice();
  const MARGIN = 56; // star layers overhang the scene so parallax never shows an edge

  const s = {
    W: 0, H: 0, theme: "malam", pal: PALETTES.malam,
    layers: [], orbits: [], planet: null, fx: null, fxDpr: 1,
    token: 0, raf: 0, last: 0, t: 0,
    inView: true, visible: document.visibilityState !== "hidden",
    userPaused: false, failed: false, lite: false,
    pointer: { tx: 0, ty: 0, x: 0, y: 0 },
    sceneTop: 0, quietBox: null, dirty: null, frames: 0, frameTime: 0, state: "",
    resizeTimer: 0, buildTimer: 0,
  };
  const listeners = [];
  const on = (target, type, fn, opts) => {
    target.addEventListener(type, fn, opts);
    listeners.push(() => target.removeEventListener(type, fn, opts));
  };

  /* ------------------------------------------------------------- layout */
  function theme() {
    return document.documentElement.dataset.tema === "terang" ? "terang" : "malam";
  }

  function planetGeometry() {
    const geom = root.querySelector("[data-planet-geom]");
    if (!geom) return null;
    const box = root.getBoundingClientRect();
    const rect = geom.getBoundingClientRect();
    if (!rect.width) return null;
    return { cx: rect.left - box.left + rect.width / 2, cy: rect.top - box.top + rect.height / 2, r: rect.width / 2 };
  }

  /** Sample every visible orbit ellipse into scene coordinates (256 points).
   *  Called with parallax transforms reset, so screen CTM = layout position. */
  function readOrbits() {
    const orbits = [];
    const box = root.getBoundingClientRect();
    root.querySelectorAll("svg.scene__orbits:not(.scene__orbits--front)").forEach((svg) => {
      if (getComputedStyle(svg).display === "none") return;
      svg.querySelectorAll("ellipse[data-orbit]").forEach((el) => {
        const m = el.getScreenCTM();
        if (!m) return;
        const cx = el.cx.baseVal.value;
        const cy = el.cy.baseVal.value;
        const rx = el.rx.baseVal.value;
        const ry = el.ry.baseVal.value;
        const n = 256;
        const xs = new Float32Array(n);
        const ys = new Float32Array(n);
        const front = new Uint8Array(n);
        for (let i = 0; i < n; i += 1) {
          const a = (i / n) * TAU;
          const lx = cx + rx * Math.cos(a);
          const ly = cy + ry * Math.sin(a);
          xs[i] = m.a * lx + m.c * ly + m.e - box.left;
          ys[i] = m.b * lx + m.d * ly + m.f - box.top;
          front[i] = Math.sin(a) > 0 ? 1 : 0;
        }
        orbits.push({
          xs, ys, front, n,
          around: el.dataset.depth === "around",
          period: clamp(Number(el.dataset.period) || 36, 12, 90),
          phase: Number(el.dataset.phase) || 0,
          tone: el.dataset.tone === "cyan" ? "cyan" : "accent",
        });
      });
    });
    return orbits;
  }

  /** Copy area (scene coordinates) where satellites fade almost out. */
  function quietBox() {
    const el = quiet ? document.querySelector(quiet) : null;
    if (!el) return null;
    const box = root.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    return { x0: r.left - box.left - 16, y0: r.top - box.top - 16, x1: r.right - box.left + 16, y1: r.bottom - box.top + 16 };
  }

  function calm(x, y) {
    const q = s.quietBox;
    if (!q) return 1;
    const dx = Math.max(q.x0 - x, 0, x - q.x1);
    const dy = Math.max(q.y0 - y, 0, y - q.y1);
    return 0.1 + 0.9 * smooth(0, 70, Math.hypot(dx, dy));
  }

  /* ---------------------------------------------------------- starfield */
  function buildStars() {
    starfield.replaceChildren();
    s.layers = [];
    const { W, H, pal } = s;
    const area = W * H;
    const density = lowPower ? 0.55 : 1;
    const dpr = Math.min(window.devicePixelRatio || 1, lowPower ? 1.25 : 1.75);
    const rand = mulberry32(seed * 131 + (s.theme === "terang" ? 7 : 0));
    // Copy area: the measured quiet box when there is one, else a rough column.
    const q = s.quietBox;
    const text = q ? { x0: q.x0 - 8, x1: q.x1 + 8, y0: q.y0 - 8, y1: q.y1 + 8 }
      : kind === "horizon" ? { x0: -Infinity, x1: W * (W > 900 ? 0.5 : 1), y0: H * 0.18, y1: H * 0.86 } : null;
    // Share of each layer kept behind text: faint dust stays, bright stars and markers do not.
    const keepBehindText = { far: 0.45, mid: 0.2, near: 0 };
    const planet = s.planet;
    const specs = [
      { name: "far", depth: 0.25, count: Math.min(900, area / 1500), r: [0.35, 0.8], a: [0.25, 0.7] },
      { name: "mid", depth: 0.55, count: Math.min(260, area / 5200), r: [0.6, 1.15], a: [0.45, 0.9] },
      { name: "near", depth: 1, count: Math.min(60, area / 24000), r: [0.9, 1.6], a: [0.6, 1] },
    ];
    const twinkles = [];
    for (const spec of specs) {
      const wrap = document.createElement("div");
      wrap.className = "scene__layer";
      wrap.style.cssText = `left:${-MARGIN}px;top:${-MARGIN}px;width:${W + 2 * MARGIN}px;height:${H + 2 * MARGIN}px`;
      const canvas = document.createElement("canvas");
      canvas.width = Math.round((W + 2 * MARGIN) * dpr);
      canvas.height = Math.round((H + 2 * MARGIN) * dpr);
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("canvas unavailable");
      ctx.scale(dpr, dpr);
      ctx.translate(MARGIN, MARGIN);
      if (spec.name === "far" && pal.grid) drawAtlasGrid(ctx, W, H);
      const count = Math.round(spec.count * density);
      for (let i = 0; i < count; i += 1) {
        const x = rand() * (W + 2 * MARGIN) - MARGIN;
        const y = rand() * (H + 2 * MARGIN) - MARGIN;
        const roll = rand();
        // Fewer stars behind the copy, and no bright ones; none hidden behind the planet.
        if (text && x > text.x0 && x < text.x1 && y > text.y0 && y < text.y1 && roll >= keepBehindText[spec.name]) continue;
        if (planet && Math.hypot(x - planet.cx, y - planet.cy) < planet.r - 2) continue;
        const radius = mix(spec.r[0], spec.r[1], rand() ** 2);
        const alpha = mix(spec.a[0], spec.a[1], rand()) * mix(pal.alpha[0], pal.alpha[1], 0.5 + 0.5 * rand()) / 0.6;
        const color = pickWeighted(rand, pal.stars, pal.starWeights);
        if (spec.name !== "far" && twinkles.length < (lowPower ? 8 : 18) && rand() < 0.12) {
          twinkles.push({ x, y, radius, alpha, layer: spec.name });
          continue;
        }
        drawStar(ctx, x, y, radius, clamp(alpha, 0, 1), color, spec.name);
      }
      wrap.append(canvas);
      starfield.append(wrap);
      s.layers.push({ el: wrap, depth: spec.depth, name: spec.name });
    }
    // Twinkling stars are tiny DOM dots animated by CSS (opacity only).
    const mid = s.layers[1].el;
    for (const star of twinkles) {
      const dot = document.createElement("span");
      dot.className = "scene__twinkle";
      const r = rand;
      dot.style.cssText = `left:${(star.x + MARGIN).toFixed(1)}px;top:${(star.y + MARGIN).toFixed(1)}px;` +
        `--s:${(star.radius * 2.2).toFixed(2)}px;--o:${clamp(star.alpha, 0.35, 0.95).toFixed(2)};` +
        `--d:${(3 + r() * 4).toFixed(2)}s;--delay:${(-r() * 6).toFixed(2)}s`;
      mid.append(dot);
    }
  }

  function drawStar(ctx, x, y, radius, alpha, [r, g, b], layer) {
    const pal = s.pal;
    if (pal.markers && layer === "near") {
      // Atlas marker: a fine cross with a dot, like a catalogued star.
      const arm = 2.2 + radius * 1.6;
      ctx.strokeStyle = `rgba(${r},${g},${b},${alpha * 0.75})`;
      ctx.lineWidth = 0.8;
      ctx.beginPath();
      ctx.moveTo(x - arm, y); ctx.lineTo(x + arm, y);
      ctx.moveTo(x, y - arm); ctx.lineTo(x, y + arm);
      ctx.stroke();
    }
    if (pal.glow && layer === "near") {
      const g2 = ctx.createRadialGradient(x, y, 0, x, y, radius * 5);
      g2.addColorStop(0, `rgba(${r},${g},${b},${alpha * 0.32})`);
      g2.addColorStop(1, `rgba(${r},${g},${b},0)`);
      ctx.fillStyle = g2;
      ctx.fillRect(x - radius * 5, y - radius * 5, radius * 10, radius * 10);
    }
    ctx.fillStyle = `rgba(${r},${g},${b},${alpha})`;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, TAU);
    ctx.fill();
  }

  /** Light theme only: faint celestial grid arcs, like a printed star chart. */
  function drawAtlasGrid(ctx, W, H) {
    ctx.save();
    ctx.strokeStyle = s.pal.grid;
    ctx.lineWidth = 1;
    const cx = W * 0.78;
    const cy = H * 2.05;
    for (const k of [1.25, 1.5, 1.78, 2.08]) {
      ctx.beginPath();
      ctx.arc(cx, cy, H * k, Math.PI * 1.02, Math.PI * 1.98);
      ctx.stroke();
    }
    ctx.setLineDash([2, 7]);
    for (const k of [0.15, 0.42]) {
      ctx.beginPath();
      ctx.ellipse(cx, cy, W * k + H * 0.3, H * 2.2, 0, Math.PI, TAU);
      ctx.stroke();
    }
    ctx.restore();
  }

  /* ------------------------------------------------------------- planet */
  function renderPlanet(token) {
    const geo = s.planet;
    if (!geo || !planetCanvas) return;
    const ctx = planetCanvas.getContext("2d");
    if (!ctx) return;
    const { W, H } = s;
    const P = s.pal.planet;
    const horizon = kind === "horizon";
    const halo = horizon ? clamp(geo.r * 0.1, 56, 150) : geo.r * 0.42;
    const x0 = Math.max(0, Math.floor(geo.cx - geo.r - halo));
    const x1 = Math.min(W, Math.ceil(geo.cx + geo.r + halo));
    const y0 = Math.max(0, Math.floor(geo.cy - geo.r - halo));
    const y1 = horizon ? H + 28 : Math.min(H, Math.ceil(geo.cy + geo.r + halo));
    if (x1 <= x0 || y1 <= y0) return;
    const dpr = Math.min(window.devicePixelRatio || 1, lowPower ? 1 : 1.25);
    const cw = Math.round((x1 - x0) * dpr);
    const ch = Math.round((y1 - y0) * dpr);
    const image = new ImageData(cw, ch);
    const data = image.data;
    const noise = makeNoise(seed);

    // Lighting: the horizon is back-lit from above; the sphere is lit front-left.
    const L = horizon ? norm(0.18, -0.95, -0.22) : norm(-0.62, -0.52, 0.6);
    const L2 = Math.hypot(L[0], L[1]) || 1;
    const pole = horizon ? norm(0.16, -0.9, 0.42) : norm(0.28, -0.92, 0.28);
    const e1 = norm(...cross(pole, [1, 0, 0]));
    const e2 = cross(pole, e1);
    const rimPow = horizon ? 5 : 3.2;
    let dither = seed * 2654435761 >>> 0;

    let row = 0;
    const step = () => {
      if (token !== s.token) return;
      const start = performance.now();
      while (row < ch && performance.now() - start < 8) {
        const y = y0 + (row + 0.5) / dpr;
        const dy = y - geo.cy;
        let i = row * cw * 4;
        for (let col = 0; col < cw; col += 1, i += 4) {
          const x = x0 + (col + 0.5) / dpr;
          const dx = x - geo.cx;
          const dist = Math.sqrt(dx * dx + dy * dy);
          const d = dist - geo.r;
          if (d > halo) continue;
          // Atmosphere (outside the limb and blended across the 1px edge).
          const facing = clamp(0.3 + 0.7 * ((dx * L[0] + dy * L[1]) / (dist * L2 || 1)), 0, 1);
          const dh = Math.max(d, 0);
          const ha = P.haloA * facing * (0.62 * Math.exp(-dh / (halo * 0.1)) + 0.38 * Math.exp(-dh / (halo * 0.42))) *
            (1 - smooth(halo * 0.7, halo, dh));
          const hm = clamp(0.5 + dx / (geo.r * 1.6), 0, 1);
          const hr = mix(P.halo[0], P.halo2[0], hm);
          const hg = mix(P.halo[1], P.halo2[1], hm);
          const hb = mix(P.halo[2], P.halo2[2], hm);
          const cover = clamp(0.5 - d * dpr, 0, 1);
          let r = hr;
          let g = hg;
          let b = hb;
          let a = ha;
          if (cover > 0) {
            const nx = dx / geo.r;
            const ny = dy / geo.r;
            const nz = Math.sqrt(Math.max(0, 1 - nx * nx - ny * ny));
            const lam = nx * L[0] + ny * L[1] + nz * L[2];
            const shade = smooth(-0.3, 0.95, lam);
            // Surface coordinates in the planet's own (tilted) frame.
            const lat = Math.asin(clamp(nx * pole[0] + ny * pole[1] + nz * pole[2], -1, 1));
            const lon = Math.atan2(nx * e2[0] + ny * e2[1] + nz * e2[2], nx * e1[0] + ny * e1[1] + nz * e1[2]);
            const warp = noise(lon * 1.6 + 40, lat * 5.5);
            const band = 0.5 + 0.5 * Math.sin(lat * 15 + warp * 4.2);
            const grain = noise(lon * 9 + 7, lat * 26) - 0.5;
            const tex = (band - 0.5) * 0.8 + grain * 0.6;
            let pr = mix(P.deep[0], P.body[0], shade);
            let pg = mix(P.deep[1], P.body[1], shade);
            let pb = mix(P.deep[2], P.body[2], shade);
            const lit = shade * shade * shade;
            pr = mix(pr, P.lit[0], lit * 0.85);
            pg = mix(pg, P.lit[1], lit * 0.85);
            pb = mix(pb, P.lit[2], lit * 0.85);
            const t = P.texture * (0.35 + 0.65 * shade) * tex;
            pr = mix(pr, P.band[0], clamp(t, -0.6, 0.6));
            pg = mix(pg, P.band[1], clamp(t, -0.6, 0.6));
            pb = mix(pb, P.band[2], clamp(t, -0.6, 0.6));
            // Fresnel rim, stronger toward the light, cyan at the far side.
            const fres = Math.pow(1 - nz, rimPow) * P.rimGain * (0.25 + 0.75 * facing);
            const rm = clamp(0.5 + nx * 0.9, 0, 1);
            pr += (mix(P.rim[0], P.rim2[0], rm) - pr) * clamp(fres, 0, 1);
            pg += (mix(P.rim[1], P.rim2[1], rm) - pg) * clamp(fres, 0, 1);
            pb += (mix(P.rim[2], P.rim2[2], rm) - pb) * clamp(fres, 0, 1);
            if (P.line) {
              const ln = Math.exp(-((d * dpr) ** 2) / 1.6) * 0.5;
              pr = mix(pr, P.line[0], ln);
              pg = mix(pg, P.line[1], ln);
              pb = mix(pb, P.line[2], ln);
            }
            const outA = cover + ha * (1 - cover);
            r = (pr * cover + hr * ha * (1 - cover)) / outA;
            g = (pg * cover + hg * ha * (1 - cover)) / outA;
            b = (pb * cover + hb * ha * (1 - cover)) / outA;
            a = outA;
          }
          if (a <= 0.002) continue;
          dither = (dither * 1664525 + 1013904223) >>> 0;
          const n = (dither / 4294967296 - 0.5) * 2.2;
          data[i] = r + n;
          data[i + 1] = g + n;
          data[i + 2] = b + n;
          data[i + 3] = a * 255 + n;
        }
        row += 1;
      }
      if (row < ch) {
        s.buildTimer = window.setTimeout(step, 0);
        return;
      }
      planetCanvas.width = cw;
      planetCanvas.height = ch;
      planetCanvas.style.cssText = `left:${x0}px;top:${y0}px;width:${x1 - x0}px;height:${y1 - y0}px`;
      ctx.putImageData(image, 0, 0);
      root.dataset.planet = "ready";
    };
    s.buildTimer = window.setTimeout(step, 0);
  }

  function cross(a, b) {
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  }

  /* --------------------------------------------------------- satellites */
  function sizeFx() {
    const dpr = Math.min(window.devicePixelRatio || 1, lowPower ? 1.25 : 1.5);
    s.fxDpr = dpr;
    fxCanvas.width = Math.round(s.W * dpr);
    fxCanvas.height = Math.round(s.H * dpr);
    s.fx = fxCanvas.getContext("2d");
    if (!s.fx) throw new Error("canvas unavailable");
    s.dirty = null;
  }

  function drawFrame(offset = { ox: 0, oy: 0, px: 0, py: 0 }) {
    const ctx = s.fx;
    if (!ctx) return;
    const dpr = s.fxDpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (s.dirty) {
      const [a, b, c, d] = s.dirty;
      ctx.clearRect(a - 14, b - 14, c - a + 28, d - b + 28);
    } else {
      ctx.clearRect(0, 0, s.W, s.H);
    }
    const box = [Infinity, Infinity, -Infinity, -Infinity];
    const grow = (x, y) => {
      if (x < box[0]) box[0] = x;
      if (y < box[1]) box[1] = y;
      if (x > box[2]) box[2] = x;
      if (y > box[3]) box[3] = y;
    };
    const pal = s.pal;
    const planet = s.planet;
    // Planet parallax differs from the orbit layer: compare in planet space.
    const pdx = offset.px - offset.ox;
    const pdy = offset.py - offset.oy;
    const hidden = (orbit, idx) => {
      if (!planet) return false;
      if (orbit.around && orbit.front[idx]) return false;
      return Math.hypot(orbit.xs[idx] - planet.cx - pdx, orbit.ys[idx] - planet.cy - pdy) < planet.r + 1;
    };
    ctx.globalCompositeOperation = pal.composite;
    ctx.lineCap = "round";
    for (const orbit of s.orbits) {
      const turns = orbit.phase + s.t / orbit.period;
      const head = (turns - Math.floor(turns)) * orbit.n;
      const color = pal.satellite[orbit.tone];
      const trail = Math.round(orbit.n * (orbit.tone === "cyan" ? 0.08 : 0.14) * (s.lite ? 0.5 : 1));
      const sample = (f) => {
        const k = ((f % orbit.n) + orbit.n) % orbit.n;
        const i0 = Math.floor(k);
        const i1 = (i0 + 1) % orbit.n;
        const u = k - i0;
        return [mix(orbit.xs[i0], orbit.xs[i1], u), mix(orbit.ys[i0], orbit.ys[i1], u), i0];
      };
      // Trail: short segments fading toward the tail.
      let prev = sample(head - trail);
      const steps = s.lite ? 10 : 22;
      for (let j = 1; j <= steps; j += 1) {
        const cur = sample(head - trail + (trail * j) / steps);
        const fade = j / steps;
        if (!hidden(orbit, cur[2])) {
          const q = calm(cur[0] + offset.ox, cur[1] + offset.oy);
          ctx.strokeStyle = `rgba(${color[0]},${color[1]},${color[2]},${(fade * fade * 0.75 * q).toFixed(3)})`;
          ctx.lineWidth = (orbit.tone === "cyan" ? 1 : 1.5) * (0.4 + fade * 0.6);
          ctx.beginPath();
          ctx.moveTo(prev[0], prev[1]);
          ctx.lineTo(cur[0], cur[1]);
          ctx.stroke();
          grow(cur[0], cur[1]);
        }
        prev = cur;
      }
      const [hx, hy, hi] = sample(head);
      if (hidden(orbit, hi)) continue;
      const big = orbit.tone === "accent" ? 1 : 0.75;
      ctx.globalAlpha = calm(hx + offset.ox, hy + offset.oy);
      const glow = ctx.createRadialGradient(hx, hy, 0, hx, hy, 11 * big);
      glow.addColorStop(0, `rgba(${color[0]},${color[1]},${color[2]},${pal.glow ? 0.55 : 0.28})`);
      glow.addColorStop(1, `rgba(${color[0]},${color[1]},${color[2]},0)`);
      ctx.fillStyle = glow;
      ctx.fillRect(hx - 11 * big, hy - 11 * big, 22 * big, 22 * big);
      ctx.fillStyle = `rgb(${pal.head[0]},${pal.head[1]},${pal.head[2]})`;
      ctx.beginPath();
      ctx.arc(hx, hy, 2 * big, 0, TAU);
      ctx.fill();
      ctx.globalAlpha = 1;
      grow(hx - 11, hy - 11);
      grow(hx + 11, hy + 11);
    }
    ctx.globalCompositeOperation = "source-over";
    s.dirty = Number.isFinite(box[0]) ? box : null;
  }

  /* ------------------------------------------------------------ parallax */
  const fx = { far: 4, mid: 9, near: 16 };
  const scrollK = { far: 0.42, mid: 0.3, near: 0.16 };

  function applyParallax() {
    const p = s.pointer;
    const scrolled = kind === "horizon" ? clamp(window.scrollY - s.sceneTop, 0, s.H) : 0;
    for (const layer of s.layers) {
      const x = -p.x * fx[layer.name];
      const y = -p.y * fx[layer.name] + scrolled * scrollK[layer.name];
      layer.el.style.transform = `translate3d(${x.toFixed(2)}px,${y.toFixed(2)}px,0)`;
    }
    const ox = -p.x * 12;
    const oy = -p.y * 8 + scrolled * 0.22;
    const px = -p.x * 5;
    const py = -p.y * 3 + scrolled * 0.16;
    const orbitTransform = `translate3d(${ox.toFixed(2)}px,${oy.toFixed(2)}px,0)`;
    root.querySelectorAll(".scene__orbits").forEach((el) => {
      el.style.transform = el.classList.contains("scene__orbits--front") || kind === "sphere"
        ? `translate3d(${px.toFixed(2)}px,${py.toFixed(2)}px,0)` : orbitTransform;
    });
    if (kind === "sphere") {
      fxCanvas.style.transform = `translate3d(${px.toFixed(2)}px,${py.toFixed(2)}px,0)`;
    } else {
      fxCanvas.style.transform = orbitTransform;
    }
    planetCanvas.style.transform = `translate3d(${px.toFixed(2)}px,${py.toFixed(2)}px,0)`;
    return kind === "sphere" ? { ox: px, oy: py, px, py } : { ox, oy, px, py };
  }

  function resetParallax() {
    s.pointer.x = s.pointer.y = s.pointer.tx = s.pointer.ty = 0;
    for (const layer of s.layers) layer.el.style.transform = "";
    root.querySelectorAll(".scene__orbits").forEach((el) => { el.style.transform = ""; });
    fxCanvas.style.transform = "";
    planetCanvas.style.transform = "";
  }

  /* ---------------------------------------------------------------- loop */
  function tick(now) {
    s.raf = window.requestAnimationFrame(tick);
    const dtMs = s.last ? now - s.last : 16.7;
    if (s.lite && dtMs < 30) return; // lite mode: ~30 fps
    s.last = now;
    const dt = Math.min(dtMs / 1000, 0.05);
    s.t += dt;
    // Watchdog: if the first ~2 s average above 24 ms a frame, go lite.
    if (!s.lite && s.frames < 120) {
      s.frames += 1;
      s.frameTime += dtMs;
      if (s.frames === 120 && s.frameTime / 120 > 24) {
        s.lite = true;
        root.classList.add("scene--lite");
        starfield.querySelectorAll(".scene__twinkle").forEach((el) => el.remove());
      }
    }
    const p = s.pointer;
    const k = 1 - Math.exp(-dt * 3.2);
    p.x += (p.tx - p.x) * k;
    p.y += (p.ty - p.y) * k;
    drawFrame(applyParallax());
  }

  function setState(state) {
    if (s.state === state) return;
    s.state = state;
    root.dataset.motion = state;
    if (onState) onState(state);
  }

  function sync() {
    const reduced = reduceQuery.matches;
    const canRun = !s.failed && !reduced && !s.userPaused && s.inView && s.visible && s.W > 0;
    if (canRun && !s.raf) {
      s.last = 0;
      s.raf = window.requestAnimationFrame(tick);
    } else if (!canRun && s.raf) {
      window.cancelAnimationFrame(s.raf);
      s.raf = 0;
    }
    if (reduced) resetParallax();
    if (!s.raf && s.fx) drawFrame(reduced ? undefined : applyParallax());
    setState(s.failed ? "static" : reduced ? "reduced" : s.userPaused ? "paused" : canRun ? "running" : "idle");
  }

  /* --------------------------------------------------------------- build */
  function build() {
    const W = root.clientWidth;
    const H = root.clientHeight;
    if (!W || !H) return;
    const themeNow = theme();
    // A no-op resize must not cancel a planet render that is still in progress.
    const unchanged = W === s.W && H === s.H && themeNow === s.theme && s.layers.length;
    if (unchanged) return;
    s.token += 1;
    window.clearTimeout(s.buildTimer);
    s.W = W;
    s.H = H;
    s.theme = themeNow;
    s.pal = PALETTES[themeNow];
    try {
      const saved = s.raf;
      if (saved) { window.cancelAnimationFrame(s.raf); s.raf = 0; }
      resetParallax();
      s.sceneTop = root.getBoundingClientRect().top + window.scrollY;
      s.planet = planetGeometry();
      s.orbits = readOrbits();
      s.quietBox = quietBox();
      buildStars();
      sizeFx();
      delete root.dataset.planet;
      renderPlanet(s.token);
      root.dataset.live = "";
    } catch (error) {
      console.warn("[orbit] scene tetap statis:", error);
      s.failed = true;
      delete root.dataset.live;
      delete root.dataset.planet;
      starfield.replaceChildren();
    }
    sync();
  }

  function scheduleBuild() {
    window.clearTimeout(s.resizeTimer);
    s.resizeTimer = window.setTimeout(build, 160);
  }

  /* ------------------------------------------------------------- wiring */
  const io = new IntersectionObserver((entries) => {
    s.inView = entries[entries.length - 1].isIntersecting;
    sync();
  });
  io.observe(root);
  const ro = new ResizeObserver(() => scheduleBuild());
  ro.observe(root);

  on(document, "visibilitychange", () => {
    s.visible = document.visibilityState !== "hidden";
    sync();
  });
  on(window, "orbit:theme-change", () => build());
  on(window, "pagehide", () => {
    s.visible = false;
    sync();
  });
  on(window, "pageshow", () => {
    s.visible = document.visibilityState !== "hidden";
    sync();
  });
  on(reduceQuery, "change", () => sync());
  if (fineQuery.matches) {
    on(window, "pointermove", (event) => {
      s.pointer.tx = clamp((event.clientX / window.innerWidth - 0.5) * 2, -1, 1);
      s.pointer.ty = clamp((event.clientY / window.innerHeight - 0.5) * 2, -1, 1);
    }, { passive: true });
    on(document.documentElement, "pointerleave", () => {
      s.pointer.tx = 0;
      s.pointer.ty = 0;
    });
  }

  build();

  return {
    pause() { s.userPaused = true; sync(); },
    resume() { s.userPaused = false; sync(); },
    toggle() { s.userPaused = !s.userPaused; sync(); return s.userPaused; },
    isPaused: () => s.userPaused,
    get state() { return s.state; },
    destroy() {
      s.token += 1;
      window.clearTimeout(s.buildTimer);
      window.clearTimeout(s.resizeTimer);
      if (s.raf) window.cancelAnimationFrame(s.raf);
      s.raf = 0;
      io.disconnect();
      ro.disconnect();
      listeners.splice(0).forEach((off) => off());
      delete root.dataset.mounted;
      setState("idle");
    },
  };
}
