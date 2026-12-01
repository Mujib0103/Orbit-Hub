(() => {
  "use strict";
  const root = document.documentElement;
  const KUNCI_TEMA = "orbit-hub.tema";
  const KUNCI_SIMPAN = "orbit-hub.tersimpan";

  function baca(kunci) {
    try { return localStorage.getItem(kunci); } catch { return null; }
  }
  function tulis(kunci, nilai) {
    try { localStorage.setItem(kunci, nilai); } catch { /* Pilihan tetap bekerja di halaman ini. */ }
  }
  function terapkanTema(nilai) {
    const tema = nilai === "terang" ? "terang" : "malam";
    root.dataset.tema = tema;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", tema === "terang" ? "#f6f5fb" : "#0a0c19");
    document.querySelectorAll("[data-mode]").forEach(tombol => {
      tombol.setAttribute("aria-pressed", String(tombol.dataset.mode === tema));
    });
  }
  function bacaSimpanan() {
    try {
      const nilai = JSON.parse(baca(KUNCI_SIMPAN));
      return new Set(Array.isArray(nilai) ? nilai.filter(x => typeof x === "string") : []);
    } catch { return new Set(); }
  }

  root.classList.add("con-js");
  terapkanTema(baca(KUNCI_TEMA)); // Sebelum CSS dilukis.
  document.addEventListener("DOMContentLoaded", () => {
    terapkanTema(root.dataset.tema);
    const kartu = [...document.querySelectorAll(".kartu[data-slug]")];
    const filter = [...document.querySelectorAll("[data-filter]")];
    let simpanan = bacaSimpanan();
    let pilihan = "semua";

    function tampilkanKartu() {
      let jumlah = 0;
      for (const item of kartu) {
        const ada = simpanan.has(item.dataset.slug);
        if (ada) jumlah++;
        const tombol = item.querySelector(".tanda");
        tombol.setAttribute("aria-pressed", String(ada));
        tombol.title = (ada ? "Hapus dari simpanan: " : "Simpan: ") + item.dataset.judul;
        item.hidden = pilihan === "tersimpan" && !ada;
      }
      filter.forEach(tombol => tombol.setAttribute("aria-pressed", String(tombol.dataset.filter === pilihan)));
      const angka = document.getElementById("jumlah");
      const kosong = document.getElementById("kosong");
      if (angka) angka.textContent = jumlah;
      if (kosong) kosong.hidden = pilihan !== "tersimpan" || jumlah !== 0;
    }

    document.querySelectorAll("[data-mode]").forEach(tombol => {
      tombol.addEventListener("click", () => {
        terapkanTema(tombol.dataset.mode);
        tulis(KUNCI_TEMA, root.dataset.tema);
      });
    });
    for (const item of kartu) {
      item.querySelector(".tanda").addEventListener("click", () => {
        const slug = item.dataset.slug;
        const hapus = simpanan.has(slug);
        if (hapus) simpanan.delete(slug); else simpanan.add(slug);
        tulis(KUNCI_SIMPAN, JSON.stringify([...simpanan]));
        tampilkanKartu();
        document.getElementById("kabar").textContent = item.dataset.judul + (hapus ? " dihapus dari simpanan." : " disimpan.");
        if (item.hidden) (kartu.find(k => !k.hidden)?.querySelector(".tanda") || document.getElementById("lihat-semua"))?.focus();
      });
    }
    filter.forEach(tombol => tombol.addEventListener("click", () => {
      pilihan = tombol.dataset.filter;
      tampilkanKartu();
    }));
    document.getElementById("lihat-semua")?.addEventListener("click", () => {
      pilihan = "semua";
      tampilkanKartu();
      filter[0]?.focus();
    });
    tampilkanKartu();
    function sinkronkan() {
      terapkanTema(baca(KUNCI_TEMA));
      simpanan = bacaSimpanan();
      tampilkanKartu();
    }
    window.addEventListener("storage", e => {
      if ([null, KUNCI_TEMA, KUNCI_SIMPAN].includes(e.key)) sinkronkan();
    });
    window.addEventListener("pageshow", e => { if (e.persisted) sinkronkan(); });

    const hero = document.querySelector(".hero");
    const gerak = window.matchMedia("(prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine)");
    if (hero) {
      hero.addEventListener("pointermove", e => {
        if (!gerak.matches) return;
        const batas = hero.getBoundingClientRect();
        hero.style.setProperty("--dx", (6 * ((e.clientX - batas.left) / batas.width - .5)).toFixed(2) + "px");
        hero.style.setProperty("--dy", (4 * ((e.clientY - batas.top) / batas.height - .5)).toFixed(2) + "px");
      });
      hero.addEventListener("pointerleave", () => {
        hero.style.removeProperty("--dx");
        hero.style.removeProperty("--dy");
      });
    }
  });
})();
