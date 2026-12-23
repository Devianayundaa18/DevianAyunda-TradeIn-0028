"""Uji integrasi backend PostgreSQL (Neon) end-to-end.

Dijalankan hanya bila paket `pgserver` tersedia (server PostgreSQL lokal untuk pengujian);
di lingkungan tanpa pgserver tes ini di-skip. Backend SQLite tetap diuji di test_acceptance.py.
"""
from __future__ import annotations

import re
import uuid
from datetime import timedelta

import pytest

from conftest import ROOT, csrf_from, login_customer

pgserver = pytest.importorskip("pgserver")

from app import create_app  # noqa: E402
from app import db as dbmod  # noqa: E402
from app.timeutil import now_wita  # noqa: E402


@pytest.fixture(scope="module")
def pg_uri(tmp_path_factory):
    import tempfile

    tmp = tempfile.mkdtemp(prefix="pgserver-")
    server = pgserver.get_server(tmp)
    try:
        yield server.get_uri()
    finally:
        try:
            server.cleanup()
        except Exception:
            pass


def _make_pg_app(pg_uri):
    return create_app(
        {
            "TESTING": True,
            "DATABASE_URL": pg_uri,
            "MODEL_PATH": str(ROOT / "ml" / "model.json"),
            "SEED_DEMO": True,
            "SEED_CATALOG": True,
            "SECRET_KEY": "pg-integration-secret",
        }
    )


def test_backend_postgres_terdeteksi(pg_uri):
    app = _make_pg_app(pg_uri)
    assert app.config["IS_POSTGRES"] is True
    conn = dbmod.connect_pg(pg_uri)
    try:
        assert conn.execute("SELECT COUNT(*) FROM device_models").fetchone()[0] == 103
        assert conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM tradeins").fetchone()[0] == 16
    finally:
        conn.close()


def test_alur_lengkap_di_postgres(pg_uri):
    app = _make_pg_app(pg_uri)
    c = app.test_client()
    assert c.get("/").status_code == 200
    models = c.get("/api/models").get_json()
    assert models["jumlah_model_aktif"] == 46 and models["jumlah_varian_aktif"] == 100

    # Login pelanggan + estimasi
    email = f"neon.{uuid.uuid4().hex[:6]}@contoh.test"
    login_customer(c, nama="Uji Neon", email=email, telepon="081234567890")
    assert c.get("/estimasi").status_code == 200
    # payload berbasis iPhone 15 128 GB
    payload = {
        "model_id": next(
            v["id"] for k in models["kategori"] if k["nama"] == "iPhone"
            for m in k["models"] if m["nama"] == "iPhone 15"
            for v in m["variants"] if v["varian"] == "128 GB"
        ),
        "usia_bulan": 18,
        "kapasitas_gb": 128,
        "kondisi_layar": 0,
        "kondisi_bodi": 1,
        "kondisi_kamera": 1,
        "battery_health": 88,
        "kelengkapan": 3,
        "nama_pelanggan": "Uji Neon",
        "kontak": email,
        "jadwal": (now_wita() + timedelta(days=2)).strftime("%Y-%m-%dT10:00"),
        "idempotency_key": "pg-" + uuid.uuid4().hex,
    }
    r = c.post("/api/estimate", json=payload)
    assert r.status_code == 200 and r.get_json()["estimasi"] > 0

    # Pengajuan + idempotensi + pelacakan + riwayat akun
    r = c.post("/api/tradeins", json=payload)
    assert r.status_code == 201, r.get_data(as_text=True)
    kode = r.get_json()["kode"]
    assert re.fullmatch(r"TI-\d{4}-[A-Z0-9]{4}", kode)
    assert c.post("/api/tradeins", json=payload).status_code == 200
    tr = c.post("/api/track", json={"kode": kode, "kontak": payload["kontak"]})
    assert tr.status_code == 200 and tr.get_json()["status"] == "diajukan"
    akun = c.get("/akun").get_data(as_text=True)
    assert kode in akun

    # Admin melihat pengajuan pelanggan lalu memprosesnya
    html = c.get("/admin/login").get_data(as_text=True)
    r = c.post("/admin/login", data={"csrf_token": csrf_from(html), "email": "admin@demo.test", "password": "AdminDemo#2026"})
    assert r.status_code == 302
    listing = c.get("/admin/pengajuan").get_data(as_text=True)
    assert kode in listing
    assert c.get(f"/admin/pengajuan/{kode}").status_code == 200
    detail = c.get(f"/admin/pengajuan/{kode}").get_data(as_text=True)
    token = csrf_from(detail)
    assert c.post(f"/admin/pengajuan/{kode}/status", data={"csrf_token": token, "ke": "diperiksa"}).status_code == 302
    estimasi = int(re.search(r"Estimasi model AI.*?Rp ([\d\.]+)", detail, re.S).group(1).replace(".", ""))
    r = c.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "disetujui", "harga_akhir": str(estimasi), "alasan_selisih": ""},
    )
    assert r.status_code == 302
    assert c.post(f"/admin/pengajuan/{kode}/status", data={"csrf_token": token, "ke": "selesai"}).status_code == 302
    row = dbmod.connect_pg(app.config["DATABASE_URL"])
    try:
        assert row.execute("SELECT status FROM tradeins WHERE kode = ?", (kode,)).fetchone()["status"] == "selesai"
    finally:
        row.close()

    # Halaman admin lain tetap berjalan di PostgreSQL
    for path in ["/admin/dashboard", "/admin/perangkat", "/admin/evaluasi"]:
        assert c.get(path).status_code == 200, path
    assert c.post(
        "/admin/perangkat/tambah",
        data={"csrf_token": token, "nama": "iPhone Uji Neon", "varian": "256 GB", "kategori": "iPhone",
              "kapasitas_gb": "256", "harga_dasar": "15000000"},
    ).status_code == 302
