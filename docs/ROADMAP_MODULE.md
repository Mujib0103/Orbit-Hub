# Modul Roadmap Mata Kuliah

Modul ini menampilkan hubungan prasyarat antarmata kuliah sebagai peta interaktif. Pengguna bisa memilih mata kuliah, melihat prasyarat dan mata kuliah lanjutannya, menandai status pribadi, dan menyusun rencana semester. Alamatnya `/modul/roadmap/`; alamat katalog lama `/fitur/roadmap` dialihkan ke sana.

Orbit bukan layanan resmi universitas. Data kurikulum adalah hasil ekstraksi yang belum diverifikasi, jadi semua hasil modul ini adalah bantuan perencanaan, bukan keputusan registrasi.

## Berkas

| Berkas | Isi |
|---|---|
| `roadmap_engine.py` | Mesin graf dan aturan: validasi dataset, BFS, jalur terpendek, siklus, urutan topologis, pencarian, saringan, evaluasi prasyarat, analisis rencana, tata letak. Tanpa Flask. |
| `roadmap_simulation.py` | Simulasi andaikan (v2.1): membaca skenario, membangun keadaan andaikan dari salinan data, menghitung dampak, perbandingan, dan data tampilan peta. Tanpa Flask, tanpa penyimpanan. |
| `roadmap_analytics.py` | Analisis pengaruh (v2.2): jangkauan, betweenness Brandes, rantai terpanjang, peringkat, skala warna, analisis pribadi, subgraf untuk jalur bidang. Tanpa Flask, tanpa pustaka graf. |
| `roadmap_specialization.py` | Galaksi Karier (v2.3): memuat dan memvalidasi katalog bidang, jalur bidang (fondasi, inti, sasaran, prasyarat pendukung), tata letak kolom jalur, kemajuan, perbandingan dua bidang, analisis pengaruh di dalam jalur, irisan dengan Simulation Lab. Tanpa Flask. |
| `modul_roadmap.py` | Blueprint Flask `roadmap`: rute, penyimpanan SQLite, integrasi Kalkulator IP. |
| `roadmap_import.py` | Perintah impor dataset dan katalog bidang (validasi, lalu salin ke `instance/`). |
| `data/roadmap/demo_curriculum.json` | Kurikulum sintetis 12 mata kuliah untuk demo dan uji. Bukan data resmi. |
| `data/roadmap/demo_specializations.json` | Katalog bidang sintetis untuk kurikulum demo (kode `DEMO…`). Juga contoh lengkap format katalog. Katalog untuk dataset asli **tidak** ada di repositori; lihat [Distribusi data](#distribusi-data). |
| `data/roadmap/aliases.json` | Singkatan pencarian (mis. DDP 1, SDA) yang dipakai di repo ini. |
| `templates/roadmap/` | `app.html` (cangkang ruang kerja layar penuh), halaman utama, dan potongan HTML (detail, rencana, statistik, jalur, petunjuk impor). `missing.html` dan `galaxy_setup.html` adalah halaman petunjuk bila dataset atau katalog bidang belum dipasang. |
| `static/js/roadmap/` | `camera.js` (geser/zoom), `graph.js` (gambar simpul dan garis, lapisan simulasi), `simulation.js` (pengendali Lab Simulasi: daftar token, permintaan, fokus), `analysis.js` (pengendali Analisis: ukuran, cakupan, permintaan, fokus), `main.js` (alur interaksi), `galaxy-math.js` (proyeksi, kamera, tata letak, *hit-test*, penempatan label; murni), `galaxy-render.js` (Canvas 2D prosedural), `galaxy.js` (pengendali Galaksi Karier). |
| `static/css/galaxy.css` | Gaya halaman Galaksi Karier saja (dimuat hanya di `/galaksi`). |
| `static/css/roadmap.css` | Gaya ruang kerja, tema gelap (tinta netral) dan terang (porselen hangat) yang dirancang terpisah. |
| `tests/test_roadmap.py` | Uji mesin, rute, penyimpanan, dan regresi dataset asli. |
| `tests/test_roadmap_simulation.py` | Uji simulasi: skenario, dampak, perbandingan, rute, keamanan, dan regresi dataset asli. |
| `tests/test_roadmap_specialization.py` | Uji katalog, jalur, kemajuan, perbandingan, analisis bidang, rute Galaksi, keamanan, dan regresi katalog asli; menjalankan `tests/js/galaxy_math.mjs` dan `tests/js/galaxy_boot_smoke.mjs` bila Node.js ada. |
| `tests/test_roadmap_analytics.py` | Uji analisis: ukuran struktural, betweenness dan rantai terpanjang (dibandingkan dengan brute force), skala, analisis pribadi, rute, isolasi pengguna, dan regresi dataset asli. |

Berkas bersama yang diubah hanya untuk pendaftaran modul: `app.py` (mendaftarkan blueprint), `konten.py` (entri katalog mengarah ke modul), dan `templates/akademik_layout.html` (tab navigasi Roadmap). Sejak v2 halaman Roadmap tidak lagi memakai `akademik_layout.html` atau tata letak publik; cangkangnya sendiri (`templates/roadmap/app.html`) memperluas `layouts/document.html` dan memuat tautan modul akademik yang sama.

## Dataset

Dataset asli tidak disimpan di Git karena hak redistribusinya belum jelas. Setiap anggota mengimpornya sendiri (lihat juga [Distribusi data](#distribusi-data)):

```bat
python roadmap_import.py jalur\ke\csui_curriculum_complete.json --periksa
python roadmap_import.py jalur\ke\csui_curriculum_complete.json
```

`--periksa` hanya memvalidasi. Tanpa `--periksa`, dataset yang lolos validasi disalin ke `instance/roadmap/curriculum.json`, beserta `instance/roadmap/import.json` (waktu impor, nama berkas, SHA-256). Dataset yang punya galat ditolak. Folder `instance/` sudah diabaikan Git.

Tanpa dataset, halaman menampilkan petunjuk impor. Kurikulum sintetis selalu bisa dibuka dengan `/modul/roadmap/?kurikulum=demo`; status demo disimpan terpisah (program `DEMO`).

Lokasi bisa diganti lewat konfigurasi Flask `ORBIT_ROADMAP_DATA` (dataset tunggal), `ORBIT_ROADMAP_PROGRAMS` (folder program studi), `ORBIT_ROADMAP_SPECIALIZATIONS` (katalog bidang), dan `ORBIT_ROADMAP_DB` (basis data). Bila `ORBIT_ROADMAP_DATA` diatur tanpa `ORBIT_ROADMAP_PROGRAMS` (uji dan QA), hanya berkas tunggal itu yang dipakai, sehingga kurikulum asli di `instance/` tidak ikut terbaca.

### Beberapa program studi

Beberapa kurikulum bisa dipasang berdampingan, satu berkas per program di `instance/roadmap/programs/<KODE>.json`. Nama berkas harus sama dengan `metadata.program`; berkas lain di folder itu (catatan impor, README) diabaikan, dan berkas yang namanya tidak cocok dilewati dengan catatan.

```
python roadmap_import.py jalur\ke\IS\curriculum.json --prodi IS        # -> instance/roadmap/programs/IS.json
python roadmap_import.py --katalog jalur\ke\katalog-IS.json --prodi IS  # -> instance/roadmap/specializations/IS.json
```

`--prodi` menolak dataset yang `metadata.program`-nya berbeda. Berkas tunggal lama `instance/roadmap/curriculum.json` tetap dipakai bila programnya belum ada di folder (folder didahulukan), jadi pemasangan satu program bekerja seperti sebelumnya.

**Program aktif.** SCELE hanya memberi id dan nama pengguna, tidak pernah program studi, jadi Orbit tidak menebaknya. Urutannya: (1) satu-satunya program yang terpasang; (2) pilihan tersimpan pemilik; (3) satu-satunya program tempat pemilik sudah punya progres (datanya sendiri, mis. dari sebelum ada pemilih). Selain itu Roadmap dan Galaksi menampilkan halaman *Pilih program studi*, Dasbor meminta memilih, dan API yang butuh kurikulum menjawab 404. Pilihan disimpan per pemilik di tabel `roadmap_choice` (lihat di bawah) dan bisa diganti dari kepala halaman. Progres sudah dikunci `(owner, program)`, jadi berganti program tidak mencampur atau menghapus status dan rencana. Tautan SCELE↔mata kuliah (v3.0) juga dikunci per program.

**Katalog bidang per program.** Galaksi memakai `instance/roadmap/specializations/<KODE>.json`, atau berkas bersama lama `specializations.json` hanya bila katalog itu dibuat untuk program yang sama. Bidang program lain tidak pernah dipinjam walaupun sebagian kode mata kuliahnya sama; tanpa katalog yang cocok, Galaksi menampilkan cara memasangnya.

**Periode kampus mitra.** Bila dataset memuat `partner_period` (mis. IK KKI), semester dan nama kampus ditampilkan apa adanya di Rencana dan panel *Sumber data*. Dataset tidak memuat mata kuliah atau aturan kelulusan periode itu, jadi Roadmap tidak membuat semester kosong untuknya.

**Data tamu.** Saat menyalin data tamu ke akun, progres Roadmap disalin per program tempat tamu punya progres, ke program yang sama di akun. Akun yang belum memilih program ikut memakai pilihan tamu; pilihan akun yang sudah ada tidak ditimpa.

**Belum ditangani.** Dataset AI menandai sebagian prasyarat sebagai *soft*. Mesin graf masih memperlakukan semua prasyarat langsung sama (seperti graf langsung di sumbernya). Arti *soft* untuk kelayakan belum diverifikasi, jadi perubahannya menunggu keputusan tim.

### Distribusi data

Keputusan finalisasi (Desember 2026, menggantikan keputusan v2.3): kurikulum keempat prodi (AI, CS, CS_KKI, IS) dan katalog Galaksi Karier-nya **ikut Git** di `instance/roadmap/`, agar `git clone` + `python app.py` langsung bekerja. Sumbernya hasil tangkapan course.csui.dev, tidak diverifikasi terhadap kurikulum resmi; lihat `instance/roadmap/programs/SUMBER_README.md`.

| Berkas | Lokasi | Ikut Git | Asal |
|---|---|---|---|
| Kurikulum sintetis | `data/roadmap/demo_curriculum.json` | ya | ditulis tangan, kode `DEMO…` |
| Katalog bidang sintetis | `data/roadmap/demo_specializations.json` | ya | ditulis tangan, `"sintetis": true` |
| Singkatan pencarian | `data/roadmap/aliases.json` | ya | kode + singkatan umum |
| Kurikulum per program studi | `instance/roadmap/programs/{AI,CS,CS_KKI,IS}.json` (+ `SUMBER_README.md`, `validation_report.md`) | **ya** | hasil tangkapan course.csui.dev |
| Katalog bidang per program | `instance/roadmap/specializations/{AI,CS_KKI,IS}.json` | **ya** | kurasi Orbit |
| Katalog bidang IK (8 bidang, kurasi Orbit) | `instance/roadmap/specializations.json` | **ya** | kurasi Orbit (lokasi lama, dibaca `catalogue_path()`) |
| Dataset tunggal lama, catatan impor (`*.import.json`, `import.json`) | `instance/roadmap/` | tidak | `roadmap_import.py` (prodi tambahan) |
| Basis data pengguna (`*.sqlite3`) | `instance/` | **tidak pernah** | dibuat aplikasi |

`.gitignore` mengabaikan seluruh `instance/` kecuali daftar berkas di atas (pengecualian per berkas), serta `*.sqlite3`, `*.db`, `.env*`, dan venv di mana pun. Uji `UjiBatasDistribusi` memeriksa bahwa berkas yang didistribusikan tidak diabaikan, data pribadi dan rahasia diabaikan, isi `instance/` yang tercatat hanya daftar izin, dan dataset tidak memuat identitas pengguna.

Memasang prodi atau katalog **tambahan** (yang belum ada di repositori):

```bat
python roadmap_import.py --katalog jalur\ke\specializations.json --periksa
python roadmap_import.py --katalog jalur\ke\specializations.json
python roadmap_import.py jalur\ke\csui_curriculum_complete.json --katalog jalur\ke\specializations.json
```

- Katalog divalidasi persis seperti di aplikasi: terhadap dataset yang terpasang (atau dataset yang diimpor bersamaan, atau `--kurikulum <berkas>`), dimuat dengan `aliases.json` yang sama. Katalog ditolak bila ada **satu saja** catatan validasi: kode tidak dikenal, nama berbeda, peran salah, bukti tidak ditemukan, program berbeda. Kode yang hilang tidak pernah diganti otomatis.
- Bila dataset dan katalog diimpor bersamaan, keduanya divalidasi dulu; bila katalog gagal, dataset juga tidak disalin.
- `specializations-import.json` mencatat waktu impor, nama berkas, SHA-256 katalog, SHA-256 dataset yang dipakai untuk validasi, dan jumlah bidang.
- Opsi lain: `--tujuan-katalog` (lokasi hasil), `--kurikulum` (dataset untuk validasi).

Keadaan aplikasi:

| Keadaan | Roadmap, Simulasi, Analisis | Galaksi Karier |
|---|---|---|
| Salinan baru dari Git | lengkap untuk AI, CS, CS_KKI, IS (pilih prodi) | lengkap untuk keempat prodi |
| Folder kurikulum kosong | petunjuk impor dataset; `?kurikulum=demo` lengkap | petunjuk impor dataset; `?kurikulum=demo` lengkap dengan katalog sintetis |
| Dataset asli terpasang, katalog belum | lengkap; detail mata kuliah tanpa bagian "Bidang terkait" | halaman `galaxy_setup.html`: katalog belum dipasang + cara memasangnya. Tidak ada kanvas kosong atau bidang tebakan. `/galaksi/data` menjawab 404 dengan pesan yang sama. |
| Katalog rusak, untuk program lain, atau tanpa bidang yang lolos | lengkap | halaman yang sama dengan alasannya (tanpa lokasi berkas) |
| Dataset dan katalog terpasang | lengkap | lengkap |

Format katalog (contoh lengkap: `data/roadmap/demo_specializations.json`):

| Kunci | Isi |
|---|---|
| `program` | kode program kurikulum (`metadata.program` dataset); katalog untuk program lain ditolak seluruhnya |
| `sintetis` | `true` hanya untuk katalog contoh |
| `versi`, `_catatan` | informasi, tidak dibaca aplikasi |
| `bidang[]` | `id` (huruf kecil, angka, tanda hubung), `nama`, `nama_en`, `ringkas`, `kompetensi[]` (≤ 8), `catatan` (opsional), `visual` {`palet`, `pola`, `cincin` 0–3, `miring` −40–40}, `matkul[]` |
| `matkul[]` | `kode`, `nama` (hanya untuk memeriksa kode yang diganti), `peran` (`fondasi`, `inti`, `pilihan`), `alasan` (kalimat tulisan sendiri, ≥ 20 karakter), `bukti[]` (istilah pendek yang harus ditemukan di metadata akademik mata kuliah itu) |

Jangan menyalin deskripsi, daftar topik, atau capaian pembelajaran ke katalog. `alasan` ditulis sendiri; `bukti` cukup istilah pendek.

Pemeriksaan kebocoran (v2.3, dijalankan di luar repositori): setiap berkas yang akan terdistribusi dan setiap blob di basis objek Git lokal (semua cabang, remote, reflog, dan blob tak terjangkau) dibandingkan dengan dataset asli (potongan 10 kata dari deskripsi, capaian, dan sumber; label topik ≥ 3 kata) dan dengan katalog asli (istilah bukti ≥ 2 kata, kalimat alasan). Hasilnya 0 temuan. Yang ada hanya kode mata kuliah di `aliases.json`, uji, dan dokumen ini, yang sudah di-commit sejak v1.

Bila kelak izin redistribusi diberikan: salin katalog ke `data/roadmap/`, hapus aturannya dari `.gitignore`, dan jadikan lokasi itu cadangan di `catalogue_path()` (`modul_roadmap.py`). Uji `test_lokasi_bawaan_di_instance` perlu disesuaikan bersamaan.

### Validasi

`build_curriculum` tidak mempercayai kolom turunan di dataset. Relasi dihitung ulang dari kolom `prerequisites`, lalu dibandingkan dengan `prerequisites_direct/indirect`, `unlocks_direct/indirect`, `edges`, `statistics`, dan `semester_groups` bila ada. Yang diperiksa: kunci JSON ganda, kode ganda atau tidak valid, nama kosong, SKS atau semester tidak sah, prasyarat ke diri sendiri, prasyarat ganda, kode prasyarat yang tidak ada, dan siklus.

Teks prasyarat yang bukan kode mata kuliah (mis. `"100 SKS"`) disimpan sebagai *syarat tambahan* dan tidak digambar sebagai garis. Angka SKS di dalamnya dibaca sebagai `minimum_credits`.

Hasil untuk dataset asli saat ini: 70 mata kuliah (32 wajib, 38 pilihan), 81 relasi langsung, 123 pasangan tidak langsung, 204 pasangan terjangkau, 3 mata kuliah dengan syarat tambahan, tanpa siklus, semua pemeriksaan silang cocok. DDP1 (`CSGE601020`) membuka 6 mata kuliah secara langsung, DDP2 (`CSGE601021`) membuka 5.

## Mesin graf

Arah sisi selalu **prasyarat → mata kuliah lanjutan**. `CourseGraph` menyimpan dua daftar ketetanggaan: `after[a]` (yang membutuhkan a) dan `before[b]` (prasyarat b).

- Relasi tidak langsung: BFS dengan himpunan `seen`, jadi tetap berhenti walau data memiliki siklus. Hasilnya `{kode: jarak}`; jarak 1 = langsung.
- Jalur terpendek: BFS dengan rekonstruksi induk. `count_paths` memberi jumlah jalur terpendek (BFS) dan jumlah semua jalur (pemrograman dinamis di atas urutan topologis).
- Siklus: DFS iteratif tiga warna. Urutan topologis: algoritma Kahn.
- Tata letak: Python menghitung sel grid unik untuk setiap simpul (kolom semester, urutan barycenter untuk mengurangi persilangan; mata kuliah pilihan dikelompokkan per klaster di pita terpisah). JavaScript hanya mengubah sel menjadi piksel dan merutekan garis (lihat *Perutean garis*).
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

Pilihan program studi (lihat *Beberapa program studi*) disimpan di basis data yang sama:

```sql
CREATE TABLE roadmap_choice (owner TEXT PRIMARY KEY, program TEXT, updated_at TEXT)
```

Tabel dibuat saat pilihan pertama disimpan; basis data lama tanpa tabel ini tetap terbaca.

GET membuka basis data hanya-baca dan tidak pernah membuat berkas. Penulisan memakai `BEGIN IMMEDIATE` dan koneksi selalu ditutup. Skema Kalkulator IP tidak disentuh.

### Integritas data (v4.0)

- **Entri tak dikenali dipertahankan.** Status dan entri rencana untuk kode yang tidak ada di kurikulum aktif (mis. setelah berkas kurikulum diganti) tidak ditampilkan, tetapi ditulis kembali apa adanya pada setiap perubahan. Rencana menampilkan catatan "N catatan tersimpan…". Memasang kurikulum lama lagi mengembalikan semuanya.
- **Baris rusak tidak ditimpa.** Bila JSON tersimpan tidak bisa dibaca, penulisan ditolak (409 untuk JSON, pengalihan dengan pesan untuk formulir). GET tetap menampilkan keadaan kosong tanpa menulis.
- **Riwayat dan urungkan.** Setiap perubahan dicatat di tabel tambahan (dibuat otomatis, tidak mengubah tabel lama):

  ```sql
  CREATE TABLE roadmap_history (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT, program TEXT,
    at TEXT, action TEXT, summary TEXT, undo TEXT)
  ```

  50 baris terakhir per pemilik dan program. Bila langkah terakhir mengeluarkan mata kuliah dari rencana (`hapus` atau `kosongkan`), kolom `undo` menyimpan entri yang keluar dan status yang ikut berubah; `aksi=urungkan` mengembalikannya sekali. Status yang sudah diubah lagi setelahnya tidak ditimpa.
- **Konfirmasi.** "Kosongkan rencana" tetap butuh `konfirmasi=ya` di server; dengan JavaScript juga ada dialog konfirmasi yang menyebut jumlah mata kuliah.
- **Ekspor.** `GET /modul/roadmap/ekspor` mengunduh status, rencana, target SKS, dan entri tak dikenali milik pemilik aktif untuk program aktif (`orbit-hub.roadmap-progress.v1`). Hanya baca.

Versi lama menyimpan status di `localStorage` (`roadmap.course_statuses`). Bila browser masih menyimpannya, halaman menawarkan untuk menambahkannya ke server lewat `POST /modul/roadmap/impor-lokal`; status yang sudah ada tidak ditimpa.

## Rute

| Rute | Fungsi |
|---|---|
| `GET /modul/roadmap/` | Ruang kerja. Parameter: `matkul`, `q`, `semester`, `jenis`, `klaster`, `status`, `tampilan` (`daftar`, `rencana`, `analisis`, atau `simulasi`; kosong atau nilai lain = Peta), `ukuran` dan `cakupan` (Analisis), `andai` (token skenario, boleh berulang), `kurikulum=demo`. Formulir simulasi tanpa JavaScript (`tambah`, `andaian`, `ke_semester`) digabung ke `andai` lalu dialihkan (303) ke URL kanonis. |
| `GET /modul/roadmap/simulasi` | Hitung saja, tidak menulis apa pun. Parameter: `andai` (berulang), `matkul`, `dasar` (sidik data asli dari hasil sebelumnya). JSON: skenario, catatan, ringkasan, data peta, `baseline_changed`, dan potongan HTML. 422 untuk token atau kode tidak sah, 404 bila kurikulum belum ada. |
| `GET /modul/roadmap/analisis` | Hitung saja, tidak menulis apa pun. Parameter: `ukuran` (`jangkauan`, `langsung`, `perantara`, `rantai`, `wajib`, `rencana`), `cakupan` (`semua`, `wajib`), `matkul`. JSON: ukuran, cakupan, data peta (tingkat, nilai, peringkat, rantai), baris ringkas untuk panel ciut, dan potongan HTML. `Cache-Control: no-store`. 422 untuk nilai tidak sah, 404 bila kurikulum belum ada. |
| `GET /modul/roadmap/galaksi` | Galaksi Karier (v2.3). Parameter: `bidang`, `tampilan` (`galaksi` bawaan, `jalur`, `banding`), `sasaran` (berulang, maks. 12, hanya pilihan bidang itu), `banding` (bidang kedua), `matkul`, `kurikulum=demo`. Nilai tidak sah ditampilkan sebagai catatan dan diabaikan, tidak pernah diganti diam-diam. |
| `GET /modul/roadmap/galaksi/data` | Sama dengan di atas sebagai JSON (`scene`, potongan HTML panel/panggung/remah/tampilan, `url`, `title`). 422 bila ada nilai tidak sah. `Cache-Control: no-store`. |
| `GET /modul/roadmap/matkul/<kode>` | Potongan HTML detail mata kuliah. |
| `GET /modul/roadmap/cari?q=` | JSON hasil pencarian berperingkat (kode, alias, nama). |
| `GET /modul/roadmap/jalur?dari=&ke=` | JSON jalur terpendek, jalur arah sebaliknya bila tidak ada, jumlah jalur, dan potongan HTML. |
| `POST /modul/roadmap/status` | Ubah status (`code`, `status`). |
| `POST /modul/roadmap/rencana` | `aksi` = `tambah`, `pindah`, `hapus`, `target`, `kosongkan` (perlu `konfirmasi=ya`), atau `urungkan` (langkah terakhir yang mengeluarkan dari rencana; 422 bila tidak ada). |
| `GET /modul/roadmap/ekspor` | Unduh progres milik sendiri untuk program aktif (JSON, hanya baca). |
| `POST /modul/roadmap/impor-lokal` | Migrasi status dari `localStorage`. |
| `POST /modul/roadmap/prodi` | Simpan program studi pilihan pemilik aktif (`prodi`; `tujuan=galaksi` kembali ke Galaksi). Program yang tidak terpasang ditolak. |

POST menerima JSON (dipakai JavaScript, jawaban berisi status terbaru dan potongan HTML) atau formulir biasa (tanpa JavaScript, dijawab dengan pengalihan 303). Formulir tanpa JavaScript membawa `tampilan`, jadi pengalihan kembali ke mode asal (mis. `?tampilan=rencana#rencana`). Seluruh halaman tetap bisa dipakai tanpa JavaScript lewat Daftar, Rencana, dan formulir.

## Integrasi

- **Kalkulator IP**: detail mata kuliah menampilkan catatan kalkulator milik pemilik yang sama bila nama, alias, atau kodenya *persis* sama. Nama yang cocok ke lebih dari satu mata kuliah diabaikan. Nilai kalkulator tidak pernah mengubah status roadmap.
- **SCELE**: hanya identitas akun yang dipakai. Orbit tidak membaca transkrip, jadi status kelulusan selalu diisi pengguna.
- **Agenda Penilaian**: belum terhubung. Agenda belum menyimpan kode mata kuliah, jadi tugas belum bisa dicocokkan dengan aman. Kontrak yang dibutuhkan: setiap item agenda memiliki `course_code` yang sama dengan kode di dataset; setelah itu detail roadmap dapat membaca item agenda milik pemilik yang sama secara hanya-baca.

## Ruang kerja (v2)

Roadmap adalah aplikasi satu layar, bukan halaman yang digulir. Strukturnya dari atas ke bawah:

1. **Kepala ringkas** (`.rm-top`, tetap di aliran dokumen, tidak melayang): merek, identitas modul "Roadmap" dan nama program, pencarian global, navigasi modul akademik (Kalkulator IP, Roadmap, Agenda, Nilai SCELE), Bantuan, tema, dan akun. Di bawah 72rem navigasi, bantuan, tema, dan akun masuk ke menu (`ui.js` `initMenus`).
2. **Bilah alat** (`.rm-bar`): mode **Peta / Daftar / Rencana / Analisis / Simulasi**, navigasi kamera *Lihat* (Wajib, semester 1–8, Pilihan, Semua), mode *Sorot*, **Cari jalur**, dan **Saring** (popover berisi saringan).
3. **Area kerja** (`.rm-work`): isi mode aktif plus inspektur di kanan.
4. **Bilah status** (`.rm-foot`): *Sumber data* (popover berisi atribusi, hasil validasi, dan batasan), legenda warna relasi, dan jumlah mata kuliah yang terlihat.

Bila tinggi jendela ≥ 34rem dan JavaScript aktif, aplikasi tepat setinggi viewport dan panel digulir di dalamnya. Lebih pendek (ponsel mendatar, zoom 200%), halaman kembali bisa digulir dan peta memakai tinggi minimum 26rem.

### Mode

Mode adalah tautan sungguhan (`?tampilan=…`, `aria-current="page"`), jadi berfungsi tanpa JavaScript. Dengan JavaScript, `main.js` berpindah mode tanpa memuat ulang, mempertahankan pilihan, kamera, dan saringan, serta menambah entri riwayat browser (tombol Kembali kembali ke mode sebelumnya). Tanpa JavaScript, Peta tidak bisa digambar, sehingga mode Peta menampilkan Daftar.

- **Peta**: graf prasyarat.
- **Daftar**: kelompok semester dan klaster, dengan jumlah P/L dan evaluasi.
- **Rencana**: perencana semester yang sama dengan v1 (semua aksi tetap), ringkasan status pribadi, tombol *Lihat di peta* pada setiap entri, dan bilah beban terhadap target SKS pribadi (hanya bila target diisi).
- **Analisis**: Orbit Academic Intelligence, peta panas pengaruh struktural di atas peta yang sama (lihat di bawah).
- **Simulasi**: Orbit Simulation Lab di atas peta yang sama (lihat di bawah).

### Peta

- Latar padat tanpa grid titik atau tekstur. Kolom semester dan pita pilihan hanya diberi judul teks, tanpa kotak.
- Simpul berukuran tetap 184 × 64 di semua tingkat zoom. Isi simpul mengikuti *zoom semantik* (`ZOOM_LEVELS` di `graph.js`): `far` (< 45%, nama besar + ikon status), `compact` (< 80%, nama + ikon), `normal` (nama, ikon, SKS), `detail` (≥ 135%, ditambah kode dan tanda syarat tambahan). Nama lengkap selalu ada di `aria-label` dan inspektur; tooltip ditambahkan hanya bila nama terpotong.
- Bingkai awal memprioritaskan kurikulum wajib: seluruh kolom semester bila skalanya ≥ 50%, selain itu semester awal pada skala terbaca.
- Kamera: seret, gulir (bila halaman tidak bisa digulir), Ctrl/⌘ + gulir atau cubit untuk zoom di sekitar penunjuk, tombol +/−, `0` (tampilkan semua yang terlihat), dan bingkai *Lihat*. Navigasi *Lihat* hanya memindahkan kamera; *Saring* mengubah apa yang disorot. Peta mini bisa dibuka-tutup (tertutup bawaan di layar kecil).
- Saringan aktif ditandai di atas peta. Bila mata kuliah terkait dengan pilihan ikut diredupkan saringan, catatan itu menyebut jumlahnya dan menawarkan *Tampilkan semua*.
- Arahkan kursor ke simpul untuk pratinjau relasi langsungnya; pilihan yang sedang aktif tetap tertandai.

### Perutean garis

Simpul berada di grid, sehingga celah antarkolom (kanal) dan antarbaris (lajur) tidak pernah berisi simpul.

- **Wajib → wajib**: kurva Bézier kubik dengan garis singgung horizontal di setiap kanal. Garis yang melompati kolom melewati setiap kolom perantara melalui *gerbang* (sel kosong atau lajur) dengan garis lurus. Garis yang berbagi gerbang diberi jalur berbeda secara deterministik.
- **Wajib → pilihan**: setiap mata kuliah asal memiliki satu *batang*: turun di kanalnya, menyusuri jalur busnya sendiri di antara dua pita, lalu turun di kanal kolom tujuan. Garis dari asal yang sama berbagi batang (dibundel), dengan sudut membulat.
- Garis dasar tipis, tanpa mata panah, dan berwarna padat (bukan transparan) agar bundel tidak menggelap. Arah dibaca dari kiri ke kanan dan dari *soket* di sisi simpul. Garis yang disorot diberi warna relasi dan mata panah kecil.
- Semua garis adalah prasyarat langsung dari dataset; tidak ada garis yang dibuat dari relasi tidak langsung. Pemeriksaan geometri (QA) dengan dataset asli: 0 dari 81 garis melewati simpul yang tidak terkait.

### Warna relasi

Terpilih = lavender Orbit, prasyarat (hulu) = amber, lanjutan (hilir) = sian/teal. Langsung = garis utuh dan lencana P/L terisi; tidak langsung = garis putus-putus dan lencana bergaris tepi; tidak terkait = diredupkan. Status pribadi tetap dibedakan dengan bentuk ikon, terpisah dari warna relasi.

### Inspektur

Di desktop menjadi kolom kanan dengan gulir sendiri; di tablet (≤ 64rem) melayang di atas peta; di ponsel (≤ 48rem) menjadi lembar bawah yang menyisakan bagian atas peta, dengan `safe-area-inset-bottom`. Urutannya: identitas (dengan *Pusatkan di peta*, *Bingkai relasinya* — bingkai kamera untuk mata kuliah terpilih beserta relasi yang sedang disorot — dan *Telusuri rantai*/tampilan fokus) → status pribadi dan kesiapan → prasyarat dan lanjutan → isi mata kuliah (dilipat) → rencana dan catatan (tambah/pindah/keluarkan dari rencana, *Lihat di Rencana*, catatan Kalkulator IP, Agenda).

### Cari jalur

Kartu ringkas di pojok kiri atas peta. Logika tetap di Python (`/jalur`). Kartu menampilkan langkah bernomor, menyorot jalur, bisa membingkai jalur, dan menjelaskan bila tidak ada jalur atau arahnya terbalik. Teks menegaskan bahwa ini *salah satu* jalur terpendek dan langkah bukan jumlah semester.

### Papan ketik dan aksesibilitas

- `/` membuka pencarian. Di peta: panah berpindah antarsimpul (*roving tabindex*), Enter memilih, `F` tampilan fokus, `+`/`−` zoom, `0` tampilkan semua, Home ke simpul pertama.
- Esc menutup popover, lalu kartu jalur, menghapus jalur, keluar dari fokus, lalu membatalkan pilihan dan mengembalikan fokus ke simpul, baris, atau entri rencana asalnya.
- Tautan lompat ke ruang kerja, mode sebagai navigasi dengan `aria-current`, *Sorot* sebagai `radiogroup`, saran pencarian sebagai `combobox`/`listbox`, pengumuman pilihan lewat wilayah `aria-live`.
- `prefers-reduced-motion` mematikan animasi kamera, garis, dan lembar; `forced-colors` memakai warna sistem.

## Simulasi andaikan (v2.1, Orbit Simulation Lab)

Pengguna mengandaikan sebuah mata kuliah **tidak lulus**, **ditunda** ke semester lain, atau **lulus**, lalu melihat apa yang berpotensi terdampak. Simulasi tidak menyimpan apa pun.

### Empat lapisan yang tetap terpisah

1. **Catatan asli**: status pribadi (SQLite), tidak pernah ditulis oleh simulasi.
2. **Rencana asli**: rencana semester pribadi, juga tidak pernah ditulis.
3. **Skenario**: daftar token di URL, mis. `?andai=CSGE601021.tidak-lulus&andai=CSGE602070.tunda-5&andai=CSGE602040.lulus`. Paling banyak 12 masukan, satu andaian per mata kuliah (yang terakhir menggantikan yang lama di posisi yang lama, dengan catatan yang terlihat). Tidak ada di basis data atau `localStorage`; tombol Kembali membatalkan perubahan skenario satu per satu.
4. **Hasil**: dihitung ulang oleh `roadmap_simulation.simulate()` dari salinan lapisan 1–3 pada setiap permintaan.

"Tidak lulus" memakai status internal `not_started` hanya untuk perhitungan (keputusan D16: tidak ada status "gagal"). Penundaan hanya berlaku untuk mata kuliah yang ada di rencana dan ke semester yang lebih akhir; andaian yang tidak bisa berlaku tetap ditampilkan dengan alasannya dan ditandai *tanpa efek*.

### Perhitungan (Python)

- Dampak ditelusuri dengan BFS dari masukan yang berlaku (`CourseGraph.reach_union`), sekali per mata kuliah, dengan jarak terkecil dan semua masukan yang menjangkaunya. Penelusuran aman terhadap siklus.
- Mata kuliah yang **sudah lulus** dalam keadaan andaikan dicapai tetapi tidak diteruskan: simulasi tidak membatalkan kelulusan. Mata kuliah di hilirnya yang hanya terhubung lewat jalur itu dilaporkan terpisah sebagai "tidak dihitung terdampak".
- Evaluasi prasyarat dan analisis rencana dijalankan dua kali (asli dan andaikan) dengan fungsi v2.0 yang sama; perubahan dibandingkan per mata kuliah, termasuk syarat SKS minimum. Teks syarat tambahan tidak pernah dianggap terpenuhi.
- Setiap mata kuliah masuk tepat satu kelompok: *Rencana perlu ditinjau*, *Prasyarat yang diketahui belum terpenuhi*, *Prasyarat yang diketahui baru terpenuhi*, *Berpotensi terdampak* (langsung / tidak langsung), atau *Sudah lulus, tidak dibatalkan*.
- Perbandingan sebelum/sesudah memakai susunan rencana andaikan yang sebenarnya. SKS tidak dikurangi otomatis; SKS yang perlu ditinjau disebut terpisah. Tidak ada skor risiko.
- Peta hanya menyorot sisi prasyarat asli dari dataset dan satu jalur wakil per mata kuliah.
- Sidik data asli (`baseline`) dikirim balik sebagai `dasar`; bila catatan berubah (tab lain, perubahan status), hasil dihitung ulang dan pengguna diberi tahu.

### Tampilan

- Peta yang sama dengan Peta; panel Simulasi menggantikan inspektur. Di tablet panel melayang di kanan, di ponsel menjadi lembar bawah; keduanya bisa diciutkan menjadi satu bilah ringkas.
- Warna selalu disertai lencana dan teks: lavender + ✕/»/✓ = masukan skenario, amber + ! = rencana perlu ditinjau, merah redup + ✕ = prasyarat yang diketahui belum terpenuhi, hijau + ✓ = baru terpenuhi, netral = berpotensi terdampak; tidak langsung = putus-putus.
- Ringkasan (angka utama, fakta, bingkai di peta) → skenario (ubah, hapus, atur ulang, tambah) → sebelum/sesudah → hasil berkelompok. Memilih mata kuliah membuka inspektur dampak: alasan, status asli dan andaikan, masukan yang menjangkaunya, jalur wakil, persyaratan yang diketahui, catatan rencana, dan tindakan.
- Pintu masuk: tab Simulasi, *Simulasikan* di inspektur Peta, dan tombol andaikan-tunda di setiap entri Rencana. Tidak ada yang diterapkan ke rencana secara otomatis.
- *Keluar* membuang skenario dan mengembalikan mode, pilihan, dan kamera sebelumnya. Esc kembali dari inspektur ke ringkasan tanpa membuang skenario.
- Tanpa JavaScript: panel tampil selebar halaman dan semua aksi berupa tautan atau formulir GET.

## Analisis pengaruh (v2.2, Orbit Academic Intelligence)

Pertanyaan yang dijawab: *mata kuliah mana yang paling banyak membentuk perjalanan akademikku, dan mengapa?* Semua angka dihitung di `roadmap_analytics.py` dari graf prasyarat; JavaScript hanya menampilkan. Analisis tidak menulis apa pun dan tidak memberi rekomendasi.

### Dua jenis analisis

1. **Struktural**: hanya graf dataset. Sama untuk semua pengguna, tidak berhenti di mata kuliah yang sudah lulus, disimpan di cache turunan `load()` bersama dataset (dibuat ulang bila berkas dataset berubah). Untuk 70 mata kuliah dan 81 sisi, kedua cakupan dihitung sekitar 3,6 ms.
2. **Pribadi** (ukuran *Relevansi terhadap rencana*): status dan rencana pemilik sesi yang aktif ditumpangkan di atas graf. Dihitung ulang setiap permintaan, tidak pernah di-cache atau dibagi. Pemilik diambil dari sesi, bukan dari parameter.

### Ukuran

| `ukuran` | Nama | Definisi | Biaya |
|---|---|---|---|
| `jangkauan` (bawaan) | Jangkauan hilir | Banyak mata kuliah **unik** yang terjangkau lewat satu sisi atau lebih; jalur ganda dihitung sekali. Tidak langsung = jangkauan − langsung. | BFS, O(V+E) per mata kuliah |
| `langsung` | Turunan langsung | Banyak mata kuliah yang mencantumkannya sebagai prasyarat langsung (derajat keluar). | O(1) |
| `perantara` | Peran penghubung | *Betweenness centrality* berarah (Brandes 2001): jumlah pasangan berurutan (s, t), s ≠ X ≠ t, dengan pecahan jalur terpendek s → t yang melewati X. Dihitung dengan `Fraction` agar tepat. Nilai ternormalisasi = mentah / ((V−1)(V−2)) untuk V > 2, selain itu 0. | O(V·E) |
| `rantai` | Rantai hilir terpanjang | Langkah pada rantai prasyarat terpanjang yang dimulai dari mata kuliah ini. Hanya bila graf asiklik. | Urutan topologis + DP, O(V+E) |
| `wajib` | Turunan wajib | Bagian jangkauan hilir yang berstatus wajib; pilihan dihitung terpisah di inspektur. | ikut BFS |
| `rencana` | Relevansi terhadap rencana | Untuk mata kuliah yang belum lulus: banyak mata kuliah rencana (belum lulus) di hilirnya. Penelusuran berhenti di mata kuliah yang sudah lulus, sama seperti Simulation Lab. | BFS per mata kuliah |

Inspektur juga menampilkan prasyarat langsung/total, kedalaman hulu, dan turunan wajib/pilihan. `cakupan=wajib` menghitung ulang semuanya di subgraf terinduksi mata kuliah wajib; mata kuliah pilihan digambar sebagai *di luar cakupan*.

### Rantai terpanjang

Urutan topologis (Kahn) lalu pemrograman dinamis ke dua arah. Bila seri, penerus dengan kode terkecil dipilih, sehingga rantai yang ditampilkan adalah yang terkecil secara leksikografis; jumlah rantai lain yang sama panjang ikut dihitung dan disebut di layar (dataset asli: 4 langkah, Pengantar Sistem Digital → … → Internet of Things, dan 6 rantai lain yang sama panjang). Setiap langkah adalah sisi asli dataset. Rantai *melalui* sebuah mata kuliah = hulu terpanjang yang berakhir di sana + hilir terpanjang yang dimulai dari sana. Bila dataset memiliki siklus, ukuran kedalaman dan rantai ditandai *tidak tersedia*; tidak ada sisi yang dibuang dan ukuran lain tetap dihitung.

### Peringkat dan skala warna

- Peringkat kompetisi (1, 2, 2, 4) dengan tanda `=` untuk seri; urutan di antara nilai seri hanya mengikuti nama. Nilai 0 tidak diberi peringkat dan disebut jumlahnya.
- Empat tingkat warna di atas nol dengan batas yang tertulis di legenda. Batas atas tingkat i dari k = maks / 2^(k−i) (dibulatkan ke atas untuk bilangan bulat dan dibuat naik tegas): dataset asli, jangkauan → 1–6, 7–11, 12–21, 22–42. Pembagian berlipat dipakai karena satu mata kuliah (DDP1 = 42) jauh di atas yang lain; interval sama lebar akan menaruh hampir semuanya di tingkat 1. Ukuran pecahan ditulis sebagai interval setengah terbuka (`≤ 5,2`, `> 5,2–10,4`, …). Ini bukan persentil dan bukan kategori risiko.
- Skala warna sekuensial dirancang terpisah untuk tema gelap dan terang (`--rm-heat-1..4`). Warna tidak pernah berdiri sendiri: setiap simpul memiliki lencana angka, `aria-label` berisi nilai, peringkat, dan tingkat, dan `forced-colors` memakai tebal tepi per tingkat.

### Tampilan

- Panel Analisis menggantikan inspektur (desktop: kolom kanan; tablet: melayang; ponsel: lembar bawah yang bisa diciutkan menjadi satu bilah berisi ukuran dan nilai teratas atau nilai mata kuliah yang sedang dilihat).
- Ringkasan menjawab dulu (angka utama + mata kuliahnya + seri), lalu ukuran dan cakupan, legenda, peringkat (10 teratas + sisanya dilipat), rantai terpanjang (bisa disorot di peta), relevansi pribadi, dan definisi.
- Memilih mata kuliah (peta, peringkat, atau tautan) membuka inspektur analitis: nilai dan peringkat → penjelasan dalam kalimat dari angka mesin → fakta struktural → relevansi terhadap rencana → rantai melalui mata kuliah ini → turunan langsung → tindakan *Pusatkan*, *Bingkai relasinya*, *Sorot rantai*, *Detail lengkap*, *Simulasikan*, dan *Andaikan tidak lulus* (tidak muncul untuk yang sudah lulus).
- Mata kuliah yang sudah lulus tetap menunjukkan pengaruh strukturalnya, tetapi dijelaskan bukan sebagai hambatan pribadi.
- Pintu masuk: tab Analisis dan tautan *Pengaruh* di inspektur Peta. Dari Analisis ke Simulation Lab lalu *Keluar* kembali ke Analisis dengan ukuran, cakupan, dan pilihan yang sama.
- URL hanya berisi `tampilan`, `ukuran`, `cakupan`, dan `matkul` (bawaan dihilangkan); tidak ada data pribadi. Mengganti ukuran atau cakupan menambah entri riwayat. Esc menghapus sorotan rantai, lalu kembali dari inspektur ke ringkasan.
- Permintaan memakai nomor urut dan `AbortController`; jawaban lama tidak pernah menimpa yang baru. Bila gagal, isi panel lama tetap ada dengan pesan dan tombol *Coba lagi*, dan formulir dikembalikan ke pilihan yang sedang tampil.
- Tanpa JavaScript: panel selebar halaman, formulir GET dengan tombol *Terapkan*, dan semua baris berupa tautan.

### Dipakai v2.3

`subgraph(graph, codes)`, `prerequisite_closure(graph, targets)`, dan `pathway_profile(curriculum, targets)` di `roadmap_analytics.py` dipakai Galaksi Karier untuk analisis di dalam jalur bidang (lihat bagian berikut). Tidak ada mesin graf kedua.

### Titik sambung umum

`CourseGraph.bfs_tree`, `path_in_tree`, `reach_union`, `induced_edges`, dan `dependency_counts` (`roadmap_engine.py`); `GraphView.highlight()`, `showSimulation()`, dan `showAnalysis()` menerima data tampilan dari Python; `GraphView.frame()` untuk bingkai kamera bernama; mode ruang kerja di `VIEWS` (`main.js`) dan `WORKSPACES` (`modul_roadmap.py`). Perhitungan baru harus ditulis di Python, bukan di JavaScript.

## Galaksi Karier (v2.3, Orbit Career Galaxy)

Pertanyaan yang dijawab: *aku tertarik pada bidang X; mata kuliah mana yang relevan, apa fondasinya, dan prasyarat apa yang benar-benar dibutuhkan pilihan yang kuincar?* Bidang adalah jalur **eksplorasi** kurasi Orbit, bukan peminatan resmi, bukan kualifikasi profesi, dan bukan jaminan kerja. Tidak ada skor persentase, gaji, peluang kerja, atau tingkat kesulitan.

### Katalog bidang

- Berkas: `instance/roadmap/specializations.json` (program `CS`, di luar Git, dipasang dengan `roadmap_import.py --katalog`; lihat [Distribusi data](#distribusi-data)), dapat diganti lewat konfigurasi `ORBIT_ROADMAP_SPECIALIZATIONS`. Demo memakai `data/roadmap/demo_specializations.json` (ikut Git); mode demo tidak pernah menampilkan kode atau nama mata kuliah asli.
- Setiap entri mata kuliah: `kode`, `nama` (hanya untuk pemeriksaan), `peran` (`fondasi`, `inti`, `pilihan`), `alasan` (kalimat tulisan sendiri), `bukti` (istilah pendek yang harus ditemukan di topik/deskripsi/capaian mata kuliah itu di dataset lokal).
- Divalidasi setiap dimuat terhadap dataset yang terpasang: kode yang tidak ada, nama yang berbeda (kemungkinan kode diganti), duplikat, mata kuliah wajib berlabel `pilihan` atau pilihan berlabel wajib, istilah bukti yang tidak ditemukan, program yang tidak cocok, dan tampilan tidak sah. Entri bermasalah dikeluarkan dan dilaporkan; tidak ada substitusi diam-diam. Katalog asli: 0 masalah, 171 istilah bukti, semuanya ditemukan di topik.
- Delapan bidang yang diusulkan semuanya dipertahankan karena masing-masing punya bukti di dataset. Satu diganti nama: *Game Development* menjadi **Game & Interaksi**, karena dataset hanya punya satu mata kuliah khusus game (pilihan); bukti wajibnya datang dari mata kuliah interaksi (Sistem Interaksi, Pemrograman Berbasis Platform).
- **Hak redistribusi.** Berkas katalog hanya berisi kode, nama, kalimat tulisan sendiri, dan label topik pendek. Deskripsi, topik lengkap, dan capaian pembelajaran **tidak** disalin. Karena izin untuk dataset dan label turunannya belum ada, katalog ini tetap lokal (`instance/`) dan tidak di-commit; repositori hanya membawa katalog sintetis.

### Peran di jalur

| Peran | Asal | Arti |
|---|---|---|
| Fondasi | kurasi | Pengetahuan pendukung bidang. |
| Inti bidang | kurasi | Isinya langsung tentang bidang. |
| Pilihan peminatan | kurasi | Untuk dijelajahi; **tidak pernah dihitung wajib**. Hanya pilihan yang dicentang sebagai *sasaran* yang ikut ke jalur. |
| Pilihan sasaranmu | pengguna | Pilihan yang ditandai di URL `sasaran`. |
| Prasyarat pendukung | dihitung | Penutupan prasyarat (`prerequisite_closure`) fondasi + inti + sasaran yang tidak dikurasi untuk bidang ini. Dibutuhkan menurut graf, bukan pokok bidang. |

Sisi selalu diambil dari graf dataset (`induced_edges`); tidak ada sisi baru. Kolom tampilan Jalur = kedalaman prasyarat terpanjang di dalam jalur, bukan semester wajib.

### Kemajuan, perbandingan, analisis

- **Kemajuan** memakai kontrak status yang sama dengan Roadmap (tanpa tabel baru) dan selalu menyebut penyebut: *x dari n mata kuliah jalur lulus · y dari z SKS*, per kelompok (lulus, diambil, rencana, belum diketahui). "Belum diketahui" tidak berarti tidak lulus.
- **Banding** dua bidang menampilkan dua diagram Venn terpisah: irisan *kurasi* dan irisan *jalur prasyarat*, masing-masing dengan daftar dan jumlah SKS. Keduanya tidak dicampur.
- **Analisis pengaruh bidang** memakai `pathway_profile` + `analyse_graph` di subgraf jalur: jangkauan di dalam jalur dibandingkan dengan jangkauan global (mis. 5 di jalur, 3 langsung, 2 tidak langsung), 5 teratas di panel bidang. Ini bentuk graf, bukan kesulitan atau kepentingan karier.
- **Simulation Lab**: inspektur menyebut berapa mata kuliah jalur yang ikut terdampak bila mata kuliah ini tidak lulus (`simulation_overlap`, hitung saja, tidak menulis) dan menautkan skenario `andai=<kode>.tidak-lulus`. Parameter `asal`, `bidang`, dan `sasaran` membuat *Keluar* kembali ke bidang, tampilan, dan mata kuliah yang sama (divalidasi ulang di server; bidang palsu jatuh ke ikhtisar).
- **Tambah ke rencana** hanya lewat tombol eksplisit di inspektur, memakai `POST /rencana` yang sama (CSRF, validasi, isolasi pemilik). Formulir tanpa JavaScript dialihkan kembali ke Galaksi dengan sasaran yang sudah disaring. Tidak ada perencana kedua dan tidak ada penulisan otomatis.

### Navigasi

Bukan tab keenam. Pintu masuk: tautan *Galaksi Karier* di kepala Roadmap (ikon saja di ponsel, 44 px), bagian *Bidang terkait* di detail mata kuliah, dan tautan balik *← Roadmap*. Halaman Galaksi punya tiga tampilan yang berbagi satu keadaan URL: **Sistem** (kanvas), **Jalur** (graf kolom SVG + daftar), **Banding**. Remah *Galaksi / bidang / mata kuliah*; Esc mundur satu tingkat (fokus kamera → sorotan prasyarat → mata kuliah → bidang). URL tidak memuat data pribadi; status dan rencana hanya dibaca dari sesi.

### Rendering

Pilihan yang dievaluasi:

| Teknik | Keputusan |
|---|---|
| SVG | Dipakai untuk tampilan Jalur dan Venn (teks tajam, DOM, cetak). Untuk ratusan bintang dan planet berbayang, terlalu banyak simpul. |
| **Canvas 2D** | **Dipakai untuk Sistem/ikhtisar.** Cukup untuk 8 planet + ≤ 20 satelit + latar; tanpa pustaka, berjalan di semua browser. |
| CSS 3D | Tidak bisa mengurutkan kedalaman orbit dan bola berbayang dengan rapi. |
| WebGL / Three.js | Tidak disetujui dan tidak perlu untuk jumlah objek ini; menambah risiko kompatibilitas. |

Hasilnya **2.5D prosedural**: titik 3D sungguhan diproyeksikan perspektif lalu digambar sebagai sprite 2D. Bukan mesin 3D. Planet diwarnai per piksel sekali (Lambert, kutub miring, pola per bidang dari *value noise*, tepi Fresnel, halo) lalu disimpan sebagai sprite di kanvas luar layar dalam 4 ukuran (96/176/320/480 px); langit berbintang juga di-cache. Tema terang dirancang terpisah (cetakan atlas di atas kertas hangat dengan garis tinta), bukan inversi.

Proyeksi (`galaxy-math.js`): `d = p − target`; yaw di sumbu Y (`x1 = dx·cos y − dz·sin y`, `z1 = dx·sin y + dz·cos y`); pitch di sumbu X kamera (`y2 = dy·cos p + z1·sin p`, `z2 = −dy·sin p + z1·cos p`); `depth = z2 + dist`; `s = focal/depth`; layar `(cx + x1·s, cy − y2·s)`. Gambar jauh → dekat, *hit-test* dekat → jauh. Jarak kamera di-*tween* dalam ruang log, yaw lewat sudut terpendek. Posisi hanya tata letak, bukan kemiripan.

### Lapisan DOM dan aksesibilitas

Setiap planet dan satelit adalah tautan sungguhan (`<a href>`) di atas kanvas, dalam urutan DOM yang bermakna, dengan label yang ditempatkan tanpa tumpang tindih (label yang tidak muat disembunyikan tetapi tetap bisa difokus dan dibaca). Kanvas `aria-hidden`. Keyboard: Tab/Enter, panah memutar, F fokus, Esc mundur. Tanpa JavaScript: indeks tautan, formulir GET sasaran, formulir POST rencana. `prefers-reduced-motion` dan *Efek ringan* (disimpan) mematikan *tween* (perpindahan langsung) dan DPR 1. `forced-colors` memakai garis tepi sistem. Ponsel: panel menjadi lembar bawah dengan pegangan (aria-expanded), baris intip, dan *safe area*; memilih bidang membiarkan lembar di baris intip, membuka mata kuliah menaikkannya.

### Siklus hidup dan performa

Satu `requestAnimationFrame` paling banyak; bingkai hanya digambar saat ada perubahan (tidak ada loop diam), dihentikan saat tab tersembunyi atau tampilan bukan Sistem. Semua pendengar terikat satu `AbortController`; `destroy()` mengembalikan jumlah pendengar ke awal. Permintaan memakai nomor urut + abort. DPR dibatasi 2 **dan** anggaran 3,3 juta piksel (monitor besar 2× turun ke ~1,5). Selama kamera bergerak, sprite ukuran baru tidak diwarnai; sprite terdekat diregangkan dan versi tajam dibuat satu bingkai setelah kamera berhenti.

Ukuran QA (Chrome headless, *software rendering*, bukan perangkat fisik): waktu gambar rata-rata 8,2 ms (1440×900@1), 11,5 ms (1920×1080@2 → DPR 1,54), 8,2 ms (390×844@3 → DPR 2); interval bingkai p50 16,7 ms; satu bingkai 0,3–0,5 s saat sprite tajam dibuat setelah kamera berhenti; 0 bingkai saat diam; heap JS 1,7–1,8 MB setelah 24 navigasi (tanpa kenaikan pendengar).

## Uji

```bat
python -m unittest tests.test_roadmap tests.test_roadmap_simulation tests.test_roadmap_analytics tests.test_roadmap_specialization -v
```

Bila Node.js tersedia, `tests/js/roadmap_boot_smoke.mjs` menjalankan `main.js` asli di DOM tiruan (tanpa browser dan tanpa dependensi) untuk kelima mode, termasuk alur Simulasi (tambah, pilih, Esc, hapus, riwayat, keluar) dan Analisis (ganti ukuran, pilih, rantai, Esc, ke Simulasi dan kembali, riwayat). Uji ini menangkap galat runtime saat inisialisasi, mis. `init()` yang dipanggil sebelum konstanta modul ada. Uji ini bukan uji visual.

Galaksi Karier punya dua uji Node: `tests/js/galaxy_math.mjs` (proyeksi, *tween*, tata letak, *hit-test*, urutan gambar, penempatan label; nilai diturunkan tangan) dan `tests/js/galaxy_boot_smoke.mjs` (menjalankan `galaxy.js` asli di DOM tiruan dengan antrean rAF: inisialisasi, bingkai digabung, tab tersembunyi, *pick* kanvas, tautan satelit, aksi dan urutan Esc, riwayat, jawaban usang, tampilan Jalur tanpa bingkai, `destroy()`, gerak dikurangi, efek ringan, tanpa kanvas). Keduanya dijalankan otomatis oleh `tests/test_roadmap_specialization.py` dengan bundel halaman demo yang dirayapi dari aplikasi uji.

Uji analisis memakai graf kecil dengan nilai yang diturunkan tangan, dan membandingkan betweenness serta rantai terpanjang dengan implementasi brute force terpisah (mendaftar semua jalur) pada graf acak dan dataset asli. Uji mesin memakai kurikulum sintetis. Uji regresi dataset asli (statistik 70/81/123/204, DDP1 = 6, DDP2 = 5) berjalan bila dataset ditemukan di `ORBIT_ROADMAP_DATASET`, `instance/roadmap/curriculum.json`, atau `orbit-spec/`, dan dilewati bila tidak ada (mis. di CI).

Uji katalog asli (format, tidak cocok dengan kurikulum demo, valid terhadap dataset) berjalan bila katalog terpasang di `ORBIT_ROADMAP_CATALOGUE` atau `instance/roadmap/specializations.json`, dan dilewati di salinan baru. Uji distribusi (`UjiDistribusiKatalog`, `UjiImporKatalog`, `UjiBatasDistribusi`) tidak butuh data terbatas: kurikulum demo disalin sebagai "dataset terpasang" untuk memeriksa halaman katalog-belum-dipasang, katalog rusak, katalog program lain, dan perintah impor. Di salinan baru (hanya berkas yang ikut Git) seluruh uji Roadmap lulus dengan 12 uji data asli dilewati.

## Batasan yang diketahui

- Data belum diverifikasi terhadap peraturan kurikulum resmi; modul tidak pernah menyatakan mata kuliah "boleh diambil" atau "terblokir".
- Syarat tambahan berbentuk teks hanya ditampilkan dan dibaca angka SKS-nya; tidak ditafsirkan lebih jauh.
- SKS dari mata kuliah di luar dataset tidak ikut terhitung.
- Rencana tidak memeriksa jadwal kelas, kuota, atau batas SKS resmi.
- Simulasi tidak memindahkan mata kuliah lain, tidak menyarankan jadwal, dan tidak memperhitungkan ketersediaan kelas. Jarak ketergantungan bukan jumlah semester.
- Bidang Galaksi Karier adalah kurasi Orbit yang bisa salah atau belum lengkap; menyelesaikan satu bidang tidak membuat seseorang berkualifikasi profesional. Kemiripan posisi planet tidak bermakna.
- Pada layar sempit, label satelit yang tidak muat disembunyikan (tetap dapat difokus); daftar lengkap ada di panel dan tampilan Jalur.
- Analisis pengaruh mengukur bentuk graf prasyarat hasil ekstraksi, bukan kesulitan, peluang gagal, lama studi, atau kelayakan registrasi. Peran penghubung tinggi tidak berarti tidak ada jalur lain. Rantai terpanjang dalam langkah, bukan semester.
