# Orbit Hub v3.0 — Ekosistem Akademik Terhubung

Dokumen ini menjelaskan cara modul-modul Orbit Hub (Kalkulator IP, Agenda, Roadmap/Galaksi Karier, Nilai SCELE)
terhubung tanpa digabung menjadi satu basis data. Tujuannya satu: dasbor dan halaman mata kuliah yang
menampilkan **data nyata dari modul asalnya, dengan label sumber**, bukan angka buatan.

## 1. Arsitektur singkat

```
             akademik.owner()  ← satu identitas untuk semua modul
                    │
  ┌─────────────────┼───────────────────────────┬───────────────────────────┐
  Kalkulator IP     Agenda (modul_focus)        Roadmap (modul_roadmap)     SCELE (akun_scele, data_scele)
  akademik.sqlite3  orbit_focus.sqlite3         roadmap.sqlite3             token di memori server
  └─────────────────┴──────────────┬────────────┴───────────────────────────┘
                         academic_sources.py   (adaptor BACA-SAJA per modul)
                                   │
                         course_registry.py    (identitas mata kuliah, murni Python)
                                   │
          modul_dasbor.py  ──  orbit_store.py  (orbit_hub.sqlite3: hanya data integrasi)
          /dashboard, /dashboard/matkul/<kunci>, /dashboard/sinkron, /dashboard/data-tamu
```

- **Tidak ada basis data yang digabung.** Setiap modul tetap memiliki berkasnya. Dasbor membaca lewat
  `academic_sources.py` (koneksi `mode=ro`, selalu ditutup) dan tidak menghitung ulang apa pun: IP dari
  `kalkulator.semester`, prioritas/beban dari `focus_engine`, kemajuan dan analisis dari modul Roadmap.
- **Tidak ada impor silang rute.** Modul baru hanya mengimpor fungsi bantu (mis. `modul_roadmap.read_progress`,
  `modul_focus.read_tasks`), tidak pernah fungsi rute.
- `orbit_hub.sqlite3` hanya menyimpan hal yang memang milik integrasi: konfirmasi pemetaan mata kuliah,
  tautan tenggat SCELE → tugas Agenda, dan catatan sinkron terakhir.

## 2. Kepemilikan data

| Data | Pemilik | Berkas | Ditulis oleh v3.0? |
| --- | --- | --- | --- |
| Mata kuliah & nilai kalkulator | Kalkulator IP | `instance/akademik.sqlite3` | Tidak oleh kode v3.0 (salin tamu tetap memakai fitur lama Kalkulator) |
| Tugas | Agenda | `instance/orbit_focus.sqlite3` | Ya, hanya: pindah tugas cookie lama (atas persetujuan), salin tamu → akun (atas persetujuan), tambah tenggat SCELE (atas permintaan), perbarui **tanggal** tugas yang berasal dari SCELE |
| Status & rencana Roadmap | Roadmap | `instance/roadmap.sqlite3` | Ya, hanya salin tamu → akun (mengisi yang kosong) |
| Pemetaan, tautan tenggat (termasuk cap waktu SCELE persis), log sinkron | Integrasi | `instance/orbit_hub.sqlite3` | Ya |
| Token SCELE | Akun | memori proses | Tidak pernah ditulis ke disk atau log |

Kunci konfigurasi: `ORBIT_DB`, `ORBIT_FOCUS_DB`, `ORBIT_ROADMAP_DB`, `ORBIT_HUB_DB`, `ORBIT_ROADMAP_DATA`,
`ORBIT_ROADMAP_SPECIALIZATIONS`. Semua opsional; bawaannya di `instance/`.

## 3. Identitas

Satu aturan di `akademik.owner()` (tidak diduplikasi):

- masuk dengan SCELE → `scele/<id pengguna Moodle>` dari sesi bertanda tangan server;
- tamu → `tamu/<sha256(cookie orbit_tamu)>` (cookie httponly acak per browser).

Pemilik **tidak pernah** dibaca dari parameter permintaan. Semua blueprint memakai `akademik.verify`
(sesi dengan token habis dibersihkan sebelum data dibaca, CSRF untuk POST) dan `akademik.private`
(`Cache-Control: no-store`). Keluar menghapus sesi, sehingga semua modul kembali ke ruang tamu browser itu.

**Perubahan untuk Agenda.** Sebelumnya Agenda memakai cookie sendiri (`orbit_focus_owner`, path `/modul/focus`)
dan token CSRF turunan pemilik. Sekarang Agenda memakai pemilik dan CSRF sesi yang sama dengan modul lain.
Tugas lama **tidak dipindah otomatis**: bila browser masih memiliki cookie lama dengan tugas, Agenda
menampilkan pratinjau dan tombol "Pindahkan". Pemindahan idempoten (`UPDATE … WHERE owner=<lama>`), lalu
cookie lama dihapus. Cookie lama tanpa tugas dihapus diam-diam.

**Tamu → akun.** Login tidak menggabungkan apa pun. `/dashboard/data-tamu` menampilkan pratinjau per modul;
penyalinan butuh pilihan bagian dan centang persetujuan. Aturannya: data akun tidak pernah ditimpa (perbedaan
dilaporkan, nilai akun dipertahankan), duplikat dilewati (tugas: nama + mata kuliah + jenis + tanggal),
data tamu tidak dihapus, dan menjalankan ulang tidak membuat duplikat. Kalkulator IP memakai fitur
"Salin data tamu" miliknya sendiri tanpa perubahan.

## 4. Identitas mata kuliah (`course_registry.py`)

Kode kurikulum adalah identitas kanonis. Pencocokan otomatis hanya menerima:

| Status | Arti |
| --- | --- |
| `kode` | teks memuat kode yang ada di dataset |
| `nama` | teks (atau bagiannya, dipisah ` — `, ` - `, `\|`) sama persis dengan nama mata kuliah setelah normalisasi |
| `alias` | sama persis dengan alias di `data/roadmap/aliases.json` |
| `dikonfirmasi` | pengguna memilih kodenya di halaman mata kuliah |
| `manual` | pengguna menyatakan catatan itu bukan mata kuliah kurikulum |
| `ambigu` | lebih dari satu kandidat → pengguna harus memilih |
| `tidak-terpetakan` | tidak ada kandidat; catatan tetap sah sebagai mata kuliah manual |
| `tanpa-kurikulum` | dataset belum dipasang; semua modul lain tetap berjalan |

Tidak ada pencocokan mirip-mirip ("Kalkulus" ≠ "Kalkulus 1"). Konfirmasi pengguna selalu menang; konfirmasi ke
kode yang hilang dari dataset ditandai *stale* dan perlu ditinjau. Memetakan atau melepas pemetaan tidak
pernah mengubah atau menghapus tugas dan nilai. Catatan tak terpetakan memakai kunci `m-<sha1(nama)[:12]>`.

## 5. Kontrak integrasi

| Fungsi | Modul | Janji |
| --- | --- | --- |
| `academic_sources.calculator(owner)` | Kalkulator | baca-saja; `{courses, reports, summary, snapshot}` |
| `academic_sources.agenda(owner)` | Agenda | baca-saja; `{tasks, view}` dengan `focus_engine.dashboard` |
| `academic_sources.roadmap()` | Roadmap | kurikulum asli (bukan demo) + progres pemilik aktif; `None` bila belum dipasang |
| `modul_roadmap.read_progress(cur, owner=None)` | Roadmap | baca-saja; `owner` hanya dari layanan server |
| `modul_roadmap.change_progress(cur, mutate, owner=None)` | Roadmap | satu transaksi, koneksi ditutup |
| `modul_focus.read_tasks(owner)` | Agenda | baca-saja |
| `orbit_course_for_record(record)` / `orbit_course_for_text(text)` | templat | tautan "Ringkasan mata kuliah"; galat → tanpa tautan |

Tautan "kembali" hanya menerima jalur internal yang dikenal (`modul_dasbor.safe_return`): tanpa skema, host,
`//`, garis miring terbalik, atau karakter kontrol.

## 6. SCELE

Terverifikasi sebelum v3.0: login Moodle mobile, `core_enrol_get_users_courses`,
`gradereport_user_get_grade_items`. Sinkron nilai tetap milik modul Nilai SCELE.

Tenggat kalender (`scele_agenda.py`) **belum terverifikasi untuk akun SCELE nyata** dan diuji hanya dengan
respons tiruan. Karena itu setiap permintaan memeriksa `core_webservice_get_site_info`; bila
`core_calendar_get_action_events_by_timesort` tidak diizinkan, impor berhenti dengan pesan jelas. Kebijakan:

- hanya atas tombol pengguna; tidak ada sinkron latar;
- tenggat baru menjadi **kandidat**; pengguna menambahkannya dengan estimasi jam dan kesulitannya sendiri;
- untuk tugas yang berasal dari SCELE, hanya **tanggal** yang mengikuti SCELE; nama, estimasi, kesulitan, bobot,
  dan status selesai milik pengguna;
- aktivitas yang hilang dari SCELE tidak menghapus tugas (tautan ditandai "tidak terlihat", hanya bila
  pengambilan lengkap); tugas yang dihapus pengguna tidak ditawarkan lagi;
- galat jaringan, fungsi tidak diizinkan, atau token habis: tidak ada perubahan; kandidat terakhir tetap ada;
  token habis mengeluarkan pengguna;
- **waktu tenggat:** cap waktu SCELE disimpan persis (`agenda_links.due_at`, UTC) dan selalu ditampilkan apa
  adanya dalam WIB, di halaman Sinkron, halaman mata kuliah, dan label "SCELE" di Agenda. Agenda sendiri hanya
  menyimpan tanggal dan menandai tugas terlambat bila tanggalnya < hari ini. Tenggat **tepat 00:00 WIB**
  disimpan dengan tanggal hari sebelumnya, karena itulah tanggal terakhir untuk mengerjakannya: sepanjang hari
  itu tugas berstatus "hari ini", dan sejak 00:00 berstatus terlambat, sama dengan SCELE. (Bila disimpan dengan
  tanggal berikutnya, Agenda akan menganggapnya belum terlambat sepanjang hari itu padahal tenggat sudah lewat.)
  Halaman Sinkron menjelaskan konvensi ini untuk setiap tenggat tengah malam. Bila jam tenggat berubah di
  tanggal yang sama, cap waktu persisnya tetap diperbarui.

Orbit tidak mengumpulkan, menyimpan, atau mencatat username, kata sandi, atau token di log.

## 7. Migrasi, cadangan, dan pemulihan

### Apa yang diubah v3.0 dan di mana

Tidak ada migrasi skema pada basis data modul. `orbit_hub.sqlite3` dibuat saat penulisan integrasi pertama
(GET tidak pernah membuatnya). Kolom baru di berkas hub hanya ditambahkan (`ALTER TABLE … ADD COLUMN`,
idempoten). Catatan modul lain **hanya** berubah karena tindakan eksplisit pengguna berikut:

| Tindakan pengguna | Berkas yang berubah | Perubahan |
| --- | --- | --- |
| "Pindahkan" tugas Agenda lama | `orbit_focus.sqlite3` | `tasks.owner` dari id cookie lama menjadi pemilik Orbit |
| Salin data tamu → akun (Roadmap) | `roadmap.sqlite3` | status/rencana akun yang kosong diisi dari tamu |
| Salin data tamu → akun (Agenda) | `orbit_focus.sqlite3` | tugas tamu disalin sebagai baris baru milik akun |
| Salin data tamu (Kalkulator, fitur lama) | `akademik.sqlite3` | mata kuliah tamu disalin ke ruang kerja akun |
| Tambahkan tenggat SCELE ke Agenda | `orbit_focus.sqlite3`, `orbit_hub.sqlite3` | tugas baru + tautan |
| Ambil tenggat SCELE (tugas yang sudah ditautkan) | `orbit_focus.sqlite3`, `orbit_hub.sqlite3` | `tasks.due` diperbarui bila tanggal SCELE berubah |
| Konfirmasi pemetaan mata kuliah | `orbit_hub.sqlite3` | baris `course_links` |

Karena itu **menghapus `orbit_hub.sqlite3` bukan rollback lengkap.** Ia hanya menghapus pemetaan, tautan
tenggat, dan log sinkron. Tugas yang sudah dipindahkan, disalin, atau ditambahkan, tanggal tugas yang sudah
diperbarui dari SCELE, serta status Roadmap yang sudah disalin tetap ada di basis data modulnya. Tanpa
`orbit_hub.sqlite3`, tenggat SCELE yang sudah ditambahkan akan ditawarkan lagi sebagai kandidat (bisa
menimbulkan duplikat bila ditambahkan lagi).

### Cadangan sebelum memakai v3.0 pada data nyata

1. Hentikan server Orbit (semua proses `python app.py` untuk folder ini).
2. Salin keempat berkas dari folder `instance/` yang sama, pada saat yang sama, ke folder cadangan **di luar
   repositori** (berkas ini berisi data akademik pribadi; jangan pernah di-commit atau diunggah):
   `akademik.sqlite3`, `orbit_focus.sqlite3`, `roadmap.sqlite3`, dan `orbit_hub.sqlite3` bila sudah ada.
   Salin juga berkas pendamping `*-wal`, `*-shm`, atau `*-journal` bila ada.
3. Bila server tidak bisa dihentikan, pakai API cadangan SQLite agar salinannya konsisten:

   ```python
   import sqlite3
   for name in ("akademik", "orbit_focus", "roadmap", "orbit_hub"):
       try:
           src = sqlite3.connect(f"file:instance/{name}.sqlite3?mode=ro", uri=True)
       except sqlite3.OperationalError:
           continue                                   # orbit_hub mungkin belum ada
       dst = sqlite3.connect(f"D:/cadangan-orbit/{name}.sqlite3")
       with dst:
           src.backup(dst)
       print(name, dst.execute("PRAGMA integrity_check").fetchone()[0])
       dst.close(); src.close()
   ```
4. Catat apakah `orbit_hub.sqlite3` sudah ada saat dicadangkan (penting untuk pemulihan).

### Pemulihan lengkap (kembali ke keadaan sebelum v3.0)

1. Hentikan server.
2. Kembalikan kode ke versi sebelum v3.0 (mis. cabang `fitur/roadmap-redesign`).
3. Ganti **ketiga atau keempat** berkas `instance/` dengan salinan dari **satu set cadangan yang sama**
   (jangan mencampur waktu cadangan; tugas, status Roadmap, dan tautan saling merujuk). Hapus berkas
   pendamping `*-wal`/`*-shm`/`*-journal` yang lama sebelum menyalin.
4. Bila `orbit_hub.sqlite3` belum ada saat dicadangkan, hapus berkas itu.
5. Jalankan `PRAGMA integrity_check` pada tiap berkas, lalu jalankan server.

Perubahan yang dibuat **setelah** cadangan (tugas baru, nilai baru, status baru) ikut hilang. Catat atau
ekspor dulu bila perlu. Setelah tugas Agenda lama dipindahkan, kode Agenda versi lama tidak bisa lagi
menampilkannya (pemiliknya sudah berganti); hanya pemulihan `orbit_focus.sqlite3` dari cadangan yang
mengembalikan keadaan itu. Orbit tidak mencatat id tugas yang dipindahkan, jadi tidak ada pembalikan per tugas.

### Pemulihan sebagian (tetap memakai kode v3.0)

- Hanya ingin membuang pemetaan dan log sinkron: hentikan server, hapus `instance/orbit_hub.sqlite3`.
  Ingat efek pada tenggat SCELE yang sudah ditambahkan (lihat di atas).
- Membatalkan satu salinan tamu atau satu tenggat SCELE: hapus tugas itu di Agenda seperti biasa. Status
  Roadmap yang tersalin diubah di Roadmap. Tidak ada tindakan v3.0 yang menghapus catatan secara otomatis.

## 8. Pengujian

- `tests/test_integrasi.py` (34 uji): identitas (tamu, dua akun, keluar, sesi habis, ganti akun, cookie lama,
  salin tamu), registri (kode, nama, alias, ambigu, tak terpetakan, tanpa kurikulum), dasbor dan halaman mata
  kuliah (agregasi, isolasi, 404, alamat kembali, GET tanpa tulis), SCELE tiruan (berhasil, fungsi tidak ada,
  galat jaringan, token habis, pengambilan sebagian, duplikat, perubahan tanggal dan jam, tenggat tengah malam:
  cap waktu persis, tampilan, dan status terlambat), peningkatan berkas hub lama, dan regresi Agenda (tambah,
  ubah, tandai, hapus, CSRF).
- Jalankan: `python -m unittest discover -s tests`. Semua uji memakai basis data sementara; jangan menjalankan
  pemindahan atau salinan v3.0 terhadap data nyata tanpa cadangan.
