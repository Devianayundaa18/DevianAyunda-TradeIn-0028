"""Apple Trade-In Estimator — aplikasi Flask (demo store fiktif, data dummy)."""
from __future__ import annotations

import os
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, current_app, g, jsonify, render_template, request

from ml.catalog import (
    KELENGKAPAN,
    KONDISI_BODI,
    KONDISI_KAMERA,
    KONDISI_LAYAR,
    SUMBER_DATA,
    TANGGAL_DATA,
)

from . import db, shared_store
from .estimator import ModelStore
from .ratelimit import RateLimiter
from .timeutil import format_wita, to_datetime_local

BASE_DIR = Path(__file__).resolve().parent.parent


def _on_vercel() -> bool:
    return bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def _serverless_storage_warning() -> bool:
    """True bila berjalan di Vercel tanpa database bersama (Neon Postgres maupun KV/Upstash)."""
    return _on_vercel() and not shared_store.enabled() and not db.resolve_database_url()


def _instance_dir() -> Path:
    """Folder data runtime: lokal `instance/`, di Vercel serverless memakai `/tmp`
    karena filesystem proyek bersifat read-only (hanya /tmp yang dapat ditulis)."""
    override = os.environ.get("DATA_DIR")
    if override:
        return Path(override)
    if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
        return Path("/tmp/tradein-instance")
    return BASE_DIR / "instance"


INSTANCE_DIR = _instance_dir()


# Kunci sesi fallback khusus serverless (Vercel). Setiap instance fungsi punya /tmp
# sendiri dan secret.key acak akan berbeda antar instance/cold start, sehingga cookie
# sesi & token CSRF admin gagal diverifikasi (muncul halaman 400 "Permintaan tidak
# valid"). Kunci stabil ini dipakai hanya bila env SECRET_KEY tidak diset di Vercel;
# untuk produksi, set SECRET_KEY di pengaturan Environment Variables Vercel.
VERCEL_FALLBACK_SECRET = "apple-tradein-demo-2026-vercel-session-fallback-change-me"


def _secret_key(instance_dir: Path | None = None) -> str:
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
        return VERCEL_FALLBACK_SECRET
    key_file = (instance_dir or INSTANCE_DIR) / "secret.key"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


def format_rupiah(value) -> str:
    if value is None:
        return "—"
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        return "—"
    return "Rp " + f"{abs(n):,}".replace(",", ".") if n >= 0 else "−Rp " + f"{abs(n):,}".replace(",", ".")


def format_rupiah_signed(value) -> str:
    if value is None:
        return "—"
    n = int(round(float(value)))
    sign = "−" if n < 0 else ("+" if n > 0 else "")
    return f"{sign}Rp {abs(n):,}".replace(",", ".")


def create_app(config: dict | None = None) -> Flask:
    instance_dir = _instance_dir()
    app = Flask(__name__, instance_path=str(instance_dir))
    instance_dir.mkdir(parents=True, exist_ok=True)

    env_db_url = db.resolve_database_url()
    app.config.update(
        SECRET_KEY=_secret_key(instance_dir),
        # Postgres (Neon) dipakai otomatis bila env DATABASE_URL/POSTGRES_URL tersedia;
        # jika tidak, fallback ke SQLite lokal.
        DATABASE=str(instance_dir / "tradein.sqlite"),
        DATABASE_URL=env_db_url,
        IS_POSTGRES=bool(env_db_url),
        MODEL_PATH=str(BASE_DIR / "ml" / "model.json"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # SEC-02: cookie Secure aktif otomatis di Vercel (HTTPS); lokal lewat COOKIE_SECURE=1.
        SESSION_COOKIE_SECURE=os.environ.get(
            "COOKIE_SECURE", "1" if (os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")) else "0"
        ) == "1",
        # Cookie sesi 30 hari agar login pelanggan tersimpan; sesi admin tetap
        # dibatasi 8 jam tidak aktif oleh pemeriksaan server di routes_admin.
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        MAX_CONTENT_LENGTH=64 * 1024,
        SEED_CATALOG=True,
        SEED_DEMO=True,
    )
    if config:
        app.config.update(config)
    if config and "DATABASE" in config and "DATABASE_URL" not in config:
        app.config["IS_POSTGRES"] = False  # pengujian/lokal eksplisit memakai SQLite
    elif app.config.get("DATABASE_URL"):
        app.config["IS_POSTGRES"] = True
        app.config["DATABASE"] = app.config["DATABASE_URL"]
    app.json.ensure_ascii = False

    app.extensions["model_store"] = ModelStore(app.config["MODEL_PATH"])
    app.extensions["limiter"] = RateLimiter(max_attempts=5, window_seconds=300)
    app.extensions["login_limiter"] = RateLimiter(max_attempts=10, window_seconds=300)

    # Filter & global template
    app.jinja_env.filters["rupiah"] = format_rupiah
    app.jinja_env.filters["rupiah_signed"] = format_rupiah_signed
    app.jinja_env.filters["waktu"] = format_wita
    app.jinja_env.filters["waktu_input"] = to_datetime_local
    app.jinja_env.globals.update(
        STATUS_LABELS=db.STATUS_LABELS,
        STATUSES=db.STATUSES,
        KONDISI_LAYAR=KONDISI_LAYAR,
        KONDISI_BODI=KONDISI_BODI,
        KONDISI_KAMERA=KONDISI_KAMERA,
        KELENGKAPAN=KELENGKAPAN,
        SUMBER_DATA=SUMBER_DATA,
        TANGGAL_DATA=TANGGAL_DATA,
        serverless_storage_warning=_serverless_storage_warning,
    )

    # Penyimpanan bersama opsional (Vercel KV / Upstash Redis) khusus backend SQLite:
    # bila Postgres (Neon) aktif, database sudah menjadi sumber data bersama.
    use_shared = shared_store.enabled() and not app.config.get("IS_POSTGRES")
    db_path = Path(app.config["DATABASE"]) if not app.config.get("IS_POSTGRES") else None
    if use_shared:
        shared_store.pull_db(db_path)

    # Di PostgreSQL (Neon), serialkan inisialisasi/seed antar cold start paralel
    # memakai advisory lock agar katalog/demo tidak ter-seed ganda.
    init_lock_conn = None
    if app.config.get("IS_POSTGRES"):
        init_lock_conn = db.connect_pg(app.config["DATABASE_URL"])
        init_lock_conn.execute("SELECT pg_advisory_lock(?)", (734001,))
    try:
        with app.app_context():
            db.init_db()
            if app.config.get("SEED_CATALOG", True):
                db.seed_catalog_and_admin()
            if app.config.get("SEED_DEMO", True):
                from .seed import seed_demo_tradeins

                seed_demo_tradeins()
    finally:
        if init_lock_conn is not None:
            try:
                init_lock_conn.execute("SELECT pg_advisory_unlock(?)", (734001,))
            finally:
                init_lock_conn.close()

    if use_shared:
        shared_store.push_db(db_path)

        @app.before_request
        def _shared_pull_latest():
            """Setiap request memakai data terbaru dari penyimpanan bersama."""
            if request.path.startswith("/static/"):
                return None
            shared_store.acquire_request_lock()
            g._shared_active = True
            shared_store.pull_db(Path(current_app.config["DATABASE"]))
            return None

        def _shared_push_latest(_exc=None):
            """Unggah perubahan ke penyimpanan bersama setelah koneksi DB ditutup."""
            if not g.get("_shared_active"):
                return
            shared_store.push_db(Path(current_app.config["DATABASE"]))

        def _shared_release(_exc=None):
            if g.get("_shared_active"):
                shared_store.release_request_lock()

        # Flask menjalankan teardown secara terbalik dari urutan pendaftaran.
        # Daftar: release-lock, push, lalu db.close_db (di bawah) sehingga urutan
        # eksekusi: tutup koneksi DB -> unggah ke KV -> lepas lock.
        app.teardown_appcontext(_shared_release)
        app.teardown_appcontext(_shared_push_latest)

    app.teardown_appcontext(db.close_db)

    from .routes_admin import bp as admin_bp
    from .routes_api import bp as api_bp
    from .routes_public import bp as public_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(admin_bp)
    from .routes_admin import _csrf_token

    app.jinja_env.globals["csrf_token"] = _csrf_token

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'self'; "
            "form-action 'self'; frame-ancestors 'none'",
        )
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.errorhandler(404)
    def not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify(error={"code": "TIDAK_DITEMUKAN", "message": "Sumber daya tidak ditemukan."}), 404
        if request.path.startswith("/admin/pengajuan/") and _serverless_storage_warning():
            return render_template(
                "error.html", kode=404, judul="Pengajuan tidak ditemukan di instance ini",
                pesan="Data pelanggan tersimpan di instance serverless lain karena database bersama "
                      "(Neon Postgres dengan env DATABASE_URL/POSTGRES_URL, atau Vercel KV / Upstash Redis) "
                      "belum terhubung ke project ini. Hubungkan Storage Neon/KV di Vercel, lalu redeploy "
                      "agar data pelanggan dan admin realtime.",
            ), 404
        return render_template("error.html", kode=404, judul="Halaman tidak ditemukan",
                               pesan="Alamat yang Anda buka tidak tersedia atau sudah dipindahkan."), 404

    @app.errorhandler(413)
    def too_large(_err):
        if request.path.startswith("/api/"):
            return jsonify(error={"code": "TERLALU_BESAR", "message": "Permintaan terlalu besar."}), 413
        return render_template("error.html", kode=413, judul="Permintaan terlalu besar",
                               pesan="Data yang dikirim melebihi batas yang diizinkan."), 413

    @app.errorhandler(500)
    def server_error(_err):
        if request.path.startswith("/api/"):
            return jsonify(error={"code": "KESALAHAN_SERVER", "message": "Terjadi kesalahan pada server. Silakan coba lagi."}), 500
        return render_template("error.html", kode=500, judul="Terjadi kesalahan",
                               pesan="Terjadi kesalahan pada server. Silakan coba beberapa saat lagi."), 500

    return app
