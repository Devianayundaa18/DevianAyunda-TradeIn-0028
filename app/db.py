"""Basis data SQLite: empat tabel inti sesuai PRD bagian 10."""
from __future__ import annotations

import secrets
import sqlite3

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


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Journal DELETE (bukan WAL) agar berkas .sqlite tunggal selalu konsisten
    # ketika disalin/disinkronkan ke penyimpanan bersama (Vercel KV / Upstash).
    conn.execute("PRAGMA journal_mode = DELETE")
    return conn


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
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
    conn = connect(current_app.config["DATABASE"])
    try:
        conn.executescript(SCHEMA)
        # Migrasi ringan untuk database lama (sebelum katalog harga pasar Apple Store).
        _ensure_column(conn, "device_models", "varian", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "device_models", "kapasitas_gb", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "device_models", "harga_baru", "INTEGER")
        _ensure_column(conn, "tradeins", "varian_snapshot", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "tradeins", "harga_baru_snapshot", "INTEGER")
        _ensure_column(conn, "tradeins", "customer_id", "INTEGER REFERENCES customers(id)")
        _ensure_column(conn, "tradeins", "kondisi_kamera", "INTEGER NOT NULL DEFAULT 0")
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
    conn = connect(current_app.config["DATABASE"])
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


def generate_tradein_code(conn: sqlite3.Connection, year: int) -> str:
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


def log_status(conn: sqlite3.Connection, tradein_id: int, dari: str | None, ke: str,
               oleh: str, waktu: str, catatan: str | None = None) -> None:
    conn.execute(
        "INSERT INTO status_logs (tradein_id, dari, ke, oleh, waktu, catatan) VALUES (?, ?, ?, ?, ?, ?)",
        (tradein_id, dari, ke, oleh, waktu, catatan),
    )


def get_tradein_by_code(conn: sqlite3.Connection, kode: str):
    return conn.execute("SELECT * FROM tradeins WHERE kode = ?", (kode.strip().upper(),)).fetchone()


def get_logs(conn: sqlite3.Connection, tradein_id: int):
    return conn.execute(
        "SELECT * FROM status_logs WHERE tradein_id = ? ORDER BY id ASC", (tradein_id,)
    ).fetchall()
