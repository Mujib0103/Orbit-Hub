/**
 * Orbit Hub — Roadmap graph view (ES module). Presentation only.
 *
 * Python decides WHAT is related (relations, distances, layout cells, focus
 * columns). This file decides HOW it looks: pixel geometry, edge routing,
 * highlight classes, minimap and keyboard movement between nodes.
 *
 * Overview routing: nodes sit on a grid, so the gaps between columns (channels)
 * and between rows (lanes) never contain a node. Edges are orthogonal polylines
 * with rounded corners that travel only through those gaps. Edges into the
 * elective band share a horizontal "bus" between the two bands, one track per
 * source course, so each line stays traceable.
 */
export const G = Object.freeze({ W: 176, H: 56, GAP_X: 72, GAP_Y: 20, PAD: 72, HEAD: 58, BUS: 150, FOCUS_GAP_X: 110, FOCUS_PITCH_Y: 98 });
const PITCH_X = G.W + G.GAP_X;
const PITCH_Y = G.H + G.GAP_Y;
const SVG = "http://www.w3.org/2000/svg";

function rounded(points, radius = 11) {
  const pts = points.filter((p, i) => i === 0 || p[0] !== points[i - 1][0] || p[1] !== points[i - 1][1]);
  let d = `M${pts[0][0]},${pts[0][1]}`;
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
    d += ` L${ax},${ay} Q${cx},${cy} ${bx},${by}`;
  }
  const last = pts[pts.length - 1];
  return `${d} L${last[0]},${last[1]}`;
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
    this.computeOverview();
    this.buildGuides();
    this.buildNodes();
    this.buildMinimap();
    this.place(this.overview, false);
    this.drawEdges();
  }

  /* ---------------------------------------------------------- geometry */
  computeOverview() {
    const L = this.data.layout;
    const cols = Math.max(L.columns.length, L.elective_cols, 1);
    this.coreTop = G.PAD + G.HEAD;
    this.coreBottom = this.coreTop + L.core_rows * PITCH_Y - G.GAP_Y;
    this.electiveTop = this.coreBottom + G.BUS;
    const electiveRows = L.elective_rows || 0;
    this.worldW = G.PAD * 2 + cols * PITCH_X - G.GAP_X;
    this.worldH = (electiveRows ? this.electiveTop + electiveRows * PITCH_Y - G.GAP_Y : this.coreBottom) + G.PAD;
    this.cells = new Map();
    this.overview = new Map();
    for (const [code, n] of Object.entries(L.nodes)) {
      const x = G.PAD + n.col * PITCH_X;
      const y = (n.band === "core" ? this.coreTop : this.electiveTop) + n.row * PITCH_Y;
      this.overview.set(code, { x, y });
      this.cells.set(`${n.band}:${n.col}:${n.row}`, code);
    }
    for (const header of L.clusters) this.cells.set(`elective:${header.col}:${header.row}`, "#header");
    this.world.style.width = `${this.worldW}px`;
    this.world.style.height = `${this.worldH}px`;
    this.edgeSvg.setAttribute("width", this.worldW);
    this.edgeSvg.setAttribute("height", this.worldH);
    this.edgeSvg.setAttribute("viewBox", `0 0 ${this.worldW} ${this.worldH}`);
  }

  computeFocus(code) {
    const focus = this.data.focus[code];
    const entries = Object.entries(focus);
    const tallest = Math.max(...entries.map(([, f]) => f[2]));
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
      const band = el("div", "rm-guide");
      band.style.transform = `translate(${G.PAD + col * PITCH_X - G.GAP_X / 2}px, ${G.PAD - 6}px)`;
      band.style.width = `${PITCH_X}px`;
      band.style.height = `${this.coreBottom - G.PAD + 6 + G.GAP_Y}px`;
      const head = el("p", "rm-guide__label");
      head.append(el("span", "rm-guide__name", label));
      const sem = Number(label.replace(/\D/g, ""));
      const info = sems.get(sem);
      if (info) head.append(el("span", "rm-guide__meta", `${info.n} mk · ${info.sks} SKS`));
      band.append(head);
      frag.append(band);
    });
    if (L.elective_cols) {
      const title = el("div", "rm-band-title");
      title.style.transform = `translate(${G.PAD}px, ${this.coreBottom + 26}px)`;
      title.append(el("strong", "", "Mata kuliah pilihan"), el("span", "", "Tidak terikat semester · dikelompokkan per klaster sumber"));
      this.bandTitle = title;
      const band = el("div", "rm-band");
      band.style.transform = `translate(${G.PAD - G.GAP_X / 2}px, ${this.electiveTop - G.GAP_Y}px)`;
      band.style.width = `${L.elective_cols * PITCH_X}px`;
      band.style.height = `${(L.elective_rows) * PITCH_Y + G.GAP_Y / 2}px`;
      frag.append(band);
      for (const h of L.clusters) {
        const label = el("p", "rm-cluster");
        label.style.transform = `translate(${G.PAD + h.col * PITCH_X}px, ${this.electiveTop + h.row * PITCH_Y}px)`;
        label.style.width = `${h.span * PITCH_X - G.GAP_X}px`;
        label.style.height = `${G.H}px`;
        label.append(el("span", "rm-cluster__name", h.label), el("span", "rm-cluster__count", `${h.count}`));
        frag.append(label);
      }
    }
    this.guidesEl.replaceChildren(frag);
    if (this.bandTitle) this.nodesEl.before(this.bandTitle);
    // Sticky ruler labels (shown when the column headers scroll out of view).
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
      const top = el("span", "rm-node__top");
      const sks = c.credits == null ? "? SKS" : `${c.credits} SKS`;
      top.append(el("span", "rm-node__code", c.code), el("span", "rm-node__sks", c.elective ? `pilihan · ${sks}` : sks));
      const name = el("span", "rm-node__name", c.name);
      const meta = el("span", "rm-node__meta");
      const status = document.createElementNS(SVG, "svg");
      status.setAttribute("class", "rm-node__status");
      status.setAttribute("aria-hidden", "true");
      const use = document.createElementNS(SVG, "use");
      status.append(use);
      button.append(status, top, name, meta);
      if (c.extra) {
        const flag = el("span", "rm-node__extra", "+syarat");
        flag.title = "Ada syarat tambahan dari sumber";
        button.append(flag);
      }
      button.addEventListener("click", () => this.onSelect(c.code, { source: "graph" }));
      button.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") this.onHover(c.code); });
      button.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") this.onHover(null); });
      button.addEventListener("focus", () => this.onFocusNode?.(c.code));
      this.nodes.set(c.code, { el: button, use, meta });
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
      n.el.setAttribute("aria-label",
        `${c.name}, ${c.code}, ${c.credits ?? "?"} SKS, ${where}. Status: ${labels[status]}. ${evaluationLabels[evaluations[code]] || ""}.`);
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
    if (animate) this.moveTimer = setTimeout(() => this.nodesEl.classList.remove("is-moving"), 520);
    this.positionMinimapNodes();
  }

  /* ---------------------------------------------------------- edges */
  route(source, target, trackOf) {
    const L = this.data.layout.nodes;
    const s = L[source]; const t = L[target];
    const S = this.overview.get(source); const T = this.overview.get(target);
    const sx = S.x + G.W; const sy = S.y + G.H / 2;
    const tx = T.x - 1.5; const ty = T.y + G.H / 2;
    const exitX = S.x + G.W + 12 + s.row * 5;
    const entryX = T.x - 12 - (trackOf(source) % 6) * 4;
    if (t.band === "elective") {
      const bus = this.coreBottom + 68 + trackOf(source) * this.busStep;
      return [[sx, sy], [exitX, sy], [exitX, bus], [entryX, bus], [entryX, ty], [tx, ty]];
    }
    const between = (row) => {
      for (let c = s.col + 1; c < t.col; c += 1) if (this.cells.has(`core:${c}:${row}`)) return false;
      return true;
    };
    if (t.col === s.col + 1) return sy === ty ? [[sx, sy], [tx, ty]] : [[sx, sy], [exitX, sy], [exitX, ty], [tx, ty]];
    if (between(s.row)) return s.row === t.row ? [[sx, sy], [tx, ty]] : [[sx, sy], [entryX, sy], [entryX, ty], [tx, ty]];
    if (between(t.row)) return [[sx, sy], [exitX, sy], [exitX, ty], [tx, ty]];
    const rows = this.data.layout.core_rows;
    let lane = Math.round((s.row + t.row + 1) / 2);
    lane = Math.max(0, Math.min(rows, lane));
    const laneY = this.coreTop + lane * PITCH_Y - G.GAP_Y / 2 + ((trackOf(source) % 3) - 1) * 4;
    return [[sx, sy], [exitX, sy], [exitX, laneY], [entryX, laneY], [entryX, ty], [tx, ty]];
  }

  drawEdges() {
    const L = this.data.layout.nodes;
    const busSources = [...new Set(this.data.edges.filter(([, t]) => L[t].band === "elective").map(([s]) => s))]
      .sort((a, b) => L[a].col - L[b].col || L[a].row - L[b].row);
    const busIndex = new Map(busSources.map((code, i) => [code, i]));
    this.busStep = Math.max(2.5, Math.min(5, (G.BUS - 84) / Math.max(1, busSources.length)));
    const order = [...this.courses.keys()].sort();
    const fallback = new Map(order.map((code, i) => [code, i]));
    const trackOf = (code) => (busIndex.has(code) ? busIndex.get(code) : fallback.get(code));
    this.routes = new Map();
    const frag = document.createDocumentFragment();
    this.edgePaths = this.data.edges.map(([s, t]) => {
      const d = rounded(this.route(s, t, trackOf));
      this.routes.set(`${s}>${t}`, d);
      const path = document.createElementNS(SVG, "path");
      path.setAttribute("d", d);
      path.setAttribute("class", "rm-edge rm-edge--base");
      path.setAttribute("marker-end", "url(#rm-arrow-base)");
      frag.append(path);
      return { s, t, path };
    });
    this.baseLayer.replaceChildren(frag);
  }

  focusPath(s, t) {
    const S = this.positions.get(s); const T = this.positions.get(t);
    const sx = S.x + G.W; const sy = S.y + G.H / 2;
    const tx = T.x - 1.5; const ty = T.y + G.H / 2;
    const dx = Math.max(36, (tx - sx) / 2);
    return `M${sx},${sy} C${sx + dx},${sy} ${tx - dx},${ty} ${tx},${ty}`;
  }

  /* ---------------------------------------------------------- highlight */
  /**
   * relation: { selected, up: {code: dist}, down: {code: dist}, mode, path: [codes] | null }
   * Only presentation: which classes go where.
   */
  highlight({ selected, relations, mode, path, hoverOnly = false }) {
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
      if (value) n.el.dataset.rel = value; else delete n.el.dataset.rel;
      n.el.setAttribute("aria-pressed", String(code === selected && !hoverOnly));
    }
    this.world.classList.toggle("has-sel", rel.size > 0);
    this.world.classList.toggle("is-hover", hoverOnly && rel.size > 0);
    this.hot = hot;
    this.drawHot();
    this.paintMinimap();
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
      path.setAttribute("marker-end", `url(#rm-arrow-${kind})`);
      frag.append(path);
    }
    this.hotLayer.replaceChildren(frag);
    for (const path of this.hotLayer.children) path.style.setProperty("--len", Math.ceil(path.getTotalLength()) + 2);
    this.edgeSvg.classList.toggle("has-hot", sorted.length > 0 || this.world.classList.contains("has-sel"));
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
    this.edgeTimer = setTimeout(() => this.drawHot(), window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 480);
  }

  exitFocus() {
    this.mode = "overview";
    this.focusCode = null;
    this.world.classList.remove("is-focus");
    this.place(this.overview, true);
    this.hotLayer.replaceChildren();
    clearTimeout(this.edgeTimer);
    this.edgeTimer = setTimeout(() => this.drawHot(), window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 480);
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
      r.setAttribute("rx", 10);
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

  paintMinimap() {
    if (!this.miniNodes) return;
    for (const [code, r] of this.miniNodes) {
      const rel = this.lastRel?.get(code);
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

  /** Sticky semester ruler: visible only while the core band is on screen but its headers are not. */
  updateRuler(camera) {
    const labels = this.ruler.children;
    const headerBottom = camera.y + (G.PAD + 30) * camera.k;
    const coreBottom = camera.y + this.coreBottom * camera.k;
    const show = this.mode === "overview" && headerBottom < 0 && coreBottom > 56;
    this.ruler.hidden = !show;
    if (!show) return;
    for (let i = 0; i < labels.length; i += 1) {
      const centre = G.PAD + i * PITCH_X + G.W / 2;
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
