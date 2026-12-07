# Modul Roadmap Mata Kuliah

Modul ini menampilkan hubungan prasyarat antarmata kuliah sebagai peta interaktif. Pengguna bisa memilih mata kuliah, melihat prasyarat dan mata kuliah lanjutannya, menandai status pribadi, dan menyusun rencana semester. Alamatnya `/modul/roadmap/`; alamat katalog lama `/fitur/roadmap` dialihkan ke sana.

Orbit bukan layanan resmi universitas. Data kurikulum adalah hasil ekstraksi yang belum diverifikasi, jadi semua hasil modul ini adalah bantuan perencanaan, bukan keputusan registrasi.

## Berkas

| Berkas | Isi |
|---|---|
| `roadmap_engine.py` | Mesin graf dan aturan: validasi dataset, BFS, jalur terpendek, siklus, urutan topologis, pencarian, saringan, evaluasi prasyarat, analisis rencana, tata letak. Tanpa Flask. |
| `modul_roadmap.py` | Blueprint Flask `roadmap`: rute, penyimpanan SQLite, integrasi Kalkulator IP. |
| `roadmap_import.py` | Perintah impor dataset (validasi, lalu salin ke `instance/`). |
| `data/roadmap/demo_curriculum.json` | Kurikulum sintetis 12 mata kuliah untuk demo dan uji. Bukan data resmi. |
| `data/roadmap/aliases.json` | Singkatan pencarian (mis. DDP 1, SDA) yang dipakai di repo ini. |
| `templates/roadmap/` | Halaman utama dan potongan HTML (detail, rencana, statistik, jalur, petunjuk impor). |
| `static/js/roadmap/` | `camera.js` (geser/zoom), `graph.js` (gambar simpul dan garis), `main.js` (alur interaksi). |
| `static/css/roadmap.css` | Gaya modul, tema gelap dan terang. |
| `tests/test_roadmap.py` | Uji mesin, rute, penyimpanan, dan regresi dataset asli. |

Berkas bersama yang diubah hanya untuk pendaftaran modul: `app.py` (mendaftarkan blueprint), `konten.py` (entri katalog mengarah ke modul), dan `templates/akademik_layout.html` (tab navigasi Roadmap).

## Dataset

Dataset asli tidak disimpan di Git karena hak redistribusinya belum jelas. Setiap anggota mengimpornya sendiri:

```bat
python roadmap_import.py jalur\ke\csui_curriculum_complete.json --periksa
python roadmap_import.py jalur\ke\csui_curriculum_complete.json
```

`--periksa` hanya memvalidasi. Tanpa `--periksa`, dataset yang lolos validasi disalin ke `instance/roadmap/curriculum.json`, beserta `instance/roadmap/import.json` (waktu impor, nama berkas, SHA-256). Dataset yang punya galat ditolak. Folder `instance/` sudah diabaikan Git.

Tanpa dataset, halaman menampilkan petunjuk impor. Kurikulum sintetis selalu bisa dibuka dengan `/modul/roadmap/?kurikulum=demo`; status demo disimpan terpisah (program `DEMO`).

Lokasi bisa diganti lewat konfigurasi Flask `ORBIT_ROADMAP_DATA` (dataset) dan `ORBIT_ROADMAP_DB` (basis data).

### Validasi

`build_curriculum` tidak mempercayai kolom turunan di dataset. Relasi dihitung ulang dari kolom `prerequisites`, lalu dibandingkan dengan `prerequisites_direct/indirect`, `unlocks_direct/indirect`, `edges`, `statistics`, dan `semester_groups` bila ada. Yang diperiksa: kunci JSON ganda, kode ganda atau tidak valid, nama kosong, SKS atau semester tidak sah, prasyarat ke diri sendiri, prasyarat ganda, kode prasyarat yang tidak ada, dan siklus.

Teks prasyarat yang bukan kode mata kuliah (mis. `"100 SKS"`) disimpan sebagai *syarat tambahan* dan tidak digambar sebagai garis. Angka SKS di dalamnya dibaca sebagai `minimum_credits`.

Hasil untuk dataset asli saat ini: 70 mata kuliah (32 wajib, 38 pilihan), 81 relasi langsung, 123 pasangan tidak langsung, 204 pasangan terjangkau, 3 mata kuliah dengan syarat tambahan, tanpa siklus, semua pemeriksaan silang cocok. DDP1 (`CSGE601020`) membuka 6 mata kuliah secara langsung, DDP2 (`CSGE601021`) membuka 5.

## Mesin graf

Arah sisi selalu **prasyarat → mata kuliah lanjutan**. `CourseGraph` menyimpan dua daftar ketetanggaan: `after[a]` (yang membutuhkan a) dan `before[b]` (prasyarat b).

- Relasi tidak langsung: BFS dengan himpunan `seen`, jadi tetap berhenti walau data memiliki siklus. Hasilnya `{kode: jarak}`; jarak 1 = langsung.
- Jalur terpendek: BFS dengan rekonstruksi induk. `count_paths` memberi jumlah jalur terpendek (BFS) dan jumlah semua jalur (pemrograman dinamis di atas urutan topologis).
- Siklus: DFS iteratif tiga warna. Urutan topologis: algoritma Kahn.
- Tata letak: Python menghitung sel grid unik untuk setiap simpul (kolom semester, urutan barycenter untuk mengurangi persilangan; mata kuliah pilihan dikelompokkan per klaster di pita terpisah). JavaScript hanya mengubah sel menjadi piksel dan merutekan garis ortogonal.
- Tampilan fokus memakai kedalaman *terpanjang* agar setiap garis bergerak ke kanan; jarak yang ditampilkan tetap jarak terpendek.

Tidak ada pustaka graf eksternal.

## Status, evaluasi, dan rencana

Status pribadi: `unknown` (bawaan, tidak disimpan), `not_started`, `planned`, `in_progress`, `passed`. Status kosong berarti *belum diketahui*, bukan *belum diambil*.

Evaluasi (`evaluate_course`) membandingkan prasyarat langsung dengan status pribadi dan selalu mengembalikan `verified: False`:

| Keadaan | Arti |
|---|---|
| `no_listed` | Sumber tidak mencantumkan prasyarat. Bukan jaminan tidak ada syarat lain. |
| `listed_met` | Semua prasyarat tercantum sudah ditandai lulus. |
| `listed_unmet` | Ada prasyarat tercantum yang belum lulus. |
| `insufficient` | Ada prasyarat yang statusnya belum diketahui. |
| `review` | Ada syarat tambahan dari sumber yang perlu ditinjau sendiri. |

Pemeriksaan SKS hanya menghitung mata kuliah di roadmap yang ditandai lulus, jadi angkanya batas bawah.

Rencana semester (1–14) menyimpan status sebelum direncanakan. Menambahkan mata kuliah berstatus `unknown`/`not_started` mengubahnya menjadi `planned`; mengeluarkannya mengembalikan status semula. Status `passed` dan `in_progress` tidak pernah diubah oleh rencana. Target SKS per semester adalah preferensi pribadi, bukan batas resmi.

## Identitas dan penyimpanan

Modul memakai identitas yang sama dengan Kalkulator IP (`akademik.owner()`): akun SCELE yang sedang masuk (`scele/<id>`) atau tamu dengan cookie `orbit_tamu` yang disimpan sebagai hash (`tamu/<sha256>`). Perlindungan juga sama: `akademik.verify` (CSRF lewat header `X-CSRF-Token` atau field `csrf`, sesi kedaluwarsa) dan `akademik.private` (`Cache-Control: no-store`).

Data disimpan di SQLite milik modul sendiri, `instance/roadmap.sqlite3`, satu baris per pemilik dan program:

```sql
CREATE TABLE roadmap_progress (
  owner TEXT, program TEXT, statuses TEXT, plan TEXT, settings TEXT, updated_at TEXT,
  PRIMARY KEY (owner, program))
```

GET membuka basis data hanya-baca dan tidak pernah membuat berkas. Penulisan memakai `BEGIN IMMEDIATE` dan koneksi selalu ditutup. Skema Kalkulator IP tidak disentuh.

Versi lama menyimpan status di `localStorage` (`roadmap.course_statuses`). Bila browser masih menyimpannya, halaman menawarkan untuk menambahkannya ke server lewat `POST /modul/roadmap/impor-lokal`; status yang sudah ada tidak ditimpa.

## Rute

| Rute | Fungsi |
|---|---|
| `GET /modul/roadmap/` | Halaman utama. Parameter: `matkul`, `q`, `semester`, `jenis`, `klaster`, `status`, `tampilan=daftar`, `kurikulum=demo`. |
| `GET /modul/roadmap/matkul/<kode>` | Potongan HTML detail mata kuliah. |
| `GET /modul/roadmap/cari?q=` | JSON hasil pencarian berperingkat (kode, alias, nama). |
| `GET /modul/roadmap/jalur?dari=&ke=` | JSON jalur terpendek, jalur arah sebaliknya bila tidak ada, jumlah jalur, dan potongan HTML. |
| `POST /modul/roadmap/status` | Ubah status (`code`, `status`). |
| `POST /modul/roadmap/rencana` | `aksi` = `tambah`, `pindah`, `hapus`, `target`, atau `kosongkan` (perlu `konfirmasi=ya`). |
| `POST /modul/roadmap/impor-lokal` | Migrasi status dari `localStorage`. |

POST menerima JSON (dipakai JavaScript, jawaban berisi status terbaru dan potongan HTML) atau formulir biasa (tanpa JavaScript, dijawab dengan pengalihan 303). Seluruh halaman tetap bisa dipakai tanpa JavaScript lewat tampilan daftar dan formulir.

## Integrasi

- **Kalkulator IP**: detail mata kuliah menampilkan catatan kalkulator milik pemilik yang sama bila nama, alias, atau kodenya *persis* sama. Nama yang cocok ke lebih dari satu mata kuliah diabaikan. Nilai kalkulator tidak pernah mengubah status roadmap.
- **SCELE**: hanya identitas akun yang dipakai. Orbit tidak membaca transkrip, jadi status kelulusan selalu diisi pengguna.
- **Agenda Penilaian**: belum terhubung. Agenda belum menyimpan kode mata kuliah, jadi tugas belum bisa dicocokkan dengan aman. Kontrak yang dibutuhkan: setiap item agenda memiliki `course_code` yang sama dengan kode di dataset; setelah itu detail roadmap dapat membaca item agenda milik pemilik yang sama secara hanya-baca.

## Interaksi di browser

- Peta: semua simpul dan 81 garis langsung. Relasi tidak langsung tidak digambar sebagai garis baru; relasi itu terlihat sebagai rantai yang disorot saat mata kuliah dipilih. Mode sorot: semua, prasyarat saja, lanjutan saja, langsung saja.
- Arti relasi ditunjukkan dengan warna sekaligus lencana (P/L) dan pola garis, bukan warna saja. Status pribadi ditunjukkan dengan bentuk ikon.
- Geser dengan seret atau satu jari; zoom dengan Ctrl/⌘ + gulir, cubit, tombol, atau `+`/`−`. Gulir biasa tetap menggulir halaman.
- Peta mini, tombol tampilkan semua, atur ulang, pusatkan pilihan, dan tampilan fokus (`F`).
- Papan ketik: panah berpindah antarsimpul (hanya satu simpul yang masuk urutan Tab, *roving tabindex*), Enter memilih, Esc keluar dari fokus lalu membatalkan pilihan, `0` menampilkan semua.
- Detail tampil sebagai panel samping di layar lebar dan lembar bawah di layar < 62rem.
- `prefers-reduced-motion` mematikan animasi kamera dan garis.

## Uji

```bat
python -m unittest tests.test_roadmap -v
```

Uji mesin memakai kurikulum sintetis. Uji regresi dataset asli (statistik 70/81/123/204, DDP1 = 6, DDP2 = 5) berjalan bila dataset ditemukan di `ORBIT_ROADMAP_DATASET`, `instance/roadmap/curriculum.json`, atau `orbit-spec/`, dan dilewati bila tidak ada (mis. di CI).

## Batasan yang diketahui

- Data belum diverifikasi terhadap peraturan kurikulum resmi; modul tidak pernah menyatakan mata kuliah "boleh diambil" atau "terblokir".
- Syarat tambahan berbentuk teks hanya ditampilkan dan dibaca angka SKS-nya; tidak ditafsirkan lebih jauh.
- SKS dari mata kuliah di luar dataset tidak ikut terhitung.
- Rencana tidak memeriksa jadwal kelas, kuota, atau batas SKS resmi.
