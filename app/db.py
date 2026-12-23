"""Basis data: PostgreSQL (Neon) untuk produksi/serverless, SQLite untuk lokal & pengujian.

Pemilihan backend:
- Bila environment variable koneksi Postgres tersedia (mis. `DATABASE_URL` dari
  integrasi Neon–Vercel), aplikasi memakai PostgreSQL melalui driver `psycopg`.
- Bila tidak ada, aplikasi memakai SQLite di `instance/tradein.sqlite`.
Kode pemanggil tetap memakai gaya `conn.execute("... ?", params)`; wrapper `PgConnection`
menerjemahkan placeholder `?` ke `%s` dan baris hasil agar kompatibel dengan `sqlite3.Row`.
"""
from __future__ import annotations

import os
import secrets
import sqlite3
import urllib.parse

from flask import current_app, g
from werkzeug.security import generate_password_hash

from ml.catalog import DEFAULT_ADMIN, DEVICE_MODELS

STATUSES = ["diajukan", "diperiksa", "disetujui", "selesai", "ditolak", "dibatalkan"]
STATUS_LABELS = {
    "diajukan": "Diajukan",
    "diperiksa": "Diperiksa",
    "disetujui": "Disetujui",
    "selesai": "Selesai",
    "ditolak": "Ditolak",
    "dibatalkan": "Dibatalkan",
}

# Transisi status yang sah (PRD bagian 05, BR-07, BR-08).
ADMIN_TRANSITIONS = {
    "diajukan": ["diperiksa", "dibatalkan"],
    "diperiksa": ["disetujui", "ditolak"],
    "disetujui": ["selesai"],
    "selesai": [],
    "ditolak": [],
    "dibatalkan": [],
}
CUSTOMER_CANCEL_FROM = "diajukan"

SCHEMA = """
CREATE TABLE IF NOT EXISTS device_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL,
    kategori TEXT NOT NULL,
    varian TEXT NOT NULL DEFAULT '',
    kapasitas_gb INTEGER NOT NULL DEFAULT 0,
    harga_dasar INTEGER NOT NULL CHECK (harga_dasar > 0),
    harga_baru INTEGER,
    aktif INTEGER NOT NULL DEFAULT 1 CHECK (aktif IN (0, 1))
);

CREATE TABLE IF NOT EXISTS admins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nama TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    telepon TEXT NOT NULL,
    dibuat_pada TEXT NOT NULL,
    terakhir_masuk TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tradeins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kode TEXT NOT NULL UNIQUE,
    device_model_id INTEGER NOT NULL REFERENCES device_models(id),
    nama_model_snapshot TEXT NOT NULL,
    varian_snapshot TEXT NOT NULL DEFAULT '',
    kategori_snapshot TEXT NOT NULL,
    harga_dasar_snapshot INTEGER NOT NULL,
    harga_baru_snapshot INTEGER,
    usia_bulan INTEGER NOT NULL,
    kapasitas_gb INTEGER NOT NULL,
    kondisi_layar INTEGER NOT NULL,
    kondisi_bodi INTEGER NOT NULL,
    kondisi_kamera INTEGER NOT NULL DEFAULT 0,
    battery_health INTEGER NOT NULL,
    kelengkapan INTEGER NOT NULL,
    estimasi INTEGER NOT NULL,
    harga_akhir INTEGER,
    alasan_selisih TEXT,
    status TEXT NOT NULL CHECK (status IN ('diajukan','diperiksa','disetujui','selesai','ditolak','dibatalkan')),
    nama_pelanggan TEXT NOT NULL,
    kontak TEXT NOT NULL,
    jadwal TEXT NOT NULL,
    dibuat_pada TEXT NOT NULL,
    idempotency_key TEXT UNIQUE,
    customer_id INTEGER REFERENCES customers(id)
);

CREATE TABLE IF NOT EXISTS status_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tradein_id INTEGER NOT NULL REFERENCES tradeins(id) ON DELETE CASCADE,
    dari TEXT,
    ke TEXT NOT NULL,
    oleh TEXT NOT NULL,
    waktu TEXT NOT NULL,
    catatan TEXT
);

CREATE INDEX IF NOT EXISTS idx_tradeins_status ON tradeins(status);
CREATE INDEX IF NOT EXISTS idx_tradeins_dibuat ON tradeins(dibuat_pada);
CREATE INDEX IF NOT EXISTS idx_logs_tradein ON status_logs(tradein_id);
"""

# Skema PostgreSQL (Neon) — isi kolom sama dengan versi SQLite.
PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS device_models (
    id SERIAL PRIMARY KEY,
    nama TEXT NOT NULL,
    kategori TEXT NOT NULL,
    varian TEXT NOT NULL DEFAULT '',
    kapasitas_gb INTEGER NOT NULL DEFAULT 0,
    harga_dasar BIGINT NOT NULL CHECK (harga_dasar > 0),
    harga_baru BIGINT,
    aktif INTEGER NOT NULL DEFAULT 1 CHECK (aktif IN (0, 1))
);

CREATE TABLE IF NOT EXISTS admins (
    id SERIAL PRIMARY KEY,
    nama TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id SERIAL PRIMARY KEY,
    nama TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    telepon TEXT NOT NULL,
    dibuat_pada TEXT NOT NULL,
    terakhir_masuk TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tradeins (
    id SERIAL PRIMARY KEY,
    kode TEXT NOT NULL UNIQUE,
    device_model_id INTEGER NOT NULL REFERENCES device_models(id),
    nama_model_snapshot TEXT NOT NULL,
    varian_snapshot TEXT NOT NULL DEFAULT '',
    kategori_snapshot TEXT NOT NULL,
    harga_dasar_snapshot BIGINT NOT NULL,
    harga_baru_snapshot BIGINT,
    usia_bulan INTEGER NOT NULL,
    kapasitas_gb INTEGER NOT NULL,
    kondisi_layar INTEGER NOT NULL,
    kondisi_bodi INTEGER NOT NULL,
    kondisi_kamera INTEGER NOT NULL DEFAULT 0,
    battery_health INTEGER NOT NULL,
    kelengkapan INTEGER NOT NULL,
    estimasi BIGINT NOT NULL,
    harga_akhir BIGINT,
    alasan_selisih TEXT,
    status TEXT NOT NULL CHECK (status IN ('diajukan','diperiksa','disetujui','selesai','ditolak','dibatalkan')),
    nama_pelanggan TEXT NOT NULL,
    kontak TEXT NOT NULL,
    jadwal TEXT NOT NULL,
    dibuat_pada TEXT NOT NULL,
    idempotency_key TEXT UNIQUE,
    customer_id INTEGER REFERENCES customers(id)
);

CREATE TABLE IF NOT EXISTS status_logs (
    id SERIAL PRIMARY KEY,
    tradein_id INTEGER NOT NULL REFERENCES tradeins(id) ON DELETE CASCADE,
    dari TEXT,
    ke TEXT NOT NULL,
    oleh TEXT NOT NULL,
    waktu TEXT NOT NULL,
    catatan TEXT
);

CREATE INDEX IF NOT EXISTS idx_tradeins_status ON tradeins(status);
CREATE INDEX IF NOT EXISTS idx_tradeins_dibuat ON tradeins(dibuat_pada);
CREATE INDEX IF NOT EXISTS idx_logs_tradein ON status_logs(tradein_id);
"""

# Kolom yang ditambahkan setelah versi awal (dipakai untuk migrasi ringan SQLite).
_DEVICE_EXTRA_COLUMNS = [
    ("varian", "TEXT NOT NULL DEFAULT ''"),
    ("kapasitas_gb", "INTEGER NOT NULL DEFAULT 0"),
    ("harga_baru", "INTEGER"),
]
_TRADEIN_EXTRA_COLUMNS = [
    ("varian_snapshot", "TEXT NOT NULL DEFAULT ''"),
    ("harga_baru_snapshot", "INTEGER"),
    ("customer_id", "INTEGER REFERENCES customers(id)"),
    ("kondisi_kamera", "INTEGER NOT NULL DEFAULT 0"),
]


def resolve_database_url() -> str | None:
    """Cari connection string Postgres dari env (integrasi Neon–Vercel, Vercel Postgres, dll.)."""
    for name in (
        "DATABASE_URL_UNPOOLED",
        "POSTGRES_URL_NON_POOLING",
        "DATABASE_URL",
        "POSTGRES_URL",
        "NEON_DATABASE_URL",
        "POSTGRES_PRISMA_URL",
    ):
        value = (os.environ.get(name) or "").strip()
        if value and value.startswith(("postgres://", "postgresql://")):
            return value
    host = os.environ.get("PGHOST") or os.environ.get("POSTGRES_HOST")
    user = os.environ.get("PGUSER") or os.environ.get("POSTGRES_USER")
    password = os.environ.get("PGPASSWORD") or os.environ.get("POSTGRES_PASSWORD")
    database = os.environ.get("PGDATABASE") or os.environ.get("POSTGRES_DATABASE")
    if host and user and password and database:
        port = os.environ.get("PGPORT") or os.environ.get("POSTGRES_PORT") or "5432"
        sslmode = os.environ.get("PGSSLMODE") or "require"
        return (
            f"postgresql://{urllib.parse.quote(user, safe='')}:{urllib.parse.quote(password, safe='')}"
            f"@{host}:{port}/{database}?sslmode={sslmode}"
        )
    return None


# --------------------------------------------------------------------------
# Wrapper PostgreSQL agar kompatibel dengan gaya pemanggilan sqlite3
# --------------------------------------------------------------------------
class PgRow(dict):
    """Baris hasil query: bisa diakses dengan nama kolom (row["x"]) maupun indeks (row[0])."""

    __slots__ = ("_values",)

    def __init__(self, names, values):
        super().__init__(zip(names, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _pg_row_factory(cursor):
    names = [col.name for col in (cursor.description or [])]

    def make_row(values):
        return PgRow(names, values)

    return make_row


class PgConnection:
    """Pembungkus koneksi psycopg dengan antarmuka mirip sqlite3.Connection.

    - Placeholder `?` diterjemahkan menjadi `%s`.
    - `BEGIN IMMEDIATE` diterjemahkan menjadi `BEGIN` (autocommit + transaksi eksplisit).
    - Error integritas psycopg dipetakan ke `sqlite3.IntegrityError` agar penanganan
      yang sudah ada (idempotensi/rollback) bekerja sama di kedua backend.
    """

    def __init__(self, url: str):
        try:
            import psycopg
            from psycopg import errors as pg_errors
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "DATABASE_URL terdeteksi tetapi paket 'psycopg[binary]' belum terpasang. "
                "Jalankan: pip install -r requirements.txt"
            ) from exc
        self._psycopg = psycopg
        self._pg_errors = pg_errors
        # prepare_threshold=None menghindari prepared statement agar kompatibel dengan
        # connection pooler Neon/PgBouncer (mode transaction).
        self._conn = psycopg.connect(
            url, autocommit=True, row_factory=_pg_row_factory,
            prepare_threshold=None, connect_timeout=15,
        )

    @staticmethod
    def _translate(sql: str) -> str:
        text = sql.strip()
        upper = text.upper()
        if upper.startswith("BEGIN IMMEDIATE"):
            text = "BEGIN" + text[len("BEGIN IMMEDIATE"):]
        elif upper.startswith("PRAGMA"):
            raise sqlite3.OperationalError("PRAGMA tidak didukung di PostgreSQL")
        # Ganti placeholder ? di luar tanda kutip tunggal.
        out, in_quote = [], False
        for ch in text:
            if ch == "'":
                in_quote = not in_quote
                out.append(ch)
            elif ch == "?" and not in_quote:
                out.append("%s")
            else:
                out.append(ch)
        return "".join(out)

    def execute(self, sql: str, params=()):
        try:
            return self._conn.execute(self._translate(sql), params or None)
        except self._pg_errors.IntegrityError as exc:
            raise sqlite3.IntegrityError(str(exc)) from exc

    def executemany(self, sql: str, seq):
        try:
            cur = self._conn.cursor()
            cur.executemany(self._translate(sql), seq)
            return cur
        except self._pg_errors.IntegrityError as exc:
            raise sqlite3.IntegrityError(str(exc)) from exc

    def executescript(self, script: str) -> None:
        for statement in script.split(";"):
            stmt = statement.strip()
            if stmt:
                self.execute(stmt)

    def commit(self) -> None:
        if not self._conn.autocommit:
            self._conn.commit()

    def rollback(self) -> None:
        if not self._conn.autocommit:
            self._conn.rollback()

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Koneksi
# --------------------------------------------------------------------------
def connect(path: str) -> sqlite3.Connection:
    """Koneksi SQLite (lokal/pengujian)."""
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Journal DELETE (bukan WAL) agar berkas .sqlite tunggal selalu konsisten
    # ketika disalin/disinkronkan ke penyimpanan bersama (Vercel KV / Upstash).
    conn.execute("PRAGMA journal_mode = DELETE")
    return conn


def connect_pg(url: str) -> PgConnection:
    return PgConnection(url)


def connect_app():
    """Koneksi sesuai backend aktif aplikasi (Postgres Neon atau SQLite)."""
    if current_app.config.get("IS_POSTGRES"):
        return connect_pg(current_app.config["DATABASE_URL"])
    return connect(current_app.config["DATABASE"])


def get_db():
    if "db" not in g:
        g.db = connect_app()
    return g.db


def close_db(_exc=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def init_db() -> None:
    if current_app.config.get("IS_POSTGRES"):
        conn = connect_app()
        try:
            conn.executescript(PG_SCHEMA)
        finally:
            conn.close()
        return

    conn = connect(current_app.config["DATABASE"])
    try:
        conn.executescript(SCHEMA)
        # Migrasi ringan untuk database lama (sebelum katalog harga pasar Apple Store).
        for column, ddl in _DEVICE_EXTRA_COLUMNS:
            _ensure_column(conn, "device_models", column, ddl)
        for column, ddl in _TRADEIN_EXTRA_COLUMNS:
            _ensure_column(conn, "tradeins", column, ddl)
        # Skema kelengkapan versi 2: 3=lengkap, 2=hanya kotak, 1=hanya charger, 0=perangkat saja.
        # Pada versi lama (<=1) nilai 1 berarti "lengkap", sehingga data lama dipetakan 1 -> 3.
        if conn.execute("PRAGMA user_version").fetchone()[0] < 2:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE tradeins SET kelengkapan = 3 WHERE kelengkapan = 1")
            conn.execute("PRAGMA user_version = 2")
            conn.execute("COMMIT")
        # Katalog dummy lama (tanpa varian) diganti sekali dengan katalog harga pasar.
        total = conn.execute("SELECT COUNT(*) FROM device_models").fetchone()[0]
        ber_varian = conn.execute("SELECT COUNT(*) FROM device_models WHERE varian != ''").fetchone()[0]
        if total > 0 and ber_varian == 0:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM status_logs")
            conn.execute("DELETE FROM tradeins")
            conn.execute("DELETE FROM device_models")
            conn.execute("COMMIT")
    finally:
        conn.close()


def seed_catalog_and_admin() -> None:
    """Isi data awal perangkat dan akun admin (idempoten)."""
    conn = connect_app()
    try:
        conn.execute("BEGIN IMMEDIATE")
        count = conn.execute("SELECT COUNT(*) FROM device_models").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO device_models (nama, kategori, varian, kapasitas_gb, harga_dasar, harga_baru, aktif) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (m["nama"], m["kategori"], m["varian"], m["kapasitas_gb"],
                     m["harga_dasar"], m.get("harga_baru"), m["aktif"])
                    for m in DEVICE_MODELS
                ],
            )
        admins = conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
        if admins == 0:
            conn.execute(
                "INSERT INTO admins (nama, email, password_hash) VALUES (?, ?, ?)",
                (
                    DEFAULT_ADMIN["nama"],
                    DEFAULT_ADMIN["email"],
                    generate_password_hash(DEFAULT_ADMIN["password"]),
                ),
            )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


# Alfabet kode pengajuan: huruf kapital + angka tanpa karakter ambigu (0/O, 1/I).
KODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
KODE_PANJANG = 4


def generate_tradein_code(conn, year: int) -> str:
    """Buat kode pengajuan unik & acak: TI-<tahun>-<4 karakter alfanumerik>.

    Kode tidak berurutan sehingga berbeda dan bervariasi untuk setiap pengajuan
    (BR-05: kode unik). Bila kebetulan bentrok dengan kode yang sudah ada,
    dibuat ulang otomatis.
    """
    prefix = f"TI-{year}-"
    for _ in range(50):
        suffix = "".join(secrets.choice(KODE_ALPHABET) for _ in range(KODE_PANJANG))
        kode = prefix + suffix
        exists = conn.execute("SELECT 1 FROM tradeins WHERE kode = ?", (kode,)).fetchone()
        if exists is None:
            return kode
    raise RuntimeError("Gagal membuat kode pengajuan unik.")


def log_status(conn, tradein_id: int, dari: str | None, ke: str,
               oleh: str, waktu: str, catatan: str | None = None) -> None:
    conn.execute(
        "INSERT INTO status_logs (tradein_id, dari, ke, oleh, waktu, catatan) VALUES (?, ?, ?, ?, ?, ?)",
        (tradein_id, dari, ke, oleh, waktu, catatan),
    )


def get_tradein_by_code(conn, kode: str):
    return conn.execute("SELECT * FROM tradeins WHERE kode = ?", (kode.strip().upper(),)).fetchone()


def get_logs(conn, tradein_id: int):
    return conn.execute(
        "SELECT * FROM status_logs WHERE tradein_id = ? ORDER BY id ASC", (tradein_id,)
    ).fetchall()
