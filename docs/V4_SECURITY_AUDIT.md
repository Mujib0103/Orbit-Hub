# Orbit Hub v4.0 — Audit keamanan

Status: **Fase 0 (audit)**, 2026-12-10, cabang `feat/v4-complete-finishing` di atas `3025461`. Belum ada perubahan
kode keamanan. Pemeriksaan dilakukan pada server QA terisolasi (basis data sintetis di luar repositori, SCELE
ditiru di dalam proses) dan dengan Flask test client pada basis data sementara. Tidak ada permintaan ke SCELE
asli dan tidak ada data pengguna nyata yang dipakai.

## 1. Yang sudah diverifikasi

| Area | Hasil | Bukti |
|---|---|---|
| CSRF | **Lulus.** Ke-18 rute POST menolak permintaan tanpa token (403; `/login` dan `/logout` 400), baik formulir maupun JSON. Tidak ada berkas basis data yang tercipta. | Test client, basis data sementara, 2026-12-10 |
| SQL | Semua kueri berparameter. `orbit_store` menyusun nama kolom hanya dari daftar putih internal. | Pemindaian statis |
| Escaping | Tidak ada `|safe` pada data pengguna; data untuk JS memakai `|tojson` di `<script type="application/json">`. | Pemindaian statis |
| Pengalihan | `safe_return` hanya menerima jalur lokal. | Pemindaian statis + uji yang ada |
| Isolasi pemilik | Semua modul membaca/menulis lewat `akademik.owner()`, tidak pernah dari parameter klien. Uji isolasi tamu/akun ada di `test_integrasi`, `test_roadmap*`, `test_akademik`, `test_roadmap_prodi`. | Uji unit |
| Kata sandi SCELE | Hanya dipakai saat masuk, tidak disimpan. Token SCELE disimpan di memori proses (maks. 8 jam), bukan di cookie atau basis data. | `akun_scele.simpan_token` |
| Pembatasan laju | `POST /login` dibatasi 10/menit per IP. | `akun_scele.py:125` |
| Batas ukuran permintaan | 16 KB untuk login; 3 MB untuk rute akademik. | `akun_scele.py:129`, `akademik.py:39` |
| Cookie | `orbit_session` dan `orbit_tamu`: `HttpOnly`, `SameSite=Lax`; `Secure` hanya bila `ORBIT_HTTPS=1`. Sesi 8 jam. | Header respons QA |
| GET tanpa efek samping | Rute GET Roadmap membuka SQLite `mode=ro`; GET tidak membuat berkas. | Uji yang ada + `read_progress` |
| Rahasia di Git | Tidak ada basis data, `instance/`, `.env`, kunci, cadangan, kurikulum nyata, atau katalog nyata di **seluruh** riwayat Git (144 jalur unik diperiksa). Hanya `demo_curriculum.json` dan `demo_specializations.json` (sintetis). | `git log --all --name-only` |
| Mode debug | `app.run()` tanpa `debug=True`; peluncur Windows juga tidak mengaktifkan debug. | `app.py`, `MULAI-WINDOWS.bat` |
| Ketergantungan | `Flask==3.1.3`, `requests`, `Flask-Limiter`. Tidak ada sumber daya eksternal yang dimuat halaman (QA: 0 origin eksternal di semua halaman). | `requirements.txt`, audit peramban |

## 2. Temuan

| ID | Tingkat | Temuan | Dampak | Usulan | Pemilik berkas |
|---|---|---|---|---|---|
| SEC-1 | Sedang | Header keamanan hanya dipasang oleh blueprint privat (`akademik.private`, `akun`). Beranda, `/fitur/*`, 404, dan `/static` tidak memiliki `X-Frame-Options`; **tidak ada** `X-Content-Type-Options` dan `Content-Security-Policy` di halaman mana pun. | Beranda bisa dibingkai (clickjacking risiko rendah karena tidak ada aksi sensitif di sana); tidak ada lapisan pertahanan kedua terhadap XSS. | `after_request` tingkat aplikasi: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, dan CSP bertahap (lihat SEC-2). | `app.py` (bersama) — perlu persetujuan Mujiburrahman |
| SEC-2 | Rendah | CSP ketat (`script-src 'self'`) belum bisa dipasang: ada skrip inline di `templates/scele.html` dan atribut `onsubmit`/`onclick` di `templates/focus.html`. | Menghambat SEC-1. | Pindahkan ke berkas JS modul masing-masing. | `scele.html` — Mujiburrahman; `focus.html` — Kasangga Ingarsa |
| SEC-3 | Sedang (penerapan) | `SECRET_KEY` jatuh ke nilai acak per proses bila `ORBIT_SECRET_KEY` tidak diisi. | Semua sesi putus saat server dimulai ulang; dengan beberapa worker, sesi tidak valid antar-worker. Bukan kebocoran. | Wajibkan `ORBIT_SECRET_KEY` di mode produksi (gagal mulai dengan pesan jelas) dan dokumentasikan. | `akun_scele.py` — Mujiburrahman |
| SEC-4 | Sedang (penerapan) | Token SCELE dan penghitung pembatas laju disimpan di memori satu proses. | Penerapan multi-worker/multi-instance: token tidak ditemukan di worker lain, pembatas laju bisa dilewati per worker. | Dokumentasikan "satu proses" untuk demo, atau `RATELIMIT_STORAGE_URI` bersama + penyimpanan token sisi server. | `akun_scele.py` — Mujiburrahman |
| SEC-5 | Rendah | `Secure` pada cookie bergantung pada `ORBIT_HTTPS=1`; tidak ada HSTS. | Lewat HTTP biasa (mis. tunnel tanpa TLS) cookie terkirim tanpa enkripsi. | Panduan penerapan: HTTPS wajib + `ORBIT_HTTPS=1`; HSTS hanya di belakang TLS. | Dokumentasi |
| SEC-6 | Rendah | `templates/components/showcase.html` tidak dirender rute mana pun (bahan referensi Stage 02). | Tidak berisiko; kode mati. | Biarkan atau pindahkan ke dokumentasi. | Fondasi (Dhawarindra) |

Tidak ditemukan temuan **Kritis**. Tidak ada alur kerja yang perlu dihentikan.

## 3. Di luar jangkauan / belum dijalankan

- Penerapan publik dengan pengguna nyata memerlukan tinjauan keamanan terpisah (keputusan D13).
- Uji penetrasi otomatis, pemindaian ketergantungan berbasis basis data CVE, dan uji dengan akun SCELE asli
  **belum dijalankan**.
- Ketersediaan kalender SCELE asli tetap **belum terverifikasi** tanpa akun resmi yang diizinkan.

## 4. Status setelah v4.0 (2026-12-10)

| Temuan | Status |
|---|---|
| SEC-1 | **Selesai.** `orbit_security.py` (dipasang di `create_app()`) memberi CSP, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Permissions-Policy` pada setiap respons termasuk statis dan 404; header blueprint pribadi tidak ditimpa. `tests/test_keamanan_header.py` (5 uji). Browser: 0 pelanggaran CSP saat muat dan saat interaksi (Roadmap fetch, Galaksi, tema, ekspor). |
| SEC-2 | **Sebagian.** CSP terpasang dengan `script-src 'self' 'unsafe-inline'`. Usulan P04 dan P05 menghapus skrip/atribut inline; setelah itu `SCRIPT_SRC = "'self'"`. Penangan `data-confirm` bersama sudah tersedia. |
| SEC-3 | Usulan P07 (peringatan) + `docs/V4_DEPLOYMENT.md`. |
| SEC-4 | Didokumentasikan (`V4_DEPLOYMENT.md` §4: satu proses). Tidak diimplementasikan. |
| SEC-5 | **Selesai untuk HSTS:** dikirim hanya bila `ORBIT_HTTPS=1`. Panduan HTTPS di `V4_DEPLOYMENT.md`. |
| SEC-6 | Keputusan tim (L-2 di `V4_PROPOSALS.md`). |

Basis data asli tidak disentuh oleh QA: sidik baca-saja (`sha256` + jumlah baris) diambil sebelum matriks. Hash
`akademik.sqlite3` dan `roadmap.sqlite3` berubah selama jendela QA; pemeriksaan baca-saja menunjukkan penulisnya
server pengembangan pengguna sendiri (port 5000: login akun asli dan pilihan program studi pada pukul yang sama
dengan waktu ubah berkas). Pemilik QA tiruan tidak ada di basis data asli, jumlah baris sama, dan
`roadmap_progress` tidak berubah (`updated_at` tetap 2026-12-08).
