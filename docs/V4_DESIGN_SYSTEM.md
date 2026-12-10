# Orbit Hub v4.0 — Sistem desain

Melengkapi [`FRONTEND_FOUNDATION.md`](FRONTEND_FOUNDATION.md) (token, berkas bersama, kontrak penyimpanan).
Dokumen ini mencatat **aturan dan keputusan** yang dipakai v4.0 agar setiap halaman terasa satu produk.
Arah visual tetap *Modern Cosmic Elegance*: serif editorial (Instrument Serif) untuk judul, Inter untuk isi,
JetBrains Mono untuk angka dan label kecil, artwork orbit orisinal, tema terang yang dirancang sendiri.

## 1. Dua bingkai, satu peta modul

| Bingkai | Dipakai oleh | Kepala | Alasan |
|---|---|---|---|
| **Situs** (`layouts/public.html`) | Beranda, login, Dasbor, Kalkulator IP, Agenda, Nilai SCELE, 404 | Pil mengambang (Beranda · Fitur · Cara kerja · FAQ · Dasbor · Masuk + tema) dan tab modul di bawahnya | Halaman dibaca dari atas ke bawah. |
| **Ruang kerja** (`roadmap/app.html`) | Roadmap (semua mode), Galaksi Karier, pemilih program | Kepala rapat setinggi satu baris, tidak mengambang, lalu bilah alat | Kanvas penuh layar butuh ruang vertikal. |

Keduanya memakai **`components/app_nav.html`** untuk navigasi modul: tujuan, urutan (Dasbor, Kalkulator IP,
Agenda, Roadmap, Nilai SCELE), dan aturan "halaman aktif" yang sama. Galaksi Karier ditandai sebagai Roadmap.
Merek selalu menuju beranda. Akun selalu di ujung kanan ("Masuk" / "Akun saya"). Jangan menambah bingkai ketiga.

## 2. Titik henti

| Lebar | Yang berubah |
|---|---|
| ≤ 56rem (896 px) | Kepala situs menjadi tombol menu (v4.0; sebelumnya 46rem dan meluap di 768 px). Sama di `layout.css` dan `ui.js`. |
| ≤ 48rem (768 px) | Kepala ruang kerja menjadi menu; panel samping Roadmap/Galaksi menjadi lembar bawah. |
| ≤ 40rem (640 px) | Kisi dua kolom menjadi satu kolom; tabel lebar digulir di dalam wadahnya sendiri, bukan halaman. |
| 360 px | Lebar minimum yang diuji. Tidak boleh ada luapan horizontal di 360–1920 px. |

## 3. Anatomi halaman (bingkai situs)

1. *Eyebrow* mono kecil (konteks: tanggal, mode tamu/akun) → judul serif → satu kalimat pengantar.
2. Aksi utama di kanan judul (desktop) atau di bawahnya (seluler); paling banyak dua.
3. Isi dalam `surface` berjari-jari `--radius-xl`; **tidak** ada kartu di dalam kartu kecuali daftar langkah.
4. Setiap angka menyebut sumbernya (label mono kecil di bawah nilai), sesuai prinsip v3.0.

## 4. Pola interaksi

- **Konfirmasi.** Aksi yang menghapus banyak data: (a) tetap divalidasi server (`konfirmasi=ya`), (b) tanpa JS
  memakai `<details>` + tombol "Ya, …" yang menyebut akibatnya, (c) dengan JS memakai `data-*-confirm` yang
  berisi jumlah, dan (d) bila memungkinkan bisa diurungkan. Satu aksi kecil (mis. keluarkan satu mata kuliah)
  tidak memakai dialog; ia bisa diurungkan.
- **Konfirmasi deklaratif.** Modul baru memakai `data-confirm="…"` pada `<form>` atau tombol submit
  (`static/js/ui.js`, `initConfirm`, dimuat di setiap halaman). Pesan tombol mengalahkan pesan form. Jangan
  memakai `onsubmit`/`onclick="return confirm(…)"`: atribut peristiwa inline menghalangi CSP ketat.
  Roadmap tetap memakai `data-rm-confirm` di pengendali fetch-nya sendiri.
- **Keadaan kosong.** Katakan apa yang belum ada, mengapa, dan satu langkah berikutnya sebagai tautan. Jangan
  menggambar grafik kosong berukuran penuh; tampilkan versi ringkas atau teks.
- **Pesan status.** `role="status"` untuk hasil, `role="alert"` hanya untuk galat yang menghalangi.
- **Kontrol tidak fungsional dilarang.** Setiap tombol/tautan melakukan sesuatu atau tidak dirender.

## 5. Kepadatan dan gerak

- Halaman baca (beranda, pengantar): gerak penuh (`reveal`, orrery), selalu dengan jeda dan *reduced motion*.
- Ruang kerja padat (Roadmap, Agenda, Kalkulator): gerak hanya untuk umpan balik (≤ `--duration-base`), tidak
  ada animasi dekoratif yang berulang di dekat data. Latar langit dapat dijeda ("Jeda latar").

## 6. Aksesibilitas minimum (diperiksa di setiap fase)

- Satu `h1`, satu `main`, tautan "Langsung ke …" dengan cincin fokus terlihat.
- Kontras teks ≥ 4,5:1 (≥ 3:1 untuk teks ≥ 24 px atau tebal ≥ 18,66 px) **termasuk elemen yang diredupkan
  tetapi masih bisa diklik** (v4.0: simpul Roadmap redup).
- Target sentuh ≥ 24 × 24 px (WCAG 2.5.8); kontrol utama ≥ `--hit-min` (44 px).
- Setiap input berlabel; ikon-saja punya `aria-label`; warna tidak pernah satu-satunya pembawa makna.

## 7. Tema terang

Tema terang bukan inversi. Permukaan hangat (`--color-canvas: #f6f4fa`), aksen lebih gelap (`#5640ae`), artwork
punya palet sendiri. Panel gelap pekat di dalam tema terang (mis. ubin IP Kalkulator) dihindari kecuali disengaja
sebagai "jendela ke langit" dan kontrasnya diperiksa.

## 8. Kepemilikan

Berkas fondasi (`tokens.css`, `base.css`, `layout.css`, `components.css`, `ui.js`, `theme*.js`, `app_nav.html`,
`ui.html`) dikelola Dhawarindra. `layouts/public.html`, `beranda`, `login`, Kalkulator, dan Nilai SCELE milik
Mujiburrahman; Agenda milik Kasangga Ingarsa. Perubahan pada berkas mereka diajukan sebagai usulan
(lihat `V4_PROPOSALS.md`).
