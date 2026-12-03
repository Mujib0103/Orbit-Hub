/**
 * Orbit Hub — shared entry module, loaded on every page by
 * templates/layouts/document.html as <script type="module">.
 *
 * Module pages add their own script in {% block skrip %} and import what they
 * need, for example:
 *
 *   import { toast } from "../ui.js";
 *   import { load, update } from "../storage.js";
 */
import { initTheme } from "./theme.js";
import { initUI } from "./ui.js";

try {
  initTheme();
} catch (error) {
  console.error("[orbit] tema gagal dijalankan", error);
}
initUI();
