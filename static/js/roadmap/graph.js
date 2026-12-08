/**
 * Orbit Hub — Roadmap graph view (ES module). Presentation only.
 *
 * Python decides WHAT is related (relations, distances, layout cells, focus
 * columns). This file decides HOW it looks: pixel geometry, edge routing,
 * highlight attributes, semantic zoom, minimap and keyboard movement.
 *
 * Routing (overview). Nodes sit on a grid, so the gaps between columns
 * (channels) and between rows (lanes) never contain a node.
 *   - Mandatory → mandatory: cubic Bézier curves with horizontal tangents that
 *     cross each channel; an edge that skips columns passes each intermediate
 *     column through a "gate" (an empty cell or a lane) on a straight line, so
 *     it never runs through an unrelated course.
 *   - Into the elective band: each source course owns one trunk (down its
 *     channel, along its own bus track, down the target column's channel), so
 *     edges from the same course are bundled instead of drawn side by side.
 * Every edge is a real direct prerequisite from the dataset. Nothing here adds,
 * removes or infers relations.
 */
export const G = Object.freeze({ W: 184, H: 64, GAP_X: 76, GAP_Y: 26, PAD: 56, HEAD: 74, FOCUS_GAP_X: 124, FOCUS_PITCH_Y: 100 });
const PITCH_X = G.W + G.GAP_X;
const PITCH_Y = G.H + G.GAP_Y;
const SVG = "http://www.w3.org/2000/svg";
/** Camera scale thresholds for semantic zoom. Node boxes never change size. */
export const ZOOM_LEVELS = [[0.45, "far"], [0.8, "compact"], [1.35, "normal"], [Infinity, "detail"]];
export const zoomLevel = (k) => ZOOM_LEVELS.find(([limit]) => k < limit)[1];

const f = (n) => Math.round(n * 10) / 10;

/** Orthogonal polyline with rounded corners (quadratic joins). */
function rounded(points, radius = 16) {
  const pts = points.filter((p, i) => i === 0 || p[0] !== points[i - 1][0] || p[1] !== points[i - 1][1]);
  let d = `M${f(pts[0][0])},${f(pts[0][1])}`;
  for (let i = 1; i < pts.length - 1; i += 1) {
    const [px, py] = pts[i - 1];
    const [cx, cy] = pts[i];
    const [nx, ny] = pts[i + 1];
    const l1 = Math.hypot(cx - px, cy - py);
    const l2 = Math.hypot(nx - cx, ny - cy);
    if (!l1 || !l2) continue;
    const r = Math.min(radius, l1 / 2, l2 / 2);
    const ax = cx - ((cx - px) / l1) * r;
    const ay = cy - ((cy - py) / l1) * r;
    const bx = cx + ((nx - cx) / l2) * r;
    const by = cy + ((ny - cy) / l2) * r;
    d += ` L${f(ax)},${f(ay)} Q${f(cx)},${f(cy)} ${f(bx)},${f(by)}`;
  }
  const last = pts[pts.length - 1];
  return `${d} L${f(last[0])},${f(last[1])}`;
}

/** Smooth path through [x, y] waypoints: curves across channels, straight runs through gates. */
function curved(points) {
  let d = `M${f(points[0][0])},${f(points[0][1])}`;
  for (let i = 1; i < points.length; i += 1) {
    const [x0, y0] = points[i - 1];
    const [x1, y1] = points[i];
    if (y0 === y1 || points[i].straight) { d += ` L${f(x1)},${f(y1)}`; continue; }
    const dx = (x1 - x0) * 0.5;
    d += ` C${f(x0 + dx)},${f(y0)} ${f(x1 - dx)},${f(y1)} ${f(x1)},${f(y1)}`;
  }
  return d;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export class GraphView {
  constructor({ data, world, nodesEl, guidesEl, edgeSvg, minimap, ruler, onSelect, onHover }) {
    this.data = data;
    this.world = world;
    this.nodesEl = nodesEl;
    this.guidesEl = guidesEl;
    this.edgeSvg = edgeSvg;
    this.baseLayer = edgeSvg.querySelector("[data-rm-edge-layer]");
    this.hotLayer = edgeSvg.querySelector("[data-rm-edge-hot]");
    this.minimap = minimap;
    this.ruler = ruler;
    this.onSelect = onSelect;
    this.onHover = onHover;
    this.courses = new Map(data.courses.map((c) => [c.code, c]));
    this.nodes = new Map();
    this.edgePaths = [];
    this.mode = "overview";
    this.focusCode = null;
    this.out = new Set();
    this.zoom = null;
    this.computeOverview();
    this.buildGuides();
    this.buildNodes();
    this.buildMinimap();
    this.place(this.overview, false);
    this.drawEdges();
  }

  /* ---------------------------------------------------------- geometry */
  colLeft(col) { return G.PAD + col * PITCH_X; }
  rowTop(band, row) { return (band === "core" ? this.coreTop : this.electiveTop) + row * PITCH_Y; }

  computeOverview() {
    const L = this.data.layout;
    const cols = Math.max(L.columns.length, L.elective_cols, 1);
    this.coreTop = G.PAD + G.HEAD;
    this.coreBottom = this.coreTop + L.core_rows * PITCH_Y - G.GAP_Y;
    // Bus tracks between the bands: one per course that has an elective successor.
    const N = L.nodes;
    this.busSources = [...new Set(this.data.edges.filter(([s, t]) => N[t].band === "elective" && N[s].band === "core").map(([s]) => s))]
      .sort((a, b) => N[a].col - N[b].col || N[a].row - N[b].row);
    this.busStep = 5;
    this.bandHeadY = this.coreBottom + 40;
    this.busTop = this.bandHeadY + 64;
    const electiveRows = L.elective_rows || 0;
    this.electiveTop = this.busTop + Math.max(0, this.busSources.length - 1) * this.busStep + 40;
    this.worldW = G.PAD * 2 + cols * PITCH_X - G.GAP_X;
    this.worldH = (electiveRows ? this.electiveTop + electiveRows * PITCH_Y - G.GAP_Y : this.coreBottom) + G.PAD;
    this.cells = new Map();
    this.overview = new Map();
    for (const [code, n] of Object.entries(N)) {
      this.overview.set(code, { x: this.colLeft(n.col), y: this.rowTop(n.band, n.row) });
      this.cells.set(`${n.band}:${n.col}:${n.row}`, code);
    }
    for (const header of L.clusters) {
      for (let c = header.col; c < header.col + header.span; c += 1) this.cells.set(`elective:${c}:${header.row}`, "#header");
    }
    this.world.style.width = `${this.worldW}px`;
    this.world.style.height = `${this.worldH}px`;
    this.edgeSvg.setAttribute("width", this.worldW);
    this.edgeSvg.setAttribute("height", this.worldH);
    this.edgeSvg.setAttribute("viewBox", `0 0 ${this.worldW} ${this.worldH}`);
  }

  computeFocus(code) {
    const focus = this.data.focus[code];
    const entries = Object.entries(focus);
    const tallest = Math.max(...entries.map(([, v]) => v[2]));
    const mid = this.coreTop + ((tallest - 1) * G.FOCUS_PITCH_Y) / 2;
    const pitch = G.W + G.FOCUS_GAP_X;
    const result = new Map();
    for (const [other, [col, row, height]] of entries) {
      result.set(other, { x: G.PAD + col * pitch, y: mid + (row - (height - 1) / 2) * G.FOCUS_PITCH_Y });
    }
    return result;
  }

  bounds(codes, positions = this.positions) {
    let x0 = Infinity; let y0 = Infinity; let x1 = -Infinity; let y1 = -Infinity;
    for (const code of codes) {
      const p = positions.get(code);
      if (!p) continue;
      x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y);
      x1 = Math.max(x1, p.x + G.W); y1 = Math.max(y1, p.y + G.H);
    }
    if (!Number.isFinite(x0)) return null;
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
  }

  worldBounds() {
    return this.mode === "focus" ? this.bounds(this.positions.keys()) : { x: 0, y: 0, w: this.worldW, h: this.worldH };
  }

  /**
   * Named camera frames (world rectangles), overview only.
   * mandatory = semester columns with their headings; electives = elective band;
   * sem-N = one semester column; all = whole map.
   */
  frame(name) {
    const L = this.data.layout;
    const coreW = Math.max(1, L.columns.length) * PITCH_X - G.GAP_X;
    if (name === "mandatory") return { x: G.PAD - 12, y: G.PAD - 8, w: coreW + 24, h: this.coreBottom - G.PAD + 20 };
    if (name === "electives" && L.elective_cols) {
      return { x: G.PAD - 12, y: this.bandHeadY - 8, w: L.elective_cols * PITCH_X - G.GAP_X + 24, h: this.worldH - G.PAD - this.bandHeadY + 16 };
    }
    const sem = /^sem-(\d+)$/.exec(name || "");
    if (sem) {
      const col = L.columns.findIndex((label) => label === `Semester ${sem[1]}`);
      if (col >= 0) {
        // Include the neighbouring channels so incoming and outgoing curves are visible.
        return { x: this.colLeft(col) - G.GAP_X * 0.9, y: G.PAD - 8, w: G.W + G.GAP_X * 1.8, h: this.coreBottom - G.PAD + 20 };
      }
    }
    return { x: 0, y: 0, w: this.worldW, h: this.worldH };
  }

  /* ---------------------------------------------------------- DOM */
  buildGuides() {
    const L = this.data.layout;
    const frag = document.createDocumentFragment();
    const sems = new Map();
    for (const c of this.data.courses) {
      if (!c.elective && c.semester) {
        const s = sems.get(c.semester) || { n: 0, sks: 0 };
        s.n += 1; s.sks += c.credits || 0;
        sems.set(c.semester, s);
      }
    }
    L.columns.forEach((label, col) => {
      const head = el("p", "rm-colhead");
      head.style.transform = `translate(${this.colLeft(col)}px, ${G.PAD}px)`;
      const match = /^(.*?)\s*(\d+)$/.exec(label);
      const name = el("span", "rm-colhead__name");
      if (match) name.append(match[1], el("b", "", match[2])); else name.append(label);
      head.append(name);
      const info = match && sems.get(Number(match[2]));
      if (info) head.append(el("span", "rm-colhead__meta", `${info.n} mk · ${info.sks} SKS`));
      frag.append(head);
    });
    this.bandHead = null;
    if (L.elective_cols) {
      const rule = el("div", "rm-bandrule");
      rule.style.transform = `translate(${G.PAD}px, ${this.bandHeadY + 16}px)`;
      rule.style.width = `${L.elective_cols * PITCH_X - G.GAP_X}px`;
      frag.append(rule);
      // The band title sits above the edge layer with a solid backing, so the
      // few edges that pass under it are interrupted cleanly instead of crossing text.
      const title = el("p", "rm-bandhead");
      title.style.transform = `translate(${G.PAD}px, ${this.bandHeadY}px)`;
      title.append(el("strong", "", "Mata kuliah pilihan"), el("span", "", "Tidak terikat semester · dikelompokkan per klaster sumber"));
      this.bandHead = title;
      for (const h of L.clusters) {
        const label = el("p", "rm-cluster");
        label.style.transform = `translate(${this.colLeft(h.col)}px, ${this.rowTop("elective", h.row)}px)`;
        label.style.width = `${h.span * PITCH_X - G.GAP_X}px`;
        label.style.height = `${G.H}px`;
        label.append(el("span", "rm-cluster__name", h.label), el("span", "rm-cluster__count", `${h.count}`));
        frag.append(label);
      }
    }
    this.guidesEl.replaceChildren(frag);
    if (this.bandHead) this.nodesEl.before(this.bandHead);
    this.ruler.replaceChildren(...L.columns.map((label) => el("span", "", label)));
  }

  buildNodes() {
    const L = this.data.layout.nodes;
    const order = [...this.courses.values()].sort((a, b) => {
      const na = L[a.code]; const nb = L[b.code];
      return (na.band > nb.band) - (na.band < nb.band) || na.col - nb.col || na.row - nb.row;
    });
    const frag = document.createDocumentFragment();
    for (const c of order) {
      const button = el("button", "rm-node");
      button.type = "button";
      button.tabIndex = -1;
      button.dataset.code = c.code;
      if (c.elective) button.dataset.elective = "";
      const row = el("span", "rm-node__row");
      const status = document.createElementNS(SVG, "svg");
      status.setAttribute("class", "rm-node__status");
      status.setAttribute("aria-hidden", "true");
      const use = document.createElementNS(SVG, "use");
      status.append(use);
      row.append(status, el("span", "rm-node__code", c.code));
      if (c.extra) row.append(el("span", "rm-node__extra", "+syarat"));
      // Simulation tag: the hypothetical condition, written out (not colour alone). Empty outside Simulasi.
      const tag = el("span", "rm-node__sim");
      row.append(tag, el("span", "rm-node__sks", c.credits == null ? "? SKS" : `${c.credits} SKS`));
      const name = el("span", "rm-node__name", c.name);
      const meta = el("span", "rm-node__meta");
      button.append(row, name, meta);
      button.addEventListener("click", () => this.onSelect(c.code, { source: "graph" }));
      button.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") this.onHover(c.code); });
      button.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") this.onHover(null); });
      button.addEventListener("focus", () => this.onFocusNode?.(c.code));
      this.nodes.set(c.code, { el: button, use, meta, name, tag, label: "" });
      frag.append(button);
    }
    this.nodesEl.replaceChildren(frag);
    this.order = order.map((c) => c.code);
    this.setRoving(this.order[0]);
  }

  setRoving(code) {
    if (this.roving && this.nodes.get(this.roving)) this.nodes.get(this.roving).el.tabIndex = -1;
    this.roving = code;
    const n = this.nodes.get(code);
    if (n) n.el.tabIndex = 0;
  }

  /** Semantic zoom level changed: names may now be clamped, so expose the full name as a tooltip only then. */
  setZoom(level) {
    if (level === this.zoom) return;
    this.zoom = level;
    requestAnimationFrame(() => {
      for (const [code, n] of this.nodes) {
        const clipped = n.name.scrollHeight > n.name.clientHeight + 1;
        if (clipped) n.el.title = this.courses.get(code).name; else n.el.removeAttribute("title");
      }
    });
  }

  updateNodeText(statuses, evaluations, labels, evaluationLabels, relations) {
    for (const [code, n] of this.nodes) {
      const c = this.courses.get(code);
      const status = statuses[code] || "unknown";
      n.el.dataset.status = status;
      n.use.setAttribute("href", `#rm-st-${status}`);
      const rel = relations[code];
      const up = Object.values(rel.up).filter((d) => d === 1).length;
      const down = Object.values(rel.down).filter((d) => d === 1).length;
      n.meta.textContent = `${labels[status]} · ${up} prasyarat · ${down} lanjutan`;
      const where = c.elective ? `pilihan${c.cluster ? `, ${c.cluster}` : ""}` : `semester ${c.semester}`;
      n.label = `${c.name}, ${c.code}, ${c.credits ?? "?"} SKS, ${where}. Status: ${labels[status]}. ${evaluationLabels[evaluations[code]] || ""}.`;
      this.applyLabel(n);
    }
  }

  place(positions, animate) {
    this.positions = positions;
    this.nodesEl.classList.toggle("is-moving", Boolean(animate));
    for (const [code, n] of this.nodes) {
      const p = positions.get(code) || this.overview.get(code);
      n.el.style.transform = `translate(${p.x}px, ${p.y}px)`;
      n.el.classList.toggle("is-hidden", !positions.has(code));
    }
    clearTimeout(this.moveTimer);
    if (animate) this.moveTimer = setTimeout(() => this.nodesEl.classList.remove("is-moving"), 480);
    this.positionMinimapNodes();
  }

  /* ---------------------------------------------------------- edges */
  /** Candidate gates for crossing column `col` of the core band: empty cells first, then lanes. */
  gates(col) {
    const rows = this.data.layout.core_rows;
    const list = [];
    for (let r = 0; r < rows; r += 1) {
      if (!this.cells.has(`core:${col}:${r}`)) list.push({ y: this.coreTop + r * PITCH_Y + G.H / 2, cell: true, key: `c${col}:${r}` });
    }
    for (let r = 0; r <= rows; r += 1) list.push({ y: this.coreTop + r * PITCH_Y - G.GAP_Y / 2, cell: false, key: `l${col}:${r}` });
    return list;
  }

  /** First pass for a mandatory edge: which gate it uses in each skipped column. */
  planCore(s, t) {
    const L = this.data.layout.nodes;
    const a = L[s]; const b = L[t];
    const sy = this.overview.get(s).y + G.H / 2;
    const ty = this.overview.get(t).y + G.H / 2;
    const plan = [];
    let prev = sy;
    for (let col = a.col + 1; col < b.col; col += 1) {
      const share = (col - a.col) / (b.col - a.col);
      const ideal = sy + (ty - sy) * share;
      let best = null; let score = Infinity;
      for (const gate of this.gates(col)) {
        const cost = Math.abs(gate.y - ideal) + Math.abs(gate.y - prev) * 0.5 + (gate.cell ? 0 : 14);
        if (cost < score) { score = cost; best = gate; }
      }
      plan.push({ col, gate: best });
      prev = best.y;
    }
    return { s, t, sy, ty, plan };
  }

  route(s, t, ctx) {
    const L = this.data.layout.nodes;
    const a = L[s]; const b = L[t];
    const S = this.overview.get(s); const T = this.overview.get(t);
    const sx = S.x + G.W; const sy = S.y + G.H / 2;
    const tx = T.x; const ty = T.y + G.H / 2;
    if (a.band === "core" && b.band === "core" && b.col > a.col) {
      const planned = ctx.core.get(`${s}>${t}`);
      const points = [[sx, sy]];
      for (const { col, gate } of planned.plan) {
        const y = gate.y + (ctx.offsets.get(`${gate.key}|${s}>${t}`) || 0);
        points.push([this.colLeft(col) - 2, y], Object.assign([this.colLeft(col) + G.W + 2, y], { straight: true }));
      }
      points.push([tx, ty]);
      return curved(points);
    }
    if (a.band === "core" && b.band === "elective") {
      const trunkX = this.colLeft(a.col) + G.W + G.GAP_X / 2 + (ctx.trunk.get(s) || 0);
      const busY = this.busTop + ctx.bus.get(s) * this.busStep;
      const dropX = this.colLeft(b.col) - G.GAP_X / 2 + (ctx.drop.get(b.col) || 0);
      return rounded([[sx, sy], [trunkX, sy], [trunkX, busY], [dropX, busY], [dropX, ty], [tx, ty]], 22);
    }
    // Unusual shapes (elective sources, same or earlier column): orthogonal detour
    // through the space between the bands, still never through a course.
    const laneY = a.band === "core" && b.band === "core" ? this.coreBottom + 22 : this.electiveTop - 22;
    const outX = sx + G.GAP_X / 2;
    const inX = tx - G.GAP_X / 2;
    return rounded([[sx, sy], [outX, sy], [outX, laneY], [inX, laneY], [inX, ty], [tx, ty]], 18);
  }

  drawEdges() {
    const L = this.data.layout.nodes;
    const edges = this.data.edges;
    // Pass 1: gate choice for mandatory edges, then spread edges sharing a gate.
    const core = new Map();
    const usage = new Map();
    for (const [s, t] of edges) {
      if (L[s].band !== "core" || L[t].band !== "core" || L[t].col <= L[s].col) continue;
      const planned = this.planCore(s, t);
      core.set(`${s}>${t}`, planned);
      for (const { gate } of planned.plan) {
        if (!usage.has(gate.key)) usage.set(gate.key, { gate, edges: [] });
        usage.get(gate.key).edges.push(planned);
      }
    }
    const offsets = new Map();
    for (const { gate, edges: through } of usage.values()) {
      // Order by where the edge comes from and goes to, so neighbours do not cross inside the gate.
      through.sort((p, q) => (p.sy + p.ty) - (q.sy + q.ty) || p.s.localeCompare(q.s) || p.t.localeCompare(q.t));
      const step = gate.cell ? 7 : Math.min(5, (G.GAP_Y - 10) / Math.max(1, through.length - 1));
      through.forEach((p, i) => offsets.set(`${gate.key}|${p.s}>${p.t}`, (i - (through.length - 1) / 2) * step));
    }
    // Trunks: courses in the same column that feed electives get separate channel tracks.
    const trunk = new Map();
    const byCol = new Map();
    for (const code of this.busSources) {
      const col = L[code].col;
      if (!byCol.has(col)) byCol.set(col, []);
      byCol.get(col).push(code);
    }
    for (const list of byCol.values()) list.forEach((code, i) => trunk.set(code, (i - (list.length - 1) / 2) * 6));
    const bus = new Map(this.busSources.map((code, i) => [code, i]));
    const drop = new Map();
    const ctx = { core, offsets, trunk, bus, drop };

    this.routes = new Map();
    const frag = document.createDocumentFragment();
    const outPorts = new Set();
    const inPorts = new Set();
    this.edgePaths = edges.map(([s, t]) => {
      const d = this.route(s, t, ctx);
      this.routes.set(`${s}>${t}`, d);
      const path = document.createElementNS(SVG, "path");
      path.setAttribute("d", d);
      path.setAttribute("class", "rm-edge rm-edge--base");
      frag.append(path);
      outPorts.add(s);
      inPorts.add(t);
      return { s, t, path };
    });
    // Sockets where edges attach: half hidden under the node, so the join reads as a connection.
    this.ports = new Map();
    const port = (code, side) => {
      const p = this.overview.get(code);
      const dot = document.createElementNS(SVG, "circle");
      dot.setAttribute("class", "rm-port");
      dot.setAttribute("cx", side === "out" ? p.x + G.W : p.x);
      dot.setAttribute("cy", p.y + G.H / 2);
      dot.setAttribute("r", 3.6);
      frag.append(dot);
      this.ports.set(`${side}:${code}`, dot);
    };
    outPorts.forEach((code) => port(code, "out"));
    inPorts.forEach((code) => port(code, "in"));
    this.baseLayer.replaceChildren(frag);
  }

  focusPath(s, t) {
    const S = this.positions.get(s); const T = this.positions.get(t);
    const sx = S.x + G.W; const sy = S.y + G.H / 2;
    const tx = T.x; const ty = T.y + G.H / 2;
    const dx = Math.max(40, (tx - sx) / 2);
    return `M${f(sx)},${f(sy)} C${f(sx + dx)},${f(sy)} ${f(tx - dx)},${f(ty)} ${f(tx)},${f(ty)}`;
  }

  /* ---------------------------------------------------------- highlight */
  /**
   * selected: the course whose relations are drawn (the hovered one during a hover preview)
   * anchor:   the course that stays selected underneath a hover preview
   * Only presentation: which attributes go where.
   */
  highlight({ selected, anchor = selected, relations, mode, path, hoverOnly = false }) {
    const rel = new Map();
    const hot = [];
    const keepUp = mode !== "down";
    const keepDown = mode !== "up";
    const directOnly = mode === "direct";
    if (path && path.length) {
      path.forEach((code) => rel.set(code, "path"));
      for (let i = 0; i < path.length - 1; i += 1) hot.push([path[i], path[i + 1], "path", true]);
    } else if (selected) {
      const r = relations[selected];
      const centre = hoverOnly ? "hov" : "sel";
      rel.set(selected, centre);
      if (keepUp) for (const [code, d] of Object.entries(r.up)) if (!directOnly || d === 1) rel.set(code, d === 1 ? "up1" : "upn");
      if (keepDown) for (const [code, d] of Object.entries(r.down)) if (!directOnly || d === 1) rel.set(code, d === 1 ? "down1" : "downn");
      for (const { s, t } of this.edgePaths) {
        const rs = rel.get(s); const rt = rel.get(t);
        if (!rs || !rt) continue;
        if (keepUp && (rs === "up1" || rs === "upn") && (rt === centre || rt === "up1" || rt === "upn")) hot.push([s, t, "up", t === selected]);
        else if (keepDown && (rs === centre || rs === "down1" || rs === "downn") && (rt === "down1" || rt === "downn")) hot.push([s, t, "down", s === selected]);
      }
    }
    this.lastRel = rel;
    for (const [code, n] of this.nodes) {
      const value = rel.get(code);
      if (value && !(value === "sel" && code === anchor)) n.el.dataset.rel = value; else delete n.el.dataset.rel;
      n.el.setAttribute("aria-pressed", String(code === anchor && !path));
    }
    this.world.classList.toggle("has-sel", rel.size > 0 || Boolean(anchor));
    this.world.classList.toggle("is-hover", hoverOnly && rel.size > 0);
    this.hot = hot;
    this.drawHot();
    this.paintMinimap(anchor);
  }

  drawHot() {
    const frag = document.createDocumentFragment();
    const focus = this.mode === "focus";
    const visible = (s, t) => !focus || (this.positions.has(s) && this.positions.has(t));
    // Indirect first, direct on top.
    const sorted = [...(this.hot || [])].sort((a, b) => Number(a[3]) - Number(b[3]));
    for (const [s, t, kind, direct] of sorted) {
      if (!visible(s, t)) continue;
      const path = document.createElementNS(SVG, "path");
      path.setAttribute("d", focus ? this.focusPath(s, t) : this.routes.get(`${s}>${t}`));
      path.setAttribute("class", `rm-edge rm-edge--${kind}${direct ? " is-direct" : ""}`);
      if (direct) path.setAttribute("marker-end", `url(#rm-arrow-${kind})`);
      frag.append(path);
    }
    this.hotLayer.replaceChildren(frag);
    this.edgeSvg.classList.toggle("has-hot", sorted.length > 0 || this.world.classList.contains("has-sel"));
  }

  /* ---------------------------------------------------------- simulation layer */
  /**
   * Draw a simulation computed in Python (roadmap_simulation.py). Presentation only:
   *   sim.nodes  {code: {tone, rel, kind, inert, tag}}  tone = scenario | conflict | unmet | satisfied | related | kept
   *   sim.edges  [[s, t, "neg" | "pos", direct]]         a subset of the real dataset edges, never new ones
   *   sim.paths  {code: [...]}                            one representative path per reached course
   * Relationship attributes (data-rel) are cleared: the simulation replaces them while active.
   */
  showSimulation(sim, { selected = null, labels = {} } = {}) {
    const nodes = sim?.nodes || {};
    const rel = new Map();
    for (const [code, n] of this.nodes) {
      const info = nodes[code];
      delete n.el.dataset.rel;
      this.setSimAttributes(n, info);
      if (info) {
        n.simLabel = `${labels[info.tone] || info.tone}${info.tag ? ` (${info.tag})` : ""}`;
        rel.set(code, `sim-${info.tone}`);
      }
      this.applyLabel(n);
      n.el.setAttribute("aria-pressed", String(code === selected));
    }
    const hot = (sim?.edges || []).map(([s, t, tone, direct]) => [s, t, tone === "neg" ? "simneg" : "simpos", direct]);
    const path = selected && sim?.paths?.[selected];
    if (path) for (let i = 0; i < path.length - 1; i += 1) hot.push([path[i], path[i + 1], "path", true]);
    this.lastRel = rel;
    this.world.classList.add("is-sim");
    this.world.classList.remove("has-sel", "is-hover");
    this.world.classList.toggle("has-simresult", rel.size > 0);
    this.hot = hot;
    this.drawHot();
    this.edgeSvg.classList.toggle("has-hot", rel.size > 0 || Boolean(selected));
    this.paintMinimap(selected);
  }

  setSimAttributes(n, info) {
    const d = n.el.dataset;
    if (info) d.sim = info.tone; else delete d.sim;
    if (info?.kind) d.simkind = info.kind; else delete d.simkind;
    if (info?.rel) d.simrel = info.rel; else delete d.simrel;
    n.el.toggleAttribute("data-siminert", Boolean(info?.inert));
    n.tag.textContent = info?.tag || "";
    if (!info) n.simLabel = "";
  }

  /** Accessible name: base label plus whichever analytical layer is active (written out, not colour). */
  applyLabel(n) {
    const extra = n.simLabel ? ` Simulasi: ${n.simLabel}.` : n.anLabel ? ` Analisis: ${n.anLabel}.` : "";
    n.el.setAttribute("aria-label", `${n.label}${extra}`);
  }

  /* ---------------------------------------------------------- analysis layer */
  /**
   * Draw an analysis computed in Python (roadmap_analytics.py). Presentation only:
   *   an.levels  {code: 0..4}        heat level from explicit thresholds (absent = outside the scope)
   *   an.values  {code: "42"}        exact value, shown in the node badge and the accessible name
   *   an.ranks   {code: rank}        competition rank among non-zero values
   *   chain      [codes]             a chain to trace; consecutive pairs are real dataset edges
   * Relationship and simulation attributes are cleared while the layer is active.
   */
  showAnalysis(an, { selected = null, chain = null } = {}) {
    const levels = an?.levels || {};
    const values = an?.values || {};
    const ranks = an?.ranks || {};
    const steps = new Map((chain || []).map((code, i) => [code, i + 1]));
    const rel = new Map();
    for (const [code, n] of this.nodes) {
      const d = n.el.dataset;
      delete d.rel;
      this.setSimAttributes(n, null);
      const level = levels[code];
      if (level === undefined) { d.heat = "out"; delete d.heatval; }
      else {
        d.heat = String(level);
        if (level > 0) d.heatval = values[code]; else delete d.heatval;
        if (level > 0) rel.set(code, `heat-${level}`);
      }
      if (steps.has(code)) d.chainstep = String(steps.get(code)); else delete d.chainstep;
      const parts = [];
      if (level === undefined) parts.push("di luar cakupan analisis");
      else parts.push(`${an.label} ${values[code]} ${an.unit}${ranks[code] ? `, peringkat ${ranks[code]}` : ""}, tingkat ${level} dari 4`);
      if (steps.has(code)) parts.push(`langkah ${steps.get(code)} dari ${steps.size} dalam rantai`);
      n.anLabel = an ? parts.join(", ") : "";
      this.applyLabel(n);
      n.el.setAttribute("aria-pressed", String(code === selected));
    }
    const hot = [];
    for (let i = 0; i < (chain || []).length - 1; i += 1) {
      if (this.routes.has(`${chain[i]}>${chain[i + 1]}`)) hot.push([chain[i], chain[i + 1], "path", true]);
    }
    this.lastRel = rel;
    this.world.classList.add("is-an");
    this.world.classList.remove("has-sel", "is-hover", "is-sim", "has-simresult");
    this.world.classList.toggle("has-chain", steps.size > 0);
    this.hot = hot;
    this.drawHot();
    this.edgeSvg.classList.toggle("has-hot", hot.length > 0);
    this.paintMinimap(selected);
  }

  /** Leave the analysis layer; the caller redraws whatever comes next. */
  clearAnalysis() {
    if (!this.world.classList.contains("is-an")) return;
    for (const n of this.nodes.values()) {
      const d = n.el.dataset;
      delete d.heat; delete d.heatval; delete d.chainstep;
      n.anLabel = "";
      this.applyLabel(n);
    }
    this.world.classList.remove("is-an", "has-chain");
  }

  /** Leave the simulation layer; the caller redraws the normal relationship highlight. */
  clearSimulation() {
    if (!this.world.classList.contains("is-sim")) return;
    for (const n of this.nodes.values()) {
      this.setSimAttributes(n, null);
      this.applyLabel(n);
    }
    this.world.classList.remove("is-sim", "has-simresult");
  }

  setFiltered(outSet) {
    this.out = outSet;
    for (const [code, n] of this.nodes) n.el.classList.toggle("is-out", outSet.has(code));
    for (const { s, t, path } of this.edgePaths) path.classList.toggle("is-out", outSet.has(s) || outSet.has(t));
    this.paintMinimap();
  }

  /* ---------------------------------------------------------- focus mode */
  enterFocus(code) {
    this.mode = "focus";
    this.focusCode = code;
    this.world.classList.add("is-focus");
    this.place(this.computeFocus(code), true);
    this.hotLayer.replaceChildren();
    clearTimeout(this.edgeTimer);
    this.edgeTimer = setTimeout(() => this.drawHot(), window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 440);
  }

  exitFocus() {
    this.mode = "overview";
    this.focusCode = null;
    this.world.classList.remove("is-focus");
    this.place(this.overview, true);
    this.hotLayer.replaceChildren();
    clearTimeout(this.edgeTimer);
    this.edgeTimer = setTimeout(() => this.drawHot(), window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 440);
  }

  /* ---------------------------------------------------------- minimap */
  buildMinimap() {
    const svg = this.minimap;
    this.miniNodes = new Map();
    const frag = document.createDocumentFragment();
    for (const code of this.courses.keys()) {
      const r = document.createElementNS(SVG, "rect");
      r.setAttribute("width", G.W);
      r.setAttribute("height", G.H);
      r.setAttribute("rx", 12);
      this.miniNodes.set(code, r);
      frag.append(r);
    }
    this.miniView = document.createElementNS(SVG, "rect");
    this.miniView.setAttribute("class", "rm-minimap__view");
    this.miniView.setAttribute("rx", 16);
    frag.append(this.miniView);
    svg.replaceChildren(frag);
  }

  positionMinimapNodes() {
    if (!this.miniNodes) return;
    const b = this.worldBounds();
    const pad = 60;
    this.miniBox = { x: b.x - pad, y: b.y - pad, w: b.w + pad * 2, h: b.h + pad * 2 };
    this.minimap.setAttribute("viewBox", `${this.miniBox.x} ${this.miniBox.y} ${this.miniBox.w} ${this.miniBox.h}`);
    for (const [code, r] of this.miniNodes) {
      const p = this.positions.get(code);
      r.style.display = p ? "" : "none";
      if (p) { r.setAttribute("x", p.x); r.setAttribute("y", p.y); }
    }
  }

  paintMinimap(anchor = this.anchor) {
    if (!this.miniNodes) return;
    this.anchor = anchor;
    for (const [code, r] of this.miniNodes) {
      const rel = code === anchor ? "sel" : this.lastRel?.get(code);
      r.setAttribute("class", `rm-mini${rel ? ` is-${rel}` : ""}${this.out.has(code) ? " is-out" : ""}`);
    }
  }

  updateMinimapView(camera) {
    const { w, h } = camera.size();
    const x = -camera.x / camera.k; const y = -camera.y / camera.k;
    this.miniView.setAttribute("x", x);
    this.miniView.setAttribute("y", y);
    this.miniView.setAttribute("width", Math.max(1, w / camera.k));
    this.miniView.setAttribute("height", Math.max(1, h / camera.k));
  }

  /** Sticky semester ruler: visible only while the core band is on screen but its headings are not. */
  updateRuler(camera) {
    const labels = this.ruler.children;
    const headerBottom = camera.y + (G.PAD + 40) * camera.k;
    const coreBottom = camera.y + this.coreBottom * camera.k;
    const show = this.mode === "overview" && headerBottom < 0 && coreBottom > 56;
    this.ruler.hidden = !show;
    if (!show) return;
    for (let i = 0; i < labels.length; i += 1) {
      const centre = this.colLeft(i) + G.W / 2;
      labels[i].style.transform = `translate(${camera.x + centre * camera.k}px, 0) translateX(-50%)`;
    }
  }

  /* ---------------------------------------------------------- keyboard */
  neighbour(code, key) {
    const from = this.positions.get(code);
    if (!from) return null;
    const dir = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[key];
    let best = null; let bestScore = Infinity;
    for (const [other, p] of this.positions) {
      if (other === code || this.out.has(other) || this.nodes.get(other).el.classList.contains("is-hidden")) continue;
      const dx = p.x - from.x; const dy = p.y - from.y;
      const along = dx * dir[0] + dy * dir[1];
      if (along <= 1) continue;
      const across = Math.abs(dx * dir[1]) + Math.abs(dy * dir[0]);
      const score = along + across * 2.4;
      if (score < bestScore) { bestScore = score; best = other; }
    }
    return best;
  }

  rectOf(code) {
    const p = this.positions.get(code);
    return p ? { x: p.x, y: p.y, w: G.W, h: G.H } : null;
  }
}
