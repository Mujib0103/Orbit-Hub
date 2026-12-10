# Orbit Hub v4.0 — Catatan rilis (cabang lokal `feat/v4-complete-finishing`)

Status: **belum di-push, belum di-merge.** Beberapa perbaikan menunggu persetujuan pemilik berkas
(`docs/V4_PROPOSALS.md`).

## Data lebih aman
- Roadmap tidak lagi membuang status/rencana saat kurikulum diganti; data yang tidak terbaca tidak pernah ditimpa.
- "Kosongkan rencana" meminta konfirmasi dengan jumlah mata kuliah dan bisa diurungkan sekali.
- Riwayat perubahan (50 langkah terakhir) dan ekspor progres Roadmap sebagai JSON.
- Penyalinan data tamu ke akun melewati program yang data akunnya tidak terbaca, dan memberi tahu pengguna.

## Tampilan dan aksesibilitas
- Header situs ringkas di bawah 56rem; tidak ada luapan horizontal di 360–1920 px.
- Roadmap: simpul yang diredupkan tetap terbaca (≥ 5,2:1), peta tanpa ruang kosong di atas, rencana semester
  membungkus alih-alih terpotong, kepala halaman muat di 1280.
- Galaksi Karier: tidak melompat saat dibuka di tablet, bilah seluler satu baris, target ≥ 24 px, planet tajam sejak
  frame pertama.
- Dasbor: kartu langkah awal sejajar; tidak ada sel kosong di ringkasan seluler.
- Footer tidak lagi menggeser halaman pendek; tab modul membungkus di layar 320 px.
- Ilustrasi Roadmap di beranda tetap terbaca saat satu simpul dipilih.

## Keamanan
- CSP, `nosniff`, anti-iframe, `Referrer-Policy`, dan `Permissions-Policy` di setiap respons; HSTS bila
  `ORBIT_HTTPS=1`.
- Konfirmasi deklaratif `data-confirm` bersama, pengganti atribut peristiwa inline.

## Dokumentasi
- `V4_AUDIT.md`, `V4_SECURITY_AUDIT.md`, `V4_DATA_INTEGRITY.md` (dengan status akhir), `V4_MASTER_PLAN.md`,
  `V4_DESIGN_SYSTEM.md`, `V4_PROPOSALS.md` + `v4-proposals/`, `V4_DEPLOYMENT.md`.

## Tidak berubah dengan sengaja
- Berkas milik anggota lain (beranda, login, Kalkulator, Nilai SCELE, Agenda, README, `akun_scele.py`): hanya usulan.
- Rute `/fitur/<slug>`, katalog `FITUR`, `create_app()`, identitas bersama, CSRF, isolasi tamu/akun.
- Tidak ada dependensi baru, tidak ada migrasi yang merusak, tidak ada data nyata di uji atau tangkapan layar.
