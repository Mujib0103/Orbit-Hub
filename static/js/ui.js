/**
 * Orbit Hub — shared interface behaviour (ES module).
 *
 * Every behaviour is opt-in through data attributes, is safe to call twice,
 * and does nothing if its markup is absent. Content always works without
 * JavaScript; these functions only enhance it.
 *
 *   Menu:    [data-menu-root] > button[data-menu-toggle][aria-controls]
 *   Dialog:  button[data-dialog-open="dialog-id"], button[data-dialog-close]
 *   Tabs:    [data-tabs] > [role=tablist] > [role=tab][aria-controls]
 *   Toast:   toast("Tersimpan.", { tone: "success" })
 *            or <button data-toast="Pesan" data-toast-tone="info">
 */

const bound = new WeakSet();

/** Mark an element as initialised; returns false if it already was. */
function once(element, key) {
  if (!element || element.dataset[key] === "true") return false;
  element.dataset[key] = "true";
  return true;
}

/* ==========================================================================
   Compact header menu (disclosure)
   ========================================================================== */
export function initMenus(scope = document) {
  scope.querySelectorAll("[data-menu-toggle]").forEach((toggle) => {
    if (!once(toggle, "menuReady")) return;
    const root = toggle.closest("[data-menu-root]");
    const panel = document.getElementById(toggle.getAttribute("aria-controls") || "");
    if (!root || !panel) return;

    // The menu button only exists below this width (see layout.css).
    const compact = window.matchMedia("(max-width: 56rem)");

    const setOpen = (open, { returnFocus = false } = {}) => {
      root.dataset.menu = open ? "open" : "closed";
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "Tutup menu" : "Buka menu");
      if (!open && returnFocus) toggle.focus();
    };

    setOpen(false);

    toggle.addEventListener("click", () => {
      const open = toggle.getAttribute("aria-expanded") !== "true";
      setOpen(open);
      if (open) panel.querySelector("a, button")?.focus();
    });

    root.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
        event.preventDefault();
        setOpen(false, { returnFocus: true });
      }
    });

    // Following a link (including same-page anchors) closes the menu.
    panel.addEventListener("click", (event) => {
      if (event.target instanceof Element && event.target.closest("a")) setOpen(false);
    });

    // Click or focus outside closes it.
    document.addEventListener("pointerdown", (event) => {
      if (toggle.getAttribute("aria-expanded") === "true" && !root.contains(event.target)) setOpen(false);
    });
    root.addEventListener("focusout", (event) => {
      if (compact.matches && event.relatedTarget && !root.contains(event.relatedTarget)) setOpen(false);
    });

    compact.addEventListener?.("change", () => setOpen(false));
  });
}

/* ==========================================================================
   Dialogs and drawers (native <dialog>)
   ========================================================================== */
const openers = new WeakMap();

export function openDialog(dialog, opener = document.activeElement) {
  if (!(dialog instanceof HTMLDialogElement) || dialog.open) return;
  openers.set(dialog, opener);
  if (typeof dialog.showModal === "function") {
    dialog.showModal();
  } else {
    dialog.setAttribute("open", ""); // Very old browsers: non-modal fallback.
  }
  // Initial focus: [autofocus], else the first field, else the first footer
  // action (put the safe choice, e.g. "Batal", first), else any button.
  const target =
    dialog.querySelector("[autofocus]") ||
    dialog.querySelector("input:not([type=hidden]), select, textarea") ||
    dialog.querySelector(".dialog__footer button") ||
    dialog.querySelector("button");
  target?.focus();
}

export function closeDialog(dialog, returnValue = "") {
  if (!(dialog instanceof HTMLDialogElement) || !dialog.open) return;
  if (typeof dialog.close === "function") dialog.close(returnValue);
  else dialog.removeAttribute("open");
}

function bindDialog(dialog) {
  if (bound.has(dialog)) return;
  bound.add(dialog);

  dialog.addEventListener("close", () => {
    const opener = openers.get(dialog);
    if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
  });

  // Clicking the backdrop (outside the dialog box) closes it.
  dialog.addEventListener("click", (event) => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    const inside = event.clientX >= box.left && event.clientX <= box.right && event.clientY >= box.top && event.clientY <= box.bottom;
    if (!inside) closeDialog(dialog, "cancel");
  });
}

export function initDialogs(scope = document) {
  scope.querySelectorAll("dialog").forEach(bindDialog);
  if (!once(document.documentElement, "dialogsReady")) return;

  document.addEventListener("click", (event) => {
    const target = event.target instanceof Element ? event.target : null;
    const opener = target?.closest("[data-dialog-open]");
    if (opener) {
      const dialog = document.getElementById(opener.getAttribute("data-dialog-open"));
      if (dialog instanceof HTMLDialogElement) {
        bindDialog(dialog);
        openDialog(dialog, opener);
      }
      return;
    }
    const closer = target?.closest("[data-dialog-close]");
    if (closer) closeDialog(closer.closest("dialog"), closer.getAttribute("data-dialog-close") || "cancel");
  });
}

/* ==========================================================================
   Toasts
   ========================================================================== */
const TONE_ICONS = {
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  success: '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.5 2.5 2.5 4.5-5.5"/>',
  warning: '<path d="M12 4 21 19.5H3Z"/><path d="M12 10v4M12 17h.01"/>',
  danger: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/>',
};

function toastRegion() {
  let region = document.getElementById("toast-region");
  if (!region) {
    region = document.createElement("div");
    region.id = "toast-region";
    region.className = "toast-region";
    region.setAttribute("aria-live", "polite");
    document.body.append(region);
  }
  return region;
}

/**
 * Show a short message. Text only (never HTML), so it is safe for user data.
 * Errors ("danger") stay until closed and are announced assertively.
 * Returns a function that dismisses the toast.
 */
export function toast(message, { tone = "info", timeout = 5000 } = {}) {
  const safeTone = Object.hasOwn(TONE_ICONS, tone) ? tone : "info";
  const region = toastRegion();
  const item = document.createElement("div");
  item.className = "toast";
  item.dataset.tone = safeTone;
  if (safeTone === "danger") item.setAttribute("role", "alert");

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = TONE_ICONS[safeTone]; // Static, trusted markup only.

  const text = document.createElement("p");
  text.textContent = String(message);

  const close = document.createElement("button");
  close.type = "button";
  close.className = "icon-button";
  close.setAttribute("aria-label", "Tutup notifikasi");
  close.innerHTML = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';

  item.append(svg, text, close);
  region.append(item);

  let timer = null;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const dismiss = () => {
    clearTimeout(timer);
    if (!item.isConnected) return;
    if (reduce) {
      item.remove();
      return;
    }
    item.dataset.leaving = "true";
    item.addEventListener("transitionend", () => item.remove(), { once: true });
    setTimeout(() => item.remove(), 400); // In case transitionend never fires.
  };
  const schedule = () => {
    clearTimeout(timer);
    if (safeTone !== "danger" && timeout > 0) timer = setTimeout(dismiss, timeout);
  };

  close.addEventListener("click", dismiss);
  // Pause while the user reads or interacts with it (WCAG 2.2.1).
  item.addEventListener("pointerenter", () => clearTimeout(timer));
  item.addEventListener("pointerleave", schedule);
  item.addEventListener("focusin", () => clearTimeout(timer));
  item.addEventListener("focusout", schedule);
  schedule();
  return dismiss;
}

export function initToastTriggers() {
  if (!once(document.documentElement, "toastReady")) return;
  document.addEventListener("click", (event) => {
    const trigger = event.target instanceof Element ? event.target.closest("[data-toast]") : null;
    if (trigger) toast(trigger.getAttribute("data-toast"), { tone: trigger.getAttribute("data-toast-tone") || "info" });
  });
}

/* ==========================================================================
   Declarative confirmation (v4.0, L-10): <form data-confirm="…"> or
   <button data-confirm="…"> asks before submitting. Replaces inline
   onsubmit/onclick="return confirm(…)", which a strict CSP would block.
   Capture phase on document, so a cancelled submit never reaches the
   page's own submit handlers (e.g. fetch-based forms).
   ========================================================================== */
export function initConfirm() {
  if (!once(document.documentElement, "confirmReady")) return;
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    const message = event.submitter?.getAttribute("data-confirm") || form.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true);
}

/* ==========================================================================
   Tabs (automatic activation, roving tabindex)
   ========================================================================== */
export function initTabs(scope = document) {
  scope.querySelectorAll("[data-tabs]").forEach((container) => {
    if (!once(container, "tabsReady")) return;
    const tabs = [...container.querySelectorAll('[role="tab"]')].filter((tab) => document.getElementById(tab.getAttribute("aria-controls") || ""));
    if (!tabs.length) return;

    const select = (tab, { focus = false } = {}) => {
      tabs.forEach((other) => {
        const selected = other === tab;
        other.setAttribute("aria-selected", String(selected));
        other.tabIndex = selected ? 0 : -1;
        const panel = document.getElementById(other.getAttribute("aria-controls"));
        if (panel) panel.hidden = !selected;
      });
      if (focus) tab.focus();
      container.dispatchEvent(new CustomEvent("orbit:tab-change", { detail: { tab }, bubbles: true }));
    };

    container.querySelector('[role="tablist"]')?.removeAttribute("hidden");
    const initial = tabs.find((tab) => tab.getAttribute("aria-selected") === "true") || tabs[0];
    select(initial);

    tabs.forEach((tab, index) => {
      tab.addEventListener("click", () => select(tab));
      tab.addEventListener("keydown", (event) => {
        const last = tabs.length - 1;
        const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: last }[event.key];
        if (next === undefined) return;
        event.preventDefault();
        select(tabs[(next + tabs.length) % tabs.length], { focus: true });
      });
    });
  });
}

/* ==========================================================================
   Entry point
   ========================================================================== */
export function initUI(scope = document) {
  for (const init of [initMenus, initDialogs, initTabs, initToastTriggers, initConfirm]) {
    try {
      init(scope);
    } catch (error) {
      // One broken widget must not stop the others.
      console.error(`[orbit] ${init.name} gagal dijalankan`, error);
    }
  }
}
