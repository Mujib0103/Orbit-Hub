/*
 * galaksi.js — katalog fitur di beranda (simpan kartu, filter Tersimpan) dan
 * paralaks halus pada langit hero.
 *
 * Sejak Stage 02 tema diatur oleh static/js/theme-boot.js dan theme.js.
 * Skrip ini dimuat dengan `defer` di setiap halaman, jadi setiap bagian
 * memeriksa dulu apakah markup yang dibutuhkan ada; jika tidak, ia diam.
 */
(() => {
  "use strict";
  const KUNCI_SIMPAN = "orbit-hub.tersimpan";

  function baca(kunci) {
    try { return localStorage.getItem(kunci); } catch { return null; }
  }
  function tulis(kunci, nilai) {
    try { localStorage.setItem(kunci, nilai); return true; } catch { return false; }
  }
  function bacaSimpanan() {
    try {
      const nilai = JSON.parse(baca(KUNCI_SIMPAN));
      return new Set(Array.isArray(nilai) ? nilai.filter((x) => typeof x === "string") : []);
    } catch { return new Set(); }
  }

  function siapkanKatalog() {
    const kartu = [...document.querySelectorAll(".kartu[data-slug]")];
    if (!kartu.length) return;
    const filter = [...document.querySelectorAll("[data-filter]")];
    const angka = document.getElementById("jumlah");
    const kosong = document.getElementById("kosong");
    const kabar = document.getElementById("kabar");
    let simpanan = bacaSimpanan();
    let pilihan = "semua";

    function tampilkanKartu() {
      let jumlah = 0;
      for (const item of kartu) {
        const ada = simpanan.has(item.dataset.slug);
        if (ada) jumlah++;
        const tombol = item.querySelector(".tanda");
        if (tombol) {
          const judul = item.dataset.judul || item.dataset.slug;
          tombol.setAttribute("aria-pressed", String(ada));
          // aria-label stays "Simpan …"; aria-pressed carries the state (toggle-button pattern).
          tombol.title = (ada ? "Hapus dari simpanan: " : "Simpan: ") + judul;
        }
        item.hidden = pilihan === "tersimpan" && !ada;
      }
      filter.forEach((tombol) => tombol.setAttribute("aria-pressed", String(tombol.dataset.filter === pilihan)));
      if (angka) angka.textContent = jumlah;
      if (kosong) kosong.hidden = pilihan !== "tersimpan" || jumlah !== 0;
    }

    for (const item of kartu) {
      const tombol = item.querySelector(".tanda");
      if (!tombol) continue;
      tombol.addEventListener("click", () => {
        const slug = item.dataset.slug;
        const hapus = simpanan.has(slug);
        if (hapus) simpanan.delete(slug); else simpanan.add(slug);
        const tersimpan = tulis(KUNCI_SIMPAN, JSON.stringify([...simpanan]));
        tampilkanKartu();
        if (kabar) {
          const judul = item.dataset.judul || slug;
          kabar.textContent = judul + (hapus ? " dihapus dari simpanan." : " disimpan.") + (tersimpan ? "" : " Browser menolak menyimpan, pilihan hanya berlaku di halaman ini.");
        }
        // Jika kartu ini baru saja tersembunyi, pindahkan fokus ke tempat yang masuk akal.
        if (item.hidden) {
          const berikutnya = kartu.find((k) => !k.hidden)?.querySelector(".tanda") || document.getElementById("lihat-semua");
          berikutnya?.focus();
        }
      });
    }
    filter.forEach((tombol) => tombol.addEventListener("click", () => {
      pilihan = tombol.dataset.filter === "tersimpan" ? "tersimpan" : "semua";
      tampilkanKartu();
    }));
    document.getElementById("lihat-semua")?.addEventListener("click", () => {
      pilihan = "semua";
      tampilkanKartu();
      filter[0]?.focus();
    });

    function sinkronkan() {
      simpanan = bacaSimpanan();
      tampilkanKartu();
    }
    window.addEventListener("storage", (e) => {
      if (e.key === null || e.key === KUNCI_SIMPAN) sinkronkan();
    });
    window.addEventListener("pageshow", (e) => { if (e.persisted) sinkronkan(); });
    tampilkanKartu();
  }

  // Paralaks: hanya pointer halus, tanpa permintaan kurangi gerakan, satu frame per gerakan.
  function siapkanParalaks() {
    const hero = document.querySelector(".hero");
    if (!hero) return;
    const gerak = window.matchMedia("(prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine)");
    let bingkai = 0;
    let x = 0;
    let y = 0;
    hero.addEventListener("pointermove", (e) => {
      if (!gerak.matches) return;
      const batas = hero.getBoundingClientRect();
      x = 8 * ((e.clientX - batas.left) / batas.width - 0.5);
      y = 5 * ((e.clientY - batas.top) / batas.height - 0.5);
      if (bingkai) return;
      bingkai = requestAnimationFrame(() => {
        bingkai = 0;
        hero.style.setProperty("--dx", x.toFixed(2) + "px");
        hero.style.setProperty("--dy", y.toFixed(2) + "px");
      });
    });
    hero.addEventListener("pointerleave", () => {
      cancelAnimationFrame(bingkai);
      bingkai = 0;
      hero.style.removeProperty("--dx");
      hero.style.removeProperty("--dy");
    });
  }

  function mulai() {
    for (const langkah of [siapkanKatalog, siapkanParalaks]) {
      try { langkah(); } catch (galat) { console.error("[galaksi]", galat); }
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mulai);
  else mulai();
})();
