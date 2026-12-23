"""Layanan domain: pembuatan pengajuan, transisi status, dan serialisasi."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from ml.catalog import KELENGKAPAN, KONDISI_BODI, KONDISI_KAMERA, KONDISI_LAYAR

from .db import (
    ADMIN_TRANSITIONS,
    CUSTOMER_CANCEL_FROM,
    STATUS_LABELS,
    generate_tradein_code,
    log_status,
)
from .timeutil import format_wita, iso_wita, parse_iso


class TransitionError(Exception):
    def __init__(self, message: str, code: str = "TRANSISI_TIDAK_VALID"):
        super().__init__(message)
        self.message = message
        self.code = code


def create_tradein(conn: sqlite3.Connection, *, model_row, kondisi: dict, sub: dict,
                   estimasi: int, idempotency_key: str, now: datetime,
                   oleh: str = "pelanggan", kode: str | None = None,
                   customer_id: int | None = None) -> tuple[sqlite3.Row, bool]:
    """Buat pengajuan baru secara atomik. Mengembalikan (row, dibuat_baru).

    Bila idempotency_key sudah pernah dipakai, pengajuan lama dikembalikan
    (tidak membuat pengajuan ganda — PG-04).
    """
    existing = conn.execute(
        "SELECT * FROM tradeins WHERE idempotency_key = ?", (idempotency_key,)
    ).fetchone()
    if existing is not None:
        return existing, False

    waktu = iso_wita(now)
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM tradeins WHERE idempotency_key = ?", (idempotency_key,)
        ).fetchone()
        if existing is not None:
            conn.execute("ROLLBACK")
            return existing, False
        kode = kode or generate_tradein_code(conn, now.year)
        cur = conn.execute(
            """
            INSERT INTO tradeins (
                kode, device_model_id, nama_model_snapshot, varian_snapshot, kategori_snapshot,
                harga_dasar_snapshot, harga_baru_snapshot, usia_bulan, kapasitas_gb, kondisi_layar,
                kondisi_bodi, kondisi_kamera, battery_health, kelengkapan, estimasi, status,
                nama_pelanggan, kontak, jadwal, dibuat_pada, idempotency_key, customer_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'diajukan', ?, ?, ?, ?, ?, ?)
            RETURNING id
            """,
            (
                kode,
                model_row["id"],
                model_row["nama"],
                model_row["varian"],
                model_row["kategori"],
                model_row["harga_dasar"],
                model_row["harga_baru"],
                kondisi["usia_bulan"],
                kondisi["kapasitas_gb"],
                kondisi["kondisi_layar"],
                kondisi["kondisi_bodi"],
                kondisi.get("kondisi_kamera", 0),
                kondisi["battery_health"],
                kondisi["kelengkapan"],
                int(estimasi),
                sub["nama_pelanggan"],
                sub["kontak"],
                iso_wita(sub["jadwal"]),
                waktu,
                idempotency_key,
                customer_id,
            ),
        )
        tradein_id = cur.fetchone()[0]
        log_status(conn, tradein_id, None, "diajukan", oleh, waktu, "Pengajuan dibuat.")
        conn.execute("COMMIT")
    except sqlite3.IntegrityError:
        conn.execute("ROLLBACK")
        existing = conn.execute(
            "SELECT * FROM tradeins WHERE idempotency_key = ?", (idempotency_key,)
        ).fetchone()
        if existing is not None:
            return existing, False
        raise
    except Exception:
        conn.execute("ROLLBACK")
        raise

    row = conn.execute("SELECT * FROM tradeins WHERE id = ?", (tradein_id,)).fetchone()
    return row, True


def change_status(conn: sqlite3.Connection, tradein, ke: str, oleh: str,
                  catatan: str | None = None, now: datetime | None = None,
                  actor: str = "admin") -> sqlite3.Row:
    """Ubah status sesuai diagram bagian 05 dan catat log (BR-07, BR-08, BR-09)."""
    dari = tradein["status"]
    if actor == "pelanggan":
        # Pelanggan hanya boleh membatalkan pengajuan yang masih Diajukan (BR-08).
        allowed = ["dibatalkan"] if (dari == CUSTOMER_CANCEL_FROM and ke == "dibatalkan") else []
    else:
        allowed = ADMIN_TRANSITIONS.get(dari, [])
    if ke not in allowed:
        raise TransitionError(f"Status ini tidak dapat diubah ke {STATUS_LABELS.get(ke, ke)}.")

    waktu = iso_wita(now) if now else iso_wita()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE tradeins SET status = ? WHERE id = ? AND status = ?",
            (ke, tradein["id"], dari),
        )
        log_status(conn, tradein["id"], dari, ke, oleh, waktu, catatan)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return conn.execute("SELECT * FROM tradeins WHERE id = ?", (tradein["id"],)).fetchone()


def nama_aktor(admin_nama: str) -> str:
    return f"Admin: {admin_nama}"


def serialize_tradein_public(row, logs) -> dict:
    """Data yang boleh dilihat pelacakan pelanggan."""
    return {
        "kode": row["kode"],
        "status": row["status"],
        "status_label": STATUS_LABELS[row["status"]],
        "nama_model": row["nama_model_snapshot"],
        "varian": row["varian_snapshot"],
        "kategori": row["kategori_snapshot"],
        "usia_bulan": row["usia_bulan"],
        "kapasitas_gb": row["kapasitas_gb"],
        "harga_pasar_bekas": row["harga_dasar_snapshot"],
        "harga_pasar_baru": row["harga_baru_snapshot"],
        "kondisi_layar": {"nilai": row["kondisi_layar"], "label": KONDISI_LAYAR[row["kondisi_layar"]]},
        "kondisi_bodi": {"nilai": row["kondisi_bodi"], "label": KONDISI_BODI[row["kondisi_bodi"]]},
        "kondisi_kamera": {"nilai": row["kondisi_kamera"], "label": KONDISI_KAMERA[row["kondisi_kamera"]]},
        "battery_health": row["battery_health"],
        "kelengkapan": {"nilai": row["kelengkapan"], "label": KELENGKAPAN[row["kelengkapan"]]},
        "estimasi": row["estimasi"],
        "harga_akhir": row["harga_akhir"],
        "alasan_selisih": row["alasan_selisih"],
        "nama_pelanggan": row["nama_pelanggan"],
        "jadwal": {"iso": row["jadwal"], "teks": format_wita(row["jadwal"])},
        "dibuat_pada": {"iso": row["dibuat_pada"], "teks": format_wita(row["dibuat_pada"])},
        "riwayat": [
            {
                "dari": log["dari"],
                "dari_label": STATUS_LABELS.get(log["dari"], log["dari"]) if log["dari"] else None,
                "ke": log["ke"],
                "ke_label": STATUS_LABELS[log["ke"]],
                "oleh": log["oleh"],
                "waktu": {"iso": log["waktu"], "teks": format_wita(log["waktu"])},
                "catatan": log["catatan"],
            }
            for log in logs
        ],
    }


def serialize_tradein_admin(row) -> dict:
    return {
        "id": row["id"],
        "kode": row["kode"],
        "status": row["status"],
        "status_label": STATUS_LABELS[row["status"]],
        "nama_model": row["nama_model_snapshot"],
        "varian": row["varian_snapshot"],
        "kategori": row["kategori_snapshot"],
        "usia_bulan": row["usia_bulan"],
        "kapasitas_gb": row["kapasitas_gb"],
        "harga_pasar_bekas": row["harga_dasar_snapshot"],
        "harga_pasar_baru": row["harga_baru_snapshot"],
        "kondisi_layar": row["kondisi_layar"],
        "kondisi_bodi": row["kondisi_bodi"],
        "kondisi_kamera": row["kondisi_kamera"],
        "battery_health": row["battery_health"],
        "kelengkapan": row["kelengkapan"],
        "estimasi": row["estimasi"],
        "harga_akhir": row["harga_akhir"],
        "alasan_selisih": row["alasan_selisih"],
        "nama_pelanggan": row["nama_pelanggan"],
        "kontak": row["kontak"],
        "jadwal": format_wita(row["jadwal"]),
        "dibuat_pada": format_wita(row["dibuat_pada"]),
    }


def selisih_persen(estimasi: int, harga_akhir: int | None) -> float | None:
    if harga_akhir is None:
        return None
    if estimasi > 0:
        return abs(harga_akhir - estimasi) / estimasi * 100.0
    return 0.0 if harga_akhir == 0 else 100.0


def hitung_metrik_selesai(rows) -> dict:
    """MAE dan MAPE dari pengajuan Selesai (DB-02)."""
    n = len(rows)
    if n == 0:
        return {"n": 0, "mae": None, "mape": None, "selisih_besar": 0, "selisih_besar_persen": None}
    abs_errs = [abs(r["estimasi"] - r["harga_akhir"]) for r in rows]
    pct_errs = [abs(r["estimasi"] - r["harga_akhir"]) / r["harga_akhir"] * 100.0
                for r in rows if r["harga_akhir"]]
    mae = sum(abs_errs) / n
    mape = sum(pct_errs) / len(pct_errs) if pct_errs else None
    besar = sum(1 for r in rows if (selisih_persen(r["estimasi"], r["harga_akhir"]) or 0) > 10.0)
    return {
        "n": n,
        "mae": round(mae, 2),
        "mape": round(mape, 4) if mape is not None else None,
        "selisih_besar": besar,
        "selisih_besar_persen": round(besar / n * 100.0, 2) if n else None,
    }
