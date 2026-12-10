# Orbit Hub v4.0 — Rencana induk

Disusun dari [`V4_AUDIT.md`](V4_AUDIT.md) (Fase 0). Setiap fase berakhir dengan uji, tangkapan sebelum/sesudah
(di luar Git), pembaruan dokumen, dan satu commit lokal yang logis. Tidak ada push atau merge tanpa persetujuan
rilis. Tidak ada dependensi baru (termasuk Three.js/WebGL) tanpa alasan tertulis dan persetujuan.

## 1. Prinsip urutan

1. **Risiko data lebih dulu.** H-1 dan H-7 menyangkut progres pengguna, jadi dikerjakan sebelum perubahan visual.
2. **Fondasi sebelum halaman.** Navigasi global (H-2) dan header (H-4) memengaruhi semua halaman; perbaikan
   halaman sebelum itu akan dikerjakan dua kali.
3. **Kepemilikan dihormati.** Berkas milik Dhawarindra (fondasi, Dasbor, Roadmap, Galaksi, integrasi)
   dikerjakan langsung. Berkas milik Mujiburrahman (beranda, login, Kalkulator, Nilai SCELE, `akun_scele.py`,
   README, CI) dan Kasangga Ingarsa (Agenda) hanya mendapat **usulan tertulis** berisi berkas dan perubahan
   persis, sampai pemiliknya menyetujui.

## 2. Fase

| # | Fase | Isi | Temuan | Pemilik | Gerbang |
|---|---|---|---|---|---|
| 0 | Audit | Dokumen ini dan tiga dokumen audit | — | — | **Selesai — menunggu tinjauan** |
| 1 | Integritas data | Pertahankan entri yang tidak dikenali kurikulum saat menulis + peringatan; tolak menulis bila JSON tersimpan rusak; dialog konfirmasi berjumlah entri + "Urungkan" satu langkah untuk kosongkan/keluarkan; riwayat perubahan kecil; ekspor JSON milik sendiri. | H-1, H-7, DI-3, DI-4 | Roadmap | Uji regresi; skema baru hanya **menambah** tabel/kolom, tanpa migrasi destruktif. Pemulihan rencana nyata **tidak** termasuk — butuh persetujuan terpisah. |
| 2 | Sistem desain & navigasi | `docs/V4_DESIGN_SYSTEM.md`; satu kepala navigasi global untuk tata letak publik dan ruang kerja (Roadmap/Galaksi tetap punya bilah alat sendiri di bawahnya); perbaiki header 768; pola konfirmasi seragam; tab modul seluler. | H-2, H-4, L-5, L-10 | Fondasi; `public.html` bersama | Persetujuan Mujiburrahman untuk `templates/layouts/public.html` |
| 3 | Dasbor | Perataan kartu langkah, keseimbangan kolom, ubin seluler, keadaan terisi sintetis berlabel. | M-5 | Dasbor | — |
| 4 | Roadmap | Kontras simpul redup/SKS, ruang kosong peta, tepi ke klaster pilihan, kontrol zoom seluler, kepala 1280, kolom Rencana + isyarat gulir, filter seluler, tautan data sintetis di pemilih. | H-5, H-6, M-6, M-7, M-8, M-11, L-8 | Roadmap | Smoke peramban multi-prodi tetap lulus |
| 5 | Galaksi | CLS 768, bilah seluler, tabrakan label, target satelit ≥ 24 px, ukur dan perbaiki penajaman planet. | M-4 (Galaksi), M-9, M-10, L-6 | Roadmap | Tanpa WebGL |
| 6 | Beranda, login, modul akademik | **Usulan** untuk beranda (Galaksi/Dasbor, tabel status, pengulangan modul), Kalkulator terang, keadaan kosong Nilai SCELE, CLS `/scele`/404, keselarasan visual Agenda, skrip inline. | H-3, M-1, M-2, M-3, M-4, L-1, L-3, L-4 | Mujiburrahman, Kasangga | Diterapkan hanya setelah persetujuan pemilik |
| 7 | Autentikasi & onboarding | Kejelasan mode tamu vs akun, pemindahan data tamu, `personal/mulai.html` dirutekan atau dihapus (keputusan tim). | L-2 | Fondasi / Mujiburrahman | Keputusan tim |
| 8 | Keamanan | Header keamanan tingkat aplikasi + `nosniff`; CSP bertahap setelah skrip inline dipindah; wajibkan `ORBIT_SECRET_KEY` di produksi. | M-12, M-13, SEC-1–5 | `app.py`, `akun_scele.py` | Persetujuan Mujiburrahman |
| 9 | Kinerja & aksesibilitas | Ulang heuristik kontras dan target sentuh; *reduced motion*; zoom 200 %; navigasi papan ketik penuh; anggaran LCP/CLS. | sisa | Semua | Tidak mengklaim pembaca layar/perangkat fisik |
| 10 | QA penuh | Matriks 7 lebar × 2 tema untuk semua halaman, smoke fungsi, uji unit, sidik jari pemilik. | — | — | Bukti nyata |
| 11 | Dokumentasi & penerapan | README (usulan), panduan penerapan (HTTPS, `ORBIT_SECRET_KEY`, satu proses), panduan kurikulum/katalog per program, catatan rilis. | L-9, M-13 | Dokumen | Putusan penerapan terpisah (keputusan D13) |

## 3. Persetujuan yang dibutuhkan

| Siapa | Berkas | Untuk |
|---|---|---|
| Mujiburrahman | `templates/layouts/public.html` | Navigasi global satu sistem (fase 2) |
| Mujiburrahman | `templates/beranda.html`, `static/css/landing.css` | Isi beranda sesuai v3/v4 (fase 6) |
| Mujiburrahman | `templates/kalkulator/*`, `static/css/akademik.css`, `templates/scele.html`, `templates/404.html` | Mode terang Kalkulator, keadaan kosong SCELE, CLS, skrip inline |
| Mujiburrahman | `akun_scele.py`, `app.py` | Header keamanan, `SECRET_KEY` wajib |
| Mujiburrahman | `tests/test_akademik.py` | Tambalan penutupan SQLite (WinError 32) |
| Mujiburrahman | `README.md` | Fitur v3/v4 dan cara pasang data per program |
| Kasangga Ingarsa | `templates/focus.html`, `static/focus.css`, `modul_focus.py` | Keselarasan sistem desain, skrip inline |
| Tim | — | Prasyarat "lunak" kurikulum AI; nasib halaman onboarding; penerapan publik |
| Pengguna (Dhawarindra) | `instance/roadmap.sqlite3` | Pemulihan rencana semester dari cadangan 2026-12-07 (opsional) |

## 4. Definisi selesai v4.0

Semua temuan Tinggi milik fondasi/Roadmap/Dasbor tertutup dengan bukti; temuan milik anggota lain tertutup
atau tercatat sebagai usulan yang menunggu; 0 luapan horizontal di matriks; tidak ada regresi uji; dokumen
audit diperbarui dengan status akhir; putusan penerapan ditulis jujur (lokal/demo vs publik).
