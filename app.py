from flask import Flask, abort, make_response, redirect, render_template, url_for
from werkzeug.routing import BuildError

from akademik import bp as akademik
from akun_scele import pasang_login
from konten import FITUR
from kalkulator import truncate
from modul_focus import bp as focus_bp
from modul_roadmap import bp as roadmap_bp
from modul_dasbor import bp as dasbor_bp
from orbit_security import pasang_keamanan

def alamat_modul(fitur):
    tujuan = fitur.get("tujuan")
    if not tujuan:
        return None
    try:
        return url_for(tujuan, _method="GET")
    except BuildError:
        return None


def create_app():
    app = Flask(__name__)
    app.register_blueprint(focus_bp)
    pasang_login(app)
    app.register_blueprint(akademik)
    app.register_blueprint(roadmap_bp)
    app.register_blueprint(dasbor_bp)
    pasang_keamanan(app)

    @app.template_filter("angka")
    def angka(nilai):
        if nilai is None:
            return "—"
        if isinstance(nilai, int):
            return str(nilai)
        return f"{truncate(nilai):.2f}".rstrip("0").rstrip(".").replace(".", ",")

    @app.get("/")
    def beranda():
        kartu = [{**item, "tersedia": bool(alamat_modul(item))} for item in FITUR]
        response = make_response(render_template("beranda.html", kartu=kartu))
        response.cache_control.no_cache = True
        return response

    @app.get("/fitur/<slug>", strict_slashes=False)
    def halaman_fitur(slug):
        for item in FITUR:
            if item["slug"] == slug:
                tujuan = alamat_modul(item)
                if tujuan:
                    return redirect(tujuan)
                return render_template("pengantar.html", fitur=item)
        abort(404)

    @app.errorhandler(404)
    def tidak_ditemukan(_error):
        return render_template("404.html"), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run()
