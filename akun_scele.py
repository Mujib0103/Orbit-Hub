"""Login web Orbit Hub, diadaptasi dari auth.py dan session.py milik scele-cli (MIT)."""
import hmac
import os
import secrets
from datetime import timedelta
from threading import Lock
from time import monotonic
from urllib.parse import urljoin, urlsplit

import requests
from flask import Blueprint, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

akun = Blueprint("akun", __name__)
pembatas = Limiter(key_func=get_remote_address)
SCELE = "https://scele.cs.ui.ac.id"


# Token hanya berada di memori proses Flask yang melayani laptop.
_tokens = {}
_lock = Lock()


def simpan_token(token):
    sid = secrets.token_urlsafe(32)
    with _lock:
        now = monotonic()
        for key in list(_tokens):
            if _tokens[key][1] <= now:
                del _tokens[key]
        _tokens[sid] = (token, now + 8 * 3600)
    return sid


def token_aktif():
    sid = session.get("sid")
    with _lock:
        value = _tokens.get(sid)
        if value and value[1] > monotonic():
            return value[0]
        _tokens.pop(sid, None)


def hapus_token():
    with _lock:
        _tokens.pop(session.get("sid"), None)


class LoginDitolak(Exception):
    pass


class SceleTidakTersedia(Exception):
    pass


def kirim(http, path, data, allow_list=False):
    """Pertahankan POST hanya untuk pengalihan 307/308 ke origin SCELE yang sama."""
    url = SCELE + path
    for _ in range(4):
        with http.post(url, data=data, timeout=(4, 10), allow_redirects=False) as respons:
            if 300 <= respons.status_code < 400:
                lokasi = respons.headers.get("Location")
                if respons.status_code not in (307, 308) or not lokasi:
                    raise SceleTidakTersedia
                url = urljoin(url, lokasi)
                asal, tujuan = urlsplit(SCELE), urlsplit(url)
                if (tujuan.scheme, tujuan.netloc) != (asal.scheme, asal.netloc):
                    raise SceleTidakTersedia
                continue
            respons.raise_for_status()
            hasil = respons.json()
            if not isinstance(hasil, (dict, list) if allow_list else dict):
                raise SceleTidakTersedia
            return hasil
    raise SceleTidakTersedia


def verifikasi(username, password):
    try:
        with requests.Session() as http:
            hasil = kirim(http, "/login/token.php", {
                "username": username, "password": password, "service": "moodle_mobile_app",
            })
            if hasil.get("errorcode") == "invalidlogin":
                raise LoginDitolak
            if not isinstance(hasil.get("token"), str) or not hasil["token"]:
                raise SceleTidakTersedia
            info = kirim(http, "/webservice/rest/server.php", {
                "wstoken": hasil["token"], "wsfunction": "core_webservice_get_site_info",
                "moodlewsrestformat": "json",
            })
            if info.get("exception") or type(info.get("userid")) is not int or info["userid"] <= 0:
                raise SceleTidakTersedia
            nama = info.get("fullname") or info.get("username") or username
            if not isinstance(nama, str):
                raise SceleTidakTersedia
            return {"id": info["userid"], "nama": nama[:200]}, hasil["token"]
    except (requests.RequestException, ValueError) as exc:
        raise SceleTidakTersedia from exc


def halaman(pesan=None, status=200, username=""):
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return render_template("login.html", pesan=pesan, username=username), status


def formulir_valid():
    masuk = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
    token = session.get("csrf")
    return bool(token and masuk.isascii() and hmac.compare_digest(token, masuk))


@akun.after_request
def cache_login(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@akun.route("/login", methods=["GET", "POST"])
@pembatas.limit("10 per minute", methods=["POST"])
def login():
    if request.method == "GET":
        return halaman()
    request.max_content_length = 16 * 1024
    if not formulir_valid():
        return halaman("Formulirmu kedaluwarsa. Silakan coba lagi.", 400)
    if session.get("akun"):
        return redirect(url_for(".login"), code=303)
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not (0 < len(username) <= 128 and 0 < len(password) <= 1024):
        return halaman("Isi username dan kata sandi akun lokal SCELE.", 400, username[:128])
    try:
        identitas, token = verifikasi(username, password)
    except LoginDitolak:
        return halaman("Username atau kata sandi belum cocok. Periksa kembali keduanya.", 401, username)
    except SceleTidakTersedia:
        return halaman("SCELE belum bisa memverifikasi akunmu. Coba lagi nanti dan pastikan akunmu mendukung login Moodle mobile.", 503, username)
    session.clear()
    session.permanent = True
    session["akun"] = identitas
    session["sid"] = simpan_token(token)
    session["csrf"] = secrets.token_urlsafe(32)
    return redirect(url_for(".login"), code=303)


@akun.errorhandler(429)
def terlalu_sering(_error):
    return halaman("Percobaan masuk terlalu sering. Tunggu satu menit sebelum mencoba lagi.", 429)


@akun.post("/logout")
def logout():
    if not formulir_valid():
        return halaman("Formulirmu kedaluwarsa. Silakan coba lagi.", 400)
    hapus_token()
    session.clear()
    return redirect(url_for("beranda"), code=303)


def pasang_login(app):
    app.config.update(
        SECRET_KEY=os.environ.get("ORBIT_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_NAME="orbit_session",
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("ORBIT_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_REFRESH_EACH_REQUEST=False,
        RATELIMIT_STORAGE_URI=os.environ.get("RATELIMIT_STORAGE_URI", "memory://"),
    )
    pembatas.init_app(app)
    app.register_blueprint(akun)
