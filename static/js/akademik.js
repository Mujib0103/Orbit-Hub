import { mountScene } from "./cosmos.js";

function siapkanPlanet() {
  const tombol = document.querySelector("[data-scene-toggle]");
  if (!tombol) return;
  const label = tombol.querySelector("[data-scene-toggle-label]");
  const tampilkan = (state) => {
    tombol.hidden = state === "static" || state === "reduced";
    tombol.toggleAttribute("data-paused", state === "paused");
    label.textContent = state === "paused" ? "Putar animasi" : "Jeda animasi";
    tombol.title = label.textContent;
  };
  const scene = mountScene(document.getElementById(tombol.getAttribute("aria-controls")), { onState: tampilkan });
  if (scene) {
    tampilkan(scene.state);
    tombol.addEventListener("click", () => scene.toggle());
  }
}

function siapkanIlustrasi() {
  const lab = document.querySelector("[data-lab]");
  if (!lab) return;
  lab.addEventListener("click", (event) => {
    const link = event.target.closest("[data-choice]");
    if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    event.preventDefault();
    const id = link.dataset.choice;
    for (const item of lab.querySelectorAll("[data-choice]")) {
      if (item === link) item.setAttribute("aria-current", "true");
      else item.removeAttribute("aria-current");
    }
    for (const item of lab.querySelectorAll("[data-result], [data-note]")) {
      item.hidden = (item.dataset.result || item.dataset.note) !== id;
    }
    history.replaceState(null, "", link.href);
  });
}

function siapkanLogin() {
  const form = document.querySelector("[data-login-form]");
  if (!form) return;
  const toggle = form.querySelector("[data-reveal-password]");
  const input = form.elements.password;
  toggle.hidden = false;
  toggle.addEventListener("click", () => {
    const lihat = input.type === "password";
    input.type = lihat ? "text" : "password";
    toggle.textContent = lihat ? "Tutup" : "Lihat";
    toggle.setAttribute("aria-pressed", String(lihat));
  });
  const submit = form.querySelector("[type=submit]");
  const label = submit.querySelector("span");
  const siap = label.textContent;
  form.addEventListener("submit", () => {
    submit.disabled = true;
    submit.setAttribute("aria-busy", "true");
    label.textContent = "Memverifikasi akun…";
  });
  window.addEventListener("pageshow", () => {
    submit.disabled = false;
    submit.removeAttribute("aria-busy");
    label.textContent = siap;
  });
}

siapkanIlustrasi();
siapkanLogin();
siapkanPlanet();
