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
