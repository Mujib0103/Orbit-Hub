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
| `templates/roadmap/` | `app.html` (cangkang ruang kerja layar penuh), halaman utama, dan potongan HTML (detail, rencana, statistik, jalur, petunjuk impor). |
| `static/js/roadmap/` | `camera.js` (geser/zoom), `graph.js` (gambar simpul dan garis), `main.js` (alur interaksi). |
| `static/css/roadmap.css` | Gaya ruang kerja, tema gelap (tinta netral) dan terang (porselen hangat) yang dirancang terpisah. |
| `tests/test_roadmap.py` | Uji mesin, rute, penyimpanan, dan regresi dataset asli. |

Berkas bersama yang diubah hanya untuk pendaftaran modul: `app.py` (mendaftarkan blueprint), `konten.py` (entri katalog mengarah ke modul), dan `templates/akademik_layout.html` (tab navigasi Roadmap). Sejak v2 halaman Roadmap tidak lagi memakai `akademik_layout.html` atau tata letak publik; cangkangnya sendiri (`templates/roadmap/app.html`) memperluas `layouts/document.html` dan memuat tautan modul akademik yang sama.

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

GET membuka basis data hanya-baca dan tidak pernah membuat berkas. Penulisan memakai `BEGIN IMMEDIATE` dan koneksi selalu ditutup. Skema Kalkulator IP tidak disentuh.

Versi lama menyimpan status di `localStorage` (`roadmap.course_statuses`). Bila browser masih menyimpannya, halaman menawarkan untuk menambahkannya ke server lewat `POST /modul/roadmap/impor-lokal`; status yang sudah ada tidak ditimpa.

## Rute

| Rute | Fungsi |
|---|---|
| `GET /modul/roadmap/` | Ruang kerja. Parameter: `matkul`, `q`, `semester`, `jenis`, `klaster`, `status`, `tampilan` (`daftar` atau `rencana`; kosong atau nilai lain = Peta), `kurikulum=demo`. |
| `GET /modul/roadmap/matkul/<kode>` | Potongan HTML detail mata kuliah. |
| `GET /modul/roadmap/cari?q=` | JSON hasil pencarian berperingkat (kode, alias, nama). |
| `GET /modul/roadmap/jalur?dari=&ke=` | JSON jalur terpendek, jalur arah sebaliknya bila tidak ada, jumlah jalur, dan potongan HTML. |
| `POST /modul/roadmap/status` | Ubah status (`code`, `status`). |
| `POST /modul/roadmap/rencana` | `aksi` = `tambah`, `pindah`, `hapus`, `target`, atau `kosongkan` (perlu `konfirmasi=ya`). |
| `POST /modul/roadmap/impor-lokal` | Migrasi status dari `localStorage`. |

POST menerima JSON (dipakai JavaScript, jawaban berisi status terbaru dan potongan HTML) atau formulir biasa (tanpa JavaScript, dijawab dengan pengalihan 303). Formulir tanpa JavaScript membawa `tampilan`, jadi pengalihan kembali ke mode asal (mis. `?tampilan=rencana#rencana`). Seluruh halaman tetap bisa dipakai tanpa JavaScript lewat Daftar, Rencana, dan formulir.

## Integrasi

- **Kalkulator IP**: detail mata kuliah menampilkan catatan kalkulator milik pemilik yang sama bila nama, alias, atau kodenya *persis* sama. Nama yang cocok ke lebih dari satu mata kuliah diabaikan. Nilai kalkulator tidak pernah mengubah status roadmap.
- **SCELE**: hanya identitas akun yang dipakai. Orbit tidak membaca transkrip, jadi status kelulusan selalu diisi pengguna.
- **Agenda Penilaian**: belum terhubung. Agenda belum menyimpan kode mata kuliah, jadi tugas belum bisa dicocokkan dengan aman. Kontrak yang dibutuhkan: setiap item agenda memiliki `course_code` yang sama dengan kode di dataset; setelah itu detail roadmap dapat membaca item agenda milik pemilik yang sama secara hanya-baca.

## Ruang kerja (v2)

Roadmap adalah aplikasi satu layar, bukan halaman yang digulir. Strukturnya dari atas ke bawah:

1. **Kepala ringkas** (`.rm-top`, tetap di aliran dokumen, tidak melayang): merek, identitas modul "Roadmap" dan nama program, pencarian global, navigasi modul akademik (Kalkulator IP, Roadmap, Agenda, Nilai SCELE), Bantuan, tema, dan akun. Di bawah 72rem navigasi, bantuan, tema, dan akun masuk ke menu (`ui.js` `initMenus`).
2. **Bilah alat** (`.rm-bar`): mode **Peta / Daftar / Rencana**, navigasi kamera *Lihat* (Wajib, semester 1–8, Pilihan, Semua), mode *Sorot*, **Cari jalur**, dan **Saring** (popover berisi saringan).
3. **Area kerja** (`.rm-work`): isi mode aktif plus inspektur di kanan.
4. **Bilah status** (`.rm-foot`): *Sumber data* (popover berisi atribusi, hasil validasi, dan batasan), legenda warna relasi, dan jumlah mata kuliah yang terlihat.

Bila tinggi jendela ≥ 34rem dan JavaScript aktif, aplikasi tepat setinggi viewport dan panel digulir di dalamnya. Lebih pendek (ponsel mendatar, zoom 200%), halaman kembali bisa digulir dan peta memakai tinggi minimum 26rem.

### Mode

Mode adalah tautan sungguhan (`?tampilan=…`, `aria-current="page"`), jadi berfungsi tanpa JavaScript. Dengan JavaScript, `main.js` berpindah mode tanpa memuat ulang, mempertahankan pilihan, kamera, dan saringan, serta menambah entri riwayat browser (tombol Kembali kembali ke mode sebelumnya). Tanpa JavaScript, Peta tidak bisa digambar, sehingga mode Peta menampilkan Daftar.

- **Peta**: graf prasyarat.
- **Daftar**: kelompok semester dan klaster, dengan jumlah P/L dan evaluasi.
- **Rencana**: perencana semester yang sama dengan v1 (semua aksi tetap), ringkasan status pribadi, tombol *Lihat di peta* pada setiap entri, dan bilah beban terhadap target SKS pribadi (hanya bila target diisi).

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

### Disiapkan untuk fitur berikutnya (belum diterapkan)

Tidak ada tombol untuk fitur yang belum ada. Titik sambung yang tersedia: `GraphView.highlight()` menerima kumpulan relasi apa pun dari Python (mis. hasil *what-if*), `GraphView.frame()` untuk bingkai kamera bernama, mode ruang kerja di `VIEWS` (`main.js`) dan `WORKSPACES` (`modul_roadmap.py`), serta inspektur yang dibangun dari potongan server. Analisis seperti *bottleneck* atau rekomendasi harus dihitung di `roadmap_engine.py`, bukan di JavaScript.

## Uji

```bat
python -m unittest tests.test_roadmap -v
```

Bila Node.js tersedia, `tests/js/roadmap_boot_smoke.mjs` menjalankan `main.js` asli di DOM tiruan (tanpa browser dan tanpa dependensi) untuk ketiga mode. Uji ini menangkap galat runtime saat inisialisasi, mis. `init()` yang dipanggil sebelum konstanta modul ada. Uji ini bukan uji visual.

Uji mesin memakai kurikulum sintetis. Uji regresi dataset asli (statistik 70/81/123/204, DDP1 = 6, DDP2 = 5) berjalan bila dataset ditemukan di `ORBIT_ROADMAP_DATASET`, `instance/roadmap/curriculum.json`, atau `orbit-spec/`, dan dilewati bila tidak ada (mis. di CI).

## Batasan yang diketahui

- Data belum diverifikasi terhadap peraturan kurikulum resmi; modul tidak pernah menyatakan mata kuliah "boleh diambil" atau "terblokir".
- Syarat tambahan berbentuk teks hanya ditampilkan dan dibaca angka SKS-nya; tidak ditafsirkan lebih jauh.
- SKS dari mata kuliah di luar dataset tidak ikut terhitung.
- Rencana tidak memeriksa jadwal kelas, kuota, atau batas SKS resmi.
