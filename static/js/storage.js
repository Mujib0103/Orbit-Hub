/**
 * Orbit Hub — personal storage contract, version 1 (ES module).
 *
 * All personal data for the personal (no-account) mode lives in ONE
 * versioned LocalStorage document. Modules read and write it only through
 * this file so that validation, backups and versioning stay in one place.
 *
 *   Key:      "orbit-hub.personal.v1"
 *   Backup:   "orbit-hub.personal.v1.backup" (written before import/reset)
 *   Demo:     "orbit-hub.demo.v1" (reserved; demo data never goes in the personal key)
 *   Legacy:   "orbit-hub.tema", "orbit-hub.tersimpan" — unchanged and NOT migrated
 *
 * LocalStorage is per browser and per site. It is not an account, it is not
 * encrypted, and clearing site data deletes it. Never store passwords,
 * tokens, official transcript files or other sensitive records here.
 *
 * Academic calculations do NOT happen here; they belong to the Python
 * modules. This file only keeps the user's inputs safe between visits.
 *
 * Full field reference: docs/FRONTEND_FOUNDATION.md ("Personal storage").
 */

export const STORAGE_KEYS = Object.freeze({
  personal: "orbit-hub.personal.v1",
  backup: "orbit-hub.personal.v1.backup",
  demo: "orbit-hub.demo.v1",
  theme: "orbit-hub.tema",
  bookmarks: "orbit-hub.tersimpan",
});

export const SCHEMA_ID = "orbit-hub.personal";
export const SCHEMA_VERSION = 1;
export const MAX_IMPORT_BYTES = 512 * 1024;
export const MAX_RECORDS = 2000;
export const MAX_TEXT = 120;
export const DEFAULT_TIMEZONE = "Asia/Jakarta";

/** One course-status vocabulary for every module (PRD RM-03 "current" = in_progress). */
export const COURSE_STATUSES = Object.freeze(["unknown", "not_started", "planned", "in_progress", "passed"]);
export const ONBOARDING_STATUSES = Object.freeze(["not_started", "in_progress", "completed", "skipped"]);
export const WEEKDAYS = Object.freeze(["mon", "tue", "wed", "thu", "fri", "sat", "sun"]);
export const CHANGE_EVENT = "orbit:personal-change";

const TOP_LEVEL_KEYS = ["schema", "version", "created_at", "updated_at", "profile", "onboarding", "capacity", "grade", "roadmap", "planner"];
const PROFILE_KEYS = ["display_name", "program", "cohort", "curriculum_version", "term", "timezone"];
/** Arrays of records owned by modules; every record needs a unique string "id". */
const RECORD_COLLECTIONS = { grade: ["records", "scenarios"], planner: ["tasks", "reviews"] };
const FORBIDDEN_KEYS = new Set(["__proto__", "constructor", "prototype"]);
const ID_PATTERN = /^[A-Za-z0-9._:-]{1,64}$/;

/**
 * Version upgrades. When v2 is introduced add `1: (data) => ({ ...data, version: 2, ... })`
 * and bump SCHEMA_VERSION. Never edit a stored document in place without a migration.
 */
const MIGRATIONS = {};

/* ---------- Small helpers ----------------------------------------------- */
const isPlainObject = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
const isIsoDate = (value) => typeof value === "string" && value.length <= 40 && Number.isFinite(Date.parse(value));
const clone = (value) => JSON.parse(JSON.stringify(value));

function storageError(code, message, details) {
  return details ? { code, message, details } : { code, message };
}

function defaultStorage() {
  try {
    return window.localStorage;
  } catch {
    return null; // Blocked by browser settings.
  }
}

/** Opaque, collision-resistant id for new records, e.g. "task_3f2a…". */
export function createId(prefix = "rec") {
  const random = globalThis.crypto?.randomUUID?.() ?? `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`;
  return `${prefix}_${random.replaceAll("-", "").slice(0, 20)}`;
}

/* ---------- Shape --------------------------------------------------------- */
export function createEmptyState(now = new Date()) {
  const timestamp = now.toISOString();
  return {
    schema: SCHEMA_ID,
    version: SCHEMA_VERSION,
    created_at: timestamp,
    updated_at: timestamp,
    profile: {
      display_name: null,
      program: null,
      cohort: null,
      curriculum_version: null,
      term: null,
      timezone: DEFAULT_TIMEZONE,
    },
    onboarding: { status: "not_started", step: null, updated_at: null },
    capacity: null, // null = not set; modules show their documented default and say so
    grade: { scale: null, records: [], scenarios: [] },
    roadmap: { curriculum: null, course_statuses: {} },
    planner: { tasks: [], reviews: [] },
  };
}

/* ---------- Validation ---------------------------------------------------- */
/**
 * Check the document envelope and the shared fields. Module-specific record
 * fields are validated by each module (in Python for calculations).
 * Returns { ok, errors: [{ path, code, message }] }.
 */
export function validateState(state) {
  const errors = [];
  const fail = (path, code, message) => errors.push({ path, code, message });

  if (!isPlainObject(state)) {
    fail("", "not_object", "Data harus berupa objek JSON.");
    return { ok: false, errors };
  }
  if (state.schema !== SCHEMA_ID) fail("schema", "wrong_schema", "Berkas ini bukan data Orbit Hub.");
  if (state.version !== SCHEMA_VERSION) fail("version", "wrong_version", `Versi data harus ${SCHEMA_VERSION}.`);
  for (const key of Object.keys(state)) {
    if (!TOP_LEVEL_KEYS.includes(key)) fail(key, "unknown_field", `Kolom "${key}" tidak dikenal.`);
  }
  for (const key of ["created_at", "updated_at"]) {
    if (!isIsoDate(state[key])) fail(key, "invalid_date", "Tanggal harus berformat ISO 8601.");
  }

  // profile
  if (!isPlainObject(state.profile)) {
    fail("profile", "not_object", "Profil harus berupa objek.");
  } else {
    for (const key of Object.keys(state.profile)) {
      if (!PROFILE_KEYS.includes(key)) fail(`profile.${key}`, "unknown_field", `Kolom profil "${key}" tidak dikenal.`);
    }
    for (const key of PROFILE_KEYS) {
      const value = state.profile[key];
      if (key === "timezone") {
        if (typeof value !== "string" || !value || value.length > 64) fail("profile.timezone", "invalid_timezone", "Zona waktu tidak valid.");
      } else if (value !== null && (typeof value !== "string" || value.length > MAX_TEXT)) {
        fail(`profile.${key}`, "invalid_text", `Isi teks maksimal ${MAX_TEXT} karakter atau kosong.`);
      }
    }
  }

  // onboarding
  const onboarding = state.onboarding;
  if (!isPlainObject(onboarding)) {
    fail("onboarding", "not_object", "Status orientasi harus berupa objek.");
  } else {
    if (!ONBOARDING_STATUSES.includes(onboarding.status)) fail("onboarding.status", "invalid_enum", "Status orientasi tidak dikenal.");
    if (onboarding.step !== null && !(Number.isInteger(onboarding.step) && onboarding.step >= 0 && onboarding.step <= 20)) {
      fail("onboarding.step", "invalid_number", "Langkah orientasi harus bilangan bulat 0–20 atau kosong.");
    }
    if (onboarding.updated_at !== null && !isIsoDate(onboarding.updated_at)) fail("onboarding.updated_at", "invalid_date", "Tanggal tidak valid.");
  }

  // capacity: null or hours per weekday, 0–24
  if (state.capacity !== null) {
    if (!isPlainObject(state.capacity)) {
      fail("capacity", "not_object", "Kapasitas harus berupa objek per hari atau kosong.");
    } else {
      for (const key of Object.keys(state.capacity)) {
        if (!WEEKDAYS.includes(key)) fail(`capacity.${key}`, "unknown_field", `Hari "${key}" tidak dikenal.`);
      }
      for (const day of WEEKDAYS) {
        const hours = state.capacity[day];
        if (typeof hours !== "number" || !Number.isFinite(hours) || hours < 0 || hours > 24) {
          fail(`capacity.${day}`, "invalid_number", "Jam per hari harus angka 0–24.");
        }
      }
    }
  }

  // module sections
  for (const section of ["grade", "roadmap", "planner"]) {
    if (!isPlainObject(state[section])) fail(section, "not_object", `Bagian "${section}" harus berupa objek.`);
  }
  for (const [section, collections] of Object.entries(RECORD_COLLECTIONS)) {
    if (!isPlainObject(state[section])) continue;
    for (const name of collections) validateRecords(state[section][name], `${section}.${name}`, fail);
  }
  if (isPlainObject(state.grade) && state.grade.scale !== null && !isPlainObject(state.grade.scale)) {
    fail("grade.scale", "not_object", "Skala nilai harus berupa objek atau kosong.");
  }
  if (isPlainObject(state.roadmap)) {
    const { curriculum, course_statuses: statuses } = state.roadmap;
    if (curriculum !== null && !isPlainObject(curriculum)) fail("roadmap.curriculum", "not_object", "Kurikulum harus berupa objek atau kosong.");
    if (!isPlainObject(statuses)) {
      fail("roadmap.course_statuses", "not_object", "Status mata kuliah harus berupa objek.");
    } else {
      const entries = Object.entries(statuses);
      if (entries.length > MAX_RECORDS) fail("roadmap.course_statuses", "too_many", `Maksimal ${MAX_RECORDS} mata kuliah.`);
      for (const [courseId, status] of entries) {
        if (FORBIDDEN_KEYS.has(courseId) || !ID_PATTERN.test(courseId)) fail(`roadmap.course_statuses.${courseId}`, "invalid_id", "Kode mata kuliah tidak valid.");
        else if (!COURSE_STATUSES.includes(status)) fail(`roadmap.course_statuses.${courseId}`, "invalid_enum", `Status harus salah satu dari: ${COURSE_STATUSES.join(", ")}.`);
      }
    }
  }

  return { ok: errors.length === 0, errors };
}

function validateRecords(list, path, fail) {
  if (!Array.isArray(list)) {
    fail(path, "not_array", "Harus berupa daftar.");
    return;
  }
  if (list.length > MAX_RECORDS) fail(path, "too_many", `Maksimal ${MAX_RECORDS} entri.`);
  const seen = new Set();
  list.forEach((record, index) => {
    if (!isPlainObject(record)) {
      fail(`${path}[${index}]`, "not_object", "Setiap entri harus berupa objek.");
      return;
    }
    if (typeof record.id !== "string" || !ID_PATTERN.test(record.id)) {
      fail(`${path}[${index}].id`, "invalid_id", "Setiap entri butuh id teks 1–64 karakter (huruf, angka, . _ : -).");
    } else if (seen.has(record.id)) {
      fail(`${path}[${index}].id`, "duplicate_id", `Id "${record.id}" muncul lebih dari sekali.`);
    } else {
      seen.add(record.id);
    }
  });
}

/* ---------- Migration ----------------------------------------------------- */
export function migrate(data) {
  if (!isPlainObject(data) || data.schema !== SCHEMA_ID || !Number.isInteger(data.version)) {
    return { ok: false, error: storageError("unsupported", "Data tidak dikenali sebagai data Orbit Hub.") };
  }
  if (data.version > SCHEMA_VERSION) {
    return { ok: false, error: storageError("version_newer", "Data dibuat oleh versi Orbit Hub yang lebih baru. Data tidak diubah.") };
  }
  let current = clone(data);
  while (current.version < SCHEMA_VERSION) {
    const step = MIGRATIONS[current.version];
    if (!step) return { ok: false, error: storageError("unsupported", `Versi data ${current.version} tidak didukung.`) };
    current = step(current);
  }
  return { ok: true, state: current };
}

/** Parse + migrate + validate a JSON text. Never throws. */
export function parseDocument(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    return { ok: false, error: storageError("corrupt", "Data tersimpan rusak dan tidak bisa dibaca.") };
  }
  const migrated = migrate(data);
  if (!migrated.ok) return migrated;
  const checked = validateState(migrated.state);
  if (!checked.ok) return { ok: false, error: storageError("invalid", "Data tidak lolos validasi.", checked.errors) };
  return { ok: true, state: migrated.state };
}

/* ---------- Read / write ------------------------------------------------- */
/**
 * Load the personal document.
 *   { ok: true,  state, source: "stored" | "empty" }
 *   { ok: false, error, raw }  — nothing was changed; show a recoverable error
 *                                 and offer export of `raw` or an explicit reset.
 */
export function load({ storage = defaultStorage() } = {}) {
  if (!storage) return { ok: false, error: storageError("storage_unavailable", "Penyimpanan browser tidak tersedia."), raw: null };
  let raw;
  try {
    raw = storage.getItem(STORAGE_KEYS.personal);
  } catch {
    return { ok: false, error: storageError("storage_unavailable", "Penyimpanan browser tidak tersedia."), raw: null };
  }
  if (raw === null) return { ok: true, state: createEmptyState(), source: "empty" };
  const parsed = parseDocument(raw);
  return parsed.ok ? { ...parsed, source: "stored" } : { ...parsed, raw };
}

/**
 * Validate and write. Refuses to overwrite stored data that could not be read
 * unless { overwriteUnreadable: true } is passed after the user confirmed.
 *   { ok: true, state } | { ok: false, error }
 */
export function save(state, { storage = defaultStorage(), now = new Date(), overwriteUnreadable = false } = {}) {
  if (!storage) return { ok: false, error: storageError("storage_unavailable", "Penyimpanan browser tidak tersedia. Perubahan belum tersimpan.") };
  if (!overwriteUnreadable) {
    const existing = load({ storage });
    if (!existing.ok && existing.raw !== null) {
      return { ok: false, error: storageError("existing_data_unreadable", "Data lama tidak bisa dibaca, jadi tidak ditimpa. Ekspor atau atur ulang dulu.") };
    }
  }
  const next = { ...clone(state), updated_at: now.toISOString() };
  const checked = validateState(next);
  if (!checked.ok) return { ok: false, error: storageError("invalid", "Data tidak lolos validasi. Perubahan belum tersimpan.", checked.errors) };
  try {
    storage.setItem(STORAGE_KEYS.personal, JSON.stringify(next));
  } catch (error) {
    const full = error && (error.name === "QuotaExceededError" || error.code === 22);
    return {
      ok: false,
      error: full
        ? storageError("storage_full", "Penyimpanan browser penuh. Perubahan belum tersimpan.")
        : storageError("storage_unavailable", "Penyimpanan browser menolak perubahan. Perubahan belum tersimpan."),
    };
  }
  notify(next);
  return { ok: true, state: next };
}

/**
 * Load → change a copy → save. The mutator receives a draft and may return a
 * replacement. Returns the same shape as save(), or the load error.
 */
export function update(mutator, options = {}) {
  const current = load(options);
  if (!current.ok) return current;
  const draft = clone(current.state);
  const result = mutator(draft);
  return save(result === undefined ? draft : result, options);
}

/* ---------- Export / import / reset -------------------------------------- */
export function exportText(state) {
  return JSON.stringify(state, null, 2);
}

/** Trigger a JSON download in the browser. */
export function downloadExport(state, now = new Date()) {
  const blob = new Blob([exportText(state)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `orbit-hub-data-${now.toISOString().slice(0, 10)}.json`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

function countSummary(state) {
  return {
    grade_records: state.grade.records.length,
    grade_scenarios: state.grade.scenarios.length,
    course_statuses: Object.keys(state.roadmap.course_statuses).length,
    planner_tasks: state.planner.tasks.length,
    planner_reviews: state.planner.reviews.length,
  };
}

function compareCollections(current, incoming) {
  const result = { added: 0, identical: 0, conflicts: [] };
  for (const [section, names] of Object.entries(RECORD_COLLECTIONS)) {
    for (const name of names) {
      const existing = new Map(current[section][name].map((record) => [record.id, JSON.stringify(record)]));
      for (const record of incoming[section][name]) {
        if (!existing.has(record.id)) result.added += 1;
        else if (existing.get(record.id) === JSON.stringify(record)) result.identical += 1;
        else result.conflicts.push(`${section}.${name}:${record.id}`);
      }
    }
  }
  return result;
}

/**
 * Check an import WITHOUT writing anything. Show the summary to the user, then
 * call applyImport() with their explicit choice.
 */
export function previewImport(text, current = null) {
  if (typeof text !== "string") return { ok: false, error: storageError("not_text", "Berkas tidak bisa dibaca sebagai teks.") };
  const bytes = new TextEncoder().encode(text).length;
  if (bytes > MAX_IMPORT_BYTES) {
    return { ok: false, error: storageError("too_large", `Berkas terlalu besar (maksimal ${Math.round(MAX_IMPORT_BYTES / 1024)} KB).`) };
  }
  const parsed = parseDocument(text);
  if (!parsed.ok) return parsed;
  return {
    ok: true,
    incoming: parsed.state,
    summary: {
      incoming: countSummary(parsed.state),
      current: current ? countSummary(current) : null,
      merge: current ? compareCollections(current, parsed.state) : null,
    },
  };
}

/**
 * Merge without overwriting: keeps every current record, adds incoming records
 * with new ids, fills only empty profile/settings fields. Conflicting ids keep
 * the current version and are reported by previewImport().
 */
export function mergeStates(current, incoming) {
  const result = clone(current);
  for (const [section, names] of Object.entries(RECORD_COLLECTIONS)) {
    for (const name of names) {
      const ids = new Set(result[section][name].map((record) => record.id));
      for (const record of incoming[section][name]) {
        if (!ids.has(record.id)) result[section][name].push(clone(record));
      }
    }
  }
  for (const [courseId, status] of Object.entries(incoming.roadmap.course_statuses)) {
    if (!Object.hasOwn(result.roadmap.course_statuses, courseId)) result.roadmap.course_statuses[courseId] = status;
  }
  for (const key of PROFILE_KEYS) {
    if (result.profile[key] === null && incoming.profile[key] !== null) result.profile[key] = incoming.profile[key];
  }
  if (result.capacity === null) result.capacity = clone(incoming.capacity);
  if (result.grade.scale === null) result.grade.scale = clone(incoming.grade.scale);
  if (result.roadmap.curriculum === null) result.roadmap.curriculum = clone(incoming.roadmap.curriculum);
  return result;
}

function writeBackup(storage) {
  try {
    const raw = storage.getItem(STORAGE_KEYS.personal);
    if (raw !== null) storage.setItem(STORAGE_KEYS.backup, raw);
    return true;
  } catch {
    return false;
  }
}

/**
 * Apply a previewed import. mode: "replace" | "merge". The current stored
 * document is copied to the backup key first; if that fails, nothing changes.
 */
export function applyImport(incoming, { mode = "merge", storage = defaultStorage(), now } = {}) {
  if (mode !== "replace" && mode !== "merge") return { ok: false, error: storageError("invalid_mode", "Pilih gabungkan atau ganti.") };
  if (!storage) return { ok: false, error: storageError("storage_unavailable", "Penyimpanan browser tidak tersedia.") };
  const checked = validateState(incoming);
  if (!checked.ok) return { ok: false, error: storageError("invalid", "Data impor tidak valid.", checked.errors) };

  const current = load({ storage });
  if (mode === "merge" && !current.ok) return current;
  if (!writeBackup(storage)) return { ok: false, error: storageError("backup_failed", "Cadangan gagal dibuat, impor dibatalkan.") };

  const next = mode === "replace" ? clone(incoming) : mergeStates(current.state, incoming);
  return save(next, { storage, now, overwriteUnreadable: true });
}

/** Remove the personal document after the user confirmed. A backup is kept. */
export function reset({ storage = defaultStorage() } = {}) {
  if (!storage) return { ok: false, error: storageError("storage_unavailable", "Penyimpanan browser tidak tersedia.") };
  if (!writeBackup(storage)) return { ok: false, error: storageError("backup_failed", "Cadangan gagal dibuat, data tidak dihapus.") };
  try {
    storage.removeItem(STORAGE_KEYS.personal);
  } catch {
    return { ok: false, error: storageError("storage_unavailable", "Penyimpanan browser menolak perubahan.") };
  }
  notify(null);
  return { ok: true };
}

/** Raw text of the last backup (or null), e.g. to offer it as a download. */
export function readBackup({ storage = defaultStorage() } = {}) {
  try {
    return storage ? storage.getItem(STORAGE_KEYS.backup) : null;
  } catch {
    return null;
  }
}

/* ---------- Change notifications ----------------------------------------- */
function notify(state) {
  if (typeof window === "undefined" || typeof window.dispatchEvent !== "function") return;
  window.dispatchEvent(new CustomEvent(CHANGE_EVENT, { detail: { state } }));
}

/**
 * Call `listener(loadResult)` when the personal document changes in this tab
 * or another tab. Returns an unsubscribe function.
 */
export function subscribe(listener, options = {}) {
  const onLocal = () => listener(load(options));
  const onStorage = (event) => {
    if (event.key === STORAGE_KEYS.personal || event.key === null) listener(load(options));
  };
  window.addEventListener(CHANGE_EVENT, onLocal);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onLocal);
    window.removeEventListener("storage", onStorage);
  };
}
