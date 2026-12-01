# Orbit Hub

Website alat bantu kuliah untuk tiga mahasiswa DDP1. Katalog, ilustrasi, dan interaksi tersedia secara lokal.

## Jalankan di laptop

Dari folder yang memuat `app.py`, buat lingkungan virtual dengan `python -m venv .venv`. Di Windows Command Prompt, aktifkan dengan `.venv\Scripts\activate.bat`. Di macOS/Linux, gunakan `source .venv/bin/activate`.

```console
python -m pip install -r requirements.txt
python app.py
```

Buka http://127.0.0.1:5000. Tekan Ctrl+C untuk menghentikan server.

## Tampilan dan interaksi

Mode malam aktif pada kunjungan pertama. Gunakan tombol Terang atau Malam di atas. Simpan kartu dengan tombol penanda dan pilih Tersimpan untuk memfilternya. Pilihan tema dan daftar tersimpan disimpan pada browser dan perangkat yang digunakan. Tab dan Enter dapat dipakai untuk navigasi. Jika perangkat mengaktifkan pengurangan gerakan, gerakan latar serta transisi dinonaktifkan.

## Tambah atau sambungkan modul

Ubah daftar `FITUR` dalam `konten.py` untuk mengatur urutan dan isi kartu. Salin satu entri dan pilih slug unik untuk menambah kartu. Entri tanpa ilustrasi memakai ikon orbit bawaan. Agenda Penilaian bisa diganti oleh anggota ketiga. Pertahankan alamat kartu yang sudah dibagikan.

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

Jika sudah punya repo tim, ekstrak **pembaruan tampilan** ke folder yang berisi `app.py` di cabang baru. Arsip pembaruan hanya berisi template dan aset tampilan. Tinjau `git diff` sebelum melakukan commit. ZIP proyek lengkap berisi kode sumber untuk menjalankan salinan terpisah.

Setiap anggota bekerja pada modulnya sendiri. Buat cabang seperti `fitur/roadmap`, jalankan tes, lalu buka pull request ke `main` untuk ditinjau satu rekan. Alur GitHub Actions ikut menjalankan perintah yang sama.

```console
python -m unittest discover -s tests -v
```

Untuk uji tampilan, pilih mode terang, muat ulang, simpan satu kartu, buka Tersimpan, lalu hapus kartu tersebut. Periksa keadaan kosong. Ulangi navigasi dengan Tab dan Enter pada lebar 360 px.
