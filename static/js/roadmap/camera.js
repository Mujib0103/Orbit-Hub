/**
 * Orbit Hub — Roadmap camera (ES module).
 *
 * One transform moves the whole graph world (HTML nodes + SVG edges share the
 * same coordinate space), so edges can never drift away from their nodes.
 *
 * Input contract (deliberately conservative):
 *   - Mouse/pen drag on the viewport pans. Movement under DRAG_THRESHOLD is a click.
 *   - Ctrl/⌘ + wheel and trackpad pinch (which browsers report as ctrl+wheel)
 *     zoom around the pointer. Browser zoom by keyboard is untouched.
 *   - A plain wheel only pans when `wheelPans()` says the page itself cannot
 *     scroll (the full-viewport workspace). Otherwise it is NOT captured and
 *     the page keeps scrolling normally.
 *   - Touch: CSS decides. In the full-viewport workspace (touch-action: none)
 *     one finger pans; in the scrolling fallback (touch-action: pan-y) vertical
 *     swipes scroll the page and horizontal drags pan. Two fingers pinch-zoom.
 */
const DRAG_THRESHOLD = 5;
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

export class Camera {
  constructor(viewport, world, { min = 0.15, max = 2.2, onChange = () => {}, onWheelHint = () => {}, wheelPans = () => false, onUserMove = () => {} } = {}) {
    this.viewport = viewport;
    this.world = world;
    this.min = min;
    this.max = max;
    this.onChange = onChange;
    this.onWheelHint = onWheelHint;
    this.wheelPans = wheelPans;
    this.onUserMove = onUserMove;
    this.x = 0;
    this.y = 0;
    this.k = 1;
    this.bounds = { x: 0, y: 0, w: 1, h: 1 };
    this.pointers = new Map();
    this.dragged = false;
    this.frame = 0;
    this.animation = 0;
    this.bind();
  }

  /* ---------------------------------------------------------- state */
  size() {
    return { w: this.viewport.clientWidth, h: this.viewport.clientHeight };
  }

  setBounds(bounds) {
    this.bounds = bounds;
  }

  /** Keep at least part of the graph on screen so it can never be "lost". */
  clamp(x, y, k) {
    const { w, h } = this.size();
    const b = this.bounds;
    const margin = Math.min(160, w * 0.3, h * 0.3);
    const left = -(b.x + b.w) * k + margin;
    const right = w - b.x * k - margin;
    const top = -(b.y + b.h) * k + margin;
    const bottom = h - b.y * k - margin;
    return {
      x: Math.min(Math.max(x, left), right),
      y: Math.min(Math.max(y, top), bottom),
      k,
    };
  }

  set(x, y, k, { animate = false, duration = 420 } = {}) {
    k = Math.min(this.max, Math.max(this.min, k));
    const target = this.clamp(x, y, k);
    cancelAnimationFrame(this.animation);
    if (!animate || reducedMotion.matches) {
      Object.assign(this, target);
      this.render();
      return;
    }
    const start = { x: this.x, y: this.y, k: this.k };
    const began = performance.now();
    const ease = (t) => 1 - Math.pow(1 - t, 3);
    const step = (now) => {
      const t = Math.min(1, (now - began) / duration);
      const e = ease(t);
      // Interpolate scale geometrically so zooming feels even.
      this.k = start.k * Math.pow(target.k / start.k, e);
      this.x = start.x + (target.x - start.x) * e;
      this.y = start.y + (target.y - start.y) * e;
      this.render();
      if (t < 1) this.animation = requestAnimationFrame(step);
    };
    this.animation = requestAnimationFrame(step);
  }

  render() {
    this.world.style.transform = `translate(${this.x}px, ${this.y}px) scale(${this.k})`;
    cancelAnimationFrame(this.frame);
    this.frame = requestAnimationFrame(() => this.onChange(this));
  }

  /* ---------------------------------------------------------- commands */
  zoomAt(factor, cx, cy, options) {
    const k = Math.min(this.max, Math.max(this.min, this.k * factor));
    const ratio = k / this.k;
    this.set(cx - (cx - this.x) * ratio, cy - (cy - this.y) * ratio, k, options);
  }

  zoomBy(factor) {
    const { w, h } = this.size();
    this.zoomAt(factor, w / 2, h / 2, { animate: true, duration: 220 });
  }

  /** Fit a rectangle (world units) into the viewport. */
  fit(rect, { padding = 48, maxK = 1.1, animate = true } = {}) {
    const { w, h } = this.size();
    if (!rect || rect.w <= 0 || rect.h <= 0 || !w || !h) return;
    const k = Math.min(maxK, (w - padding * 2) / rect.w, (h - padding * 2) / rect.h);
    const clamped = Math.min(this.max, Math.max(this.min, k));
    this.set(w / 2 - (rect.x + rect.w / 2) * clamped, h / 2 - (rect.y + rect.h / 2) * clamped, clamped, { animate });
  }

  centerOn(px, py, { k = this.k, animate = true } = {}) {
    const { w, h } = this.size();
    this.set(w / 2 - px * k, h / 2 - py * k, k, { animate });
  }

  /** Pan just enough to bring a rectangle fully on screen. */
  reveal(rect, { margin = 40 } = {}) {
    const { w, h } = this.size();
    const left = this.x + rect.x * this.k;
    const top = this.y + rect.y * this.k;
    const right = left + rect.w * this.k;
    const bottom = top + rect.h * this.k;
    let dx = 0;
    let dy = 0;
    if (left < margin) dx = margin - left;
    else if (right > w - margin) dx = w - margin - right;
    if (top < margin) dy = margin - top;
    else if (bottom > h - margin) dy = h - margin - bottom;
    if (dx || dy) this.set(this.x + dx, this.y + dy, this.k, { animate: true, duration: 240 });
  }

  toWorld(clientX, clientY) {
    const r = this.viewport.getBoundingClientRect();
    return { x: (clientX - r.left - this.x) / this.k, y: (clientY - r.top - this.y) / this.k };
  }

  /* ---------------------------------------------------------- input */
  bind() {
    const v = this.viewport;
    v.addEventListener("pointerdown", (e) => this.down(e));
    v.addEventListener("pointermove", (e) => this.move(e));
    v.addEventListener("pointerup", (e) => this.up(e));
    v.addEventListener("pointercancel", (e) => this.up(e));
    v.addEventListener("lostpointercapture", (e) => this.up(e));
    v.addEventListener("wheel", (e) => this.wheel(e), { passive: false });
    // A drag that ends over a node must not select it.
    v.addEventListener("click", (e) => {
      if (this.dragged) {
        e.stopPropagation();
        e.preventDefault();
        this.dragged = false;
      }
    }, true);
  }

  down(e) {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    if (e.target.closest(".rm-hud, .rm-minimap, .rm-pathcard")) return;
    this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY });
    this.dragged = false;
    if (this.pointers.size === 2) this.pinch = this.pinchState();
  }

  move(e) {
    const p = this.pointers.get(e.pointerId);
    if (!p) return;
    const dx = e.clientX - p.x;
    const dy = e.clientY - p.y;
    p.x = e.clientX;
    p.y = e.clientY;
    if (this.pointers.size === 2 && this.pinch) {
      const now = this.pinchState();
      const r = this.viewport.getBoundingClientRect();
      const factor = now.dist / this.pinch.dist;
      const k = Math.min(this.max, Math.max(this.min, this.k * factor));
      const ratio = k / this.k;
      const cx = now.cx - r.left;
      const cy = now.cy - r.top;
      this.set(cx - (cx - this.x) * ratio + (now.cx - this.pinch.cx), cy - (cy - this.y) * ratio + (now.cy - this.pinch.cy), k);
      this.pinch = now;
      this.dragged = true;
      return;
    }
    if (!this.dragged && Math.hypot(e.clientX - p.sx, e.clientY - p.sy) < DRAG_THRESHOLD) return;
    if (!this.dragged) {
      this.dragged = true;
      this.onUserMove();
      this.viewport.classList.add("is-dragging");
      try { this.viewport.setPointerCapture(e.pointerId); } catch { /* pointer already gone */ }
    }
    this.set(this.x + dx, this.y + dy, this.k);
  }

  up(e) {
    if (!this.pointers.has(e.pointerId)) return;
    this.pointers.delete(e.pointerId);
    if (this.pointers.size < 2) this.pinch = null;
    if (!this.pointers.size) this.viewport.classList.remove("is-dragging");
  }

  pinchState() {
    const [a, b] = [...this.pointers.values()];
    return { dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)), cx: (a.x + b.x) / 2, cy: (a.y + b.y) / 2 };
  }

  wheel(e) {
    if (!(e.ctrlKey || e.metaKey)) {
      if (!this.wheelPans()) {
        this.onWheelHint();
        return; // Leave normal page scrolling alone.
      }
      e.preventDefault();
      const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? this.size().h : 1;
      const dx = (e.shiftKey && !e.deltaX ? e.deltaY : e.deltaX) * unit;
      const dy = (e.shiftKey && !e.deltaX ? 0 : e.deltaY) * unit;
      this.set(this.x - dx, this.y - dy, this.k);
      this.onUserMove();
      return;
    }
    e.preventDefault();
    this.onUserMove();
    const r = this.viewport.getBoundingClientRect();
    const delta = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    this.zoomAt(Math.exp(-delta * 0.0025), e.clientX - r.left, e.clientY - r.top);
  }
}
