# Orbit Hub v4.0 — Audit produk lengkap (Fase 0)

Tanggal: 2026-12-10 · Cabang: `feat/v4-complete-finishing` (dasar `3025461`, di atas `origin/main` `dbe5036`).
Fase 0 hanya mengaudit; belum ada perubahan tampilan atau perilaku. Dokumen pendamping:
[`V4_SECURITY_AUDIT.md`](V4_SECURITY_AUDIT.md), [`V4_DATA_INTEGRITY.md`](V4_DATA_INTEGRITY.md),
[`V4_MASTER_PLAN.md`](V4_MASTER_PLAN.md).

## 1. Metode dan batasan

| Aspek | Yang dilakukan |
|---|---|
| Rute | 37 aturan URL diinventarisasi; 30 halaman dirayapi (23 sebagai tamu, 7 sebagai akun SCELE tiruan), termasuk semua tampilan Roadmap (Peta, Daftar, Rencana, Analisis, Simulasi + skenario, detail), Galaksi + bidang, pemilih program, dasbor kosong/tamu/akun, 404. |
| Matriks | Lebar 1920/1440/1280/1024/768/390/360 × tema malam/terang = **420 tangkapan**. Halaman penuh pada 1440 dan 390. Beranda juga ditangkap setelah digulir agar semua bagian `reveal` tampil. |
| Pengukuran otomatis per halaman | luapan horizontal dan elemen asalnya, jumlah `h1`/`main`, id ganda, kontrol tanpa nama, input tanpa label, `img` tanpa `alt`, tautan `href="#"`, target sentuh < 24 px (390), heuristik kontras teks (1440 dan 390), fokus Tab pertama, galat konsol, TTFB/LCP/CLS/jumlah sumber daya/DOM, asal eksternal. |
| Data | Server QA terisolasi (`serve_v4.py`, port 5064): semua SQLite di `D:\DevStorage\QA\orbit-v4\data`, tiga program studi **sintetis**, katalog bidang sintetis, SCELE ditiru di dalam proses. Tidak ada `instance/` nyata, kurikulum nyata, atau katalog nyata di tangkapan. |
| Uji | `python -m unittest discover -s tests`: 316 uji, 1 galat lama (`test_akademik` WinError 32). Sidik jari pemilik nyata sama sebelum/sesudah. |
| Bukti | Tangkapan dan `audit.json`/`audit_summary.txt` di `D:\DevStorage\QA\orbit-v4\` (di luar Git). |

**Belum dijalankan / tidak diklaim:** pembaca layar sungguhan, perangkat fisik, zoom 200 %, uji kinerja di
perangkat lambat (Chrome headless dirender perangkat lunak; angka waktu adalah pengukuran lokal, bukan
lapangan), akun SCELE asli, halaman mata kuliah dasbor (SCELE tiruan tidak mengembalikan kelas), alur penuh
Kalkulator/Agenda dengan data terisi. Heuristik kontras tidak dapat menilai teks di atas gambar/gradien dan
salah membaca elemen yang sedang beranimasi masuk; temuan kontras di bawah sudah dipilah manual.

## 2. Ringkasan

| Tingkat | Jumlah | Inti |
|---|---|---|
| Kritis | 0 | Tidak ada kebocoran data, pelanggaran isolasi, atau celah CSRF. Tidak ada alur yang dihentikan. |
| Tinggi | 7 | Risiko kehilangan progres saat kurikulum berubah; navigasi global terpecah dua; beranda tidak mencerminkan v3; header meluap di 768; kontras simpul redup; ruang kosong besar di peta; tak ada urungkan untuk "Kosongkan rencana". |
| Sedang | 16 | Konsistensi visual antarmodul, CLS, tata letak dasbor, header Roadmap sempit di 1280, Galaksi seluler, header keamanan, dokumentasi penerapan. |
| Rendah | 10 | Kerapian, kode mati, target sentuh kecil yang tersisa, dokumentasi. |

Hal yang sudah baik dan wajib dipertahankan: 0 halaman dengan `h1` ≠ 1, 0 kontrol tanpa nama, 0 input tanpa
label, 0 id ganda, 0 galat konsol (selain 404 yang disengaja), 0 sumber daya eksternal, tautan "Langsung ke
konten" dengan cincin fokus di semua halaman, LCP median 120 ms (p95 224 ms) lokal, CLS median 0, tidak ada
luapan horizontal di semua lebar kecuali header 768.

## 3. Temuan

Kolom **Pemilik** menentukan siapa yang harus menyetujui perubahan. "Fondasi/Roadmap/Dasbor" = Dhawarindra
(boleh dikerjakan di cabang ini); berkas milik anggota lain hanya diberi usulan.

### 3.1 Tinggi

| ID | Area | Temuan | Bukti | Pemilik |
|---|---|---|---|---|
| H-1 | Data | Tulis-ulang setelah pembersihan dapat menghapus progres secara permanen bila berkas kurikulum diganti (lihat DI-1). | `V4_DATA_INTEGRITY.md` §3 | Roadmap |
| H-2 | Navigasi | Dua sistem navigasi global: tata letak publik (pil Beranda/Fitur/Cara kerja/FAQ/Dasbor/Masuk + tab modul) vs kepala ruang kerja Roadmap/Galaksi (Dasbor/Kalkulator/Agenda/Roadmap/Nilai SCELE + tema + Masuk). Berpindah modul mengubah posisi, bentuk, dan isi navigasi. | `guest-dashboard-*`, `guest-roadmap-*` | Fondasi (+ `public.html` bersama Mujiburrahman) |
| H-3 | Beranda | Beranda tidak menyebut Galaksi Karier sama sekali dan hampir tidak menyebut Dasbor. Tabel "Yang sudah ada" usang: "Ruang pribadi dan onboarding — belum terhubung ke rute aplikasi" padahal Dasbor dan pemindahan data tamu sudah ada; Dasbor, Galaksi, tenggat kalender SCELE, multi-prodi tidak tercantum. | `templates/beranda.html:382–401`, `landing-scrolled-*` | **Mujiburrahman** (usulan) |
| H-4 | Responsif | Header publik meluap 6 px di 768 px (semua halaman tata letak publik); "Cara kerja" patah dua baris dan sakelar tema terpotong. | offender `div#panel-situs.site-header__panel` r=774; `guest-login-768-terang.png` | Fondasi (`layout.css`/`components.css`) |
| H-5 | A11y | Saat satu mata kuliah dipilih (detail/simulasi), simpul yang diredupkan turun ke kontras 2,56:1 (nama) dan 1,73:1 (SKS); simpul tetap dapat diklik sehingga harus tetap terbaca (≥ 4,5:1 atau 3:1 untuk teks besar). SKS di mode Analisis 3,36:1. | heuristik + visual `guest-detail-*`, `guest-analysis-*` | Roadmap |
| H-6 | Roadmap | Peta menyisakan ±200 px ruang kosong antara kepala semester dan simpul pertama di semua lebar; garis tepi menjulur ke bawah menuju klaster pilihan tanpa konteks; di 390 panel zoom/minimap menutupi judul "Mata kuliah pilihan". | `guest-roadmap-1440/1280/390-*` | Roadmap |
| H-7 | Data/UX | "Kosongkan rencana" tidak dapat diurungkan; atribut `data-rm-confirm` mati (DI-2). Ini jalur paling mungkin pada insiden rencana hilang, walau niat pengguna tidak dapat dipastikan. | `V4_DATA_INTEGRITY.md` §2 | Roadmap |

### 3.2 Sedang

| ID | Area | Temuan | Bukti | Pemilik |
|---|---|---|---|---|
| M-1 | Desain | Agenda memakai bahasa visual sendiri (kartu putih berbingkai di dalam kartu, tombol solid ungu, angka sans tebal "0.0%", select abu, lebar konten lebih sempit dari header) — tidak selaras dengan sistem desain bersama di kedua tema. Grafik 8 minggu tetap tampil penuh saat kosong. | `guest-agenda-*` | **Kasangga Ingarsa** (usulan) |
| M-2 | Desain | Kalkulator mode terang menampilkan ubin "IP SEMESTER" gelap pekat; terang tidak dirancang mandiri untuk elemen itu. | `guest-kalkulator-1024-terang.png` | **Mujiburrahman** (usulan) |
| M-3 | Desain | Nilai SCELE: keadaan kosong hanya satu baris teks kecil di halaman lebar; tidak ada arahan langkah berikutnya. | `account-scele-*` | **Mujiburrahman** (usulan) |
| M-4 | Kinerja | CLS > 0,1 pada 8 tangkapan: Galaksi 768 (0,41), `/scele` 1024 (0,19–0,29), 404 1024 (0,19). | `audit.json` | Galaksi: Roadmap; `/scele`, 404: Mujiburrahman |
| M-5 | Dasbor | Kartu "Mulai dari satu langkah" tidak sejajar: judul tiap kartu turun-naik karena isi dipusatkan vertikal; kolom kiri jauh lebih pendek dari kanan sehingga ada ruang kosong besar; ubin "Sisa kerja" di seluler menyisakan sel kosong. | `guest-dashboard-*`, `account-dashboard-*` | Dasbor |
| M-6 | Roadmap | Di 1280 kepala Roadmap sesak: placeholder pencarian terpotong ("…koc"), nama program bertumpuk dengan tombol Galaksi Karier, label "Sorot" dan sebagian legenda hilang. | `guest-roadmap-1280-*` | Roadmap |
| M-7 | Roadmap | Rencana: 8 kolom semester terpotong di kanan pada 1440 tanpa petunjuk gulir; "Belum ada mata kuliah." diulang di setiap kolom kosong; input target SKS memakai teks placeholder berukuran besar. | `guest-roadmap-plan-1440-terang.png` | Roadmap |
| M-8 | Roadmap | Seluler: baris filter semester ("Wajib 1 2 3 4 Pilihan Semua") terpotong tanpa isyarat gulir. | `guest-roadmap-390-*` | Roadmap |
| M-9 | Galaksi | Seluler: bilah "Galaksi" + tombol efek memakan ±100 px di bawah kepala; label planet menumpuk dengan orbit/cincin planet lain. | `guest-galaxy-390-*` | Roadmap |
| M-10 | Galaksi | Satelit (mata kuliah) di tampilan bidang setinggi 19 px dan tautan "naik" 14 px — di bawah target 24 px pada 390. | `smallTargets` | Roadmap |
| M-11 | Pemilih prodi | Tautan "Coba dengan data sintetis" tampil sebagai tombol hantu mengambang tanpa konteks di bawah kartu. | `guest-roadmap-chooser-*` | Roadmap |
| M-12 | Keamanan | Header keamanan tidak seragam; tidak ada `nosniff`/CSP (SEC-1/2). | `V4_SECURITY_AUDIT.md` | `app.py` bersama |
| M-13 | Penerapan | `SECRET_KEY` acak per proses; token & pembatas laju di memori satu proses (SEC-3/4). Belum ada panduan penerapan. | `akun_scele.py` | **Mujiburrahman** (usulan) + dokumentasi |
| M-14 | Data | Tidak ada riwayat perubahan dan ekspor progres Roadmap (DI-3, DI-4). | — | Roadmap |
| M-15 | Uji | `test_akademik` WinError 32: uji membuka SQLite dengan `with sqlite3.connect(...)` yang tidak menutup koneksi, sehingga folder sementara tidak bisa dihapus di Windows. Bukan bug aplikasi; CI Linux lulus. Usulan tambalan (`contextlib.closing`) sudah disiapkan, tidak diterapkan. | log uji baseline | **Mujiburrahman** (usulan) |
| M-16 | Produk | Keputusan tim terbuka: prasyarat "lunak" pada kurikulum AI masih diperlakukan sebagai prasyarat biasa. | `docs/ROADMAP_MODULE.md` | Tim |

### 3.3 Rendah

| ID | Temuan | Pemilik |
|---|---|---|
| L-1 | Beranda: tiga presentasi modul yang sama berturut-turut (orrery "Tiga alat", tiga showcase, kartu "Fitur akademik"); jarak antarbagian sangat besar. | Mujiburrahman (usulan) |
| L-2 | `templates/components/showcase.html` dan `templates/personal/mulai.html` + `static/js/onboarding.js` tidak dirender rute mana pun. | Fondasi / Mujiburrahman |
| L-3 | Skrip inline di `scele.html` dan `onsubmit`/`onclick` di `focus.html` menghalangi CSP ketat. | Mujiburrahman / Kasangga (usulan) |
| L-4 | Tautan footer "Ruang pribadi" mengarah ke bagian beranda yang mendeskripsikan fitur yang belum dirutekan. | Mujiburrahman (usulan) |
| L-5 | Di seluler, lima tab modul (Dasbor…Nilai SCELE) mengisi lebar penuh tanpa sela di 360–390 px; label baru akan meluap. | Fondasi |
| L-6 | Galaksi: dilaporkan planet baru tajam 0,3–0,5 s setelah muat. **Belum diukur** di fase ini. | Roadmap |
| L-7 | Satu lonjakan TTFB 2–4 s di `/dashboard/sinkron` saat perayapan; tidak dapat direproduksi (15 permintaan berturut: median 6 ms, maks 15 ms). Dicatat, tidak ditindaklanjuti. | — |
| L-8 | Simulasi seluler: tautan nama skenario dan tombol teks < 24 px. | Roadmap |
| L-9 | README belum menyebut Dasbor, Galaksi, multi-prodi, dan cara memasang kurikulum/katalog per program. | Mujiburrahman (README) + dokumen modul |
| L-10 | `data-rm-confirm` adalah satu-satunya atribut konfirmasi deklaratif; pola konfirmasi tidak seragam (`window.confirm` di Kalkulator/Agenda, `<details>` di Roadmap). | Fondasi |

## 4. Inventaris fitur yang wajib dipertahankan (v1.0–v3.0)

- Rute stabil `/fitur/<slug>` + katalog `FITUR`, pengalihan, 404 yang ramah, pratinjau.
- Kalkulator IP (manual, rekomendasi, nilai huruf; contoh 18 SKS; impor nilai SCELE; salin data tamu).
- Agenda Penilaian (tugas, prioritas, Stress Radar, beban 8 minggu, rencana mencicil, kapasitas).
- Nilai SCELE (masuk dengan akun SCELE, sinkron nilai; token di memori).
- Roadmap: Peta/Daftar/Rencana/Analisis/Simulasi, cari, saring, sorot, cari jalur, status pribadi, rencana
  semester + target SKS, impor status dari browser, minimap/zoom, papan ketik.
- Multi-prodi: pemilih, pengalih di kepala, progres per program, catatan kampus mitra KKI.
- Galaksi Karier: bidang per program, satelit, jalur dasar, efek ringan, `/galaksi/data`.
- Dasbor v3.0: ringkasan lintas modul berlabel sumber, halaman mata kuliah, sinkron tenggat SCELE dengan
  persetujuan, tautan konfirmasi, pemindahan data tamu (tidak otomatis).
- Tema malam/terang/sistem sebelum *first paint*, penanda fitur, jeda animasi, *reduced motion*.
- Identitas bersama `akademik.owner()`, CSRF, isolasi tamu/akun, GET tanpa tulis.

## 5. Status setelah v4.0 (2026-12-10)

Bukti: matriks QA ulang yang sama dengan Fase 0 (7 lebar × 2 tema, 420 tangkapan, server QA terisolasi dengan
data sintetis), uji otomatis, dan pemeriksaan terarah per fase. "Usulan" = tambalan di `docs/v4-proposals/`,
**belum diterapkan**, menunggu pemilik berkas (`docs/V4_PROPOSALS.md`).

| Temuan | Status | Bukti / commit |
|---|---|---|
| H-1 | Selesai | Entri di luar kurikulum aktif disimpan dan ditulis ulang; baris rusak → 409 tanpa tulis (`8f3af39`, `tests/test_roadmap_integritas.py`). |
| H-2 | Sebagian | Dua bingkai + satu peta modul `app_nav` didokumentasikan (`V4_DESIGN_SYSTEM.md` §1). Penyatuan penuh memerlukan `layouts/public.html` (bersama, Mujiburrahman). |
| H-3 | Usulan P01, P02 | Tabel status beranda + teks kartu Roadmap. |
| H-4 | Selesai | Header ringkas di bawah 56rem (`c036614`); luapan 0 di semua lebar. |
| H-5 | Selesai | Simpul redup tanpa opacity, ≥ 5,2:1 (`400d1ee`); pola sama di ilustrasi beranda (`dc1929b`). |
| H-6 | Selesai | Baris kosong di atas peta dihapus (`400d1ee`). |
| H-7 | Selesai | Konfirmasi dengan jumlah + urungkan sekali + riwayat (`8f3af39`). |
| M-1 | Usulan P05, P06 | Agenda: konfirmasi deklaratif, grafik kosong ringkas, penyelarasan visual. |
| M-2 | Usulan P03 | Ubin IP Kalkulator untuk tema terang. |
| M-3 | Usulan P04 | Keadaan kosong Nilai SCELE. |
| M-4 | Selesai | Galaksi 768: CLS 0,407 → 0,067 (`681dfcc`); `/scele` 0,42 → 0,008 dan 404 0,19 → 0 lewat `layout.css` (`8f53e60`). Matriks: 0 tangkapan CLS > 0,1 (Fase 0: 8). |
| M-5 | Selesai | `9eaf344`. |
| M-6, M-7, M-8 | Selesai | `400d1ee`. |
| M-9 | Sebagian | Bilah seluler satu baris (`681dfcc`). Tumpang tindih label planet tidak terlihat pada katalog sintetis 3 bidang; **belum diverifikasi** dengan katalog 7–8 bidang (katalog asli tidak boleh tampil di tangkapan QA). |
| M-10 | Selesai | Target ≥ 24 px (`681dfcc`). Matriks: 0 tangkapan dengan target < 24 px (Fase 0: 42). |
| M-11 | Selesai | `400d1ee`. |
| M-12 | Selesai | `orbit_security.py` (`3354451`); lihat `V4_SECURITY_AUDIT.md` §4. |
| M-13 | Usulan P07 + dokumentasi | `docs/V4_DEPLOYMENT.md`. |
| M-14 | Selesai | Riwayat 50 langkah + ekspor JSON (`8f3af39`). |
| M-15 | Usulan P09 | Terbukti menghilangkan WinError 32 pada salinan uji. |
| M-16 | Keputusan tim | Tidak diubah. |
| L-1, L-2 | Keputusan tim | `V4_PROPOSALS.md`. |
| L-3 | Usulan P04, P05 | Setelah diterapkan, `SCRIPT_SRC` bisa menjadi `'self'`. |
| L-4 | Usulan P01 | Klaim usang di bagian "Ruang pribadi" diperbaiki lewat tabel. |
| L-5 | Selesai | Tab modul dua baris di bawah ±360 px; 320 px tidak meluap (`6362a14`). |
| L-6 | Selesai | Pra-lukis sebelum animasi kedatangan (`681dfcc`). |
| L-7 | Tidak ditindaklanjuti | Matriks v4: TTFB maks 60 ms (Fase 0: 3 949 ms, tidak terulang). |
| L-8 | Selesai | `400d1ee`. |
| L-9 | Usulan P08 | README. |
| L-10 | Selesai | `data-confirm` bersama di `ui.js` (`8110cb4`). |

### Matriks QA: Fase 0 → v4.0 (jumlah tangkapan bermasalah dari 420)

| Pemeriksaan | Fase 0 | v4.0 |
|---|---|---|
| Luapan horizontal > 1 px | 10 | 0 |
| Target sentuh < 24 px | 42 | 0 |
| CLS > 0,1 | 8 | 0 |
| Kontras rendah, di luar beranda (heuristik) | 17 | 4\* |
| Galat muat, `h1`≠1, `main`≠1, id ganda, kontrol tanpa nama, isian tanpa label, galat konsol, aset eksternal | 0 | 0 |
| TTFB median / maks | 13 / 3 949 ms | 15 / 60 ms |
| LCP median / maks | 120 / 4 040 ms | 116 / 568 ms |

\* Keempatnya rasio 1,00 pada label Galaksi yang sengaja tak terlihat (`opacity: 0`, tampil saat fokus) dan teks
khusus pembaca layar; bukan teks yang terlihat. Beranda diperiksa terpisah setelah digulir (bagian muncul saat
terlihat): 0 teks kontras rendah di 1440/390, malam dan terang, setelah `dc1929b`.

Tidak dijalankan: pembaca layar nyata, perangkat fisik, Lighthouse, dan browser selain Chromium headless
(dirender perangkat lunak, jadi waktu frame pesimistis).
