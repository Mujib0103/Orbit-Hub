# Orbit Hub v4.0 — Panduan penerapan

## Putusan

**Siap untuk pemakaian lokal dan demo kelas** (satu laptop, `python app.py`, alamat `127.0.0.1`).
**Belum siap untuk penerapan publik** di internet tanpa tinjauan terpisah. Alasannya ada di bagian 4; tidak ada
yang menghalangi pemakaian lokal.

## 1. Lokal (bawaan)

```sh
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py                   # debug mati, hanya 127.0.0.1:5000
```

- Jangan menjalankan dengan `debug=True` atau `flask run --debug` di jaringan yang bisa diakses orang lain:
  debugger Werkzeug mengizinkan eksekusi kode.
- Data ada di `instance/` (tidak ikut Git): `akademik.sqlite3` (Kalkulator, SCELE), `orbit_focus.sqlite3` (Agenda),
  `roadmap.sqlite3` (Roadmap), `orbit_hub.sqlite3` (penghubung antarmodul), dan `instance/roadmap/` (kurikulum,
  katalog bidang).

## 2. Kurikulum dan katalog per program studi

Kurikulum keempat prodi (AI, CS, CS_KKI, IS) dan katalog Galaksi Karier-nya **ikut repositori** di
`instance/roadmap/` (keputusan tim saat finalisasi), jadi salinan baru langsung lengkap. Prodi **tambahan**
dipasang dengan `roadmap_import.py` (lihat `docs/ROADMAP_MODULE.md`):

```sh
python roadmap_import.py jalur/ke/dataset.json --periksa             # validasi saja
python roadmap_import.py jalur/ke/IS.json --prodi IS                  # kurikulum satu program
python roadmap_import.py --katalog jalur/ke/katalog-IS.json --prodi IS
```

Berkas yang gagal validasi ditolak dan tidak ada yang disalin. Tanpa kurikulum, Roadmap menjelaskan cara memasangnya;
kurikulum contoh sintetis tetap tersedia di `/modul/roadmap/?kurikulum=demo`.

## 3. Memperbarui dari versi sebelumnya

1. Hentikan server, lalu **salin folder `instance/`** sebagai cadangan.
2. Perbarui kode, jalankan `python -m unittest discover -s tests`.
3. Jalankan server. v4.0 tidak punya migrasi yang merusak: tabel baru `roadmap_history` dibuat otomatis
   (`CREATE TABLE IF NOT EXISTS`) saat Roadmap pertama kali menulis. Tabel dan kolom lama tidak diubah.
4. Mengganti berkas kurikulum tidak lagi menghapus progres: status/rencana untuk kode yang tidak ada di kurikulum
   baru tetap disimpan dan ikut ekspor JSON (`docs/V4_DATA_INTEGRITY.md`, DI-1).

## 4. Bila suatu saat diterapkan untuk orang lain

Semua butir berikut wajib, dan penerapan publik tetap memerlukan tinjauan keamanan terpisah serta persetujuan tim.

| Butir | Mengapa | Cara |
|---|---|---|
| HTTPS | Cookie sesi berisi identitas terverifikasi. | Reverse proxy dengan TLS, lalu `ORBIT_HTTPS=1` (cookie `Secure` + HSTS). |
| `ORBIT_SECRET_KEY` | Tanpa itu kunci acak per proses: sesi putus setiap mulai ulang. | Nilai acak ≥ 32 bita dari variabel lingkungan, tidak pernah di Git. Usulan P07 menambah peringatan log. |
| Satu proses | Token SCELE dan pembatas laju login disimpan di memori proses (SEC-4). | Satu worker. Lebih dari satu worker memerlukan penyimpanan token bersama dan `RATELIMIT_STORAGE_URI` (mis. Redis). Belum diimplementasikan. |
| Data pengguna | Basis data SQLite lokal berisi nilai dan rencana. | Cadangan terjadwal folder `instance/`; jangan pernah memasukkan `instance/` ke Git atau artefak rilis. |
| Kurikulum | Dataset hasil tangkapan course.csui.dev; situs sumber tidak mencantumkan lisensi. | Tim memutuskan mendistribusikannya di repositori untuk penilaian. Tampilkan catatan sumber dan "belum diverifikasi terhadap kurikulum resmi"; tarik bila pemilik sumber keberatan. |
| Afiliasi | Orbit bukan layanan resmi UI. | Pertahankan pernyataan "bukan layanan resmi Universitas Indonesia" di footer. |

## 5. Header keamanan

`orbit_security.py` memasang CSP, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, dan
`Permissions-Policy` pada setiap respons. `script-src` masih mengizinkan `'unsafe-inline'` sampai usulan P04 dan
P05 (`docs/V4_PROPOSALS.md`) diterapkan; setelah itu ubah `SCRIPT_SRC` menjadi `"'self'"` dan jalankan
`tests/test_keamanan_header.py`.

## 6. Daftar periksa sebelum demo

- [ ] `python -m unittest discover -s tests` lulus (di Windows, `test_akademik` WinError 32 hilang setelah P09).
- [ ] `git status` bersih; tidak ada `instance/`, `.env`, cadangan, atau tangkapan layar QA di commit.
- [ ] Server berjalan tanpa `debug=True`.
- [ ] Demo memakai akun dan data milik presenter sendiri, atau kurikulum contoh sintetis.
