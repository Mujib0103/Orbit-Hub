/**
 * Orbit Hub — onboarding.js: personal entry flow for templates/personal/mulai.html.
 *
 * Storage rules (docs/FRONTEND_FOUNDATION.md, decision D15):
 *   - every read and write goes through static/js/storage.js; no direct
 *     localStorage access here;
 *   - nothing is written until the user acts (no empty-document creation);
 *   - unreadable stored data is reported and never overwritten;
 *   - a completed or skipped onboarding is not shown again: the page opens on
 *     a summary with "Ubah jawaban"; edits there are saved only on finish.
 *
 * Fields written: profile.display_name, program, cohort, term ("1"–"14"),
 * capacity (null or hours per weekday) and onboarding {status, step,
 * updated_at}. profile.curriculum_version stays untouched (no official data).
 */
import { load, update } from "./storage.js";
import { mountScene } from "./cosmos.js";

const STEPS = ["Profil", "Ritme belajar", "Tinjau"];
const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"];
const WEEKEND = ["sat", "sun"];

const panel = document.querySelector("[data-onboarding]");
const $ = (selector, scope = panel) => scope.querySelector(selector);

const ui = {
  wizard: $('[data-view="wizard"]'),
  done: $('[data-view="done"]'),
  form: $("[data-form]"),
  alert: $("[data-alert]"),
  live: $("[data-announce]"),
  back: $('[data-action="back"]'),
  skip: $('[data-action="skip"]'),
  next: $('[data-action="next"]'),
  capacity: $("[data-capacity]"),
  total: $("[data-capacity-total]"),
  review: $("[data-review]"),
  doneReview: $("[data-done-review]"),
  doneTitle: $("[data-done-title]"),
  doneText: $("[data-done-text]"),
};

const flow = {
  step: 1,
  editing: false,          // true when changing an already completed/skipped onboarding
  status: "not_started",
  capacityTouched: false,  // keep a stored per-day capacity unless the user changes it
  stored: null,
};

/* ----------------------------------------------------------- messages */
function announce(text) {
  ui.live.textContent = "";
  window.setTimeout(() => { ui.live.textContent = text; }, 30);
}

function showAlert(title, body, tone = "danger") {
  ui.alert.hidden = false;
  ui.alert.className = "alert entry__alert";
  ui.alert.dataset.tone = tone;
  ui.alert.setAttribute("role", "alert");
  ui.alert.replaceChildren();
  const t = document.createElement("p");
  t.className = "alert__title";
  t.textContent = title;
  ui.alert.append(t);
  if (body) {
    const b = document.createElement("p");
    b.className = "alert__body";
    b.textContent = body;
    ui.alert.append(b);
  }
}

function clearAlert() {
  ui.alert.hidden = true;
  ui.alert.replaceChildren();
}

/* ------------------------------------------------------------- fields */
const field = (name) => ui.form.elements.namedItem(name);
const text = (name) => {
  const value = field(name).value.trim();
  return value ? value.slice(0, 120) : null;
};

function setError(name, message) {
  const input = field(name);
  const id = `${input.id}-galat`;
  let error = document.getElementById(id);
  const described = (input.getAttribute("aria-describedby") || "").split(" ").filter((x) => x && x !== id);
  if (!message) {
    error?.remove();
    input.removeAttribute("aria-invalid");
    if (described.length) input.setAttribute("aria-describedby", described.join(" "));
    else input.removeAttribute("aria-describedby");
    return;
  }
  if (!error) {
    error = document.createElement("p");
    error.className = "field__error";
    error.id = id;
    input.closest(".field").append(error);
  }
  error.textContent = message;
  input.setAttribute("aria-invalid", "true");
  input.setAttribute("aria-describedby", [...described, id].join(" "));
}

function hours(name) {
  const raw = field(name).value.trim().replace(",", ".");
  if (raw === "") return NaN;
  return Number(raw);
}

function capacityMode() {
  return ui.form.querySelector('input[name="capacity_mode"]:checked')?.value || "nanti";
}

/** Validate one step; returns the first invalid input or null. */
function validate(step) {
  let first = null;
  if (step === 1) {
    const cohort = text("cohort");
    const year = new Date().getFullYear();
    const bad = cohort !== null && (!/^\d{4}$/.test(cohort) || Number(cohort) < 1950 || Number(cohort) > year + 1);
    setError("cohort", bad ? `Tulis tahun masuk 4 digit, 1950–${year + 1}. Boleh dikosongkan.` : "");
    if (bad) first = field("cohort");
  }
  if (step === 2 && capacityMode() === "atur") {
    for (const name of ["weekday_hours", "weekend_hours"]) {
      const value = hours(name);
      const bad = !Number.isFinite(value) || value < 0 || value > 24;
      setError(name, bad ? "Isi angka 0–24 (boleh desimal, mis. 2,5)." : "");
      if (bad && !first) first = field(name);
    }
  }
  return first;
}

function readCapacity() {
  if (capacityMode() !== "atur") return null;
  const weekday = hours("weekday_hours");
  const weekend = hours("weekend_hours");
  const capacity = {};
  for (const day of WEEKDAYS) capacity[day] = weekday;
  for (const day of WEEKEND) capacity[day] = weekend;
  return capacity;
}

/** Copy the form into a storage draft (only what this page owns). */
function apply(doc, { includeCapacity = true } = {}) {
  doc.profile.display_name = text("display_name");
  doc.profile.program = text("program");
  doc.profile.cohort = text("cohort");
  doc.profile.term = field("term").value || null;
  if (includeCapacity && flow.capacityTouched) doc.capacity = readCapacity();
}

function fill(doc) {
  field("display_name").value = doc.profile.display_name || "";
  field("program").value = doc.profile.program || "";
  field("cohort").value = doc.profile.cohort || "";
  const term = field("term");
  term.value = [...term.options].some((o) => o.value === doc.profile.term) ? doc.profile.term : "";
  const cap = doc.capacity;
  ui.form.querySelector(`input[name="capacity_mode"][value="${cap ? "atur" : "nanti"}"]`).checked = true;
  if (cap) {
    field("weekday_hours").value = String(cap.mon ?? 0);
    field("weekend_hours").value = String(cap.sat ?? 0);
  }
  syncCapacity();
}

function weeklyTotal(capacity) {
  return Object.values(capacity).reduce((sum, h) => sum + h, 0);
}

function formatHours(value) {
  return Number.isInteger(value) ? String(value) : value.toLocaleString("id-ID", { maximumFractionDigits: 1 });
}

function syncCapacity() {
  const on = capacityMode() === "atur";
  ui.capacity.hidden = !on;
  if (!on) return;
  const wd = hours("weekday_hours");
  const we = hours("weekend_hours");
  ui.total.textContent = Number.isFinite(wd) && Number.isFinite(we)
    ? `Total ${formatHours(wd * 5 + we * 2)} jam per minggu.`
    : "Isi kedua kolom untuk melihat total per minggu.";
}

/* ------------------------------------------------------------- review */
function summaryRows(doc) {
  const p = doc.profile;
  const cap = doc.capacity;
  const capText = cap
    ? `${formatHours(cap.mon ?? 0)} jam/hari kerja, ${formatHours(cap.sat ?? 0)} jam/hari akhir pekan (${formatHours(weeklyTotal(cap))} jam per minggu)`
    : "Atur nanti — modul memakai nilai bawaan";
  return [
    ["Nama panggilan", p.display_name],
    ["Program studi", p.program],
    ["Angkatan", p.cohort],
    ["Semester", p.term ? `Semester ${p.term}` : null],
    ["Kapasitas belajar", capText],
  ];
}

function renderSummary(list, doc, { editable = false } = {}) {
  list.replaceChildren();
  summaryRows(doc).forEach(([label, value], index) => {
    const row = document.createElement("div");
    row.className = "ringkasan__row";
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    const span = document.createElement("span");
    span.textContent = value || "Belum diisi";
    if (!value) span.className = "ringkasan__kosong";
    dd.append(span);
    if (editable) {
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "ringkasan__ubah";
      edit.dataset.goto = index < 4 ? "1" : "2";
      edit.textContent = "Ubah";
      const sr = document.createElement("span");
      sr.className = "visually-hidden";
      sr.textContent = ` ${label.toLowerCase()}`;
      edit.append(sr);
      dd.append(edit);
    }
    row.append(dt, dd);
    list.append(row);
  });
}

function previewDoc() {
  const doc = structuredClone(flow.stored);
  apply(doc);
  return doc;
}

/* ---------------------------------------------------------- navigation */
function showStep(step, { focus = true, say = true } = {}) {
  flow.step = step;
  ui.form.querySelectorAll("[data-step]").forEach((el) => {
    el.hidden = Number(el.dataset.step) !== step;
  });
  panel.querySelectorAll("[data-step-marker]").forEach((el) => {
    const n = Number(el.dataset.stepMarker);
    el.toggleAttribute("data-done", n < step);
    if (n === step) el.setAttribute("aria-current", "step");
    else el.removeAttribute("aria-current");
  });
  ui.back.hidden = step === 1;
  const last = step === STEPS.length;
  ui.next.querySelector("span").textContent = last ? (flow.editing ? "Simpan perubahan" : "Mulai ruang pribadi") : "Lanjut";
  ui.skip.querySelector("span").textContent = flow.editing ? "Batal" : "Lewati dulu";
  if (last) renderSummary(ui.review, previewDoc(), { editable: true });
  if (focus) ui.form.querySelector(`[data-step="${step}"] .step__title`).focus();
  if (say) announce(`Langkah ${step} dari ${STEPS.length}: ${STEPS[step - 1]}.`);
}

function showView(name) {
  ui.wizard.hidden = name !== "wizard";
  ui.done.hidden = name !== "done";
}

function showDone({ focus = true } = {}) {
  const skipped = flow.status === "skipped";
  ui.doneTitle.textContent = skipped ? "Onboarding dilewati." : "Ruang pribadimu siap.";
  ui.doneText.textContent = skipped
    ? "Tidak masalah. Kamu bisa melengkapinya kapan saja; yang sudah diisi tetap tersimpan di browser ini."
    : "Jawabanmu tersimpan di browser ini dan bisa diubah kapan saja.";
  renderSummary(ui.doneReview, flow.stored);
  showView("done");
  if (focus) ui.doneTitle.focus();
}

/* --------------------------------------------------------------- saving */
function persist(mutator) {
  const result = update(mutator);
  if (!result.ok) {
    const code = result.error?.code;
    const title = code === "storage_full"
      ? "Penyimpanan browser penuh. Jawaban belum tersimpan."
      : code === "existing_data_unreadable"
        ? "Data lama tidak bisa dibaca, jadi tidak ditimpa."
        : "Jawaban belum tersimpan.";
    const body = code === "storage_full"
      ? "Kosongkan sebagian penyimpanan browser untuk situs ini, lalu coba lagi."
      : result.error?.message || "Coba lagi sebentar lagi.";
    showAlert(title, body);
    return false;
  }
  clearAlert();
  flow.stored = result.state;
  flow.status = result.state.onboarding.status;
  return true;
}

const stamp = () => new Date().toISOString();

function saveDraft(step) {
  if (flow.editing) return true; // edits to a finished onboarding are saved on finish only
  return persist((doc) => {
    apply(doc);
    doc.onboarding = { status: "in_progress", step, updated_at: stamp() };
  });
}

function finish() {
  const ok = persist((doc) => {
    apply(doc);
    doc.onboarding = { status: "completed", step: null, updated_at: stamp() };
  });
  if (ok) {
    flow.editing = false;
    showDone();
    announce("Tersimpan. Ruang pribadimu siap.");
  }
}

function skip() {
  if (flow.editing) {
    flow.editing = false;
    fill(flow.stored);
    flow.capacityTouched = false;
    showDone();
    announce("Perubahan dibatalkan.");
    return;
  }
  // Keep what is valid on the current step; never block skipping on an error.
  const valid = !validate(flow.step);
  const ok = persist((doc) => {
    if (valid) apply(doc);
    doc.onboarding = { status: "skipped", step: null, updated_at: stamp() };
  });
  if (ok) {
    showDone();
    announce("Onboarding dilewati.");
  }
}

/* --------------------------------------------------------------- events */
function bind() {
  ui.form.addEventListener("submit", (event) => {
    event.preventDefault();
    const invalid = validate(flow.step);
    if (invalid) {
      invalid.focus();
      announce("Periksa kolom yang ditandai.");
      return;
    }
    if (flow.step < STEPS.length) {
      if (saveDraft(flow.step + 1)) showStep(flow.step + 1);
    } else {
      finish();
    }
  });
  ui.back.addEventListener("click", () => {
    if (flow.step > 1) {
      if (!validate(flow.step) && !flow.editing) saveDraft(flow.step - 1);
      showStep(flow.step - 1);
    }
  });
  ui.skip.addEventListener("click", skip);
  ui.form.addEventListener("change", (event) => {
    const name = event.target.name;
    if (name === "capacity_mode" || name === "weekday_hours" || name === "weekend_hours") flow.capacityTouched = true;
    if (name === "capacity_mode") syncCapacity();
    if (event.target.getAttribute("aria-invalid")) validate(flow.step);
  });
  ui.form.addEventListener("input", (event) => {
    if (event.target.name === "weekday_hours" || event.target.name === "weekend_hours") {
      flow.capacityTouched = true;
      syncCapacity();
    }
  });
  ui.review.addEventListener("click", (event) => {
    const target = event.target.closest("[data-goto]");
    if (target) showStep(Number(target.dataset.goto));
  });
  panel.querySelector('[data-action="edit"]').addEventListener("click", () => {
    flow.editing = true;
    flow.capacityTouched = false;
    fill(flow.stored);
    showView("wizard");
    showStep(1);
  });
}

/* ------------------------------------------------------------------ start */
function start() {
  if (!panel || !ui.form) return;
  bind();
  const result = load();
  if (!result.ok) {
    const code = result.error?.code;
    if (code === "storage_unavailable") {
      showAlert("Penyimpanan browser tidak tersedia.", "Orbit menyimpan ruang pribadi di browser. Izinkan penyimpanan situs (atau keluar dari mode privat yang ketat), lalu muat ulang halaman ini.");
    } else {
      showAlert("Data pribadi yang tersimpan tidak bisa dibaca.", `${result.error?.message || ""} Orbit tidak mengubah atau menimpanya. Pengaturan untuk mengekspor atau mengatur ulang data hadir bersama ruang kerja.`, "warning");
    }
    showView("none");
    return;
  }
  flow.stored = result.state;
  flow.status = result.state.onboarding.status;
  fill(result.state);
  if (flow.status === "completed" || flow.status === "skipped") {
    showDone({ focus: false });
    return;
  }
  showView("wizard");
  const resume = flow.status === "in_progress" ? Math.min(Math.max(result.state.onboarding.step || 1, 1), STEPS.length) : 1;
  showStep(resume, { focus: false, say: false });
  if (flow.status === "in_progress") announce(`Melanjutkan dari langkah ${resume}: ${STEPS[resume - 1]}.`);
}

function startScene() {
  const sceneEl = document.querySelector(".entry__art [data-scene]");
  const toggle = document.querySelector(".entry__art [data-scene-toggle]");
  if (!sceneEl) return;
  const label = toggle?.querySelector("[data-scene-toggle-label]");
  const render = (state) => {
    if (!toggle) return;
    toggle.hidden = state === "static" || state === "reduced";
    toggle.toggleAttribute("data-paused", state === "paused");
    if (label) label.textContent = state === "paused" ? "Putar animasi" : "Jeda animasi";
  };
  const scene = mountScene(sceneEl, { onState: render });
  if (scene && toggle) {
    render(scene.state);
    toggle.addEventListener("click", () => scene.toggle());
  }
}

try {
  start();
} catch (error) {
  console.error("[orbit] onboarding gagal dimuat", error);
  showAlert("Halaman ini gagal dimuat.", "Muat ulang halaman. Data yang sudah tersimpan tidak diubah.");
}
try {
  startScene();
} catch (error) {
  console.warn("[orbit] adegan tetap statis:", error);
}
