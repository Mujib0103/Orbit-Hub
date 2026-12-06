# Orbit Focus — pemasangan

Salin `modul_focus.py`, `focus_engine.py`, `templates/focus.html`, `static/focus.css`, dan `tests/test_focus_engine.py` ke lokasi yang sama relatif terhadap app.py. Jangan mengganti folder templates/static/tests yang sudah ada; gabungkan file saja.

Di app.py tambahkan import:
```python
from modul_focus import bp as focus_bp
```
Di create_app(), sesudah `app = Flask(__name__)`, tambahkan:
```python
    app.register_blueprint(focus_bp)
```
Di konten.py, pada entri slug `agenda` saja, ubah judul menjadi `Orbit Focus`, ringkasan menjadi `Atur deadline dan antisipasi beban akademik.`, pengantar menjadi `Kelola tugas, prioritas, dan rencana belajar dalam satu tempat.`, dan tujuan menjadi `focus.index`. Pertahankan slug dan ilustrasi agenda. Koordinasikan dengan pemilik modul agenda.

Tambahkan `/instance/` ke .gitignore jika belum ada. Jangan commit database atau .venv.

Jalankan `python -m unittest discover -s tests -v`, lalu `python app.py`. Buka http://127.0.0.1:5000/modul/focus/ atau kartu Orbit Focus di beranda. Coba tambah/edit/selesaikan/hapus tugas, muat ulang, mode terang/malam, mobile, dan dua browser terpisah. Deadline berupa tanggal WIB, bukan jam. Jadwal berupa agenda kronologis, bukan grid kalender. Rencana mencicil memakai kapasitas harian manual dan horizon 56 hari, tidak memeriksa jadwal kuliah otomatis. Tidak ada integrasi SCELE atau notifikasi eksternal. Penyimpanan SQLite per browser, bukan akun; cookie yang dihapus dapat menyebabkan data tidak lagi dapat diakses. Cocok untuk demo lokal, belum untuk deployment publik tanpa review privasi dan penyimpanan persisten.

Referensi pilihan mata kuliah (tidak lengkap): https://cs.ui.ac.id/sarjana-ilmu-komputer/ dan https://cs.ui.ac.id/sarjana-sistem-informasi/. Tidak mengasumsikan deadline, SKS, bobot resmi, atau kelayakan akademik. Skor dan ambang workload merupakan heuristic produk.

Pengujian pembuatan paket: 10 unit test algoritma berhasil dan kompilasi sintaks Python berhasil. Flask dan browser belum diuji di lingkungan pembuatan paket.
