"""Halaman publik pelanggan, termasuk login pelanggan (nama, email, nomor telepon)."""
from __future__ import annotations

import re

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from ml.catalog import KATEGORI, SUMBER_DATA, TANGGAL_DATA

from . import db
from .timeutil import iso_wita, min_schedule_local, now_wita
from .validation import EMAIL_RE, PHONE_ALLOWED_RE

bp = Blueprint("public", __name__)


def _safe_next(value: str) -> str:
    value = (value or "").strip()
    if value.startswith("/") and not value.startswith("//") and not value.startswith("/admin"):
        return value
    return url_for("public.akun")


def _current_customer() -> dict | None:
    if not session.get("customer_id"):
        return None
    return {
        "id": session.get("customer_id"),
        "nama": session.get("customer_nama", ""),
        "email": session.get("customer_email", ""),
        "telepon": session.get("customer_telepon", ""),
    }


def _valid_phone(value: str) -> bool:
    if not value or not PHONE_ALLOWED_RE.fullmatch(value):
        return False
    digits = re.sub(r"\D", "", value)
    return 8 <= len(digits) <= 15


@bp.get("/")
def home():
    conn = db.get_db()
    rows = conn.execute(
        "SELECT kategori, COUNT(DISTINCT nama) AS jumlah_model, COUNT(*) AS jumlah_varian, "
        "MIN(harga_dasar) AS min_harga, MAX(harga_dasar) AS max_harga "
        "FROM device_models WHERE aktif = 1 GROUP BY kategori"
    ).fetchall()
    by_kat = {r["kategori"]: r for r in rows}
    kategori_cards = [
        {
            "nama": kat,
            "jumlah": by_kat[kat]["jumlah_model"] if kat in by_kat else 0,
            "jumlah_varian": by_kat[kat]["jumlah_varian"] if kat in by_kat else 0,
            "min_harga": by_kat[kat]["min_harga"] if kat in by_kat else None,
            "max_harga": by_kat[kat]["max_harga"] if kat in by_kat else None,
        }
        for kat in KATEGORI
        if kat in by_kat
    ]
    total_aktif = sum(c["jumlah"] for c in kategori_cards)
    total_varian = conn.execute(
        "SELECT COUNT(*) FROM device_models WHERE aktif = 1"
    ).fetchone()[0]
    return render_template(
        "index.html",
        kategori_cards=kategori_cards,
        total_aktif=total_aktif,
        total_varian=total_varian,
        sumber_data=SUMBER_DATA,
        tanggal_data=TANGGAL_DATA,
    )


@bp.route("/login", methods=["GET", "POST"])
def login():
    """Login / identifikasi pelanggan: nama, email, nomor telepon.

    Data pelanggan disimpan di tabel `customers`. Bila email sudah pernah
    terdaftar, data diperbarui (nama & nomor telepon) dan pelanggan langsung
    masuk kembali tanpa registrasi ulang.
    """
    next_url = request.values.get("next", "")
    if request.method == "GET":
        if _current_customer():
            return redirect(_safe_next(next_url))
        return render_template(
            "login_pelanggan.html", next=next_url, values={}, errors={},
            sumber_data=SUMBER_DATA,
        )

    nama = " ".join((request.form.get("nama") or "").split())
    email = (request.form.get("email") or "").strip().lower()
    telepon = (request.form.get("telepon") or "").strip()
    errors: dict[str, str] = {}
    if not (2 <= len(nama) <= 80):
        errors["nama"] = "Nama wajib diisi (2–80 karakter)."
    if not EMAIL_RE.fullmatch(email or ""):
        errors["email"] = "Masukkan alamat email yang valid, mis. nama@contoh.test."
    if not _valid_phone(telepon):
        errors["telepon"] = "Nomor telepon harus 8–15 digit angka."

    values = {"nama": nama, "email": email, "telepon": telepon}
    if errors:
        return render_template(
            "login_pelanggan.html", next=next_url, values=values, errors=errors,
            sumber_data=SUMBER_DATA,
        ), 400

    conn = db.get_db()
    waktu = iso_wita(now_wita())
    existing = conn.execute("SELECT * FROM customers WHERE email = ?", (email,)).fetchone()
    if existing is not None:
        conn.execute(
            "UPDATE customers SET nama = ?, telepon = ?, terakhir_masuk = ? WHERE id = ?",
            (nama, telepon, waktu, existing["id"]),
        )
        customer_id = existing["id"]
        # Tautkan pengajuan lama yang dibuat dengan kontak email sama sebelum fitur login ada.
        conn.execute(
            "UPDATE tradeins SET customer_id = ? WHERE customer_id IS NULL AND lower(kontak) = ?",
            (customer_id, email),
        )
        flash(f"Selamat datang kembali, {nama}. Data akun dan riwayat pengajuan Anda tersimpan.", "success")
    else:
        cur = conn.execute(
            "INSERT INTO customers (nama, email, telepon, dibuat_pada, terakhir_masuk) "
            "VALUES (?, ?, ?, ?, ?) RETURNING id",
            (nama, email, telepon, waktu, waktu),
        )
        customer_id = cur.fetchone()[0]
        flash(f"Akun pelanggan tersimpan. Selamat datang, {nama}.", "success")

    session.permanent = True
    session["customer_id"] = customer_id
    session["customer_nama"] = nama
    session["customer_email"] = email
    session["customer_telepon"] = telepon
    return redirect(_safe_next(next_url))


@bp.post("/keluar")
def logout_customer():
    for key in ("customer_id", "customer_nama", "customer_email", "customer_telepon"):
        session.pop(key, None)
    flash("Anda telah keluar dari akun pelanggan.", "info")
    return redirect(url_for("public.home"))


@bp.get("/estimasi")
def estimasi():
    customer = _current_customer()
    if customer is None:
        flash("Silakan masuk terlebih dahulu untuk mulai estimasi.", "info")
        return redirect(url_for("public.login", next="/estimasi"))
    return render_template(
        "estimasi.html", min_jadwal=min_schedule_local(), sumber_data=SUMBER_DATA,
        tanggal_data=TANGGAL_DATA, customer=customer,
    )


@bp.get("/akun")
def akun():
    """Halaman akun pelanggan: profil login dan riwayat seluruh pengajuan perangkatnya."""
    customer = _current_customer()
    if customer is None:
        flash("Silakan masuk terlebih dahulu untuk melihat riwayat pengajuan Anda.", "info")
        return redirect(url_for("public.login", next="/akun"))
    conn = db.get_db()
    # Pastikan akun pelanggan ada di database instance ini (Vercel serverless punya
    # /tmp terpisah per instance), lalu pakai id lokal untuk menautkan pengajuan.
    lokal = conn.execute("SELECT id FROM customers WHERE email = ?", (customer["email"],)).fetchone()
    if lokal is None:
        waktu = iso_wita(now_wita())
        cur = conn.execute(
            "INSERT INTO customers (nama, email, telepon, dibuat_pada, terakhir_masuk) "
            "VALUES (?, ?, ?, ?, ?) RETURNING id",
            (customer["nama"], customer["email"], customer["telepon"], waktu, waktu),
        )
        local_id = cur.fetchone()[0]
    else:
        local_id = lokal["id"]
    if session.get("customer_id") != local_id:
        session["customer_id"] = local_id
    # Tautkan pengajuan lama dengan kontak email sama agar ikut tampil dalam riwayat.
    conn.execute(
        "UPDATE tradeins SET customer_id = ? WHERE customer_id IS NULL AND lower(kontak) = ?",
        (local_id, customer["email"]),
    )
    rows = conn.execute(
        "SELECT * FROM tradeins WHERE customer_id = ? OR lower(kontak) = ? "
        "ORDER BY dibuat_pada DESC, id DESC",
        (local_id, customer["email"]),
    ).fetchall()
    return render_template(
        "akun.html", customer=customer, rows=rows,
        sumber_data=SUMBER_DATA, tanggal_data=TANGGAL_DATA,
    )


@bp.get("/lacak")
def lacak():
    return render_template(
        "lacak.html", sumber_data=SUMBER_DATA, tanggal_data=TANGGAL_DATA,
        customer=_current_customer(),
    )
