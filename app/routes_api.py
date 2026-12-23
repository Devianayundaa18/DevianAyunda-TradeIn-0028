"""API JSON publik: model, estimasi, pengajuan, pelacakan, pembatalan."""
from __future__ import annotations

import sqlite3

from flask import Blueprint, current_app, jsonify, request, session

from ml.catalog import KATEGORI, SUMBER_DATA, TANGGAL_DATA

from . import db
from .estimator import ModelUnavailable, estimate
from .services import (
    TransitionError,
    change_status,
    create_tradein,
    serialize_tradein_public,
)
from .timeutil import now_wita
from .validation import (
    normalize_code,
    normalize_contact,
    validate_condition,
    validate_submission,
)

bp = Blueprint("api", __name__, url_prefix="/api")

GENERIC_TRACK_ERROR = "Kode atau kontak tidak cocok. Periksa kembali isian Anda."
MODEL_DOWN_MESSAGE = "Estimator sedang mengalami gangguan. Silakan coba lagi beberapa saat lagi."
RATE_LIMIT_MESSAGE = "Terlalu banyak percobaan. Silakan coba lagi beberapa menit lagi."


def _payload() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _error(code: str, message: str, status: int, fields: dict | None = None):
    body = {"error": {"code": code, "message": message}}
    if fields:
        body["error"]["fields"] = fields
    return jsonify(body), status


def _client_key(prefix: str) -> str:
    return f"{prefix}:{request.remote_addr or 'unknown'}"


# --------------------------------------------------------------------------
# Model perangkat aktif
# --------------------------------------------------------------------------
@bp.get("/models")
def list_models():
    """Daftar model aktif dikelompokkan per kategori & keluarga model.

    Setiap keluarga model berisi `variants` (satu baris device_models per
    varian/kapasitas) dengan harga pasar bekas (`harga_dasar`) dan harga pasar
    baru (`harga_baru`, null bila belum tersedia).
    """
    conn = db.get_db()
    rows = conn.execute(
        "SELECT id, nama, kategori, varian, kapasitas_gb, harga_dasar, harga_baru "
        "FROM device_models WHERE aktif = 1 ORDER BY id DESC"
    ).fetchall()
    kategori = []
    total_keluarga = 0
    for kat in KATEGORI:
        fams: dict[str, dict] = {}
        for r in rows:
            if r["kategori"] != kat:
                continue
            fam = fams.setdefault(
                r["nama"], {"nama": r["nama"], "kategori": kat, "variants": []}
            )
            fam["variants"].append(
                {
                    "id": r["id"],
                    "varian": r["varian"],
                    "kapasitas_gb": r["kapasitas_gb"],
                    "harga_dasar": r["harga_dasar"],
                    "harga_baru": r["harga_baru"],
                }
            )
        models = []
        for fam in fams.values():
            fam["variants"].sort(key=lambda v: (v["kapasitas_gb"], v["id"]))
            fam["harga_bekas_min"] = min(v["harga_dasar"] for v in fam["variants"])
            baru = [v["harga_baru"] for v in fam["variants"] if v["harga_baru"] is not None]
            fam["harga_baru_min"] = min(baru) if baru else None
            fam["jumlah_varian"] = len(fam["variants"])
            models.append(fam)
        if models:
            total_keluarga += len(models)
            kategori.append({"nama": kat, "models": models})
    return jsonify(
        {
            "kategori": kategori,
            "jumlah_model_aktif": total_keluarga,
            "jumlah_varian_aktif": len(rows),
            "sumber_harga": SUMBER_DATA,
            "tanggal_data": TANGGAL_DATA,
        }
    )


# --------------------------------------------------------------------------
# Estimasi harga (ES-01 .. ES-05, BR-01 .. BR-03)
# --------------------------------------------------------------------------
@bp.post("/estimate")
def post_estimate():
    data = _payload()
    conn = db.get_db()
    model_id = data.get("model_id")
    model_row = None
    if isinstance(model_id, int) and not isinstance(model_id, bool):
        model_row = conn.execute("SELECT * FROM device_models WHERE id = ?", (model_id,)).fetchone()
    elif isinstance(model_id, str) and model_id.strip().isdigit():
        model_row = conn.execute(
            "SELECT * FROM device_models WHERE id = ?", (int(model_id.strip()),)
        ).fetchone()

    clean, errors, special = validate_condition(data, model_row)
    if errors:
        if special == "MODEL_TIDAK_AKTIF":
            return _error("MODEL_TIDAK_AKTIF",
                          "Model yang dipilih sudah tidak tersedia. Silakan pilih model lain yang aktif.",
                          409, errors)
        return _error("VALIDASI", "Periksa kembali isian Anda.", 400, errors)

    try:
        doc = current_app.extensions["model_store"].load()
    except ModelUnavailable:
        return _error("MODEL_TIDAK_TERSEDIA", MODEL_DOWN_MESSAGE, 503)

    result = estimate(clean, model_row["harga_dasar"], model_row["kategori"], doc)
    result["model"] = {
        "id": model_row["id"],
        "nama": model_row["nama"],
        "varian": model_row["varian"],
        "kategori": model_row["kategori"],
        "harga_dasar": model_row["harga_dasar"],
        "harga_baru": model_row["harga_baru"],
    }
    result["input"] = clean
    return jsonify(result)


# --------------------------------------------------------------------------
# Ajukan trade-in (PG-01 .. PG-04, BR-04, BR-05)
# --------------------------------------------------------------------------
@bp.post("/tradeins")
def post_tradein():
    data = _payload()
    conn = db.get_db()
    model_id = data.get("model_id")
    model_row = None
    if isinstance(model_id, int) and not isinstance(model_id, bool):
        model_row = conn.execute("SELECT * FROM device_models WHERE id = ?", (model_id,)).fetchone()
    elif isinstance(model_id, str) and model_id.strip().isdigit():
        model_row = conn.execute(
            "SELECT * FROM device_models WHERE id = ?", (int(model_id.strip()),)
        ).fetchone()

    clean, errors, special = validate_condition(data, model_row)
    clean_sub, sub_errors = validate_submission(data)
    all_errors = {**errors, **sub_errors}
    if all_errors:
        if special == "MODEL_TIDAK_AKTIF":
            return _error("MODEL_TIDAK_AKTIF",
                          "Model yang dipilih sudah tidak tersedia. Silakan pilih model lain yang aktif.",
                          409, all_errors)
        return _error("VALIDASI", "Periksa kembali isian Anda.", 400, all_errors)

    try:
        doc = current_app.extensions["model_store"].load()
    except ModelUnavailable:
        return _error("MODEL_TIDAK_TERSEDIA",
                      "Estimasi tidak dapat dihitung saat ini. Silakan coba lagi beberapa saat lagi.", 503)

    estimasi = estimate(clean, model_row["harga_dasar"], model_row["kategori"], doc)["estimasi"]

    # Pastikan akun pelanggan ada di database instance ini. Di Vercel serverless,
    # setiap instance punya /tmp sendiri sehingga customer_id dari cookie sesi bisa
    # belum ada di database lokal (cold start) dan menyebabkan pelanggaran foreign key.
    customer_id = None
    customer_email = (session.get("customer_email") or "").strip().lower()
    if customer_email and (session.get("customer_id") or session.get("customer_nama")):
        lokal = conn.execute("SELECT id FROM customers WHERE email = ?", (customer_email,)).fetchone()
        if lokal is not None:
            customer_id = lokal["id"]
        else:
            waktu = now_wita()
            cur = conn.execute(
                "INSERT INTO customers (nama, email, telepon, dibuat_pada, terakhir_masuk) "
                "VALUES (?, ?, ?, ?, ?) RETURNING id",
                (session.get("customer_nama") or "Pelanggan", customer_email,
                 session.get("customer_telepon") or "", waktu.isoformat(timespec="seconds"),
                 waktu.isoformat(timespec="seconds")),
            )
            customer_id = cur.fetchone()[0]
        if session.get("customer_id") != customer_id:
            session["customer_id"] = customer_id

    try:
        row, created = create_tradein(
            conn,
            model_row=model_row,
            kondisi=clean,
            sub=clean_sub,
            estimasi=estimasi,
            idempotency_key=clean_sub["idempotency_key"],
            now=now_wita(),
            oleh="pelanggan",
            customer_id=customer_id,
        )
    except sqlite3.IntegrityError:
        # Fallback terakhir: jangan gagalkan pengajuan hanya karena tautan akun.
        row, created = create_tradein(
            conn,
            model_row=model_row,
            kondisi=clean,
            sub=clean_sub,
            estimasi=estimasi,
            idempotency_key=clean_sub["idempotency_key"],
            now=now_wita(),
            oleh="pelanggan",
            customer_id=None,
        )
    body = serialize_tradein_public(row, db.get_logs(conn, row["id"]))
    body["pesan"] = "Pengajuan diterima. Simpan kode Anda untuk melacak status."
    body["baru"] = created
    return jsonify(body), (201 if created else 200)


# --------------------------------------------------------------------------
# Pelacakan (LC-01 .. LC-03, BR-11, SEC-04)
# --------------------------------------------------------------------------
def _check_tracking_access(data: dict):
    """Kembalikan (row, error_response). Menerapkan rate limit & pesan umum."""
    limiter = current_app.extensions["limiter"]
    key = _client_key("track")
    if limiter.is_limited(key):
        resp, status = _error("TERLALU_BANYAK_PERCOBAAN", RATE_LIMIT_MESSAGE, 429)
        resp.headers["Retry-After"] = str(limiter.retry_after(key))
        return None, (resp, status)

    kode = normalize_code(data.get("kode") if isinstance(data.get("kode"), str) else "")
    kontak = data.get("kontak") if isinstance(data.get("kontak"), str) else ""
    conn = db.get_db()
    row = db.get_tradein_by_code(conn, kode) if kode else None
    if row is None or not kontak.strip() or normalize_contact(row["kontak"]) != normalize_contact(kontak):
        limiter.fail(key)
        return None, _error("TIDAK_COCOK", GENERIC_TRACK_ERROR, 404)
    limiter.reset(key)
    return row, None


@bp.post("/track")
def post_track():
    row, err = _check_tracking_access(_payload())
    if err:
        return err
    conn = db.get_db()
    return jsonify(serialize_tradein_public(row, db.get_logs(conn, row["id"])))


@bp.post("/tradeins/<kode>/cancel")
def cancel_tradein(kode: str):
    data = _payload()
    data["kode"] = kode
    row, err = _check_tracking_access(data)
    if err:
        return err
    conn = db.get_db()
    if row["status"] != db.CUSTOMER_CANCEL_FROM:
        return _error("TIDAK_DAPAT_DIBATALKAN",
                      "Pengajuan hanya dapat dibatalkan selama statusnya masih Diajukan.", 409)
    try:
        row = change_status(conn, row, "dibatalkan", "pelanggan",
                            "Dibatalkan oleh pelanggan.", now=now_wita(), actor="pelanggan")
    except TransitionError as exc:
        return _error(exc.code, exc.message, 409)
    body = serialize_tradein_public(row, db.get_logs(conn, row["id"]))
    body["pesan"] = "Pengajuan berhasil dibatalkan."
    return jsonify(body)
