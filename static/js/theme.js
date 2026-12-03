/**
 * Orbit Hub — theme preference (ES module).
 *
 * Works with theme-boot.js, which already applied the theme before paint.
 * This module wires up the controls and keeps every open tab in sync.
 *
 * Controls:
 *   <button data-theme-option="terang|malam|sistem" aria-pressed="…">  (current)
 *   <button data-mode="terang|malam" aria-pressed="…">                  (legacy, still supported)
 */

export const THEME_KEY = "orbit-hub.tema";
export const THEME_PREFERENCES = Object.freeze(["malam", "terang", "sistem"]);
export const DEFAULT_PREFERENCE = "malam";

const THEME_COLORS = { malam: "#080912", terang: "#f6f4fa" };
const root = document.documentElement;
const lightQuery = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : null;

function readStored() {
  try {
    return window.localStorage.getItem(THEME_KEY);
  } catch {
    return null;
  }
}

function writeStored(value) {
  try {
    window.localStorage.setItem(THEME_KEY, value);
    return true;
  } catch {
    return false; // The choice still applies to this page.
  }
}

/** Normalise any stored or requested value to a known preference. */
export function normalisePreference(value) {
  return THEME_PREFERENCES.includes(value) ? value : DEFAULT_PREFERENCE;
}

/** Turn a preference into the theme that is actually displayed. */
export function resolveTheme(preference) {
  const pref = normalisePreference(preference);
  if (pref !== "sistem") return pref;
  return lightQuery && lightQuery.matches ? "terang" : "malam";
}

export function getPreference() {
  return normalisePreference(root.dataset.temaPilihan || readStored());
}

export function getTheme() {
  return root.dataset.tema === "terang" ? "terang" : "malam";
}

function syncControls(preference, theme) {
  document.querySelectorAll("[data-theme-option]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.themeOption === preference));
  });
  // Legacy two-state buttons reflect the visible theme.
  document.querySelectorAll("[data-mode]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.mode === theme));
  });
}

/**
 * Apply a preference. Pass { persist: true } when the user chose it.
 * Dispatches "orbit:theme-change" on window with { preference, theme }.
 */
export function applyTheme(preference, { persist = false } = {}) {
  const pref = normalisePreference(preference);
  const theme = resolveTheme(pref);
  const changed = root.dataset.tema !== theme || root.dataset.temaPilihan !== pref;

  root.dataset.temaPilihan = pref;
  root.dataset.tema = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", THEME_COLORS[theme]);
  syncControls(pref, theme);
  if (persist) writeStored(pref);
  if (changed) {
    window.dispatchEvent(new CustomEvent("orbit:theme-change", { detail: { preference: pref, theme } }));
  }
  return { preference: pref, theme };
}

let initialised = false;

export function initTheme() {
  if (initialised) {
    syncControls(getPreference(), getTheme());
    return;
  }
  initialised = true;

  // Event delegation: controls added later (dialogs, menus) work too.
  document.addEventListener("click", (event) => {
    const target = event.target instanceof Element ? event.target : null;
    const option = target?.closest("[data-theme-option]");
    if (option) {
      applyTheme(option.dataset.themeOption, { persist: true });
      return;
    }
    const legacy = target?.closest("[data-mode]");
    if (legacy && (legacy.dataset.mode === "terang" || legacy.dataset.mode === "malam")) {
      applyTheme(legacy.dataset.mode, { persist: true });
    }
  });

  // "Ikuti sistem": follow OS changes live.
  lightQuery?.addEventListener?.("change", () => {
    if (getPreference() === "sistem") applyTheme("sistem");
  });

  // Another tab changed the preference (or cleared storage).
  window.addEventListener("storage", (event) => {
    if (event.key === THEME_KEY || event.key === null) applyTheme(readStored());
  });

  // Returning through the back/forward cache: re-read the stored value.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) applyTheme(readStored());
  });

  applyTheme(getPreference());
}
