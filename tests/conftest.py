from __future__ import annotations

import re
import sys
import uuid
from datetime import timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app import db as dbmod  # noqa: E402
from app.timeutil import now_wita  # noqa: E402

ADMIN_EMAIL = "admin@demo.test"
ADMIN_PASSWORD = "AdminDemo#2026"


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "DATABASE": str(tmp_path / "test.sqlite"),
            "MODEL_PATH": str(ROOT / "ml" / "model.json"),
            "SEED_DEMO": False,
            "SEED_CATALOG": True,
            "SECRET_KEY": "test-secret-key",
        }
    )
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


def csrf_from(html: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert m, "token CSRF tidak ditemukan di halaman"
    return m.group(1)


def login_admin(client) -> None:
    html = client.get("/admin/login").get_data(as_text=True)
    r = client.post(
        "/admin/login",
        data={"csrf_token": csrf_from(html), "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert r.status_code == 302, "login admin harus mengalihkan ke halaman admin"


def admin_token(client, path: str = "/admin/pengajuan") -> str:
    html = client.get(path).get_data(as_text=True)
    return csrf_from(html)


def model_id(app, nama: str, varian: str | None = None) -> int:
    """Id varian (baris device_models) untuk keluarga model `nama` (default varian aktif pertama)."""
    conn = dbmod.connect(app.config["DATABASE"])
    try:
        if varian is not None:
            row = conn.execute(
                "SELECT id FROM device_models WHERE nama = ? AND varian = ?", (nama, varian)
            ).fetchone()
            assert row is not None, f"varian {nama} · {varian} tidak ada"
            return row["id"]
        row = conn.execute(
            "SELECT id FROM device_models WHERE nama = ? AND aktif = 1 ORDER BY id LIMIT 1", (nama,)
        ).fetchone()
        assert row is not None, f"model {nama} tidak ada"
        return row["id"]
    finally:
        conn.close()


def login_customer(client, nama: str = "Pelanggan Uji", email: str = "pelanggan.uji@contoh.test",
                   telepon: str = "081234567890") -> None:
    """Login pelanggan (nama, email, nomor telepon) lalu berakhir di /estimasi."""
    r = client.post("/login", data={"nama": nama, "email": email, "telepon": telepon, "next": "/estimasi"})
    assert r.status_code == 302, "login pelanggan harus mengalihkan"
    assert "/estimasi" in r.headers["Location"]


def future_schedule(days: int = 1) -> str:
    return (now_wita() + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M")


def condition_payload(app, **overrides) -> dict:
    payload = {
        "model_id": model_id(app, "iPhone 13"),
        "usia_bulan": 24,
        "kapasitas_gb": 128,
        "kondisi_layar": 0,
        "kondisi_bodi": 1,
        "kondisi_kamera": 0,  # khusus iPhone; 0 = Mulus
        "battery_health": 86,
        "kelengkapan": 3,  # 3 = Lengkap (kotak dan charger)
    }
    payload.update(overrides)
    return payload


def submission_payload(app, **overrides) -> dict:
    payload = condition_payload(app)
    payload.update(
        {
            "nama_pelanggan": "Pelanggan Uji",
            "kontak": "pelanggan.uji@contoh.test",
            "jadwal": future_schedule(1),
            "idempotency_key": "uji-" + uuid.uuid4().hex,
        }
    )
    payload.update(overrides)
    return payload


def create_submission(client, app, **overrides):
    r = client.post("/api/tradeins", json=submission_payload(app, **overrides))
    assert r.status_code in (200, 201), r.get_data(as_text=True)
    return r.get_json()


def db_rows(app, sql: str, params: tuple = ()):
    conn = dbmod.connect(app.config["DATABASE"])
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def advance_to_diperiksa(client, app, kode: str, detail_path: str | None = None) -> None:
    path = detail_path or f"/admin/pengajuan/{kode}"
    token = admin_token(client, path)
    r = client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "diperiksa"},
    )
    assert r.status_code == 302
    row = db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]
    assert row["status"] == "diperiksa"
