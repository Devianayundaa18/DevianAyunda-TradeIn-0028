"""Halaman admin: login, daftar/detail pengajuan, kelola perangkat, dashboard, evaluasi."""
from __future__ import annotations

import hmac
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from ml.catalog import KATEGORI

from . import db
from .estimator import FEATURE_LABELS, ModelUnavailable
from .services import (
    TransitionError,
    change_status,
    hitung_metrik_selesai,
    nama_aktor,
    selisih_persen,
)
from .timeutil import WITA, iso_wita, now_wita
from .validation import parse_final_price, parse_model_form

bp = Blueprint("admin", __name__, url_prefix="/admin")
SESSION_IDLE_HOURS = 8


# --------------------------------------------------------------------------
# Sesi & CSRF
# --------------------------------------------------------------------------
def _csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def _check_csrf() -> None:
    sent = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not expected or not sent or not hmac.compare_digest(sent, expected):
        abort(400)


def _session_valid() -> bool:
    if not session.get("admin_id"):
        return False
    try:
        last = datetime.fromisoformat(session.get("last_activity", ""))
        if last.tzinfo is None:
            last = last.replace(tzinfo=WITA)
    except (TypeError, ValueError):
        return False
    return (now_wita() - last.astimezone(WITA)) <= timedelta(hours=SESSION_IDLE_HOURS)


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not _session_valid():
            if session.get("admin_id"):
                session.clear()
                flash("Sesi Anda telah berakhir. Silakan masuk kembali.", "error")
            else:
                flash("Silakan masuk terlebih dahulu untuk mengakses halaman admin.", "info")
            target = request.path if request.method != "GET" else request.full_path.rstrip("?")
            return redirect(url_for("admin.login", next=target))
        session["last_activity"] = iso_wita(now_wita())
        return view(*args, **kwargs)

    return wrapped


@bp.errorhandler(400)
def bad_request(_err):
    return render_template(
        "error.html", kode=400, judul="Permintaan tidak valid",
        pesan="Sesi formulir tidak valid atau permintaan tidak dapat diproses. Muat ulang halaman lalu coba lagi.",
    ), 400


# --------------------------------------------------------------------------
# Login / Logout (AK-01, AK-02)
# --------------------------------------------------------------------------
@bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.values.get("next", "")
    if request.method == "GET":
        if _session_valid():
            return redirect(url_for("admin.list_tradeins"))
        return render_template("admin/login.html", next=next_url, email="")

    _check_csrf()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    limiter = current_app.extensions["login_limiter"]
    key = f"login:{request.remote_addr or 'unknown'}"
    if limiter.is_limited(key):
        flash("Terlalu banyak percobaan masuk. Silakan coba lagi beberapa menit lagi.", "error")
        return render_template("admin/login.html", next=next_url, email=email), 429

    admin = db.get_db().execute(
        "SELECT * FROM admins WHERE lower(email) = ?", (email,)
    ).fetchone()
    if admin is None or not check_password_hash(admin["password_hash"], password):
        limiter.fail(key)
        flash("Email atau password salah.", "error")
        return render_template("admin/login.html", next=next_url, email=email), 401

    limiter.reset(key)
    session.clear()
    session.permanent = True
    session["admin_id"] = admin["id"]
    session["admin_nama"] = admin["nama"]
    session["last_activity"] = iso_wita(now_wita())
    session["csrf_token"] = secrets.token_urlsafe(32)
    flash(f"Selamat datang, {admin['nama']}.")
    if next_url.startswith("/admin") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect(url_for("admin.list_tradeins"))


@bp.post("/logout")
def logout():
    _check_csrf()
    session.clear()
    flash("Anda telah keluar dari halaman admin.", "info")
    return redirect(url_for("admin.login"))


# --------------------------------------------------------------------------
# Daftar pengajuan (AD-01)
# --------------------------------------------------------------------------
@bp.get("")
@bp.get("/pengajuan")
@admin_required
def list_tradeins():
    conn = db.get_db()
    status = (request.args.get("status") or "").strip().lower()
    q = (request.args.get("q") or "").strip()
    where, params = [], []
    if status in db.STATUSES:
        where.append("status = ?")
        params.append(status)
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(kode LIKE ? ESCAPE '\\' OR nama_pelanggan LIKE ? ESCAPE '\\')")
        params.extend([like, like])
    sql = "SELECT * FROM tradeins"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY dibuat_pada DESC, id DESC"
    rows = conn.execute(sql, params).fetchall()

    counts = {s: 0 for s in db.STATUSES}
    for r in conn.execute("SELECT status, COUNT(*) AS c FROM tradeins GROUP BY status"):
        counts[r["status"]] = r["c"]
    total = sum(counts.values())
    return render_template(
        "admin/list.html", rows=rows, counts=counts, total=total, status=status, q=q
    )


# --------------------------------------------------------------------------
# Detail pengajuan, harga akhir, perubahan status (AD-02 .. AD-04)
# --------------------------------------------------------------------------
def _get_tradein_or_404(kode: str):
    row = db.get_tradein_by_code(db.get_db(), kode)
    if row is None:
        abort(404)
    return row


@bp.get("/pengajuan/<kode>")
@admin_required
def detail_tradein(kode: str):
    conn = db.get_db()
    row = _get_tradein_or_404(kode)
    logs = db.get_logs(conn, row["id"])
    selisih = selisih_persen(row["estimasi"], row["harga_akhir"])
    return render_template(
        "admin/detail.html",
        row=row,
        logs=logs,
        allowed=db.ADMIN_TRANSITIONS[row["status"]],
        selisih=selisih,
    )


@bp.post("/pengajuan/<kode>/harga")
@admin_required
def save_price(kode: str):
    _check_csrf()
    conn = db.get_db()
    row = _get_tradein_or_404(kode)
    if row["status"] != "diperiksa":
        flash("Harga akhir hanya dapat diisi saat status Diperiksa.", "error")
        return redirect(url_for("admin.detail_tradein", kode=row["kode"]))

    clean, errors = parse_final_price(request.form, row["estimasi"])
    if errors:
        msg = errors.get("harga_akhir") or errors.get("alasan_selisih") or "Periksa kembali isian harga akhir."
        flash(msg, "error")
        return redirect(url_for("admin.detail_tradein", kode=row["kode"]))

    conn.execute(
        "UPDATE tradeins SET harga_akhir = ?, alasan_selisih = ? WHERE id = ?",
        (clean["harga_akhir"], clean["alasan_selisih"], row["id"]),
    )
    flash("Harga akhir berhasil disimpan.", "success")
    return redirect(url_for("admin.detail_tradein", kode=row["kode"]))


@bp.post("/pengajuan/<kode>/status")
@admin_required
def change_tradein_status(kode: str):
    _check_csrf()
    conn = db.get_db()
    row = _get_tradein_or_404(kode)
    target = (request.form.get("ke") or "").strip().lower()
    detail_url = url_for("admin.detail_tradein", kode=row["kode"])

    if target not in db.STATUSES:
        flash("Status tidak dikenal.", "error")
        return redirect(detail_url)
    if target not in db.ADMIN_TRANSITIONS.get(row["status"], []):
        flash(f"Status ini tidak dapat diubah ke {db.STATUS_LABELS.get(target, target)}.", "error")
        return redirect(detail_url)

    catatan = (request.form.get("catatan") or "").strip()[:500] or None

    if target == "disetujui":
        clean, errors = parse_final_price(request.form, row["estimasi"])
        if errors:
            msg = errors.get("harga_akhir") or errors.get("alasan_selisih") or "Periksa kembali isian harga akhir."
            flash(msg, "error")
            return redirect(detail_url)
        conn.execute(
            "UPDATE tradeins SET harga_akhir = ?, alasan_selisih = ? WHERE id = ?",
            (clean["harga_akhir"], clean["alasan_selisih"], row["id"]),
        )
        catatan = catatan or "Harga akhir diterima pelanggan."

    elif target == "ditolak":
        alasan = (request.form.get("alasan_selisih") or "").strip()
        if not alasan:
            flash("Tulis alasan penolakan.", "error")
            return redirect(detail_url)
        harga_raw = (request.form.get("harga_akhir") or "").strip()
        if harga_raw:
            clean, errors = parse_final_price(
                {"harga_akhir": harga_raw, "alasan_selisih": alasan}, row["estimasi"]
            )
            if errors:
                msg = errors.get("harga_akhir") or errors.get("alasan_selisih")
                flash(msg, "error")
                return redirect(detail_url)
            conn.execute(
                "UPDATE tradeins SET harga_akhir = ?, alasan_selisih = ? WHERE id = ?",
                (clean["harga_akhir"], alasan, row["id"]),
            )
        else:
            conn.execute(
                "UPDATE tradeins SET alasan_selisih = ? WHERE id = ?", (alasan, row["id"])
            )
        catatan = alasan[:500]

    elif target == "diperiksa":
        catatan = catatan or "Perangkat mulai diperiksa."
    elif target == "selesai":
        catatan = catatan or "Serah terima perangkat dan harga akhir tercatat."
    elif target == "dibatalkan":
        catatan = catatan or "Dibatalkan oleh admin toko."

    try:
        change_status(conn, row, target, nama_aktor(session.get("admin_nama", "Admin")),
                      catatan, now=now_wita(), actor="admin")
    except TransitionError as exc:
        flash(exc.message, "error")
        return redirect(detail_url)

    flash(f"Status pengajuan diubah menjadi {db.STATUS_LABELS[target]}.", "success")
    return redirect(detail_url)


# --------------------------------------------------------------------------
# Kelola model perangkat (PM-01, PM-02)
# --------------------------------------------------------------------------
@bp.get("/perangkat")
@admin_required
def devices():
    conn = db.get_db()
    rows = conn.execute(
        "SELECT * FROM device_models ORDER BY kategori, harga_dasar DESC, id"
    ).fetchall()
    # Kelompokkan per keluarga model agar halaman tetap ringkas (103 varian).
    families: dict[tuple[str, str], dict] = {}
    for r in rows:
        key = (r["kategori"], r["nama"])
        fam = families.setdefault(
            key,
            {
                "nama": r["nama"],
                "kategori": r["kategori"],
                "variants": [],
                "jumlah_aktif": 0,
            },
        )
        fam["variants"].append(r)
        if r["aktif"]:
            fam["jumlah_aktif"] += 1
    for fam in families.values():
        fam["variants"].sort(key=lambda x: (x["kapasitas_gb"], x["id"]))
    kategori_order = {k: i for i, k in enumerate(KATEGORI)}
    family_list = sorted(
        families.values(),
        key=lambda f: (kategori_order.get(f["kategori"], 9), -max(v["id"] for v in f["variants"])),
    )
    return render_template(
        "admin/devices.html",
        families=family_list,
        kategori_list=KATEGORI,
        jumlah_varian=len(rows),
        jumlah_aktif=sum(1 for r in rows if r["aktif"]),
        jumlah_nonaktif=sum(1 for r in rows if not r["aktif"]),
        jumlah_keluarga=len(family_list),
    )


def _duplicate_model_name(conn, nama: str, varian: str, exclude_id: int | None = None) -> bool:
    sql = "SELECT id FROM device_models WHERE lower(nama) = lower(?) AND lower(varian) = lower(?)"
    params: list = [nama, varian]
    if exclude_id is not None:
        sql += " AND id != ?"
        params.append(exclude_id)
    return conn.execute(sql, params).fetchone() is not None


@bp.post("/perangkat/tambah")
@admin_required
def add_device():
    _check_csrf()
    conn = db.get_db()
    clean, errors = parse_model_form(request.form)
    if not errors and _duplicate_model_name(conn, clean["nama"], clean["varian"]):
        flash("Model dengan varian tersebut sudah ada. Gunakan nama/varian lain.", "error")
        return redirect(url_for("admin.devices"))
    if errors:
        flash(next(iter(errors.values())), "error")
        return redirect(url_for("admin.devices"))
    conn.execute(
        "INSERT INTO device_models (nama, kategori, varian, kapasitas_gb, harga_dasar, harga_baru, aktif) "
        "VALUES (?, ?, ?, ?, ?, ?, 1)",
        (clean["nama"], clean["kategori"], clean["varian"], clean["kapasitas_gb"],
         clean["harga_dasar"], clean["harga_baru"]),
    )
    flash(f"Varian {clean['nama']} · {clean['varian']} berhasil ditambahkan.", "success")
    return redirect(url_for("admin.devices"))


@bp.post("/perangkat/<int:model_id>/ubah")
@admin_required
def edit_device(model_id: int):
    _check_csrf()
    conn = db.get_db()
    row = conn.execute("SELECT * FROM device_models WHERE id = ?", (model_id,)).fetchone()
    if row is None:
        abort(404)
    clean, errors = parse_model_form(request.form)
    if not errors and _duplicate_model_name(conn, clean["nama"], clean["varian"], exclude_id=model_id):
        flash("Model dengan varian tersebut sudah ada. Gunakan nama/varian lain.", "error")
        return redirect(url_for("admin.devices"))
    if errors:
        flash(next(iter(errors.values())), "error")
        return redirect(url_for("admin.devices"))
    conn.execute(
        "UPDATE device_models SET nama = ?, kategori = ?, varian = ?, kapasitas_gb = ?, "
        "harga_dasar = ?, harga_baru = ? WHERE id = ?",
        (clean["nama"], clean["kategori"], clean["varian"], clean["kapasitas_gb"],
         clean["harga_dasar"], clean["harga_baru"], model_id),
    )
    flash(f"Varian {clean['nama']} · {clean['varian']} berhasil diperbarui.", "success")
    return redirect(url_for("admin.devices"))


@bp.post("/perangkat/<int:model_id>/toggle")
@admin_required
def toggle_device(model_id: int):
    _check_csrf()
    conn = db.get_db()
    row = conn.execute("SELECT * FROM device_models WHERE id = ?", (model_id,)).fetchone()
    if row is None:
        abort(404)
    baru = 0 if row["aktif"] else 1
    conn.execute("UPDATE device_models SET aktif = ? WHERE id = ?", (baru, model_id))
    status = "diaktifkan" if baru else "dinonaktifkan"
    flash(f"Varian {row['nama']} · {row['varian']} {status}.", "success")
    return redirect(url_for("admin.devices"))


# --------------------------------------------------------------------------
# Dashboard (DB-01, DB-02) dan evaluasi model (DB-03, ES-07)
# --------------------------------------------------------------------------
@bp.get("/dashboard")
@admin_required
def dashboard():
    conn = db.get_db()
    counts = {s: 0 for s in db.STATUSES}
    for r in conn.execute("SELECT status, COUNT(*) AS c FROM tradeins GROUP BY status"):
        counts[r["status"]] = r["c"]
    per_kat = {k: 0 for k in KATEGORI}
    for r in conn.execute(
        "SELECT kategori_snapshot AS kategori, COUNT(*) AS c FROM tradeins GROUP BY kategori_snapshot"
    ):
        per_kat[r["kategori"]] = per_kat.get(r["kategori"], 0) + r["c"]
    selesai_rows = conn.execute(
        "SELECT kode, nama_model_snapshot, varian_snapshot, kategori_snapshot, estimasi, harga_akhir, dibuat_pada "
        "FROM tradeins WHERE status = 'selesai' AND harga_akhir IS NOT NULL ORDER BY dibuat_pada DESC, id DESC"
    ).fetchall()
    metrik = hitung_metrik_selesai(selesai_rows)
    selesai_detail = [
        {
            "kode": r["kode"],
            "nama_model": r["nama_model_snapshot"],
            "varian": r["varian_snapshot"],
            "estimasi": r["estimasi"],
            "harga_akhir": r["harga_akhir"],
            "selisih": r["harga_akhir"] - r["estimasi"],
            "persen": selisih_persen(r["estimasi"], r["harga_akhir"]),
        }
        for r in selesai_rows
    ]
    total = sum(counts.values())
    max_status = max([1] + list(counts.values()))
    max_kat = max([1] + list(per_kat.values()))
    model_aktif = conn.execute("SELECT COUNT(*) FROM device_models WHERE aktif = 1").fetchone()[0]
    return render_template(
        "admin/dashboard.html",
        counts=counts, total=total, per_kat=per_kat, metrik=metrik,
        selesai_detail=selesai_detail, max_status=max_status, max_kat=max_kat,
        model_aktif=model_aktif,
    )


@bp.get("/evaluasi")
@admin_required
def evaluation():
    doc, error = None, None
    try:
        doc = current_app.extensions["model_store"].load()
    except ModelUnavailable as exc:
        error = f"model.json tidak terbaca: {exc}. Pelatihan ulang diperlukan."
    fitur_rows = []
    if doc:
        fitur_rows = [
            {
                "nama": name,
                "label": FEATURE_LABELS.get(name, name),
                "koefisien": doc["koefisien"].get(name),
            }
            for name in doc.get("fitur", [])
        ]
    return render_template(
        "admin/evaluation.html", doc=doc, error=error, fitur_rows=fitur_rows
    )
