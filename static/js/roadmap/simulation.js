/**
 * Orbit Hub — Simulation Lab controller (ES module). Presentation and requests only.
 *
 * Every academic answer comes from Python (GET /modul/roadmap/simulasi, see
 * roadmap_simulation.py). This module keeps the temporary scenario as an ordered list
 * of URL tokens ("KODE.tidak-lulus", "KODE.tunda-5", "KODE.lulus"), asks the server,
 * swaps in the server-rendered lab body, and reports the result to main.js.
 * Nothing is stored: not in the database and not in browser storage.
 *
 * Requests: every run aborts the previous one and carries a sequence number, so a slow
 * or out-of-order response can never overwrite a newer one. Each request also sends
 * the baseline fingerprint it was computed from (?dasar=), so the server can say when
 * the user's real records changed in the meantime.
 */
export const tokenCode = (token) => String(token).split(".")[0];

export class SimulationLab {
  /** The constructor only reads the DOM; it never calls back into main.js. */
  constructor({ root, data, hooks }) {
    this.root = root;
    this.data = data;
    this.hooks = hooks;
    this.el = root.querySelector("[data-rm-sim]");
    this.body = root.querySelector("[data-rm-simbody]");
    this.peek = root.querySelector("[data-rm-simpeek]");
    this.collapseButton = root.querySelector("[data-rm-simcollapse]");
    this.tokens = [...(data.scenario || [])];
    this.result = data.simulation || null;
    this.baseline = data.simulation?.baseline || null;
    // Course whose inspector the body shows: "" = overview, null = nothing rendered yet.
    this.shown = data.simulation ? data.simulation.course || "" : null;
    this.dirty = !data.simulation && this.tokens.length > 0;
    this.seq = 0;
    this.request = null;
    this.retry = null;
    this.el.addEventListener("click", (e) => this.onClick(e));
    this.el.addEventListener("submit", (e) => this.onSubmit(e));
  }

  /* ---------------------------------------------------------- scenario edits */
  withToken(token) {
    const code = tokenCode(token);
    const next = [...this.tokens];
    const index = next.findIndex((t) => tokenCode(t) === code);
    if (index >= 0) next[index] = token; else next.push(token);
    return next;
  }

  without(code) { return this.tokens.filter((t) => tokenCode(t) !== code); }

  /** Tokens from the URL (history navigation). Marks the result stale when they differ. */
  setTokens(tokens) {
    if (tokens.join("|") === this.tokens.join("|")) return;
    this.tokens = [...tokens];
    this.dirty = true;
  }

  /** Exit: forget the scenario. The server never had it, so there is nothing to undo. */
  discard() {
    this.request?.abort();
    this.seq += 1;
    this.tokens = [];
    this.result = null;
    this.baseline = null;
    this.shown = null;
    this.dirty = false;
    this.body.replaceChildren();
    this.updatePeek();
  }

  markDirty() { this.dirty = true; }

  /* ---------------------------------------------------------- requests */
  /**
   * Recalculate. options:
   *   tokens   scenario to calculate (default: current)
   *   course   "" = overview, code = impact inspector of that course
   *   reason   "edit" | "remove" | "reset" | "select" | "back" | "enter" | "recheck" | "refresh"
   *   keyboard move focus into the inspector title
   *   focusCode  after "back": return focus to this course's row
   *   moveFocus  false keeps keyboard focus where it is (e.g. Esc pressed on a graph node)
   *   onlyIfChanged  keep the current DOM when the baseline did not change (tab refocus)
   */
  async run({ tokens = this.tokens, course = this.shown || "", reason = "refresh", keyboard = false,
              focusCode = null, moveFocus = true, onlyIfChanged = false } = {}) {
    this.request?.abort();
    const controller = new AbortController();
    this.request = controller;
    const seq = ++this.seq;
    const url = new URL(this.data.urls.simulate, location.href);
    for (const token of tokens) url.searchParams.append("andai", token);
    if (course) url.searchParams.set("matkul", course);
    if (this.baseline) url.searchParams.set("dasar", this.baseline);
    this.el.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(url, { signal: controller.signal, headers: { Accept: "application/json" } });
      const result = await response.json().catch(() => ({}));
      if (seq !== this.seq) return null;                       // a newer request owns the lab
      if (!response.ok || typeof result.html !== "string") {
        throw new Error(result.problems?.join(" ") || result.error || "Simulasi belum bisa dihitung.");
      }
      if (onlyIfChanged && !result.baseline_changed && this.shown === (result.selected || "")) return this.result;
      const keepScroll = reason === "edit" || reason === "remove" || reason === "refresh" || reason === "recheck";
      const scroll = this.body.scrollTop;
      const adding = Boolean(this.body.querySelector(".rm-lab__add[open]"));
      this.tokens = Array.isArray(result.scenario) ? result.scenario : tokens;
      this.baseline = result.baseline || null;
      this.result = { graph: result.graph, baseline: result.baseline, summary: result.summary, course: result.selected || null };
      this.shown = result.selected || "";
      this.dirty = false;
      this.retry = null;
      this.body.innerHTML = result.html;
      // Someone adding several assumptions in a row keeps the add form open.
      if (adding && reason === "edit") this.body.querySelector(".rm-lab__add")?.setAttribute("open", "");
      this.body.scrollTop = keepScroll && !course ? scroll : 0;
      this.updatePeek();
      this.hooks.onResult(this.result, { reason, changed: Boolean(result.baseline_changed) });
      if (moveFocus) this.placeFocus({ reason, keyboard, focusCode });
      return this.result;
    } catch (error) {
      if (error.name === "AbortError" || seq !== this.seq) return null;
      const message = error.message === "Failed to fetch"
        ? "Koneksi ke server Orbit terputus. Simulasi belum diperbarui."
        : error.message;
      this.showError(message, () => this.run({ tokens, course, reason, keyboard, focusCode, moveFocus }));
      return null;
    } finally {
      if (seq === this.seq) this.el.removeAttribute("aria-busy");
    }
  }

  showError(message, retry) {
    this.retry = retry;
    this.body.querySelector("[data-rm-simerror]")?.remove();
    const box = document.createElement("div");
    box.className = "rm-lab__notice";
    box.dataset.tone = "warn";
    box.dataset.rmSimerror = "";
    box.setAttribute("role", "alert");
    const text = document.createElement("span");
    text.textContent = `${message} Hasil di bawah masih dari perhitungan sebelumnya.`;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "rm-textbtn";
    button.dataset.rmSimretry = "";
    button.textContent = "Coba lagi";
    box.append(text, button);
    this.body.prepend(box);
    this.body.toggleAttribute("data-stale", true);
    this.body.scrollTop = 0;
  }

  placeFocus({ reason, keyboard, focusCode }) {
    const $ = (selector) => this.body.querySelector(selector);
    let target = null;
    if (reason === "select" || reason === "enter") {
      if (keyboard) target = $("#rm-simcourse-title");
    } else if (reason === "back") {
      target = (focusCode && $(`[data-code="${CSS.escape(focusCode)}"] a`)) || $("#rm-lab-impact") || $("#rm-lab-new");
    } else if (reason === "edit") {
      target = $("#rm-simcourse-title") || $("#rm-lab-impact");
    } else if (reason === "remove" || reason === "reset") {
      target = $("#rm-simcourse-title") || $("#rm-lab-scn") || $("[data-rm-simform] select");
    }
    target?.focus({ preventScroll: false });
  }

  updatePeek() {
    const s = this.result?.summary;
    const n = this.tokens.length;
    this.peek.textContent = n ? `${n} andaian · ${s ? s.related_total : "…"} terdampak` : "Belum ada andaian";
  }

  /* ---------------------------------------------------------- events inside the lab */
  onSubmit(e) {
    const form = e.target.closest("[data-rm-simform]");
    if (!form) return;
    e.preventDefault();
    const values = new FormData(form);
    const code = values.get("tambah");
    const kind = values.get("andaian");
    if (!code || !kind) {
      this.showError("Pilih mata kuliah dan jenis andaian dulu.", null);
      form.querySelector(code ? "input[name=andaian]" : "select[name=tambah]")?.focus();
      return;
    }
    const token = `${code}.${kind === "tunda" ? `tunda-${values.get("ke_semester")}` : kind}`;
    if (!this.tokens.some((t) => tokenCode(t) === code) && this.tokens.length >= (this.data.maxInputs || 12)) {
      this.showError(`Skenario dibatasi ${this.data.maxInputs || 12} andaian. Hapus salah satu dulu.`, null);
      return;
    }
    const inCourse = form.querySelector("input[type=hidden][name=tambah]") !== null;
    this.run({ tokens: this.withToken(token), course: inCourse ? code : "", reason: "edit" });
  }

  onClick(e) {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    const hit = (selector) => e.target.closest(selector);
    let el;
    if ((el = hit("[data-rm-simretry]"))) { this.retry?.(); return; }
    if ((el = hit("[data-rm-simremove]"))) {
      e.preventDefault();
      const code = el.dataset.rmSimremove;
      this.run({ tokens: this.without(code), course: this.shown === code ? code : "", reason: "remove" });
      return;
    }
    if ((el = hit("[data-rm-simreset]"))) { e.preventDefault(); this.run({ tokens: [], course: "", reason: "reset" }); return; }
    if ((el = hit("[data-rm-simback]"))) { e.preventDefault(); this.hooks.onBack(); return; }
    if ((el = hit("[data-rm-simfocus]"))) { this.hooks.onFrame(); return; }
    if ((el = hit("[data-rm-simcenter]"))) { this.hooks.onCenter(); return; }
    if ((el = hit("[data-rm-simdetail]"))) { e.preventDefault(); this.hooks.onDetail(el.dataset.rmSimdetail); return; }
    if ((el = hit("[data-rm-simexit]"))) { e.preventDefault(); this.hooks.onExit(); return; }
    if ((el = hit("[data-rm-simcollapse]"))) { this.setCollapsed(!this.el.hasAttribute("data-collapsed")); }
  }

  setCollapsed(collapsed) {
    this.el.toggleAttribute("data-collapsed", collapsed);
    this.collapseButton.setAttribute("aria-expanded", String(!collapsed));
    this.collapseButton.setAttribute("aria-label", collapsed ? "Buka panel simulasi" : "Ciutkan panel simulasi");
    this.collapseButton.title = collapsed ? "Buka" : "Ciutkan";
    this.updatePeek();
  }
}
