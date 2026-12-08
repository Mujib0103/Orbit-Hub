/**
 * Orbit Career Galaxy — procedural 2.5D renderer (Canvas 2D, no libraries, no textures).
 *
 * Honest description: every body is a sprite shaded per pixel once (Lambert light, latitude/longitude
 * on a tilted pole, field-specific surface pattern from value noise, Fresnel rim, exponential
 * atmosphere; the same shading language as the landing-page planet) and cached in an offscreen
 * canvas. Each frame only projects points (galaxy-math.project), paints far → near, and blits the
 * cached sprites. Orbits are projected circles split into a back half (drawn before the planet) and a
 * front half (after it). There is no WebGL, no lighting per frame, and no continuous animation loop:
 * a frame is drawn only when something changed (camera tween, hover, resize, theme, data).
 *
 * Dark theme ("malam"): cinematic deep space. Light theme ("terang"): an atlas print — paper sky,
 * ink graticule and outlined, engraved-looking planets. Designed separately, not inverted.
 */
import { TAU, clamp, hashString, mulberry32, orbitPoints, paintOrder, project } from "./galaxy-math.js";

/* ------------------------------------------------------------------ colour */
const mix = (a, b, t) => a + (b - a) * t;
const mixRGB = (a, b, t) => [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)];
const rgba = (c, a = 1) => `rgba(${c[0] | 0}, ${c[1] | 0}, ${c[2] | 0}, ${a})`;
const smooth = (e0, e1, x) => {
  const t = clamp((x - e0) / (e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
};

/** Night palettes per field (palet in the catalogue). Light palettes are derived deliberately below. */
const NIGHT = {
  lavender: { deep: [12, 9, 30], body: [54, 42, 124], lit: [178, 160, 255], band: [96, 74, 196], rim: [214, 202, 255], rim2: [150, 228, 252], halo: [150, 122, 255] },
  zamrud: { deep: [3, 16, 15], body: [16, 78, 66], lit: [118, 232, 192], band: [28, 128, 100], rim: [176, 255, 226], rim2: [150, 220, 255], halo: [64, 214, 172] },
  biru: { deep: [5, 11, 32], body: [24, 54, 136], lit: [128, 186, 255], band: [42, 92, 196], rim: [194, 222, 255], rim2: [160, 240, 255], halo: [92, 152, 255] },
  tembaga: { deep: [24, 9, 5], body: [112, 52, 28], lit: [255, 176, 126], band: [164, 82, 44], rim: [255, 214, 186], rim2: [255, 186, 156], halo: [240, 134, 84] },
  magenta: { deep: [24, 5, 22], body: [108, 30, 100], lit: [255, 148, 224], band: [168, 52, 150], rim: [255, 204, 242], rim2: [204, 176, 255], halo: [238, 104, 204] },
  es: { deep: [6, 18, 26], body: [38, 100, 122], lit: [206, 246, 255], band: [92, 170, 192], rim: [232, 252, 255], rim2: [194, 222, 255], halo: [142, 222, 246] },
  emas: { deep: [22, 15, 4], body: [112, 82, 26], lit: [255, 222, 136], band: [172, 132, 42], rim: [255, 238, 194], rim2: [255, 212, 156], halo: [242, 192, 84] },
  nila: { deep: [8, 8, 28], body: [38, 36, 112], lit: [146, 146, 255], band: [62, 62, 172], rim: [204, 204, 255], rim2: [172, 204, 255], halo: [112, 112, 250] },
};
const WHITE = [255, 255, 255];
const PAPER = [246, 243, 237];   // warm atlas paper, same family as the Roadmap light ground

function planetPalette(name, theme) {
  const n = NIGHT[name] || NIGHT.lavender;
  if (theme !== "terang") return { ...n, haloA: 0.78, rimGain: 1.1, line: null, texture: 0.22 };
  // Atlas print: pale pigment body, darker engraved bands, an ink limb line, a faint pigment halo.
  const ink = mixRGB(n.band, [20, 18, 48], 0.35);
  return {
    deep: mixRGB(n.body, WHITE, 0.32), body: mixRGB(n.lit, WHITE, 0.58), lit: WHITE,
    band: mixRGB(n.band, WHITE, 0.25), rim: WHITE, rim2: mixRGB(n.rim2, WHITE, 0.5),
    halo: n.halo, haloA: 0.32, rimGain: 0.45, line: ink, texture: 0.34, ink,
  };
}

/** Role colours for satellites (shape carries the meaning too; colour is never the only cue). */
function roleColours(theme, accent) {
  return theme === "terang"
    ? { fondasi: [34, 84, 164], prasyarat: [92, 92, 116], inti: accent, sasaran: [168, 38, 104], pilihan: [104, 94, 146] }
    : { fondasi: [150, 200, 255], prasyarat: [176, 176, 198], inti: accent, sasaran: [255, 156, 196], pilihan: [196, 186, 232] };
}

/* ------------------------------------------------------------------ noise + surface patterns */
function makeNoise(seed) {
  const rand = mulberry32(seed * 7919 + 13);
  const values = new Float32Array(256);
  const perm = new Uint8Array(512);
  for (let i = 0; i < 256; i++) { values[i] = rand(); perm[i] = i; }
  for (let i = 255; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [perm[i], perm[j]] = [perm[j], perm[i]];
  }
  for (let i = 0; i < 256; i++) perm[i + 256] = perm[i];
  const at = (x, y) => values[perm[(perm[x & 255] + y) & 511]];
  const noise = (x, y) => {
    const xi = Math.floor(x), yi = Math.floor(y);
    const xf = x - xi, yf = y - yi;
    const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
    const a = at(xi, yi), b = at(xi + 1, yi), c = at(xi, yi + 1), d = at(xi + 1, yi + 1);
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
  };
  return (x, y) => noise(x, y) * 0.57 + noise(x * 2.03, y * 2.03) * 0.29 + noise(x * 4.1, y * 4.1) * 0.14;
}

/** Surface texture in [-1, 1] for each field pattern, from latitude/longitude on the sphere. */
const PATTERNS = {
  pita: (lat, lon, n) => Math.sin(lat * 15 + n(lon * 1.6 + 40, lat * 5.5) * 4.2) * 0.8 + (n(lon * 9, lat * 26) - 0.5) * 0.6,
  arus: (lat, lon, n) => Math.sin(lat * 9 + Math.sin(lon * 3 + lat * 4) * 1.6 + n(lon * 2, lat * 3) * 3) * 0.9,
  kisi: (lat, lon, n) => {
    const g = Math.max(Math.abs(Math.sin(lat * 10)), Math.abs(Math.sin(lon * 6)));
    return (smooth(0.9, 0.99, g) - 0.4) * 1.1 + (n(lon * 6, lat * 12) - 0.5) * 0.4;
  },
  perisai: (lat, lon, n) => {
    const cell = n(lon * 3.2 + 9, lat * 6.4) * 6;
    return (Math.abs((cell % 1) - 0.5) * 2 - 0.5) * 1.2;
  },
  pusaran: (lat, lon, n) => Math.sin(lon * 2 + lat * 10 + n(lon * 1.2, lat * 2.4) * 5) * 0.85,
  awan: (lat, lon, n) => (n(lon * 2.2 + 3, lat * 4.4) - 0.5) * 2.2 + Math.sin(lat * 6) * 0.2,
  logam: (lat, lon, n) => Math.sin(lat * 38 + n(lon * 0.8, lat * 2) * 2) * 0.45 + (n(lon * 1.4, lat * 2.8) - 0.5) * 1.1,
  segi: (lat, lon, n) => {
    const facet = Math.floor((lon + Math.PI) * 2.2) + Math.floor((lat + 1.6) * 3.1) * 7;
    return (mulberry32(facet + 3)() - 0.5) * 1.4 + (n(lon * 7, lat * 14) - 0.5) * 0.3;
  },
};

/* ------------------------------------------------------------------ sprites */
function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function norm(x, y, z) { const l = Math.hypot(x, y, z) || 1; return [x / l, y / l, z / l]; }

/**
 * Shade one planet into an offscreen canvas: diameter `px` device pixels plus a halo margin.
 * Returns {canvas, pad} where pad = halo margin in device pixels.
 */
export function paintPlanet(doc, { palette, pattern, theme, px, seed, glow = true }) {
  const P = planetPalette(palette, theme);
  const r = px / 2;
  const halo = glow ? Math.max(4, Math.round(px * 0.16)) : 2;
  const size = Math.ceil(px + halo * 2);
  const canvas = doc.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) return { canvas, pad: halo };
  const image = ctx.createImageData(size, size);
  const data = image.data;
  const noise = makeNoise(seed);
  const texture = PATTERNS[pattern] || PATTERNS.pita;
  const L = norm(-0.6, -0.5, 0.62);
  const L2 = Math.hypot(L[0], L[1]);
  const tilt = ((seed % 40) - 20) / 100;
  const pole = norm(0.22 + tilt, -0.92, 0.3);
  const e1 = norm(...cross(pole, [1, 0, 0]));
  const e2 = cross(pole, e1);
  const c = size / 2;
  let dither = (seed * 2654435761) >>> 0;
  for (let row = 0, i = 0; row < size; row++) {
    const dy = row + 0.5 - c;
    for (let col = 0; col < size; col++, i += 4) {
      const dx = col + 0.5 - c;
      const dist = Math.sqrt(dx * dx + dy * dy);
      const d = dist - r;
      if (d > halo) continue;
      const facing = clamp(0.3 + 0.7 * ((dx * L[0] + dy * L[1]) / (dist * L2 || 1)), 0, 1);
      const dh = Math.max(d, 0);
      const ha = glow ? P.haloA * facing * (0.6 * Math.exp(-dh / (halo * 0.12)) + 0.4 * Math.exp(-dh / (halo * 0.45))) * (1 - smooth(halo * 0.7, halo, dh)) : 0;
      const cover = clamp(0.5 - d, 0, 1);
      let R = P.halo[0], G = P.halo[1], B = P.halo[2], A = ha;
      if (cover > 0) {
        const nx = dx / r, ny = dy / r;
        const nz = Math.sqrt(Math.max(0, 1 - nx * nx - ny * ny));
        const lam = nx * L[0] + ny * L[1] + nz * L[2];
        const shade = smooth(-0.3, 0.95, lam);
        const lat = Math.asin(clamp(nx * pole[0] + ny * pole[1] + nz * pole[2], -1, 1));
        const lon = Math.atan2(nx * e2[0] + ny * e2[1] + nz * e2[2], nx * e1[0] + ny * e1[1] + nz * e1[2]);
        const tex = texture(lat, lon, noise);
        let pr = mix(P.deep[0], P.body[0], shade), pg = mix(P.deep[1], P.body[1], shade), pb = mix(P.deep[2], P.body[2], shade);
        const lit = shade * shade * shade;
        pr = mix(pr, P.lit[0], lit * 0.82); pg = mix(pg, P.lit[1], lit * 0.82); pb = mix(pb, P.lit[2], lit * 0.82);
        const t = clamp(P.texture * (0.35 + 0.65 * shade) * tex, -0.6, 0.6);
        pr = mix(pr, P.band[0], t); pg = mix(pg, P.band[1], t); pb = mix(pb, P.band[2], t);
        const fres = clamp(Math.pow(1 - nz, 3.2) * P.rimGain * (0.25 + 0.75 * facing), 0, 1);
        const rm = clamp(0.5 + nx * 0.9, 0, 1);
        pr += (mix(P.rim[0], P.rim2[0], rm) - pr) * fres;
        pg += (mix(P.rim[1], P.rim2[1], rm) - pg) * fres;
        pb += (mix(P.rim[2], P.rim2[2], rm) - pb) * fres;
        if (P.line) {
          const ln = Math.exp(-(d * d) / 1.4) * 0.75;
          pr = mix(pr, P.line[0], ln); pg = mix(pg, P.line[1], ln); pb = mix(pb, P.line[2], ln);
        }
        const outA = cover + ha * (1 - cover);
        R = (pr * cover + P.halo[0] * ha * (1 - cover)) / outA;
        G = (pg * cover + P.halo[1] * ha * (1 - cover)) / outA;
        B = (pb * cover + P.halo[2] * ha * (1 - cover)) / outA;
        A = outA;
      }
      if (A <= 0.003) continue;
      dither = (dither * 1664525 + 1013904223) >>> 0;
      const nz2 = (dither / 4294967296 - 0.5) * 2;
      data[i] = R + nz2; data[i + 1] = G + nz2; data[i + 2] = B + nz2; data[i + 3] = A * 255;
    }
  }
  ctx.putImageData(image, 0, 0);
  return { canvas, pad: halo };
}

/* ------------------------------------------------------------------ renderer */
const SPRITE_BUCKETS = [96, 176, 320, 480];

/** Returns null when the browser cannot provide a 2D context. */
/** Most device pixels the canvas may hold (≈ a 1280 × 640 stage at 2×). */
export const MAX_PIXELS = 3.3e6;

export function createRenderer(canvas, { doc = document, win = window } = {}) {
  const ctx = canvas.getContext("2d", { alpha: false });
  if (!ctx) return null;              // no 2D canvas: the caller keeps the server-rendered index
  const sprites = new Map();          // key → {canvas, pad}
  let sky = null;                     // cached background {canvas, key}
  let cssW = 0, cssH = 0, dpr = 1;
  let stale = false;                  // a stretched sprite was drawn; repaint sharp when still
  let theme = "malam";
  let lite = false;

  function resize(w, h, { maxDpr = 2 } = {}) {
    cssW = Math.max(1, Math.round(w));
    cssH = Math.max(1, Math.round(h));
    // Pixel budget: a large stage on a 2× screen would mean ~6 M pixels per frame. Above the budget
    // the ratio drops (never below 1), keeping frame cost bounded on big monitors.
    const budget = Math.sqrt(MAX_PIXELS / (cssW * cssH));
    dpr = Math.max(1, Math.min(win.devicePixelRatio || 1, lite ? 1 : maxDpr, budget));
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    sky = null;
  }

  function setTheme(next) {
    if (next !== theme) { theme = next; sky = null; }
  }
  function setLite(value) {
    if (value !== lite) { lite = value; sky = null; sprites.clear(); }
  }

  /** Sprite for a planet drawn at `diameter` CSS px; bucketed so zooming reuses a few sizes. */
  function sprite(field, diameter, moving = false) {
    const want = diameter * dpr;
    const px = SPRITE_BUCKETS.find((b) => b >= want) || SPRITE_BUCKETS[SPRITE_BUCKETS.length - 1];
    const base = `${field.id}|${field.visual.palette}|${field.visual.pattern}|${theme}|`;
    const key = `${base}${px}|${lite ? 1 : 0}`;
    let entry = sprites.get(key);
    if (!entry && moving) {
      // Shading a large sprite takes tens of milliseconds; mid-tween, stretch the largest cached
      // size of this planet instead and paint the sharp one once the camera has stopped.
      let fallback = null;
      for (const b of SPRITE_BUCKETS) fallback = sprites.get(`${base}${b}|${lite ? 1 : 0}`) || fallback;
      if (fallback) { stale = true; return fallback; }
    }
    if (!entry) {
      entry = paintPlanet(doc, { palette: field.visual.palette, pattern: field.visual.pattern, theme, px,
                                 seed: hashString(field.id) % 9973, glow: !lite });
      entry.px = px;
      sprites.set(key, entry);
    }
    return entry;
  }

  function paintSky() {
    const key = `${cssW}x${cssH}@${dpr}|${theme}|${lite}`;
    if (sky && sky.key === key) return sky.canvas;
    const c = doc.createElement("canvas");
    c.width = canvas.width;
    c.height = canvas.height;
    const g = c.getContext("2d");
    const w = c.width, h = c.height;
    const rnd = mulberry32(20231207);
    if (theme === "terang") {
      g.fillStyle = rgba(PAPER);
      g.fillRect(0, 0, w, h);
      const vignette = g.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.2, w / 2, h / 2, Math.max(w, h) * 0.75);
      vignette.addColorStop(0, "rgba(255,253,248,0.7)");
      vignette.addColorStop(1, "rgba(226,216,198,0.38)");
      g.fillStyle = vignette;
      g.fillRect(0, 0, w, h);
      const count = Math.round((w * h) / (dpr * dpr) / 5200);
      for (let i = 0; i < count; i++) {
        const x = rnd() * w, y = rnd() * h, s = (0.4 + rnd() * 0.9) * dpr;
        g.fillStyle = `rgba(48, 36, 116, ${0.12 + rnd() * 0.22})`;
        g.fillRect(x, y, s, s);
      }
    } else {
      const base = g.createLinearGradient(0, 0, 0, h);
      base.addColorStop(0, "#07081a");
      base.addColorStop(1, "#04050c");
      g.fillStyle = base;
      g.fillRect(0, 0, w, h);
      if (!lite) {
        for (const [px, py, rad, col, a] of [[0.25, 0.3, 0.55, [90, 70, 200], 0.16], [0.78, 0.7, 0.5, [40, 120, 170], 0.12], [0.6, 0.18, 0.35, [150, 70, 160], 0.07]]) {
          const neb = g.createRadialGradient(w * px, h * py, 0, w * px, h * py, Math.max(w, h) * rad);
          neb.addColorStop(0, rgba(col, a));
          neb.addColorStop(1, rgba(col, 0));
          g.fillStyle = neb;
          g.fillRect(0, 0, w, h);
        }
      }
      const count = Math.round((w * h) / (dpr * dpr) / (lite ? 2600 : 1500));
      const tints = [[255, 255, 255], [222, 214, 255], [186, 228, 255], [255, 240, 222]];
      for (let i = 0; i < count; i++) {
        const x = rnd() * w, y = rnd() * h;
        const big = rnd() < 0.04;
        const s = (big ? 1.4 : 0.5 + rnd() * 0.7) * dpr;
        g.fillStyle = rgba(tints[Math.floor(rnd() * tints.length)], big ? 0.9 : 0.25 + rnd() * 0.55);
        g.beginPath();
        g.arc(x, y, s / 2 + 0.2, 0, TAU);
        g.fill();
      }
    }
    sky = { key, canvas: c };
    return c;
  }

  /* ---------------------------------------------------------- frame */
  /**
   * scene: {
   *   cam, view, fields: [{id, visual, pos:{x,y,z}, r, count, dim, hover, home}],
   *   shared: [[aId, bId, n]], system: {fieldId, centre, tilt, orbits, moons:[{code, role, x,y,z, status, dim, hover, selected, up, down}]},
   *   edges: [[fromCode, toCode, kind]], accent: [r,g,b] (active field colour), focusAmount: 0..1
   * }
   * Returns hit items in screen space ({id, x, y, r, depth}) for picking and DOM label sync.
   */
  function draw(scene) {
    const { cam, view } = scene;
    stale = false;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(paintSky(), 0, 0);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const ink = theme === "terang";
    const hits = [];

    // Galactic graticule: projected guide rings around the origin (layout aid, not data).
    ctx.lineWidth = 1;
    for (const radius of [6, 12, 18, 24]) {
      const pts = orbitPoints(radius, 0, 120).map((p) => project(cam, p, view));
      ctx.strokeStyle = ink ? "rgba(86, 64, 174, 0.11)" : "rgba(199, 184, 255, 0.06)";
      strokePath(pts);
    }
    if (!ink && !lite) {
      const core = project(cam, { x: 0, y: 0, z: 0 }, view);
      if (core.visible) {
        const rad = 7 * core.s;
        const glow = ctx.createRadialGradient(core.x, core.y, 0, core.x, core.y, rad);
        glow.addColorStop(0, "rgba(199, 184, 255, 0.16)");
        glow.addColorStop(1, "rgba(199, 184, 255, 0)");
        ctx.fillStyle = glow;
        ctx.fillRect(core.x - rad, core.y - rad, rad * 2, rad * 2);
      }
    }

    // Shared-course filaments between planets (how many curated courses two fields have in common).
    const centres = new Map(scene.fields.map((f) => [f.id, project(cam, f.pos, view)]));
    if (scene.showShared) {
      for (const [a, b, n] of scene.shared) {
        const pa = centres.get(a), pb = centres.get(b);
        if (!pa?.visible || !pb?.visible) continue;
        ctx.strokeStyle = ink ? `rgba(86, 64, 174, ${0.06 + Math.min(n, 8) * 0.03})` : `rgba(199, 184, 255, ${0.04 + Math.min(n, 8) * 0.025})`;
        ctx.lineWidth = 0.6 + Math.min(n, 8) * 0.18;
        ctx.setLineDash([2, 5]);
        ctx.beginPath();
        ctx.moveTo(pa.x, pa.y);
        ctx.lineTo(pb.x, pb.y);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }

    // Bodies: planets + the active system's moons, painted far → near together.
    const bodies = [];
    for (const field of scene.fields) {
      const p = centres.get(field.id);
      if (!p.visible) continue;
      bodies.push({ kind: "planet", field, p, depth: p.depth });
    }
    const sys = scene.system;
    const colours = roleColours(theme, scene.accent || [199, 184, 255]);
    if (sys) {
      for (const moon of sys.moons) {
        const world = { x: sys.centre.x + moon.x, y: sys.centre.y + moon.y, z: sys.centre.z + moon.z };
        const p = project(cam, world, view);
        if (!p.visible) continue;
        moon.screen = p;
        bodies.push({ kind: "moon", moon, p, depth: p.depth });
      }
    }
    const order = paintOrder(bodies);
    const systemCentre = sys ? project(cam, sys.centre, view) : null;

    // Orbits of the active system, back halves first (behind the planet).
    if (sys && systemCentre?.visible) drawOrbits(sys, systemCentre, colours, "back", cam, view);

    for (const body of order) {
      if (body.kind === "planet") {
        const { field, p } = body;
        if (sys && systemCentre && body.field.id === sys.fieldId) {
          // The edges of the focused chain sit on the orbit plane, between back moons and the planet.
          drawEdges(scene, colours, "back");
        }
        const dia = Math.max(2, field.r * 2 * p.s);
        const alpha = field.alpha ?? 1;
        if (alpha < 0.02) continue;
        if (alpha > 0.5) drawRing(field, p, cam, view, "back");
        const spr = sprite(field, dia, scene.moving);
        const scale = dia / spr.px;
        ctx.globalAlpha = alpha;
        ctx.drawImage(spr.canvas, p.x - (spr.px / 2 + spr.pad) * scale, p.y - (spr.px / 2 + spr.pad) * scale,
                      spr.canvas.width * scale, spr.canvas.height * scale);
        ctx.globalAlpha = 1;
        if (alpha > 0.5) drawRing(field, p, cam, view, "front");
        if (field.hover || field.selected) {
          ctx.strokeStyle = ink ? "rgba(79, 58, 168, 0.9)" : "rgba(143, 224, 250, 0.85)";
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.arc(p.x, p.y, dia / 2 + 6, 0, TAU);
          ctx.stroke();
        }
        if (!field.home && !field.dim && scene.overview) drawMiniMoons(field, p, dia, ink);
        if (!field.dim) hits.push({ id: `@${field.id}`, x: p.x, y: p.y, r: Math.max(dia / 2, 14), depth: p.depth, dia });
      } else {
        drawMoon(body.moon, body.p, colours, ink);
        hits.push({ id: body.moon.code, x: body.p.x, y: body.p.y, r: Math.max(body.moon.radiusPx, 12), depth: body.p.depth, dia: body.moon.radiusPx * 2 });
      }
    }
    if (sys && systemCentre?.visible) {
      drawOrbits(sys, systemCentre, colours, "front", cam, view);
      drawEdges(scene, colours, "front");
    }
    return hits;
  }

  function strokePath(pts) {
    ctx.beginPath();
    let started = false;
    for (const p of pts) {
      if (!p.visible) { started = false; continue; }
      if (!started) { ctx.moveTo(p.x, p.y); started = true; } else ctx.lineTo(p.x, p.y);
    }
    ctx.stroke();
  }

  /** Field rings (decorative identity from the catalogue: 0–3 rings), split around the planet. */
  function drawRing(field, p, cam, view, half) {
    const rings = field.visual.rings || 0;
    if (!rings || p.s * field.r < 6) return;
    const tilt = ((field.visual.tilt || 0) * Math.PI) / 180 + 0.35;
    const ink = theme === "terang";
    for (let k = 0; k < rings; k++) {
      const radius = field.r * (1.45 + k * 0.22);
      const pts = orbitPoints(radius, tilt, 72).map((q) => project(cam, { x: field.pos.x + q.x, y: field.pos.y + q.y, z: field.pos.z + q.z }, view));
      ctx.strokeStyle = ink ? `rgba(40, 30, 90, ${field.dim ? 0.18 : 0.42 - k * 0.1})` : `rgba(230, 222, 255, ${field.dim ? 0.12 : 0.36 - k * 0.08})`;
      ctx.lineWidth = Math.max(0.6, p.s * field.r * 0.05 * (1 - k * 0.25));
      ctx.beginPath();
      let started = false;
      for (const q of pts) {
        const behind = q.depth > p.depth;
        if (!q.visible || behind !== (half === "back")) { started = false; continue; }
        if (!started) { ctx.moveTo(q.x, q.y); started = true; } else ctx.lineTo(q.x, q.y);
      }
      ctx.stroke();
    }
  }

  function drawMiniMoons(field, p, dia, ink) {
    if (dia < 18) return;
    const n = Math.min(field.count || 0, 18);
    const rnd = mulberry32(hashString(field.id));
    ctx.fillStyle = ink ? "rgba(40, 30, 90, 0.5)" : "rgba(230, 222, 255, 0.55)";
    for (let i = 0; i < n; i++) {
      const a = rnd() * TAU;
      const rr = dia * (0.78 + rnd() * 0.5);
      ctx.beginPath();
      ctx.arc(p.x + Math.cos(a) * rr, p.y + Math.sin(a) * rr * 0.42, 1.1, 0, TAU);
      ctx.fill();
    }
  }

  function drawOrbits(sys, centre, colours, half, cam, view) {
    const ink = theme === "terang";
    for (const orbit of sys.orbits) {
      const pts = orbitPoints(orbit.r, sys.tilt, 140).map((q) => project(cam, { x: sys.centre.x + q.x, y: sys.centre.y + q.y, z: sys.centre.z + q.z }, view));
      const role = orbit.role === "luar" ? "pilihan" : orbit.role;
      const col = colours[role];
      ctx.strokeStyle = rgba(col, ink ? 0.42 : 0.3);
      ctx.lineWidth = role === "inti" ? 1.4 : 1;
      ctx.setLineDash(role === "prasyarat" ? [3, 5] : role === "pilihan" ? [1, 4] : []);
      ctx.beginPath();
      let started = false;
      for (const q of pts) {
        const behind = q.depth > centre.depth;
        if (!q.visible || behind !== (half === "back")) { started = false; continue; }
        if (!started) { ctx.moveTo(q.x, q.y); started = true; } else ctx.lineTo(q.x, q.y);
      }
      ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  /** Satellites: size by role, SHAPE by role (fill, ring, double ring, dashed, hollow). */
  function drawMoon(moon, p, colours, ink) {
    const col = colours[moon.role];
    const base = { inti: 7.5, sasaran: 7, fondasi: 6, pilihan: 5.2, prasyarat: 5 }[moon.role] || 5;
    const scale = clamp(p.s / 22, 0.55, 1.6);
    const r = base * scale;
    moon.radiusPx = r;
    const alpha = (moon.dim ? 0.28 : 1) * (moon.fade ?? 1);
    if (alpha < 0.02) return;
    ctx.globalAlpha = alpha;
    if (!lite && !ink && (moon.selected || moon.hover || moon.role === "inti" || moon.role === "sasaran")) {
      const glow = ctx.createRadialGradient(p.x, p.y, r * 0.5, p.x, p.y, r * 3.2);
      glow.addColorStop(0, rgba(col, moon.selected ? 0.45 : 0.22));
      glow.addColorStop(1, rgba(col, 0));
      ctx.fillStyle = glow;
      ctx.fillRect(p.x - r * 3.2, p.y - r * 3.2, r * 6.4, r * 6.4);
    }
    const filled = moon.role === "inti" || moon.role === "fondasi" || moon.role === "sasaran";
    if (filled) {
      // A tiny lit sphere: Lambert-ish radial gradient offset toward the light.
      const g = ctx.createRadialGradient(p.x - r * 0.35, p.y - r * 0.35, r * 0.1, p.x, p.y, r);
      g.addColorStop(0, ink ? rgba(mixRGB(col, WHITE, 0.55)) : rgba(mixRGB(col, WHITE, 0.6)));
      g.addColorStop(1, ink ? rgba(col) : rgba(mixRGB(col, [10, 10, 30], 0.35)));
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, TAU);
      ctx.fill();
      if (ink) { ctx.strokeStyle = rgba(mixRGB(col, [20, 18, 48], 0.4), 0.9); ctx.lineWidth = 1; ctx.stroke(); }
      if (moon.role === "fondasi") {
        // Foundation: a flat inner core mark (square) so it differs from core courses without colour.
        ctx.fillStyle = ink ? "rgba(255,255,255,0.85)" : "rgba(10,10,30,0.55)";
        const k = r * 0.42;
        ctx.fillRect(p.x - k / 2, p.y - k / 2, k, k);
      }
      if (moon.role === "sasaran") {
        ctx.strokeStyle = rgba(col, 0.95);
        ctx.lineWidth = 1.3;
        ctx.beginPath();
        ctx.arc(p.x, p.y, r + 3.2, 0, TAU);
        ctx.stroke();
      }
    } else {
      ctx.fillStyle = ink ? "rgba(246,244,250,0.95)" : "rgba(8,9,18,0.85)";
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, TAU);
      ctx.fill();
      ctx.strokeStyle = rgba(col, 0.95);
      ctx.lineWidth = 1.4;
      ctx.setLineDash(moon.role === "pilihan" ? [2.2, 2.2] : []);
      ctx.stroke();
      ctx.setLineDash([]);
      if (moon.role === "prasyarat") {
        ctx.fillStyle = rgba(col, 0.9);
        ctx.beginPath();
        ctx.arc(p.x, p.y, Math.max(1, r * 0.28), 0, TAU);
        ctx.fill();
      }
    }
    if (moon.status === "passed") {
      // Passed: a small bright tick arc, readable next to the DOM label's status icon.
      ctx.strokeStyle = ink ? "rgba(22,112,76,0.95)" : "rgba(125,219,182,0.95)";
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(p.x, p.y, r + (moon.role === "sasaran" ? 6 : 3), -Math.PI * 0.85, Math.PI * 0.15);
      ctx.stroke();
    }
    if (moon.selected || moon.hover) {
      ctx.strokeStyle = ink ? "rgba(79, 58, 168, 0.95)" : "rgba(143, 224, 250, 0.95)";
      ctx.lineWidth = moon.selected ? 2 : 1.4;
      ctx.beginPath();
      ctx.arc(p.x, p.y, r + (moon.role === "sasaran" ? 8 : 5.5), 0, TAU);
      ctx.stroke();
    }
    if (moon.up || moon.down) {
      ctx.fillStyle = moon.up ? (ink ? "rgb(160,91,0)" : "rgb(242,183,102)") : (ink ? "rgb(12,122,115)" : "rgb(95,211,201)");
      ctx.beginPath();
      ctx.arc(p.x + r * 0.9, p.y - r * 0.9, 2.2, 0, TAU);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  /** Real prerequisite edges between visible moons (only for a focused course or revealed chain). */
  function drawEdges(scene, colours, half) {
    const sys = scene.system;
    if (!sys || !scene.edges?.length) return;
    const ink = theme === "terang";
    const byCode = new Map(sys.moons.map((m) => [m.code, m]));
    const centre = project(scene.cam, sys.centre, scene.view);
    for (const [from, to, kind] of scene.edges) {
      const a = byCode.get(from)?.screen, b = byCode.get(to)?.screen;
      if (!a || !b) continue;
      const behind = (a.depth + b.depth) / 2 > centre.depth;
      if (behind !== (half === "back")) continue;
      // Bow the curve away from the planet; a chord that would cross the disc is routed around it.
      // Quadratic Bézier midpoint = (M + Q) / 2, so Q = 2·(C + n·D) − M puts the curve's middle at
      // distance D from the planet centre C along the chord normal n.
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      const dx = b.x - a.x, dy = b.y - a.y;
      const len = Math.hypot(dx, dy) || 1;
      const t = clamp(((centre.x - a.x) * dx + (centre.y - a.y) * dy) / (len * len), 0, 1);
      const cx = a.x + dx * t, cy = a.y + dy * t;
      const gap = Math.hypot(cx - centre.x, cy - centre.y);
      const planetR = (sys.planetR || 1) * centre.s;
      let qx, qy;
      if (gap < planetR * 1.3) {
        let nx = -dy / len, ny = dx / len;
        if ((mx - centre.x) * nx + (my - centre.y) * ny < 0) { nx = -nx; ny = -ny; }
        const D = planetR * 1.45;
        qx = 2 * (centre.x + nx * D) - mx;
        qy = 2 * (centre.y + ny * D) - my;
      } else {
        const ox = mx - centre.x, oy = my - centre.y;
        const ol = Math.hypot(ox, oy) || 1;
        const bend = Math.min(60, len * 0.25);
        qx = mx + (ox / ol) * bend;
        qy = my + (oy / ol) * bend;
      }
      // Same semantics as the Roadmap: amber = prerequisite (upstream), teal = what it opens (downstream).
      const col = kind === "down" ? (ink ? [12, 122, 115] : [95, 211, 201]) : (ink ? [160, 91, 0] : [242, 183, 102]);
      ctx.strokeStyle = rgba(col, 0.85);
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.quadraticCurveTo(qx, qy, b.x, b.y);
      ctx.stroke();
      // Arrow head at the dependent course (prerequisite → dependent).
      const ang = Math.atan2(b.y - qy, b.x - qx);
      const rb = (byCode.get(to).radiusPx || 6) + 3;
      const hx = b.x - Math.cos(ang) * rb, hy = b.y - Math.sin(ang) * rb;
      ctx.fillStyle = rgba(col, 0.95);
      ctx.beginPath();
      ctx.moveTo(hx, hy);
      ctx.lineTo(hx - Math.cos(ang - 0.45) * 7, hy - Math.sin(ang - 0.45) * 7);
      ctx.lineTo(hx - Math.cos(ang + 0.45) * 7, hy - Math.sin(ang + 0.45) * 7);
      ctx.closePath();
      ctx.fill();
    }
  }

  return {
    resize, setTheme, setLite, draw,
    get theme() { return theme; },
    get dpr() { return dpr; },
    get stale() { return stale; },
    get spriteCount() { return sprites.size; },
    dispose() { sprites.clear(); sky = null; },
  };
}
