# Orbit Hub v4.0 — Audit integritas data

Status: **Fase 0 (audit)**. Belum ada data nyata yang dipulihkan, diubah, atau dihapus. Semua pembacaan basis data
nyata dilakukan dengan SQLite `mode=ro`; semua uji otomatis dan QA peramban memakai basis data sintetis di folder
QA terpisah (bukan `instance/`). Identitas pengguna disamarkan di dokumen ini karena repositori bersifat publik.

## 1. Peta jalur tulis Roadmap

Semua progres Roadmap tersimpan di satu baris `roadmap_progress(owner, program)` (`instance/roadmap.sqlite3`).
Setiap perubahan memakai `change_progress()`: `BEGIN IMMEDIATE` → baca baris → `parse_row()` (membersihkan) →
ubah → tulis ulang **seluruh** baris. Tidak ada riwayat versi dan tidak ada log audit.

| Rute | Aksi | Yang ditulis |
|---|---|---|
| `POST /modul/roadmap/status` | ubah status satu mata kuliah | `statuses[code]` (status `unknown` = dihapus dari peta) |
| `POST /modul/roadmap/rencana` `aksi=tambah/pindah` | masukkan/pindahkan ke semester | `plan[code]`, status `planned` bila sebelumnya `unknown`/`not_started` |
| `POST /modul/roadmap/rencana` `aksi=hapus` | keluarkan satu mata kuliah | `remove_from_plan()` |
| `POST /modul/roadmap/rencana` `aksi=kosongkan` | kosongkan seluruh rencana | `remove_from_plan()` untuk semua entri |
| `POST /modul/roadmap/rencana` `aksi=target` | target SKS | `settings.target_credits` |
| `POST /modul/roadmap/impor-lokal` | impor status dari browser | hanya mengisi status yang masih kosong |
| `POST /modul/roadmap/prodi` | pilih program studi | tabel `roadmap_choice` (bukan progres) |
| Pemindahan data tamu (`/dashboard/data-tamu`) | atas persetujuan pengguna | gabung per program, tidak menimpa status yang sudah ada |

`remove_from_plan()` menghapus entri rencana; bila status mata kuliah itu masih `planned`, status dikembalikan ke
status sebelum direncanakan (`prior`), dan `prior` `unknown` berarti status dihapus. Status lain (mis. `passed`)
tidak diubah. Mengubah status **tidak** menghapus entri rencana.

## 2. Insiden: rencana semester pengguna hilang

### 2.1 Bukti terkonfirmasi

Sumber: cadangan lokal v2.3 (terbatas, tidak dipublikasikan), cadangan SQLite sebelum penerapan v3.0, dan basis
data nyata saat ini. Semua dibaca dengan `mode=ro`.

| Waktu `updated_at` (UTC) | Sumber | Status | Entri rencana |
|---|---|---|---|
| 2026-12-07 11:47:16 | cadangan v2.3 | 9: 6 `in_progress`, 3 `planned` | 9 (semester 1: 6, semester 2: 3; `prior`: 6 `in_progress`, 3 `unknown`) |
| 2026-12-08 07:10:29 | cadangan pra-v3 **dan** basis data nyata | 7: 4 `in_progress`, 3 `passed` | 0 |

- Pemilik baris sama (akun SCELE yang sama, program CS). Baris diperbarui di tempat; tidak ada baris lain yang
  menampung entri itu, jadi ini bukan salah petakan identitas atau tamu.
- Seluruh 9 kode rencana masih ada di kurikulum CS yang terpasang, dan semesternya valid (1–2). Jadi entri
  tidak dibuang oleh `clean_plan()` karena kode/semester tak dikenal.
- Cadangan pra-v3 diambil pukul 07:15:59 UTC, **setelah** perubahan 07:10:29. Kode v3.0 belum diterapkan saat
  perubahan terjadi; kode v2.3 yang berjalan saat itu memiliki logika `remove_from_plan`/`kosongkan` yang identik
  (diperiksa dari commit `b3b5bff`).
- Tidak ada skrip QA yang menulis ke basis data nyata: semua server QA yang dipakai menimpa `ORBIT_ROADMAP_DB`
  ke folder QA; satu-satunya server tanpa penimpaan (`serve_fresh.py`) melayani salinan klon terpisah dengan
  `instance/`-nya sendiri. Uji unit memakai basis data sementara; sidik jari pemilik nyata tidak berubah setelah
  setiap rangkaian uji.
- Penulisan berasal dari server pengembangan pengguna sendiri (port 5000) pada pohon kerja nyata.

### 2.2 Rekonstruksi yang konsisten dengan bukti

Perubahan dari 9 status menjadi 7 cocok persis dengan kode, tetapi **urutannya tidak bisa dipastikan** karena
hanya ada satu `updated_at`:

1. Satu mata kuliah `planned` ditandai `passed` (status berubah, entri rencana tetap).
2. Dua mata kuliah `in_progress` ditandai `passed`.
3. Semua 9 entri rencana dikeluarkan, baik lewat **"Kosongkan rencana… → Ya, kosongkan"** maupun 9 kali
   "Keluarkan dari rencana". Dua entri yang masih `planned` dengan `prior` `unknown` kehilangan statusnya;
   enam entri `in_progress` dan satu `passed` mempertahankan status.

### 2.3 Hipotesis yang belum terbukti

| Hipotesis | Mendukung | Melemahkan |
|---|---|---|
| H1 Pengguna sengaja mengosongkan rencana | Pola cocok dengan `kosongkan`; status lulus diperbarui di sesi yang sama | Pengguna melaporkan rencana "hilang", bukan dihapus |
| H2 Kosongkan tanpa sengaja | Tidak ada dialog `confirm()` (atribut `data-rm-confirm` tidak dibaca JS); tidak ada urungkan | Butuh dua klik: membuka `<details>` lalu tombol "Ya, kosongkan" |
| H3 Sembilan kali "Keluarkan dari rencana" | Hasil identik | Tidak mungkin dibedakan tanpa log; 9 aksi terpisah kurang mungkin tanpa sengaja |
| H4 Galat program/data | — | Ditolak oleh bukti 2.1 (kode masih valid, pemilik sama, tidak ada skrip QA) |

Tanpa log audit, H1–H3 tidak dapat dibedakan. Dokumen ini tidak menyimpulkan niat pengguna.

### 2.4 Rekomendasi pemulihan (BELUM dijalankan)

Pemulihan hanya atas persetujuan eksplisit pengguna, setelah cadangan baru basis data nyata dibuat:

1. Tampilkan kepada pengguna 9 entri rencana dari cadangan 2026-12-07 (kode, semester) dan bandingkan dengan
   status saat ini.
2. Bila disetujui, kembalikan **hanya** `plan` (bukan `statuses`) lewat skrip satu kali yang memakai
   `change_progress()`; entri untuk mata kuliah yang kini `passed` sebaiknya dilewati atau dikonfirmasi satu per
   satu. Status yang lebih baru tidak boleh ditimpa oleh cadangan lama.
3. Catat hasilnya dan verifikasi dengan sidik jari pemilik sebelum/sesudah.

Alternatif tanpa skrip: pengguna menyusun ulang rencana secara manual dari daftar yang ditampilkan.

## 3. Temuan integritas data

| ID | Tingkat | Temuan | Bukti | Usulan (fase 8) |
|---|---|---|---|---|
| DI-1 | **Tinggi** | Tulis-ulang setelah pembersihan: `parse_row()` membuang status/rencana yang kodenya tidak ada di kurikulum aktif (atau semesternya di luar 1–14), lalu `change_progress()` menulis hasil bersih itu. Jika berkas kurikulum suatu program diganti dengan versi yang kodenya berubah, **tulisan berikutnya menghapus progres lama secara permanen tanpa pemberitahuan**. JSON rusak juga dibaca sebagai kosong lalu ditimpa. | `modul_roadmap.parse_row`, `roadmap_engine.clean_plan/clean_statuses`, `change_progress` | Pertahankan entri yang tidak dikenali di kolom terpisah (atau gabungkan kembali saat menulis) dan tampilkan peringatan "N entri tidak cocok dengan kurikulum saat ini"; tolak menulis bila JSON tersimpan rusak. Uji regresi. |
| DI-2 | Sedang | "Kosongkan rencana" tidak dapat diurungkan; atribut `data-rm-confirm` mati (JS tidak membacanya). | `_plan.html:29`, `static/js/roadmap/main.js` handler `submit` | Dialog konfirmasi yang menyebut jumlah entri, plus "Urungkan" satu langkah (snapshot rencana terakhir di `settings`) — keduanya tetap divalidasi di server. |
| DI-3 | Sedang | Tidak ada riwayat/log perubahan progres; insiden tidak dapat ditelusuri. | Skema `roadmap_progress` | Tabel `roadmap_history` kecil (owner, program, aksi, ringkasan, waktu), dibatasi per pemilik; tidak menyimpan data di luar progres pengguna itu sendiri. |
| DI-4 | Sedang | Tidak ada ekspor progres Roadmap sisi server untuk pengguna. | Tidak ada rute ekspor | Unduhan JSON milik sendiri (GET, `no-store`, hanya pemilik aktif). |
| DI-5 | Rendah | Konkurensi aman: `BEGIN IMMEDIATE` + `timeout=10`; GET tidak menulis (`mode=ro`). | `change_progress`, `read_progress` | Tidak perlu perubahan. |
| DI-6 | Rendah | Pemindahan data tamu tidak otomatis, per program, tidak menimpa status yang ada; pilihan program ikut dipindahkan. | `orbit_identity.guest_transfer`, `tests/test_roadmap_prodi.py` | Tidak perlu perubahan. |

Modul milik anggota lain (Kalkulator, Agenda) tidak diaudit sedalam Roadmap di fase ini; temuan untuk modul itu
dicatat di `docs/V4_AUDIT.md` sebagai usulan yang memerlukan persetujuan pemiliknya.

## 4. Status setelah v4.0 (2026-12-10)

| Temuan | Status |
|---|---|
| DI-1 | **Selesai** (`8f3af39`). `kept_entries` menyimpan entri di luar kurikulum aktif; baris yang tak terbaca memicu `StoredProgressError` (409) tanpa tulis. Penyalinan data tamu melewati program yang baris akunnya tak terbaca dan memberi tahu pengguna (`tests/test_integrasi.py::test_salin_tamu_melewati_baris_akun_rusak`). |
| DI-2 | **Selesai.** Konfirmasi dengan jumlah mata kuliah, lalu satu langkah urungkan. |
| DI-3 | **Selesai.** Tabel aditif `roadmap_history` (50 langkah terakhir per pemilik/program), dibuat otomatis saat tulis pertama; tidak ada migrasi. |
| DI-4 | **Selesai.** `GET /modul/roadmap/ekspor`, hanya pemilik aktif, `no-store`. |
| DI-5, DI-6 | Tidak perlu perubahan; tetap teruji. |

Rencana semester pengguna yang hilang (§2) **belum dipulihkan**; pemulihan dari cadangan memerlukan persetujuan
eksplisit pengguna. Perubahan v4.0 mencegah kehilangan serupa ke depan (urungkan + riwayat) tetapi tidak mengubah
data lama.
