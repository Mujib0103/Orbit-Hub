/**
 * Orbit Career Galaxy — pure geometry (no DOM, no canvas). Imported by the renderer, the
 * orchestrator and the Node tests (tests/js/galaxy_math.mjs).
 *
 * Projection ("2.5D"): a real perspective projection of 3D points, drawn with Canvas 2D.
 * World: Y is up; the galactic plane is XZ. The camera orbits a target point.
 *
 *   d  = p − target                                  (world → target-relative)
 *   x1 = d.x·cos(yaw) − d.z·sin(yaw)                  (yaw: rotation about the Y axis)
 *   z1 = d.x·sin(yaw) + d.z·cos(yaw)
 *   y2 = d.y·cos(pitch) + z1·sin(pitch)              (pitch: tilt about the camera X axis;
 *   z2 = −d.y·sin(pitch) + z1·cos(pitch)              pitch > 0 looks down onto the plane)
 *   depth = z2 + dist                                 (camera sits `dist` in front of the target)
 *   s  = focal / depth                                (pinhole scale)
 *   screen = (cx + x1·s, cy − y2·s)
 *
 * Larger depth = farther away. Painter's algorithm: draw far → near; hit-test near → far.
 * Nothing here decides academic meaning: positions are layout only, never similarity.
 */

export const TAU = Math.PI * 2;
export const NEAR = 0.6;

export const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

/** Deterministic PRNG (same family as the landing cosmos) so layouts and stars never jump. */
export function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** FNV-1a: stable seed from a string id. */
export function hashString(text) {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

/* ------------------------------------------------------------------ camera */
export function makeCamera(o = {}) {
  return { tx: 0, ty: 0, tz: 0, yaw: 0, pitch: 0.5, dist: 30, ...o };
}

/** Viewport: size in CSS pixels; focal length scales with the shorter side. */
export function makeView(w, h, { offsetX = 0, offsetY = 0 } = {}) {
  return { w, h, cx: w / 2 + offsetX, cy: h / 2 + offsetY, focal: Math.min(w, h) * 1.1 };
}

export function project(cam, p, view) {
  const dx = p.x - cam.tx, dy = p.y - cam.ty, dz = p.z - cam.tz;
  const cyw = Math.cos(cam.yaw), syw = Math.sin(cam.yaw);
  const x1 = dx * cyw - dz * syw;
  const z1 = dx * syw + dz * cyw;
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
  const y2 = dy * cp + z1 * sp;
  const z2 = -dy * sp + z1 * cp;
  const depth = z2 + cam.dist;
  if (depth < NEAR) return { x: 0, y: 0, depth, s: 0, visible: false };
  const s = view.focal / depth;
  return { x: view.cx + x1 * s, y: view.cy - y2 * s, depth, s, visible: true };
}

/** Shortest signed angle from a to b, so a yaw tween never spins the long way round. */
export function angleDelta(a, b) {
  let d = (b - a) % TAU;
  if (d > Math.PI) d -= TAU;
  if (d < -Math.PI) d += TAU;
  return d;
}

export function lerpCamera(from, to, t) {
  const k = clamp(t, 0, 1);
  return {
    tx: lerp(from.tx, to.tx, k), ty: lerp(from.ty, to.ty, k), tz: lerp(from.tz, to.tz, k),
    yaw: from.yaw + angleDelta(from.yaw, to.yaw) * k,
    pitch: lerp(from.pitch, to.pitch, k),
    // Distance eases in log space: a 60 → 9 approach feels like constant speed, not a sudden lurch.
    dist: Math.exp(lerp(Math.log(from.dist), Math.log(to.dist), k)),
  };
}

/** Distance at which a sphere of `radius` around the target fills `fill` of the shorter side. */
export function fitDistance(radius, view, fill = 0.8) {
  const half = (Math.min(view.w, view.h) / 2) * fill;
  return Math.max(radius * 1.2, (radius * view.focal) / Math.max(1, half));
}

/* ------------------------------------------------------------------ layouts */
function rotateX(p, angle) {
  const c = Math.cos(angle), s = Math.sin(angle);
  return { x: p.x, y: p.y * c - p.z * s, z: p.y * s + p.z * c };
}

export function planetRadius(count) {
  return 0.78 + 0.11 * Math.sqrt(Math.max(1, count));
}

/**
 * Galaxy overview: fields on a gently wound two-armed spiral in the XZ plane, deterministic
 * per id list. Returns [{id, x, y, z, r}] with a guaranteed minimum centre spacing.
 */
export function overviewLayout(fields, { spread = 8.4, minGap = 6.6 } = {}) {
  const n = fields.length;
  const out = [];
  fields.forEach((field, i) => {
    const rnd = mulberry32(hashString(field.id));
    const arm = i % 2;
    const step = Math.floor(i / 2);
    const turns = n <= 2 ? 0.5 : (step + 0.6) / Math.ceil(n / 2);
    const angle = arm * Math.PI + turns * TAU * 0.62 + (rnd() - 0.5) * 0.18;
    const radius = spread * (0.45 + turns * 1.05);
    out.push({ id: field.id, x: Math.cos(angle) * radius, y: (rnd() - 0.5) * 1.4, z: Math.sin(angle) * radius,
               r: planetRadius(field.count || 1) });
  });
  // Relax: push apart any pair closer than minGap (few passes; n is small).
  for (let pass = 0; pass < 24; pass++) {
    let moved = false;
    for (let i = 0; i < out.length; i++) {
      for (let j = i + 1; j < out.length; j++) {
        const a = out[i], b = out[j];
        const dx = b.x - a.x, dz = b.z - a.z;
        const d = Math.hypot(dx, dz) || 0.001;
        const need = minGap + (a.r + b.r) * 0.5;
        if (d < need) {
          const push = (need - d) / 2;
          const ux = dx / d, uz = dz / d;
          a.x -= ux * push; a.z -= uz * push;
          b.x += ux * push; b.z += uz * push;
          moved = true;
        }
      }
    }
    if (!moved) break;
  }
  return out;
}

export function minSpacing(points) {
  let best = Infinity;
  for (let i = 0; i < points.length; i++) {
    for (let j = i + 1; j < points.length; j++) {
      best = Math.min(best, Math.hypot(points[i].x - points[j].x, points[i].y - points[j].y, points[i].z - points[j].z));
    }
  }
  return best;
}

/** Orbit radius (in planet radii) per role; inner = what the field stands on, outer = what it opens. */
export const ORBITS = { prasyarat: 1.85, fondasi: 2.55, inti: 3.3, sasaran: 4.15, pilihan: 4.15 };
export const ORBIT_ORDER = ["prasyarat", "fondasi", "inti", "sasaran", "pilihan"];

/**
 * Solar system of one field. `groups` = {role: [codes]}; sasaran and pilihan share the outer orbit
 * (targets first). Satellites are spread evenly per orbit with a per-field phase. Returns
 * {orbits: [{role, r}], moons: [{code, role, angle, r, x, y, z}]} relative to the planet centre.
 */
export function systemLayout(fieldId, groups, { radius = 1, tilt = 0 } = {}) {
  const rnd = mulberry32(hashString(`sys:${fieldId}`));
  const tiltRad = (tilt * Math.PI) / 180;
  const orbits = [];
  const moons = [];
  const rings = [["prasyarat"], ["fondasi"], ["inti"], ["sasaran", "pilihan"]];
  rings.forEach((roles, ringIndex) => {
    const codes = roles.flatMap((role) => (groups[role] || []).map((code) => ({ code, role })));
    if (!codes.length) return;
    const r = ORBITS[roles[0]] * radius;
    orbits.push({ role: roles.length > 1 ? "luar" : roles[0], r });
    const phase = rnd() * TAU + ringIndex * 0.9;
    codes.forEach((item, k) => {
      const angle = phase + (k / codes.length) * TAU;
      const p = rotateX({ x: Math.cos(angle) * r, y: 0, z: Math.sin(angle) * r }, tiltRad);
      moons.push({ code: item.code, role: item.role, angle, r, ...p });
    });
  });
  return { orbits, moons, tilt: tiltRad };
}

/** Points of a tilted orbit circle (relative to its centre), for drawing as a projected ellipse. */
export function orbitPoints(r, tiltRad, segments = 96) {
  const pts = [];
  for (let i = 0; i <= segments; i++) {
    const a = (i / segments) * TAU;
    pts.push(rotateX({ x: Math.cos(a) * r, y: 0, z: Math.sin(a) * r }, tiltRad));
  }
  return pts;
}

/* ------------------------------------------------------------------ picking */
/**
 * Front-most hit. `items`: [{id, x, y, r, depth}] in screen space. A point inside several discs
 * picks the nearest one (smallest depth); `slack` widens small targets for touch.
 */
export function pick(items, x, y, slack = 0) {
  let best = null;
  for (const item of items) {
    const reach = item.r + slack;
    const dx = x - item.x, dy = y - item.y;
    if (dx * dx + dy * dy > reach * reach) continue;
    if (!best || item.depth < best.depth) best = item;
  }
  return best ? best.id : null;
}

/** Sort for painting: far first. Stable for equal depths (keeps DOM and canvas order identical). */
export function paintOrder(items) {
  return items.map((item, i) => [item, i]).sort((a, b) => b[0].depth - a[0].depth || a[1] - b[1]).map(([item]) => item);
}

/* ------------------------------------------------------------------ labels */
function overlaps(a, b, pad) {
  return a.x < b.x + b.w + pad && b.x < a.x + a.w + pad && a.y < b.y + b.h + pad && b.y < a.y + a.h + pad;
}

/**
 * Greedy label placement. `boxes`: [{id, ax, ay, w, h, priority, side?}] — anchor point and label
 * size. Tries right, left, below, above the anchor; a label that cannot be placed without overlap
 * (or outside `bounds`) is hidden (it stays reachable by keyboard and screen readers).
 * Returns Map id → {x, y, visible}.
 */
export function placeLabels(boxes, bounds, { gap = 10, pad = 3, blockers = [] } = {}) {
  const placed = [...blockers];
  const out = new Map();
  const order = [...boxes].sort((a, b) => b.priority - a.priority || a.id.localeCompare(b.id));
  for (const box of order) {
    const preferLeft = box.side === "left";
    const options = [
      { x: box.ax + gap, y: box.ay - box.h / 2 },
      { x: box.ax - gap - box.w, y: box.ay - box.h / 2 },
      { x: box.ax - box.w / 2, y: box.ay + gap },
      { x: box.ax - box.w / 2, y: box.ay - gap - box.h },
    ];
    if (preferLeft) [options[0], options[1]] = [options[1], options[0]];
    let chosen = null;
    for (const option of options) {
      const rect = { x: option.x, y: option.y, w: box.w, h: box.h };
      const inside = rect.x >= bounds.x && rect.y >= bounds.y && rect.x + rect.w <= bounds.x + bounds.w &&
        rect.y + rect.h <= bounds.y + bounds.h;
      if (!inside) continue;
      if (placed.some((other) => overlaps(rect, other, pad))) continue;
      chosen = rect;
      break;
    }
    if (chosen || box.force) {
      const rect = chosen || { x: options[0].x, y: options[0].y, w: box.w, h: box.h };
      placed.push(rect);
      out.set(box.id, { x: rect.x, y: rect.y, visible: true });
    } else {
      out.set(box.id, { x: options[0].x, y: options[0].y, visible: false });
    }
  }
  return out;
}
