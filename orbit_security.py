"""Header keamanan untuk SEMUA respons Orbit Hub (v4.0, audit SEC-1/SEC-2).

Sebelumnya hanya blueprint pribadi (Kalkulator, SCELE, Roadmap, Agenda, Dasbor) yang memasang header lewat
``akademik.private``; halaman publik dan berkas statis tidak punya ``nosniff`` maupun CSP. Modul ini memasang
dasar yang sama di mana-mana. Header yang sudah diatur blueprint (mis. ``Cache-Control: no-store``) tidak
ditimpa: semua memakai ``setdefault``.

CSP disusun dari inventaris halaman v4.0: semua skrip, gaya, fon, dan gambar berasal dari server ini; tidak ada
asal eksternal. ``script-src`` masih memuat ``'unsafe-inline'`` karena dua berkas milik anggota lain memakai
skrip/atribut peristiwa inline (``templates/scele.html``, ``templates/focus.html``). Usulan P04 dan P05 di
``docs/V4_PROPOSALS.md`` menghapusnya; setelah keduanya diterima, ganti ``SCRIPT_SRC`` menjadi ``"'self'"``.
``style-src`` memuat ``'unsafe-inline'`` karena beberapa templat memakai atribut ``style`` untuk lebar/tinggi
yang dihitung server (bilah kapasitas, grafik). Blok ``<script type="application/json">`` tidak dieksekusi,
jadi tidak terpengaruh CSP.
"""
import os

SCRIPT_SRC = "'self' 'unsafe-inline'"   # -> "'self'" setelah usulan P04 dan P05 diterapkan

CSP = "; ".join((
    "default-src 'self'",
    f"script-src {SCRIPT_SRC}",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
))

HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}


def pasang_keamanan(app):
    """Daftarkan header dasar untuk setiap respons, termasuk berkas statis dan halaman galat."""
    https = os.environ.get("ORBIT_HTTPS") == "1"

    @app.after_request
    def header_keamanan(response):
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        if https:
            # Hanya bila situs memang dilayani lewat HTTPS; tanpa includeSubDomains.
            response.headers.setdefault("Strict-Transport-Security", "max-age=15552000")
        return response

    return app
