/**
 * Career Galaxy geometry tests (Node, no dependencies): projection, camera tweening, layouts,
 * hit-testing, paint order and label placement. Expected values are derived by hand in comments.
 *
 * Usage: node tests/js/galaxy_math.mjs   → prints "OK <n> checks" or exits non-zero.
 */
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const M = await import(pathToFileURL(path.join(here, "..", "..", "static", "js", "roadmap", "galaxy-math.js")).href);

let checks = 0;
const errors = [];
function ok(cond, label) {
  checks += 1;
  if (!cond) errors.push(label);
}
const near = (a, b, eps = 1e-6) => Math.abs(a - b) <= eps;

/* projection --------------------------------------------------------------- */
const view = M.makeView(800, 600);                    // focal = 600 * 1.1 = 660, centre (400, 300)
ok(view.focal === 660 && view.cx === 400 && view.cy === 300, "makeView focal/centre");
const flat = M.makeCamera({ yaw: 0, pitch: 0, dist: 10 });
let p = M.project(flat, { x: 0, y: 0, z: 0 }, view);
ok(p.visible && near(p.x, 400) && near(p.y, 300) && near(p.depth, 10) && near(p.s, 66), "target projects to centre, s = f/dist");
p = M.project(flat, { x: 1, y: 0, z: 0 }, view);
ok(near(p.x, 466) && near(p.y, 300), "+x is to the right (400 + 1*66)");
p = M.project(flat, { x: 0, y: 1, z: 0 }, view);
ok(near(p.y, 234), "+y is up on screen (300 - 66)");
p = M.project(flat, { x: 0, y: 0, z: 10 }, view);
ok(near(p.depth, 20) && near(p.s, 33), "+z is farther away: depth 20, s halves");
p = M.project(flat, { x: 0, y: 0, z: -9.6 }, view);
ok(!p.visible, "points behind the near plane are not visible");
// Looking down (pitch 90°): +z (far side of the plane) maps to screen-up, depth stays dist.
const top = M.makeCamera({ yaw: 0, pitch: Math.PI / 2, dist: 10 });
p = M.project(top, { x: 0, y: 0, z: 1 }, view);
ok(near(p.y, 234, 1e-9) && near(p.depth, 10, 1e-9), "pitch 90°: far side of the plane is up");
p = M.project(top, { x: 0, y: 1, z: 0 }, view);
ok(near(p.depth, 9, 1e-9), "pitch 90°: +y comes toward the camera");
// Yaw 90°: world +x rotates into depth (x1 = 0, z1 = 1).
const side = M.makeCamera({ yaw: Math.PI / 2, pitch: 0, dist: 10 });
p = M.project(side, { x: 1, y: 0, z: 0 }, view);
ok(near(p.x, 400, 1e-9) && near(p.depth, 11, 1e-9), "yaw 90°: +x turns away from the camera");
// Target offset: projecting the target itself always lands in the centre.
const moved = M.makeCamera({ tx: 5, ty: -2, tz: 3, yaw: 1.1, pitch: 0.7, dist: 12 });
p = M.project(moved, { x: 5, y: -2, z: 3 }, view);
ok(near(p.x, 400) && near(p.y, 300) && near(p.depth, 12), "target-relative projection");
const offset = M.makeView(800, 600, { offsetY: -100 });
ok(near(M.project(flat, { x: 0, y: 0, z: 0 }, offset).y, 200), "view offset shifts the centre (bottom sheet)");

/* easing and camera tweening ------------------------------------------------- */
ok(M.easeInOutCubic(0) === 0 && M.easeInOutCubic(1) === 1 && near(M.easeInOutCubic(0.5), 0.5), "easeInOutCubic endpoints");
ok(near(M.angleDelta(0.1, 2 * Math.PI - 0.1), -0.2), "angleDelta takes the short way round");
ok(near(M.angleDelta(3, -3), 2 * Math.PI - 6), "angleDelta across ±π");
const a = M.makeCamera({ tx: 0, yaw: 0.1, pitch: 0.2, dist: 60 });
const b = M.makeCamera({ tx: 10, yaw: 2 * Math.PI - 0.1, pitch: 0.6, dist: 15 });
let c = M.lerpCamera(a, b, 0);
ok(near(c.tx, 0) && near(c.dist, 60) && near(c.yaw, 0.1), "lerpCamera t=0");
c = M.lerpCamera(a, b, 1);
ok(near(c.tx, 10) && near(c.dist, 15) && near(c.yaw, -0.1), "lerpCamera t=1 (yaw via short path)");
c = M.lerpCamera(a, b, 0.5);
ok(near(c.dist, 30) && near(c.yaw, 0) && near(c.pitch, 0.4), "distance interpolates in log space (geometric mean 30)");
ok(near(M.lerpCamera(a, b, 7).tx, 10), "lerpCamera clamps t");

/* fitDistance: the fitted sphere's projected radius = half of the shorter side × fill */
const fit = M.fitDistance(5, view, 0.8);
ok(near((5 * view.focal) / fit, 300 * 0.8), "fitDistance fills the requested fraction");
ok(M.fitDistance(5, M.makeView(10, 10), 0.8) >= 6, "fitDistance never closer than 1.2 radii");

/* layouts ----------------------------------------------------------------- */
const fields = ["ai", "sains-data", "rekayasa-pl", "keamanan", "game", "cloud", "robotika-iot", "algoritma"]
  .map((id, i) => ({ id, count: 8 + i }));
const L1 = M.overviewLayout(fields);
const L2 = M.overviewLayout(fields);
ok(JSON.stringify(L1) === JSON.stringify(L2), "overview layout is deterministic");
ok(L1.length === 8 && new Set(L1.map((f) => f.id)).size === 8, "one position per field");
ok(M.minSpacing(L1) >= 6.6, `overview keeps minimum spacing (got ${M.minSpacing(L1).toFixed(2)})`);
ok(L1.every((f) => near(f.r, M.planetRadius(fields.find((x) => x.id === f.id).count))), "planet radius from course count");
ok(M.minSpacing([{ x: 0, y: 0, z: 0 }, { x: 3, y: 4, z: 0 }]) === 5, "minSpacing is Euclidean");

const groups = { prasyarat: ["P1", "P2"], fondasi: ["F1"], inti: ["I1", "I2", "I3"], sasaran: ["S1"], pilihan: ["O1", "O2"] };
const sys = M.systemLayout("ai", groups, { radius: 1.2, tilt: 20 });
ok(sys.moons.length === 9, "every course gets one satellite");
ok(sys.orbits.map((o) => o.role).join() === "prasyarat,fondasi,inti,luar", "orbits inner → outer");
ok(sys.orbits.every((o, i, all) => i === 0 || o.r > all[i - 1].r), "orbit radii strictly increase");
for (const moon of sys.moons) {
  ok(near(Math.hypot(moon.x, moon.y, moon.z), moon.r, 1e-9), `satellite ${moon.code} lies on its orbit`);
}
ok(sys.moons.filter((m) => m.role === "sasaran" || m.role === "pilihan").every((m) => near(m.r, M.ORBITS.sasaran * 1.2)), "targets share the outer orbit with electives");
const inti = sys.moons.filter((m) => m.role === "inti").map((m) => m.angle).sort((x, y) => x - y);
ok(near(inti[1] - inti[0], (2 * Math.PI) / 3) && near(inti[2] - inti[1], (2 * Math.PI) / 3), "satellites evenly spaced per orbit");
ok(M.systemLayout("x", {}, {}).moons.length === 0, "empty field: no satellites, no crash");
const pts = M.orbitPoints(2, 0.3, 16);
ok(pts.length === 17 && pts.every((q) => near(Math.hypot(q.x, q.y, q.z), 2)), "orbitPoints lie on the circle");

/* picking + paint order ------------------------------------------------------- */
const items = [
  { id: "far", x: 100, y: 100, r: 20, depth: 30 },
  { id: "near", x: 110, y: 100, r: 10, depth: 10 },
  { id: "other", x: 300, y: 300, r: 8, depth: 5 },
];
ok(M.pick(items, 112, 100) === "near", "overlap picks the nearest (smallest depth)");
ok(M.pick(items, 85, 100) === "far", "only the far disc contains the point");
ok(M.pick(items, 200, 200) === null, "empty space picks nothing");
ok(M.pick(items, 312, 300) === null && M.pick(items, 312, 300, 6) === "other", "slack widens touch targets");
ok(M.paintOrder(items).map((i) => i.id).join() === "far,near,other", "paint far → near");
ok(M.paintOrder([{ id: "a", depth: 1 }, { id: "b", depth: 1 }]).map((i) => i.id).join() === "a,b", "paint order stable for ties");

/* labels ------------------------------------------------------------------- */
const bounds = { x: 0, y: 0, w: 400, h: 300 };
const boxes = [];
for (let i = 0; i < 30; i++) boxes.push({ id: `L${i}`, ax: 200 + (i % 5) * 4, ay: 150 + Math.floor(i / 5) * 4, w: 90, h: 18, priority: i });
boxes.push({ id: "SEL", ax: 200, ay: 150, w: 90, h: 18, priority: 100, force: true });
const placed = M.placeLabels(boxes, bounds);
const visible = boxes.filter((bx) => placed.get(bx.id).visible).map((bx) => ({ ...placed.get(bx.id), w: bx.w, h: bx.h }));
let overlap = false;
for (let i = 0; i < visible.length; i++) {
  for (let j = i + 1; j < visible.length; j++) {
    const u = visible[i], v = visible[j];
    if (u.x < v.x + v.w && v.x < u.x + u.w && u.y < v.y + v.h && v.y < u.y + u.h) overlap = true;
  }
}
ok(!overlap, "visible labels never overlap");
ok(placed.get("SEL").visible, "the selected label is always shown");
ok(visible.length < boxes.length && visible.length >= 2, "crowded labels are hidden, not stacked (2 fit around one cluster)");
ok(visible.every((r) => r.x >= 0 && r.y >= 0 && r.x + r.w <= 400 && r.y + r.h <= 300), "labels stay inside the stage");
const blocked = M.placeLabels([{ id: "x", ax: 50, ay: 50, w: 40, h: 10, priority: 1 }], bounds, { blockers: [{ x: 0, y: 0, w: 400, h: 300 }] });
ok(!blocked.get("x").visible, "blockers (planet discs/names) hide labels under them");
ok(M.placeLabels([{ id: "l", ax: 390, ay: 100, w: 60, h: 12, priority: 1, side: "right" }], bounds).get("l").x < 390, "falls back to the left at the right edge");

/* deterministic helpers -------------------------------------------------- */
ok(M.hashString("ai") === M.hashString("ai") && M.hashString("ai") !== M.hashString("ia"), "hashString stable and order-sensitive");
const r1 = M.mulberry32(7), r2 = M.mulberry32(7);
ok(r1() === r2() && r1() >= 0 && r1() < 1, "mulberry32 deterministic in [0, 1)");

if (errors.length) {
  console.error(`FAILED ${errors.length}/${checks}:\n- ${errors.join("\n- ")}`);
  process.exit(1);
}
console.log(`OK ${checks} checks`);
