# Orbit Hub

Website alat bantu kuliah untuk tiga mahasiswa DDP1. Katalog, ilustrasi, dan interaksi tersedia secara lokal.

## Mulai cepat

```sh
git clone https://github.com/Mujib0103/Orbit-Hub.git
cd Orbit-Hub
pip install -r requirements.txt
python app.py
```

Buka http://127.0.0.1:5000. Semua modul langsung bisa dipakai, termasuk Roadmap empat program studi (Ilmu Komputer Reguler, Sistem Informasi, Kecerdasan Artifisial, Ilmu Komputer KKI) dan Galaksi Karier-nya: kurikulum dan katalognya sudah ada di repositori, jadi tidak perlu mengunduh atau mengimpor apa pun. Disarankan memakai virtual environment seperti di bawah.

## Jalankan di terminal

Gunakan Python 3.10 atau lebih baru. Ekstrak ZIP. Di Windows, buka folder yang berisi `app.py` dan `requirements.txt`, klik bilah alamat File Explorer, ketik `cmd`, lalu tekan Enter.

Untuk pengaturan pertama di Command Prompt, jalankan perintah berikut.

```bat
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python app.py
```

Jika sudah ada `(.venv)` di awal baris terminal dan dependensi sudah terpasang, cukup ketik `python app.py`. Pada sesi terminal baru, aktifkan kembali dengan `.venv\Scripts\activate.bat`. Di PowerShell, perintah aktivasinya adalah `.\.venv\Scripts\Activate.ps1`.

Di macOS/Linux gunakan perintah berikut.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Saat terminal menampilkan `Running on http://127.0.0.1:5000`, buka http://127.0.0.1:5000/kalkulator untuk kalkulator atau http://127.0.0.1:5000/scele untuk nilai SCELE. Biarkan terminal terbuka saat menggunakan website. Tekan Ctrl+C untuk menghentikan server.

## Ambil nilai dari SCELE

1. Masuk dengan akun lokal SCELE Fasilkom UI. Saat pertama membuka **Kalkulator IP** atau **Nilai SCELE** setelah login, Orbit mengambil nilai komponen kelasmu. Untuk mengambil nilai yang baru terbit selama sesi itu, pilih **Sinkronkan nilai**.
2. Buka salah satu kelas. Nilai ditampilkan per jenis sesuai buku nilai dosen, misalnya kuis, lab, UTS, UAS, presentasi, atau proyek akhir. Angka 0 tetap dihitung. Nilai yang belum terbit ditandai kosong.
3. Pilih **Gunakan di kalkulator**, isi SKS, lalu periksa bobot dan aturan nilai terbaik di kontrak kuliah. Hanya komponen yang sudah dinilai yang diimpor. Nilai 0 dan bonus di atas 100 ikut masuk. Kamu dapat mengganti atau mengosongkan nilai SCELE di kalkulator; pilih **Pakai nilai SCELE** untuk kembali mengikuti buku nilai. Untuk ujian mendatang, tambahkan baris kosong secara manual.
4. Buka **Tanya Orbit** di panel target C untuk melihat saran berdasarkan nilai saat ini. Ketika ada target yang bisa dikejar, tombol di bawah saran membuka kelompok penilaian yang dituju.

Setelah login, aplikasi memanggil daftar kelas untuk memperoleh ID dan nama matkul, kemudian meminta buku nilai mahasiswa untuk setiap kelas. Yang disimpan dari laporan adalah nama komponen, jenis, ID pencocokan, nilai yang ditampilkan, persentase SCELE, nilai yang dipakai kalkulator, dan bobot bila tersedia. Tugas, berkas, forum, kalender, serta notifikasi tidak diminta. Jika buku nilai suatu kelas gagal dibaca, Orbit menandai kelas tersebut dan memakai nilai komponen terakhir yang tersedia. Agenda di beranda memakai jadwal contoh.

Alur diuji memakai respons simulasi SCELE. Akses langsung memerlukan akun dan koneksi ke layanan Moodle mobile kampus. Adaptasi login dari `scele-cli` menggunakan lisensi di `docs/LICENSE-scele-cli.md`.

## Pakai kalkulator tanpa akun

Buka **Fitur → Kalkulator IP → Buka fitur**. Tambahkan nama mata kuliah, pilih skema awal, lalu masukkan SKS. Tambahkan jenis penilaian, persentase bobot, dan satu baris untuk tiap kegiatan, termasuk yang belum terbit. Untuk memasukkan banyak kegiatan sekaligus, isi jumlah di samping **+ Baris nilai**.

- **Susun manual** untuk mengisi jenis, bobot, jumlah kegiatan, dan jumlah nilai terbaik sesuai kontrak kuliah.
- **Pakai rekomendasi** menyediakan contoh **Berbasis ujian**, **Praktikum**, dan **Proyek & presentasi**. Semua nama, jumlah kegiatan, dan bobot bisa diedit. Keduanya mendapat saran target yang sama.
- Bobot satu jenis maupun totalnya boleh melebihi 100%. Untuk kontrak dengan total di bawah 100%, tandai bahwa seluruh bobot sudah masuk jika ingin menghitung hasil akhir. Sebelum itu, rata-rata sementara sudah bisa dibaca. Selama total belum dirinci, rekomendasi menandai asumsi total 100% dan menunjukkan target untuk sisa bobot.
- Untuk nilai transkrip, pilih **Nilai transkrip**. Nilai akhir yang pernah kamu konfirmasi di versi sebelumnya tetap bisa dilihat sebagai **Nilai akhir tersimpan**.
- Perubahan disimpan otomatis. Tombol **Simpan nilai** menyimpan segera. Saat indikator menampilkan **Tersimpan**, hasil perhitungan berasal dari Python. Beberapa tab yang mengedit mata kuliah yang sama menerima pemeriksaan versi agar perubahan tidak saling menimpa.

## Cara hitung dan rekomendasi

Nilai tiap kegiatan boleh melebihi 100 jika ada poin bonus. Misalnya, kuis 105 berbobot 20% menyumbang 21 poin. Untuk skala SCELE dengan maksimum 100 atau lebih, kalkulator memakai poin yang diperoleh. Misalnya Lab 07 dengan skor 130 dari 130 menampilkan 100% di SCELE dan masuk sebagai 130 ke kalkulator. Pada rubrik yang maksimumnya di bawah 100, skor dikonversi supaya dapat dibandingkan, misalnya 8 dari 10 menjadi 80. Jika nilai lama tersimpan sebagai 100, pilih **Sinkronkan nilai** lagi untuk mengambil bonus dari buku nilai. Setiap jenis memakai rata-rata N nilai terbaik atau semua nilai. Kontribusinya adalah rata-rata × bobot / 100. Jumlahkan seluruh kontribusi, batasi pada 100, lalu konversikan ke huruf menggunakan batas sebelum pembulatan. Mata kuliah dengan bobot belum lengkap atau nilai belum terisi ditandai untuk dilengkapi.

Kalkulator memotong nilai masukan hingga dua desimal, misalnya 7,98999 menjadi 7,98. Untuk setiap jenis penilaian, jumlahkan nilai terisi yang dipakai, bagi dengan banyaknya nilai tersebut, lalu kalikan bobot / 100. Rata-rata sementara memakai jumlah kontribusi dibagi total bobot jenis yang sudah berisi nilai, dikali 100. Hasil antarjenis dijumlahkan dengan presisi penuh, kemudian hasil tampilan dipotong dua desimal. Contoh tujuh Lab berjumlah 653 dengan bobot 10% menghasilkan rerata 93,28 dan kontribusi 9,32. Rencana target C tetap memperhitungkan kegiatan kosong yang dijadwalkan dan aturan N terbaik.

Untuk mata kuliah yang hanya memberikan huruf, pilih **Nilai huruf langsung** saat menambah mata kuliah, kemudian isi SKS dan hurufnya. Mode ini juga tersedia di pengaturan mata kuliah. IP semester dihitung dari total mutu dibagi total SKS yang sudah memiliki bobot nilai.

Mutu = SKS × bobot huruf. IP = jumlah mutu ÷ jumlah SKS yang memiliki bobot huruf. D dan E tetap masuk penyebut. T berbobot 0. I, BS, dan mata kuliah yang belum lengkap menunggu nilai akhir. Contoh enam mata kuliah pada tombol **Coba contoh 18 SKS** menghasilkan 52,4 mutu, 15 SKS lulus, dan IP 2,91.

Orbit menghitung target C di Python dengan bobot dan aturan nilai terbaik yang sama dengan kalkulator. Untuk jenis yang baru punya sedikit nilai, perkiraannya juga memakai rata-rata mata kuliah. Rentang awal mengasumsikan nilai 0 sampai 100 untuk kegiatan yang belum dinilai. Jika semua kegiatan tersisa mendapat 100 dan hasilnya masih di bawah 55, Orbit menampilkan target yang diperlukan apabila dosen menyediakan bonus.

## Penyimpanan

Data akun dan ruang tamu berada di `instance/akademik.sqlite3` pada komputer yang menjalankan Flask. Ruang tamu dikenali lewat cookie browser. Setelah login, gunakan **Salin ke akun saya** untuk menyalin mata kuliah tamu. Data akun tersedia kembali setelah login ulang. Untuk membawa rencana ke laptop lain, hentikan server, lalu salin folder proyek beserta `instance`. Ruang tamu tetap memerlukan cookie browser asal. Basis data di `instance/` (`*.sqlite3`) berisi data pribadi dan tidak pernah ikut Git; yang ikut hanya kurikulum dan katalog Roadmap.

Kata sandi hanya digunakan untuk permintaan login. Token Moodle disimpan dalam memori proses hingga keluar, server dimulai ulang, atau sesi delapan jam berakhir. Cookie sesi berisi identitas terverifikasi dan ID sesi acak. Konfigurasi ini ditujukan untuk satu proses Flask di laptop. `ORBIT_SECRET_KEY` dapat dipakai sebagai kunci sesi yang stabil. `ORBIT_HTTPS=1` mengaktifkan cookie khusus HTTPS.

## Modul Python

| Berkas | Tanggung jawab |
| --- | --- |
| `app.py` | Membuat aplikasi Flask dan memasang modul |
| `akun_scele.py` | Verifikasi akun dan token sesi |
| `data_scele.py` | Membaca data dari SCELE dan mengonversi skala nilai |
| `akademik.py` | Halaman akademik, penyimpanan SQLite dan sinkronisasi |
| `kalkulator.py` | Pemilihan nilai terbaik, IP semester dan perencana target C |
| `modul_focus.py`, `focus_engine.py` | Agenda Penilaian: tugas, prioritas, dan beban mingguan |
| `modul_roadmap.py`, `roadmap_*.py` | Roadmap Mata Kuliah, simulasi, analisis, dan Galaksi Karier |
| `modul_dasbor.py` | Dasbor akademik dan penyalinan data tamu ke akun |
| `orbit_identity.py`, `orbit_store.py`, `course_registry.py`, `academic_sources.py` | Identitas bersama dan penghubung antarmodul |
| `scele_agenda.py` | Tenggat kalender SCELE ke Agenda, hanya atas permintaan |

Jalankan pengujian dari folder proyek dengan `python -m unittest discover -s tests -v`. Tes memakai respons simulasi dan basis data sementara.

## Roadmap, Galaksi Karier, dan Dasbor

Roadmap ada di http://127.0.0.1:5000/modul/roadmap/ dan Galaksi Karier di `/modul/roadmap/galaksi`. Dasbor ada di `/dashboard`. Pilih program studi saat pertama membuka Roadmap; pilihan bisa diganti dari kepala halaman. Kurikulum dan katalog keempat prodi ada di `instance/roadmap/programs/` dan `instance/roadmap/specializations/` (ikut Git). Datanya hasil tangkapan course.csui.dev dan **belum diverifikasi terhadap kurikulum resmi**; lihat `instance/roadmap/programs/SUMBER_README.md`. Prodi tambahan dipasang dengan `roadmap_import.py` (`docs/ROADMAP_MODULE.md`). Kurikulum contoh sintetis ada di `/modul/roadmap/?kurikulum=demo`.

Progres Roadmap dapat diekspor sebagai JSON dari panel Rencana. Data tamu tidak pernah digabung ke akun secara otomatis; pilih sendiri apa yang disalin di Dasbor.

## Tampilan dan interaksi

Mode malam aktif pada kunjungan pertama. Gunakan tombol Terang atau Malam di atas. Simpan kartu dengan tombol penanda dan pilih Tersimpan untuk memfilternya. Pilihan tema dan daftar tersimpan disimpan pada browser dan perangkat yang digunakan. Tab dan Enter dapat dipakai untuk navigasi. Jika perangkat mengaktifkan pengurangan gerakan, gerakan latar serta transisi dinonaktifkan.

## Tambah atau sambungkan modul

Ubah daftar `FITUR` dalam `konten.py` untuk mengatur urutan dan isi kartu. Salin satu entri dan pilih slug unik untuk menambah kartu. Entri tanpa ilustrasi memakai ikon orbit bawaan. Agenda Penilaian bisa diganti oleh anggota ketiga. Pertahankan alamat kartu yang sudah dibagikan.

Roadmap sudah terpasang; contoh berikut menunjukkan pola yang sama untuk modul baru.

Contoh untuk memasang Roadmap:

1. Buat `modul_roadmap.py`.

   ```python
   from flask import Blueprint, render_template

   bp = Blueprint("roadmap", __name__, url_prefix="/modul/roadmap")

   @bp.get("/")
   def index():
       return render_template("roadmap.html")
   ```

2. Buat `templates/roadmap.html`.

   ```jinja
   {% extends "base.html" %}
   {% block judul %}Roadmap Mata Kuliah · Orbit Hub{% endblock %}
   {% block isi %}<section class="wadah isi-detail"><h1>Roadmap Mata Kuliah</h1></section>{% endblock %}
   ```

3. Tambahkan `from modul_roadmap import bp as roadmap_bp` di `app.py`. Di dalam `create_app()`, setelah `app = Flask(__name__)`, panggil `app.register_blueprint(roadmap_bp)`.
4. Setel `"tujuan": "roadmap.index"` pada kartu Roadmap. Mulai ulang server. Alamat lama membuka modul dan status berubah menjadi Tersedia. Hapus registrasi dan impor untuk melepas modul. Template dasar menyediakan tautan kembali.

## Kolaborasi

Untuk memakai ZIP proyek lengkap ini di repo tim, buat branch baru dari main. Salin isi folder Orbit-Hub hasil ekstrak ke folder repo yang berisi `app.py`. Di VS Code, periksa perubahan di Source Control, commit, lalu pilih Publish Branch.

Setiap anggota bekerja pada modulnya sendiri. Buat cabang seperti `fitur/roadmap`, jalankan tes, lalu buka pull request ke `main` untuk ditinjau satu rekan. Alur GitHub Actions ikut menjalankan perintah yang sama.

```console
python -m unittest discover -s tests -v
```

Untuk uji tampilan, pilih mode terang, muat ulang, simpan satu kartu, buka Tersimpan, lalu hapus kartu tersebut. Periksa keadaan kosong. Ulangi navigasi dengan Tab dan Enter pada lebar 360 px.
