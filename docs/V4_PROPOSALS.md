# Orbit Hub v4.0 — Usulan untuk berkas anggota lain

Temuan audit v4.0 yang menyentuh berkas milik anggota lain **tidak diterapkan**. Setiap usulan disiapkan sebagai
tambalan di `docs/v4-proposals/` agar pemilik berkas bisa meninjau, mengubah, atau menolaknya. Status
semuanya: **menunggu persetujuan pemilik**, kecuali P08 (README, diterapkan dan disesuaikan saat finalisasi)
dan P09 (`test_akademik`, diterapkan oleh pemilik repositori).

Cara memeriksa dan menerapkan satu usulan dari folder proyek:

```sh
git apply --check docs/v4-proposals/P03-kalkulator-light-ip-tile.patch   # hanya memeriksa
git apply docs/v4-proposals/P03-kalkulator-light-ip-tile.patch           # menerapkan
```

## Bukti verifikasi

Kesembilan tambalan diterapkan bersama pada salinan `HEAD` di luar repo (bukan pohon kerja ini), lalu:

- `python -m unittest discover -s tests`: **325 uji, OK** (14 dilewati karena salinan itu tidak memuat dataset
  kurikulum yang tidak ikut Git). Galat WinError 32 `test_akademik` hilang dengan P09.
- Server QA terisolasi dengan data sintetis dan SCELE tiruan (bukan basis data nyata). Kalkulator dan Agenda di
  1440/390 malam dan terang; Agenda dan Nilai SCELE di 1440/768 terang; Nilai SCELE setelah sinkron di 1024 malam;
  tabel beranda di 1280 malam. Hasil: tidak ada luapan horizontal, satu `h1`, CLS ≤ 0,001, tidak ada teks kontras
  rendah. Tangkapan layar disimpan di luar Git. Pembaca layar dan perangkat fisik **tidak** diuji.
- P04: setelah sinkronisasi tanpa kelas, halaman menampilkan keadaan kosong baru dan hanya memuat
  `static/js/scele_sync.js` (tidak ada skrip inline).

## Daftar usulan

| # | Temuan | Pemilik | Berkas | Isi |
|---|---|---|---|---|
| P01 | H-3, L-4 | Mujiburrahman | `templates/beranda.html`, `tests/test_landing.py` | Tabel "Yang sudah ada, dan yang belum" dimutakhirkan: Dasbor, Galaksi Karier, Roadmap multi-prodi, salin data tamu, dan ekspor progres Roadmap ditandai Tersedia; baris usang "Ruang pribadi dan onboarding — belum terhubung" dihapus; "Tenggat dari kalender SCELE" ditandai **Bersyarat** karena kalender SCELE belum diverifikasi; cadangan seluruh data tetap Direncanakan. Uji diperbarui: tetap memastikan butir yang direncanakan/bersyarat tidak pernah tampil Tersedia, dan kini juga memeriksa butir yang memang tersedia. Dengan tabel yang benar, tautan footer "Ruang pribadi" (L-4) tidak lagi mengarah ke klaim usang. |
| P02 | H-3 | Bersama (katalog `FITUR`) | `konten.py` | Ringkasan kartu Roadmap menyebut Galaksi Karier. Slug dan `tujuan` tidak berubah. |
| P03 | M-2 | Mujiburrahman | `static/css/workspace.css` | Ubin "IP semester" dirancang sendiri untuk tema terang (permukaan terang + kabut lilac, angka beraksen) alih-alih panorama malam yang gelap pekat. Tema malam tidak berubah. |
| P04 | M-3, L-3 | Mujiburrahman | `templates/scele.html`, `static/js/scele_sync.js` (baru) | Keadaan "sinkronisasi berhasil tetapi tanpa kelas" menjadi keadaan kosong lengkap (apa yang terjadi, langkah berikutnya, tautan ke kalkulator) menggantikan satu baris kecil. Skrip inline tombol sinkron dipindah ke berkas modul agar CSP tidak memerlukan `'unsafe-inline'` untuk skrip. |
| P05 | L-3, M-1 | Kasangga Ingarsa | `templates/focus.html` | `onsubmit`/`onclick="return confirm(…)"` diganti `data-confirm="…"` (penangan bersama di `static/js/ui.js`, sudah ada di cabang ini). Grafik 8 minggu yang kosong diganti satu kalimat sampai ada tugas. |
| P06 | M-1 | Kasangga Ingarsa | `static/focus.css` | Penyelarasan visual dengan sistem desain bersama, hanya CSS bertoken: satu permukaan datar per panel, angka serif seperti Dasbor, satu strip statistik, tombol dan kolom isian bersama, lebar konten sama dengan tab modul (sebelumnya selokan ganda). |
| P07 | M-13 | Mujiburrahman | `akun_scele.py` | Peringatan log saat `ORBIT_HTTPS=1` tetapi `ORBIT_SECRET_KEY` tidak diatur. Perilaku tidak berubah. |
| P08 | L-9 | Mujiburrahman | `README.md` | Tabel modul Python dilengkapi; bagian baru "Roadmap, Galaksi Karier, dan Dasbor" (alamat, pemasangan kurikulum per program, ekspor, aturan data tamu); catatan bahwa contoh pemasangan Roadmap kini hanya ilustrasi pola. |
| P09 | M-15 | Mujiburrahman | `tests/test_akademik.py` | `with closing(sqlite3.connect(...)) as db, db:` agar koneksi benar-benar ditutup dan folder sementara bisa dihapus di Windows. Pernyataan uji tidak dilemahkan. |

## Keputusan tim tanpa tambalan

| Temuan | Pertanyaan | Rekomendasi |
|---|---|---|
| L-1 | Beranda menampilkan tiga modul yang sama tiga kali berturut-turut (orrery, showcase, kartu). | Pertahankan satu presentasi utama (kartu katalog) dan satu ilustrasi; jarak antarbagian dirapatkan. Butuh keputusan desain Mujiburrahman. |
| L-2 | `templates/components/showcase.html`, `templates/personal/mulai.html`, `static/js/onboarding.js` tidak dirender rute mana pun. | Hapus, atau sambungkan `personal/mulai.html` sebagai onboarding Dasbor. Jangan dibiarkan sebagai kode mati. |
| M-16 | Prasyarat "lunak" kurikulum AI. | Tetap diperlakukan sebagai prasyarat biasa sampai tim memutuskan; Orbit tidak menebak. |

## Sudah ditangani tanpa menyentuh berkas anggota lain

- **M-4** CLS `/scele` (0,42 → 0,008) dan 404 (0,19 → 0): penyebabnya tombol "Jeda langit" yang dimunculkan
  `langit.js` setelah dimuat. Ruangnya kini dicadangkan di `static/css/layout.css` (Fondasi).
- **L-10** Pola konfirmasi: penangan deklaratif `data-confirm` di `static/js/ui.js` (Fondasi), didokumentasikan di
  `V4_DESIGN_SYSTEM.md` §4.
