/**
 * Orbit Hub — Academic Intelligence controller (ES module). Presentation and requests only.
 *
 * Every number (reach, betweenness, longest chains, heat levels, rankings, personal relevance)
 * comes from Python: GET /modul/roadmap/analisis (see roadmap_analytics.py). This module asks for a
 * metric + scope (+ course), swaps in the server-rendered panel body, and reports the graph layer
 * to main.js. Nothing is stored and no personal data travels in the URL.
 *
 * Requests: every run aborts the previous one and carries a sequence number, so a slow or
 * out-of-order response can never overwrite a newer one (same contract as simulation.js).
 */
export class AnalysisLab {
  /** The constructor only reads the DOM; it never calls back into main.js. */
  constructor({ root, data, hooks }) {
    this.root = root;
    this.data = data;
    this.hooks = hooks;
    this.el = root.querySelector("[data-rm-an]");
    this.body = root.querySelector("[data-rm-anbody]");
    this.peek = root.querySelector("[data-rm-anpeek]");
    this.collapseButton = root.querySelector("[data-rm-ancollapse]");
    const defaults = data.analysisDefaults || { metric: "jangkauan", scope: "semua" };
    this.defaults = defaults;
    const initial = data.analysis;
    const params = new URLSearchParams(location.search);
    this.metric = initial?.metric || params.get("ukuran") || defaults.metric;
    this.scope = initial?.scope || params.get("cakupan") || defaults.scope;
    this.result = initial ? { graph: initial.graph, course: initial.course || null, peek: initial.peek } : null;
    // Course whose inspector the body shows: "" = overview, null = nothing rendered yet.
    this.shown = initial ? initial.course || "" : null;
    this.dirty = false;
    this.seq = 0;
    this.request = null;
    this.retry = null;
    this.updatePeek();
    this.el.addEventListener("click", (e) => this.onClick(e));
    this.el.addEventListener("change", (e) => this.onChange(e));
    this.el.addEventListener("submit", (e) => this.onSubmit(e));
  }

  markDirty() { this.dirty = true; }

  /** Metric and scope from the URL (history navigation). */
  setChoice({ metric, scope }) {
    const next = { metric: metric || this.defaults.metric, scope: scope || this.defaults.scope };
    if (next.metric === this.metric && next.scope === this.scope) return;
    Object.assign(this, next);
    this.dirty = true;
  }

  /** Query params that describe the current analysis (defaults omitted). Never personal data. */
  params() {
    const out = [];
    if (this.metric !== this.defaults.metric) out.push(["ukuran", this.metric]);
    if (this.scope !== this.defaults.scope) out.push(["cakupan", this.scope]);
    return out;
  }

  /**
   * Recalculate. options:
   *   metric, scope   analysis choice (default: current)
   *   course          "" = overview, code = analytical inspector of that course
   *   reason          "enter" | "metric" | "scope" | "select" | "back" | "recheck" | "refresh"
   *   keyboard        move focus into the inspector title
   *   focusCode       after "back": return focus to this course's row
   *   moveFocus       false keeps keyboard focus where it is
   */
  async run({ metric = this.metric, scope = this.scope, course = this.shown || "", reason = "refresh",
              keyboard = false, focusCode = null, moveFocus = true } = {}) {
    this.request?.abort();
    const controller = new AbortController();
    this.request = controller;
    const seq = ++this.seq;
    const url = new URL(this.data.urls.analyse, location.href);
    if (metric !== this.defaults.metric) url.searchParams.set("ukuran", metric);
    if (scope !== this.defaults.scope) url.searchParams.set("cakupan", scope);
    if (course) url.searchParams.set("matkul", course);
    this.el.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(url, { signal: controller.signal, headers: { Accept: "application/json" } });
      const result = await response.json().catch(() => ({}));
      if (seq !== this.seq) return null;                       // a newer request owns the panel
      if (!response.ok || typeof result.html !== "string") {
        throw new Error(result.problems?.join(" ") || result.error || "Analisis belum bisa dihitung.");
      }
      const keepScroll = reason === "recheck" || reason === "refresh";
      const scroll = this.body.scrollTop;
      const openDetails = [...this.body.querySelectorAll("details[open] > summary")].map((s) => s.textContent.trim());
      this.metric = result.metric;
      this.scope = result.scope;
      this.result = { graph: result.graph, course: result.selected || null, peek: result.peek };
      this.shown = result.selected || "";
      this.dirty = false;
      this.retry = null;
      this.body.innerHTML = result.html;
      // Changing the metric should not fold sections the reader had opened.
      if (reason === "metric" || reason === "scope" || keepScroll) {
        for (const summary of this.body.querySelectorAll("details > summary")) {
          if (openDetails.includes(summary.textContent.trim())) summary.parentElement.open = true;
        }
      }
      this.body.scrollTop = keepScroll && !course ? scroll : 0;
      this.updatePeek();
      this.hooks.onResult(this.result, { reason });
      if (moveFocus) this.placeFocus({ reason, keyboard, focusCode });
      return this.result;
    } catch (error) {
      if (error.name === "AbortError" || seq !== this.seq) return null;
      const message = error.message === "Failed to fetch"
        ? "Koneksi ke server Orbit terputus. Analisis belum diperbarui."
        : error.message;
      this.showError(message, () => this.run({ metric, scope, course, reason, keyboard, focusCode, moveFocus }));
      return null;
    } finally {
      if (seq === this.seq) this.el.removeAttribute("aria-busy");
    }
  }

  showError(message, retry) {
    this.retry = retry;
    this.body.querySelector("[data-rm-anerror]")?.remove();
    const box = document.createElement("div");
    box.className = "rm-lab__notice";
    box.dataset.tone = "warn";
    box.dataset.rmAnerror = "";
    box.setAttribute("role", "alert");
    const text = document.createElement("span");
    text.textContent = `${message} Isi panel masih dari perhitungan sebelumnya.`;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "rm-textbtn";
    button.dataset.rmAnretry = "";
    button.textContent = "Coba lagi";
    box.append(text, button);
    this.body.prepend(box);
    this.body.scrollTop = 0;
    // The form already shows the new choice; put it back so it matches what is on screen.
    const form = this.body.querySelector("[data-rm-anform]");
    if (form) {
      form.elements.ukuran.value = this.metric;
      for (const radio of form.querySelectorAll("input[name=cakupan]")) radio.checked = radio.value === this.scope;
    }
  }

  placeFocus({ reason, keyboard, focusCode }) {
    const $ = (selector) => this.body.querySelector(selector);
    let target = null;
    if (reason === "select" || reason === "enter") {
      if (keyboard) target = $("#rm-ancourse-title");
    } else if (reason === "back") {
      target = (focusCode && $(`[data-code="${CSS.escape(focusCode)}"] a`)) || $("#rm-an-answer");
    }
    // "metric" / "scope": focus stays on the control that was changed (it was re-rendered, so find it again).
    else if (reason === "metric") target = $("[data-rm-anform] select[name=ukuran]");
    else if (reason === "scope") target = $(`[data-rm-anform] input[name=cakupan][value="${CSS.escape(this.scope)}"]`);
    target?.focus({ preventScroll: reason === "metric" || reason === "scope" });
  }

  updatePeek() {
    this.peek.textContent = this.result?.peek || "Analisis pengaruh";
  }

  /* ---------------------------------------------------------- events inside the panel */
  onChange(e) {
    const form = e.target.closest("[data-rm-anform]");
    if (!form) return;
    const metric = form.elements.ukuran.value;
    const scope = form.querySelector("input[name=cakupan]:checked")?.value || this.scope;
    const reason = e.target.name === "cakupan" ? "scope" : "metric";
    this.run({ metric, scope, course: this.shown || "", reason });
  }

  onSubmit(e) {
    if (!e.target.closest("[data-rm-anform]")) return;
    e.preventDefault();
    this.onChange(e);
  }

  onClick(e) {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    const hit = (selector) => e.target.closest(selector);
    let el;
    if ((el = hit("[data-rm-anretry]"))) { this.retry?.(); return; }
    if ((el = hit("[data-rm-anback]"))) { e.preventDefault(); this.hooks.onBack(); return; }
    if ((el = hit("[data-rm-anscope]"))) { e.preventDefault(); this.run({ scope: el.dataset.rmAnscope, reason: "scope", moveFocus: false }); return; }
    if ((el = hit("[data-rm-ancenter]"))) { this.hooks.onCenter(); return; }
    if ((el = hit("[data-rm-anframe]"))) { this.hooks.onFrame(); return; }
    if ((el = hit("[data-rm-anchain]"))) { this.hooks.onChain(el.dataset.rmAnchain, el); return; }
    if ((el = hit("[data-rm-andetail]"))) { e.preventDefault(); this.hooks.onDetail(el.dataset.rmAndetail); return; }
    if ((el = hit("[data-rm-anexit]"))) { e.preventDefault(); this.hooks.onExit(); return; }
    if ((el = hit("[data-rm-ancollapse]"))) { this.setCollapsed(!this.el.hasAttribute("data-collapsed")); }
  }

  setCollapsed(collapsed) {
    this.el.toggleAttribute("data-collapsed", collapsed);
    this.collapseButton.setAttribute("aria-expanded", String(!collapsed));
    this.collapseButton.setAttribute("aria-label", collapsed ? "Buka panel analisis" : "Ciutkan panel analisis");
    this.collapseButton.title = collapsed ? "Buka" : "Ciutkan";
  }
}
