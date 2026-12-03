/*
 * Orbit Hub — theme boot (classic script, loaded in <head> BEFORE the CSS).
 *
 * It must stay tiny and synchronous: it decides the theme before the first
 * paint so the page never flashes the wrong colors.
 *
 *   localStorage "orbit-hub.tema" = "malam" | "terang" | "sistem"
 *   <html data-tema-pilihan>      = the stored preference
 *   <html data-tema>              = the theme actually shown ("malam"|"terang")
 *
 * Old values ("malam", "terang") written by earlier versions remain valid.
 * Without a stored preference the site keeps its original default: "malam".
 */
(function () {
  "use strict";
  var root = document.documentElement;
  var preference = null;

  root.classList.add("con-js");

  try {
    preference = window.localStorage.getItem("orbit-hub.tema");
  } catch (error) {
    preference = null; // Storage blocked (private mode, policy): use the default.
  }

  if (preference !== "malam" && preference !== "terang" && preference !== "sistem") {
    preference = "malam";
  }

  var theme = preference;
  if (preference === "sistem") {
    var prefersLight = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches;
    theme = prefersLight ? "terang" : "malam";
  }

  root.setAttribute("data-tema-pilihan", preference);
  root.setAttribute("data-tema", theme);

  var meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute("content", theme === "terang" ? "#f6f4fa" : "#080912");
  }
})();
