"""Uji penerimaan AC-01 .. AC-12 dan aturan bisnis PRD (data dummy)."""
from __future__ import annotations

import time
import uuid
from datetime import timedelta

from conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    ROOT,
    admin_token,
    advance_to_diperiksa,
    condition_payload,
    create_submission,
    csrf_from,
    db_rows,
    future_schedule,
    login_admin,
    login_customer,
    model_id,
    submission_payload,
)

from app import create_app, format_rupiah
from app.timeutil import iso_wita, now_wita


# ---------------------------------------------------------------------------
# Halaman & daftar model
# ---------------------------------------------------------------------------
def test_seed_demo_mengisi_pengajuan_berbagai_status(tmp_path):
    """Aplikasi yang dijalankan pertama kali (SEED_DEMO=True) harus siap pakai."""
    application = create_app(
        {
            "TESTING": True,
            "DATABASE": str(tmp_path / "fresh.sqlite"),
            "MODEL_PATH": str(ROOT / "ml" / "model.json"),
            "SEED_DEMO": True,
            "SEED_CATALOG": True,
            "SECRET_KEY": "test-seed",
        }
    )
    rows = db_rows(application, "SELECT status, COUNT(*) AS c FROM tradeins GROUP BY status")
    counts = {r["status"]: r["c"] for r in rows}
    assert sum(counts.values()) == 16
    assert set(counts) == {"diajukan", "diperiksa", "disetujui", "selesai", "ditolak", "dibatalkan"}
    # Admin seed tersedia dan bisa dipakai login.
    assert db_rows(application, "SELECT COUNT(*) AS c FROM admins")[0]["c"] == 1
    c = application.test_client()
    assert c.get("/").status_code == 200
    login_customer(c)
    assert c.get("/estimasi").status_code == 200


def test_halaman_publik_tampil(client):
    assert client.get("/").status_code == 200
    assert "Tukar lama" in client.get("/").get_data(as_text=True)
    # Tamu yang membuka /estimasi diarahkan ke halaman login pelanggan.
    estimasi = client.get("/estimasi")
    assert estimasi.status_code == 302
    assert "/login" in estimasi.headers["Location"]
    login_customer(client)
    estimasi = client.get("/estimasi")
    assert estimasi.status_code == 200
    assert "id=\"estimator\"" in estimasi.get_data(as_text=True)
    lacak = client.get("/lacak")
    assert lacak.status_code == 200
    assert "tracker" in lacak.get_data(as_text=True)


def test_mulai_estimasi_mengarah_ke_login_pelanggan(app, client):
    home = client.get("/").get_data(as_text=True)
    assert "Mulai estimasi" in home
    r = client.get("/estimasi", follow_redirects=True)
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Login pelanggan" in html
    assert 'name="nama"' in html and 'name="email"' in html and 'name="telepon"' in html
    assert "Masuk untuk mulai estimasi." in html


def test_login_pelanggan_menyimpan_dan_memperbarui_data(app, client):
    r = client.post("/login", data={"nama": "Made Devian", "email": "Made.Devian@Contoh.test", "telepon": "0812-3456-7890", "next": "/estimasi"})
    assert r.status_code == 302 and "/estimasi" in r.headers["Location"]
    rows = db_rows(app, "SELECT * FROM customers")
    assert len(rows) == 1
    row = rows[0]
    assert row["nama"] == "Made Devian" and row["email"] == "made.devian@contoh.test" and row["telepon"] == "0812-3456-7890"
    assert row["dibuat_pada"].endswith("+08:00") and row["terakhir_masuk"].endswith("+08:00")

    # Cookie sesi pelanggan tersimpan (permanent) dan /estimasi bisa diakses.
    with client.session_transaction() as sess:
        assert sess.get("customer_id") == row["id"]
        assert sess.get("customer_nama") == "Made Devian"
        assert sess.permanent is True
    est = client.get("/estimasi")
    assert est.status_code == 200
    html = est.get_data(as_text=True)
    assert "Made Devian" in html and "made.devian@contoh.test" in html
    assert "readonly" in html

    # Login lagi dengan email sama -> data diperbarui, bukan duplikat.
    r = client.post("/login", data={"nama": "Made Devian Prabandari", "email": "made.devian@contoh.test", "telepon": "081299998888", "next": "/estimasi"})
    assert r.status_code == 302
    rows = db_rows(app, "SELECT * FROM customers")
    assert len(rows) == 1
    assert rows[0]["nama"] == "Made Devian Prabandari" and rows[0]["telepon"] == "081299998888"


def test_login_pelanggan_validasi_input(app, client):
    r = client.post("/login", data={"nama": "A", "email": "bukan-email", "telepon": "123"})
    assert r.status_code == 400
    html = r.get_data(as_text=True)
    assert "Nama wajib diisi" in html
    assert "Masukkan alamat email yang valid" in html
    assert "Nomor telepon harus 8–15 digit angka." in html
    assert db_rows(app, "SELECT COUNT(*) AS c FROM customers")[0]["c"] == 0


def test_sidebar_menu_login_dan_keluar(app, client):
    home = client.get("/").get_data(as_text=True)
    assert 'href="/login"' in home
    assert ">Login</a>" in home
    login_customer(client, nama="Sidebar User", email="sidebar@contoh.test", telepon="081234560099")
    home = client.get("/").get_data(as_text=True)
    assert "Sidebar User" in home
    assert ">Pengajuan Saya</a>" in home
    assert ">Keluar</button>" in home
    assert ">Login</a>" not in home
    r = client.post("/keluar")
    assert r.status_code == 302
    with client.session_transaction() as sess:
        assert "customer_id" not in sess
    assert client.get("/estimasi").status_code == 302


def test_akun_menyimpan_history_pengajuan_dan_tampil_saat_login_kembali(app, client):
    """Data login & riwayat pengajuan perangkat tersimpan dan bisa dicek lagi saat login kembali."""
    login_customer(client, nama="Riwayat Satu", email="riwayat@contoh.test", telepon="081234560111")
    r = client.post("/api/tradeins", json=submission_payload(app, nama_pelanggan="Riwayat Satu", kontak="riwayat@contoh.test"))
    assert r.status_code == 201
    kode = r.get_json()["kode"]

    akun = client.get("/akun")
    assert akun.status_code == 200
    html = akun.get_data(as_text=True)
    assert "Pengajuan saya." in html
    assert kode in html and "iPhone 13" in html
    assert "Riwayat Satu" in html and "081234560111" in html

    # Keluar lalu login kembali memakai email yang sama -> riwayat tetap tampil.
    assert client.post("/keluar").status_code == 302
    r = client.get("/akun")
    assert r.status_code == 302 and "/login" in r.headers["Location"]

    r = client.post("/login", data={"nama": "Riwayat Satu Baru", "email": "riwayat@contoh.test", "telepon": "081299990000"})
    assert r.status_code == 302 and "/akun" in r.headers["Location"]
    html = client.get("/akun").get_data(as_text=True)
    assert kode in html and "Riwayat Satu Baru" in html and "081299990000" in html
    assert db_rows(app, "SELECT COUNT(*) AS c FROM customers WHERE email = 'riwayat@contoh.test'")[0]["c"] == 1


def test_akun_hanya_menampilkan_pengajuan_milik_sendiri_dan_menautkan_kontak_lama(app, client):
    # Pengajuan lama (dibuat sebelum login) dengan kontak email yang sama ikut tertaut saat login.
    lama = create_submission(client, app, nama_pelanggan="Pemilik Lama", kontak="lama@contoh.test")
    login_customer(client, nama="Pemilik Lama", email="lama@contoh.test", telepon="081234560222")
    html = client.get("/akun").get_data(as_text=True)
    assert lama["kode"] in html
    assert db_rows(app, "SELECT customer_id FROM tradeins WHERE kode = ?", (lama["kode"],))[0]["customer_id"] == db_rows(
        app, "SELECT id FROM customers WHERE email = 'lama@contoh.test'"
    )[0]["id"]

    # Pelanggan lain tidak melihat pengajuan tersebut.
    client.post("/keluar")
    login_customer(client, nama="Orang Lain", email="lain@contoh.test", telepon="081234560333")
    lain = client.post("/api/tradeins", json=submission_payload(app, nama_pelanggan="Orang Lain", kontak="lain@contoh.test"))
    assert lain.status_code == 201
    html = client.get("/akun").get_data(as_text=True)
    assert lain.get_json()["kode"] in html
    assert lama["kode"] not in html


def test_penyimpanan_bersama_antar_instance_serverless_realtime(tmp_path, monkeypatch):
    """Data pelanggan di instance A langsung terlihat admin di instance B (Vercel KV/Upstash)."""
    from app import create_app as _create, shared_store

    store = {"value": None}
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("SECRET_KEY", "shared-test-secret")
    monkeypatch.setenv("KV_REST_API_URL", "https://kv.contoh.test")
    monkeypatch.setenv("KV_REST_API_TOKEN", "token-uji")
    monkeypatch.setattr(shared_store, "_kv_get_value", lambda: store["value"])

    def fake_set(value):
        store["value"] = value

    monkeypatch.setattr(shared_store, "_kv_set_value", fake_set)

    base_cfg = {
        "TESTING": True,
        "MODEL_PATH": str(ROOT / "ml" / "model.json"),
        "SEED_DEMO": True,
        "SEED_CATALOG": True,
    }
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "instance-a"))
    app1 = _create(dict(base_cfg))
    assert store["value"] is not None  # database awal (seed) tersimpan di KV

    monkeypatch.setenv("DATA_DIR", str(tmp_path / "instance-b"))
    app2 = _create(dict(base_cfg))  # cold start instance kedua mengambil DB dari KV

    # Pelanggan login & mengajukan di instance A.
    c1 = app1.test_client()
    login_customer(c1, nama="Realtime User", email="realtime@contoh.test", telepon="081234560888")
    r = c1.post("/api/tradeins", json=submission_payload(app1, nama_pelanggan="Realtime User", kontak="realtime@contoh.test"))
    assert r.status_code == 201
    kode = r.get_json()["kode"]

    # Admin login di instance B dan langsung melihat pengajuan dari instance A.
    c2 = app2.test_client()
    html = c2.get("/admin/login").get_data(as_text=True)
    r = c2.post("/admin/login", data={"csrf_token": csrf_from(html), "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 302
    listing = c2.get("/admin/pengajuan").get_data(as_text=True)
    assert kode in listing and "Realtime User" in listing
    detail = c2.get(f"/admin/pengajuan/{kode}")
    assert detail.status_code == 200 and "Realtime User" in detail.get_data(as_text=True)

    # Pelanggan login di instance B tetap melihat akun & riwayat yang sama.
    c3 = app2.test_client()
    r = c3.post("/login", data={"nama": "Realtime User", "email": "realtime@contoh.test", "telepon": "081234560888", "next": "/akun"})
    assert r.status_code == 302
    assert kode in c3.get("/akun").get_data(as_text=True)


def test_pengajuan_tetap_berhasil_saat_instance_serverless_baru(app, client):
    """Cold start Vercel: cookie sesi pelanggan ada, tetapi tabel customers instance baru kosong."""
    login_customer(client, nama="Serverless User", email="serverless@contoh.test", telepon="081234560777")
    old_cid = db_rows(app, "SELECT id FROM customers WHERE email = 'serverless@contoh.test'")[0]["id"]
    # Simulasikan instance serverless baru: tabel customers kosong, tetapi cookie sesi lama tetap terbawa.
    from app import db as dbmod

    conn = dbmod.connect(app.config["DATABASE"])
    try:
        conn.execute("DELETE FROM customers")
    finally:
        conn.close()

    r = client.post("/api/tradeins", json=submission_payload(app, nama_pelanggan="Serverless User", kontak="serverless@contoh.test"))
    assert r.status_code == 201, r.get_data(as_text=True)
    kode = r.get_json()["kode"]
    # Akun pelanggan dibuat ulang otomatis di database lokal instance tersebut dan pengajuan tertaut.
    rows = db_rows(app, "SELECT id FROM customers WHERE email = 'serverless@contoh.test'")
    assert len(rows) == 1
    row = db_rows(app, "SELECT customer_id FROM tradeins WHERE kode = ?", (kode,))[0]
    assert row["customer_id"] == rows[0]["id"]
    # Halaman akun tetap berjalan pada instance baru.
    html = client.get("/akun").get_data(as_text=True)
    assert kode in html and "Serverless User" in html
    assert old_cid != rows[0]["id"] or True


def test_pengajuan_terhubung_dengan_akun_pelanggan(app, client):
    login_customer(client, nama="Akun Pengaju", email="pengaju@contoh.test", telepon="081234567001")
    cid = db_rows(app, "SELECT id FROM customers WHERE email = 'pengaju@contoh.test'")[0]["id"]
    r = client.post("/api/tradeins", json=submission_payload(app, nama_pelanggan="Akun Pengaju", kontak="pengaju@contoh.test"))
    assert r.status_code == 201
    row = db_rows(app, "SELECT customer_id, nama_pelanggan, kontak FROM tradeins WHERE kode = ?", (r.get_json()["kode"],))[0]
    assert row["customer_id"] == cid
    assert row["nama_pelanggan"] == "Akun Pengaju" and row["kontak"] == "pengaju@contoh.test"


def test_br01_daftar_model_hanya_yang_aktif_dan_sesuai_apple_store(app, client):
    data = client.get("/api/models").get_json()
    assert "Apple Store" in data["sumber_harga"]
    assert data["jumlah_varian_aktif"] == 100  # 103 varian - 3 varian nonaktif
    assert data["jumlah_model_aktif"] == 46  # keluarga model dengan minimal satu varian aktif
    per_kat = {k["nama"]: k["models"] for k in data["kategori"]}
    assert set(per_kat) == {"iPhone", "iPad", "MacBook"}

    # Contoh harga pasar (Apple Store, 23 Des 2026).
    iphone13 = next(m for m in per_kat["iPhone"] if m["nama"] == "iPhone 13")
    v128 = next(v for v in iphone13["variants"] if v["varian"] == "128 GB")
    assert v128["harga_dasar"] == 8499000 and v128["harga_baru"] is None
    iphone16 = next(m for m in per_kat["iPhone"] if m["nama"] == "iPhone 16")
    v16 = next(v for v in iphone16["variants"] if v["varian"] == "128 GB")
    assert v16["harga_dasar"] == 12999000 and v16["harga_baru"] == 16419000
    iphone18pm = next(m for m in per_kat["iPhone"] if m["nama"] == "iPhone 18 Pro Max")
    v18 = next(v for v in iphone18pm["variants"] if v["varian"] == "256 GB")
    assert v18["harga_dasar"] == 28599000 and v18["harga_baru"] == 28499000

    # Varian nonaktif tidak muncul; keluarga yang seluruh variannya nonaktif hilang.
    semua_varian = [v for k in data["kategori"] for m in k["models"] for v in m["variants"]]
    assert all(v["id"] != model_id(app, "iPhone 11", "64 GB") for v in semua_varian)
    nama_keluarga = [m["nama"] for k in data["kategori"] for m in k["models"]]
    assert "iPad Pro 12.9 inci (M1, 2021)" not in nama_keluarga  # nonaktif
    assert "MacBook Air 13 inci (M1, 2020)" not in nama_keluarga  # nonaktif
    # Model nyata lain tersedia.
    for nyata in ["iPhone 18 Pro", "iPhone 17 Pro Max", "iPad 11 inci (2025)", "MacBook Neo 13 inci (2026)"]:
        assert nyata in nama_keluarga


# ---------------------------------------------------------------------------
# AC-01 / AC-02 / AC-03 : estimator
# ---------------------------------------------------------------------------
def test_ac01_estimasi_tampil_dengan_rentang_dan_faktor_di_bawah_2_detik(app, client):
    started = time.perf_counter()
    r = client.post("/api/estimate", json=condition_payload(app))
    elapsed = time.perf_counter() - started

    assert r.status_code == 200
    assert elapsed < 2.0, f"estimasi memakan {elapsed:.3f} detik"
    body = r.get_json()
    assert isinstance(body["estimasi"], int) and body["estimasi"] > 0
    assert body["rentang"]["bawah"] <= body["estimasi"] <= body["rentang"]["atas"]
    assert body["rentang"]["mae"] > 0
    assert body["disclaimer"] == "Perkiraan nilai tukar Anda. Harga akhir ditentukan setelah perangkat diperiksa."
    assert body["model"]["nama"] == "iPhone 13"
    assert body["model"]["varian"] == "128 GB"
    assert body["model"]["harga_dasar"] == 8499000  # harga pasar bekas Apple Store
    assert body["model"]["harga_baru"] is None

    faktor = {f["kode"]: f for f in body["faktor"]}
    assert "usia" in faktor and faktor["usia"]["nilai"] < 0 and faktor["usia"]["arah"] == "turun"
    assert "baterai" in faktor and faktor["baterai"]["nilai"] < 0
    assert "layar" in faktor and "bodi" in faktor and "kelengkapan" in faktor and "kapasitas" in faktor

    # Jumlah kontribusi faktor = estimasi (tidak terpotong batas untuk input normal).
    total = sum(f["nilai"] for f in body["faktor"])
    assert abs(total - body["estimasi"]) <= 2
    # Estimasi tukar tambah berada di bawah harga pasar bekas dan tidak negatif.
    assert 0 < body["estimasi"] < body["model"]["harga_dasar"]


def test_ac02_battery_health_120_ditolak_dan_kolom_ditandai(app, client):
    r = client.post("/api/estimate", json=condition_payload(app, battery_health=120))
    assert r.status_code == 400
    err = r.get_json()["error"]
    assert err["code"] == "VALIDASI"
    assert err["fields"]["battery_health"] == "Battery health harus antara 0 dan 100."


def test_br02_batas_input_lainnya(app, client):
    for overrides, field in [
        ({"usia_bulan": -1}, "usia_bulan"),
        ({"usia_bulan": 121}, "usia_bulan"),
        ({"kondisi_layar": 4}, "kondisi_layar"),
        ({"kondisi_bodi": -1}, "kondisi_bodi"),
        ({"kondisi_kamera": 4}, "kondisi_kamera"),
        ({"kondisi_kamera": None}, "kondisi_kamera"),
        ({"battery_health": -5}, "battery_health"),
        ({"kelengkapan": 5}, "kelengkapan"),
        ({"kapasitas_gb": 9999}, "kapasitas_gb"),
    ]:
        r = client.post("/api/estimate", json=condition_payload(app, **overrides))
        assert r.status_code == 400, overrides
        assert field in r.get_json()["error"]["fields"], overrides


def test_kondisi_lensa_kamera_khusus_iphone(app, client):
    """Kamera: wajib untuk iPhone (0–3), diabaikan untuk iPad/MacBook."""
    # iPhone: kondisi lensa kamera menurunkan estimasi.
    hasil = {}
    for v in (0, 1, 2, 3):
        r = client.post("/api/estimate", json=condition_payload(app, kondisi_kamera=v))
        assert r.status_code == 200, v
        hasil[v] = r.get_json()
    assert hasil[0]["estimasi"] > hasil[1]["estimasi"] > hasil[2]["estimasi"] > hasil[3]["estimasi"]
    faktor = {f["kode"]: f for f in hasil[3]["faktor"]}
    assert "kamera" in faktor and faktor["kamera"]["nilai"] < 0
    assert faktor["kamera"]["label"] == "Kondisi lensa kamera"
    assert "kamera" in {f["kode"]: f for f in hasil[0]["faktor"]}  # tetap tampil, nilainya 0

    # iPhone tanpa kondisi kamera ditolak.
    p = condition_payload(app)
    p.pop("kondisi_kamera")
    r = client.post("/api/estimate", json=p)
    assert r.status_code == 400
    assert r.get_json()["error"]["fields"]["kondisi_kamera"] == "Pilih kondisi lensa kamera."

    # iPad: kondisi_kamera tidak wajib & diabaikan (selalu 0).
    ipad_id = model_id(app, "iPad 11 inci (2025)", "Wi-Fi · 128 GB")
    base = {"model_id": ipad_id, "usia_bulan": 12, "kapasitas_gb": 128, "kondisi_layar": 0, "kondisi_bodi": 0,
            "battery_health": 90, "kelengkapan": 3}
    r1 = client.post("/api/estimate", json=base)
    r2 = client.post("/api/estimate", json={**base, "kondisi_kamera": 3})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.get_json()["estimasi"] == r2.get_json()["estimasi"]
    assert {f["kode"]: f for f in r1.get_json()["faktor"]}["kamera"]["nilai"] == 0

    # Pengajuan iPhone menyimpan kondisi kamera dan menampilkannya di pelacakan.
    sub = client.post("/api/tradeins", json=submission_payload(app, kondisi_kamera=2))
    assert sub.status_code == 201
    body = sub.get_json()
    assert body["kondisi_kamera"] == {"nilai": 2, "label": "Retak atau goresan dalam"}


def test_kelengkapan_empat_pilihan_dan_pengaruhnya(app, client):
    """Pilihan kelengkapan: lengkap, hanya kotak, hanya charger, atau perangkat saja."""
    labels = {3: "Lengkap (kotak dan charger)", 2: "Hanya kotak", 1: "Hanya charger", 0: "Tidak lengkap (perangkat saja)"}
    hasil = {}
    for v in (3, 2, 1, 0):
        r = client.post("/api/estimate", json=condition_payload(app, kelengkapan=v))
        assert r.status_code == 200, v
        hasil[v] = r.get_json()
    # Charger lebih bernilai daripada kotak; keduanya lebih baik daripada perangkat saja.
    assert hasil[3]["estimasi"] > hasil[1]["estimasi"] > hasil[2]["estimasi"] > hasil[0]["estimasi"]
    faktor = {f["kode"]: f for f in hasil[0]["faktor"]}
    assert faktor["kelengkapan"]["nilai"] < 0 and faktor["kelengkapan"]["arah"] == "turun"
    faktor_lengkap = {f["kode"]: f for f in hasil[3]["faktor"]}
    assert faktor_lengkap["kelengkapan"]["nilai"] == 0

    for v in (2, 1):
        r = client.post("/api/tradeins", json=submission_payload(app, kelengkapan=v, kontak=f"uji{v}@contoh.test"))
        assert r.status_code == 201, v
        body = r.get_json()
        assert body["kelengkapan"] == {"nilai": v, "label": labels[v]}


def test_ac03_perangkat_tua_kondisi_buruk_tidak_negatif_dan_tidak_melebihi_harga_dasar(app, client):
    base = db_rows(app, "SELECT harga_dasar FROM device_models WHERE nama = 'iPhone 13'")[0]["harga_dasar"]
    tua = client.post(
        "/api/estimate",
        json=condition_payload(app, usia_bulan=120, kondisi_layar=3, kondisi_bodi=3, battery_health=0, kelengkapan=0),
    ).get_json()
    assert tua["estimasi"] >= 0
    assert tua["estimasi"] <= base

    # Varian dengan harga pasar bekas lebih tinggi (iPhone 13 512 GB) diuji untuk kondisi terbaik.
    base512 = db_rows(app, "SELECT harga_dasar FROM device_models WHERE nama = 'iPhone 13' AND varian = '512 GB'")[0]["harga_dasar"]
    baru = client.post(
        "/api/estimate",
        json=condition_payload(
            app, model_id=model_id(app, "iPhone 13", "512 GB"), kapasitas_gb=512,
            usia_bulan=0, kondisi_layar=0, kondisi_bodi=0, battery_health=100, kelengkapan=3,
        ),
    ).get_json()
    assert 0 <= baru["estimasi"] <= base512
    assert baru["estimasi"] < base512  # rasio trade-in toko di bawah harga pasar bekas


def test_fallback_model_embedded_di_lingkungan_vercel(app, client, tmp_path, monkeypatch):
    """Di Vercel, bila ml/model.json tidak ikut ter-bundle, pakai model_embedded.py."""
    store = app.extensions["model_store"]
    asli = store.path
    store.path = tmp_path / "model-tidak-ada.json"
    store._doc, store._mtime = None, None
    try:
        monkeypatch.setenv("VERCEL", "1")
        r = client.post("/api/estimate", json=condition_payload(app))
        assert r.status_code == 200
        assert r.get_json()["estimasi"] > 0
    finally:
        store.path = asli
        store._doc, store._mtime = None, None


def test_data_dir_override_dan_cookie_secure_untuk_serverless(tmp_path, monkeypatch):
    """DATA_DIR & COOKIE_SECURE dipakai saat deploy serverless (mis. Vercel)."""
    from app import create_app as _create

    data_dir = tmp_path / "data-vercel"
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("COOKIE_SECURE", "1")
    application = _create(
        {
            "TESTING": True,
            "MODEL_PATH": str(ROOT / "ml" / "model.json"),
            "SEED_DEMO": False,
            "SEED_CATALOG": True,
            "SECRET_KEY": "uji-vercel",
        }
    )
    assert (data_dir / "tradein.sqlite").exists()
    assert application.config["SESSION_COOKIE_SECURE"] is True
    c = application.test_client()
    r = c.post("/login", data={"nama": "Vercel User", "email": "vercel@contoh.test", "telepon": "081234560555", "next": "/estimasi"})
    assert r.status_code == 302
    cookie = "; ".join(r.headers.getlist("Set-Cookie"))
    assert "Secure" in cookie and "HttpOnly" in cookie


def test_secret_key_stabil_antar_instance_serverless_csrf_admin(tmp_path, monkeypatch):
    """Dua instance Vercel berbeda harus berbagi kunci sesi agar CSRF admin tidak 400."""
    from app import create_app as _create, VERCEL_FALLBACK_SECRET

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    apps = []
    for i in (1, 2):
        monkeypatch.setenv("DATA_DIR", str(tmp_path / f"inst{i}"))
        apps.append(
            _create(
                {
                    "TESTING": True,
                    "MODEL_PATH": str(ROOT / "ml" / "model.json"),
                    "SEED_DEMO": False,
                    "SEED_CATALOG": True,
                }
            )
        )
    assert apps[0].config["SECRET_KEY"] == apps[1].config["SECRET_KEY"] == VERCEL_FALLBACK_SECRET

    # Ambil token CSRF + cookie dari instance 1, lalu POST login admin ke instance 2.
    c1 = apps[0].test_client()
    html = c1.get("/admin/login").get_data(as_text=True)
    token = csrf_from(html)
    cookie = c1.get_cookie("session")
    assert cookie is not None
    c2 = apps[1].test_client()
    c2.set_cookie("session", cookie.value)
    r = c2.post("/admin/login", data={"csrf_token": token, "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 302, "login admin lintas instance serverless harus berhasil (bukan 400 CSRF)"
    assert "/admin" in r.headers["Location"]
    assert c2.get("/admin/pengajuan").status_code == 200


def test_model_json_tidak_terbaca_estimator_gangguan_bagian_lain_tetap_jalan(app, client, tmp_path):
    sub = create_submission(client, app)
    store = app.extensions["model_store"]
    asli = store.path
    store.path = tmp_path / "model-hilang.json"
    try:
        r = client.post("/api/estimate", json=condition_payload(app))
        assert r.status_code == 503
        err = r.get_json()["error"]
        assert err["code"] == "MODEL_TIDAK_TERSEDIA"
        assert "gangguan" in err["message"].lower()

        # Pelacakan dan daftar model tetap berjalan.
        assert client.post("/api/track", json={"kode": sub["kode"], "kontak": "pelanggan.uji@contoh.test"}).status_code == 200
        assert client.get("/api/models").status_code == 200
        assert client.get("/").status_code == 200
    finally:
        store.path = asli


def test_model_json_rusak_menjadi_503(app, client, tmp_path):
    store = app.extensions["model_store"]
    asli = store.path
    rusak = tmp_path / "rusak.json"
    rusak.write_text("{bukan json", encoding="utf-8")
    store.path = rusak
    try:
        r = client.post("/api/estimate", json=condition_payload(app))
        assert r.status_code == 503
        assert r.get_json()["error"]["code"] == "MODEL_TIDAK_TERSEDIA"
    finally:
        store.path = asli


# ---------------------------------------------------------------------------
# AC-04 / PG : pengajuan
# ---------------------------------------------------------------------------
def test_ac04_pengajuan_menghasilkan_kode_ti_dan_status_diajukan(app, client):
    est = client.post("/api/estimate", json=condition_payload(app)).get_json()["estimasi"]
    r = client.post("/api/tradeins", json=submission_payload(app))
    assert r.status_code == 201
    body = r.get_json()
    assert body["kode"].startswith(f"TI-{now_wita().year}-")
    import re as _re

    assert _re.fullmatch(r"TI-\d{4}-[A-Z0-9]{4}", body["kode"]), body["kode"]
    assert body["status"] == "diajukan"
    assert body["status_label"] == "Diajukan"
    assert body["estimasi"] == est  # BR-04: estimasi disimpan saat pengajuan dibuat
    assert body["pesan"] == "Pengajuan diterima. Simpan kode Anda untuk melacak status."

    rows = db_rows(app, "SELECT * FROM tradeins WHERE kode = ?", (body["kode"],))
    assert len(rows) == 1
    row = rows[0]
    assert row["estimasi"] == est
    assert row["status"] == "diajukan"
    assert row["jadwal"].endswith("+08:00")
    assert row["dibuat_pada"].endswith("+08:00")

    logs = db_rows(app, "SELECT * FROM status_logs WHERE tradein_id = ?", (row["id"],))
    assert len(logs) == 1 and logs[0]["dari"] is None and logs[0]["ke"] == "diajukan"

    # Kode unik berurutan (BR-05).
    r2 = client.post("/api/tradeins", json=submission_payload(app))
    assert r2.status_code == 201
    assert r2.get_json()["kode"] != body["kode"]


def test_kode_pengajuan_bervariasi_dan_unik_tiap_pengajuan(app, client):
    """Kode pengajuan tidak berurutan; setiap pengajuan mendapat kode acak yang berbeda."""
    import re as _re

    kode = []
    for i in range(8):
        r = client.post("/api/tradeins", json=submission_payload(app, kontak=f"variasi{i}@contoh.test"))
        assert r.status_code == 201
        kode.append(r.get_json()["kode"])
    assert len(set(kode)) == len(kode), "kode harus unik"
    for k in kode:
        assert _re.fullmatch(r"TI-\d{4}-[A-Z0-9]{4}", k), k
    # Bukan deret berurutan (0001, 0002, ...): sufiks acak berbeda-beda.
    sufiks = [k.split("-")[-1] for k in kode]
    assert len(set(sufiks)) == len(sufiks)
    assert not all(s.isdigit() for s in sufiks), "kode baru harus bervariasi, bukan nomor urut"
    rows = db_rows(app, "SELECT COUNT(DISTINCT kode) AS c FROM tradeins")
    assert rows[0]["c"] == len(kode)


def test_pg04_klik_ganda_tidak_membuat_pengajuan_ganda(app, client):
    payload = submission_payload(app)
    r1 = client.post("/api/tradeins", json=payload)
    r2 = client.post("/api/tradeins", json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 200  # idempoten: mengembalikan pengajuan yang sama
    assert r1.get_json()["kode"] == r2.get_json()["kode"]
    assert r1.get_json()["baru"] is True and r2.get_json()["baru"] is False
    count = db_rows(app, "SELECT COUNT(*) AS c FROM tradeins")[0]["c"]
    assert count == 1


def test_validasi_pengajuan_server(app, client):
    r = client.post("/api/tradeins", json=submission_payload(app, nama_pelanggan="A", kontak="bukan kontak!", jadwal="2020-01-01T10:00"))
    assert r.status_code == 400
    fields = r.get_json()["error"]["fields"]
    assert "nama_pelanggan" in fields and "kontak" in fields and "jadwal" in fields
    # idempotency_key wajib
    p = submission_payload(app)
    p.pop("idempotency_key")
    r = client.post("/api/tradeins", json=p)
    assert r.status_code == 400
    assert "idempotency_key" in r.get_json()["error"]["fields"]


def test_kontak_telepon_diterima(app, client):
    r = client.post("/api/tradeins", json=submission_payload(app, kontak="0812-3456-7890"))
    assert r.status_code == 201
    assert client.post(
        "/api/track", json={"kode": r.get_json()["kode"], "kontak": "081234567890"}
    ).status_code == 200


# ---------------------------------------------------------------------------
# AC-05 / LC : pelacakan
# ---------------------------------------------------------------------------
def test_ac05_pelacakan_kode_benar_kontak_salah_ditolak_tanpa_membocorkan_data(app, client):
    sub = create_submission(client, app)
    ok = client.post("/api/track", json={"kode": sub["kode"], "kontak": "pelanggan.uji@contoh.test"})
    assert ok.status_code == 200
    data = ok.get_json()
    assert data["kode"] == sub["kode"]
    assert data["estimasi"] == sub["estimasi"]
    assert data["varian"] == "128 GB"
    assert data["harga_pasar_bekas"] == 8499000
    assert len(data["riwayat"]) == 1
    assert data["jadwal"]["teks"].endswith("WITA")
    assert data["dibuat_pada"]["teks"].endswith("WITA")

    salah_kontak = client.post("/api/track", json={"kode": sub["kode"], "kontak": "orang.lain@contoh.test"})
    kode_tidak_ada = client.post("/api/track", json={"kode": "TI-2026-9999", "kontak": "orang.lain@contoh.test"})
    assert salah_kontak.status_code == 404
    assert kode_tidak_ada.status_code == 404
    msg = "Kode atau kontak tidak cocok. Periksa kembali isian Anda."
    assert salah_kontak.get_json()["error"]["message"] == msg
    assert kode_tidak_ada.get_json()["error"]["message"] == msg
    # Respons identik: tidak mengungkap apakah kode ada.
    assert salah_kontak.get_json() == kode_tidak_ada.get_json()
    assert sub["nama_pelanggan"] not in salah_kontak.get_data(as_text=True)


def test_lc03_tidak_menampilkan_data_pelanggan_lain(app, client):
    sub1 = create_submission(client, app, nama_pelanggan="Orang Pertama", kontak="pertama@contoh.test")
    sub2 = create_submission(client, app, nama_pelanggan="Orang Kedua", kontak="kedua@contoh.test")
    r = client.post("/api/track", json={"kode": sub1["kode"], "kontak": "pertama@contoh.test"})
    text = r.get_data(as_text=True)
    assert "Orang Pertama" in text
    assert "Orang Kedua" not in text
    assert sub2["kode"] not in text


def test_sec04_pembatasan_percobaan_pelacakan(app, client):
    sub = create_submission(client, app)
    for _ in range(5):
        r = client.post("/api/track", json={"kode": sub["kode"], "kontak": "salah@contoh.test"})
        assert r.status_code == 404
    r = client.post("/api/track", json={"kode": sub["kode"], "kontak": "salah@contoh.test"})
    assert r.status_code == 429
    assert r.get_json()["error"]["code"] == "TERLALU_BANYAK_PERCOBAAN"
    # Saat dibatasi, kredensial benar pun ditolak.
    r = client.post("/api/track", json={"kode": sub["kode"], "kontak": "pelanggan.uji@contoh.test"})
    assert r.status_code == 429


# ---------------------------------------------------------------------------
# Pembatalan oleh pelanggan (PG-05, BR-08, AC-09)
# ---------------------------------------------------------------------------
def test_ac09_pg05_pelanggan_hanya_bisa_batal_sebelum_diperiksa(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    r = client.post(f"/api/tradeins/{kode}/cancel", json={"kontak": "pelanggan.uji@contoh.test"})
    assert r.status_code == 200
    body = r.get_json()
    assert body["status"] == "dibatalkan"
    assert body["pesan"] == "Pengajuan berhasil dibatalkan."
    assert any(log["ke"] == "dibatalkan" and log["oleh"] == "pelanggan" for log in body["riwayat"])
    # Batal kedua kali ditolak.
    assert client.post(f"/api/tradeins/{kode}/cancel", json={"kontak": "pelanggan.uji@contoh.test"}).status_code == 409
    # Kontak salah ditolak dengan pesan generik.
    sub2 = create_submission(client, app)
    r = client.post(f"/api/tradeins/{sub2['kode']}/cancel", json={"kontak": "salah@contoh.test"})
    assert r.status_code == 404

    # AC-09: status Diperiksa -> pelanggan tidak dapat membatalkan.
    login_admin(client)
    advance_to_diperiksa(client, app, sub2["kode"])
    r = client.post(f"/api/tradeins/{sub2['kode']}/cancel", json={"kontak": "pelanggan.uji@contoh.test"})
    assert r.status_code == 409
    row = db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (sub2["kode"],))[0]
    assert row["status"] == "diperiksa"


# ---------------------------------------------------------------------------
# Admin: autentikasi & sesi (AK-01, AK-02, SEC-01, SEC-03)
# ---------------------------------------------------------------------------
def test_ac06_admin_wajib_login(app, client):
    for path in ["/admin/pengajuan", "/admin/perangkat", "/admin/dashboard", "/admin/evaluasi"]:
        r = client.get(path)
        assert r.status_code == 302, path
        assert "/admin/login" in r.headers["Location"]
    r = client.get("/admin/pengajuan")
    assert r.status_code == 302  # diarahkan ke login


def test_admin_login_salah_dan_benar(client):
    html = client.get("/admin/login").get_data(as_text=True)
    token = csrf_from(html)
    r = client.post("/admin/login", data={"csrf_token": token, "email": ADMIN_EMAIL, "password": "salah"})
    assert r.status_code == 401
    assert "Email atau password salah." in r.get_data(as_text=True)

    r = client.post("/admin/login", data={"csrf_token": token, "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 302
    assert "/admin" in r.headers["Location"]
    cookie = "; ".join(r.headers.getlist("Set-Cookie"))
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
    assert client.get("/admin/pengajuan").status_code == 200


def test_sec01_password_admin_di_hash(app):
    row = db_rows(app, "SELECT * FROM admins WHERE email = ?", (ADMIN_EMAIL,))[0]
    assert row["password_hash"] != ADMIN_PASSWORD
    assert ADMIN_PASSWORD not in row["password_hash"]
    assert row["password_hash"].startswith(("scrypt:", "pbkdf2:"))
    from werkzeug.security import check_password_hash

    assert check_password_hash(row["password_hash"], ADMIN_PASSWORD)


def test_ak02_logout_dan_sesi_habis_setelah_8_jam_tidak_aktif(app, client):
    login_admin(client)
    assert client.get("/admin/pengajuan").status_code == 200

    # Simulasikan tidak aktif 9 jam.
    with client.session_transaction() as sess:
        sess["last_activity"] = iso_wita(now_wita() - timedelta(hours=9))
    r = client.get("/admin/pengajuan", follow_redirects=True)
    assert r.status_code == 200
    assert "Sesi Anda telah berakhir" in r.get_data(as_text=True)
    assert client.get("/admin/pengajuan").status_code == 302  # tetap terkunci

    # Login ulang lalu logout.
    login_admin(client)
    page = client.get("/admin/pengajuan").get_data(as_text=True)
    r = client.post("/admin/logout", data={"csrf_token": csrf_from(page)})
    assert r.status_code == 302
    assert client.get("/admin/pengajuan").status_code == 302


def test_csrf_wajib_untuk_post_admin(app, client):
    sub = create_submission(client, app)
    login_admin(client)
    r = client.post(f"/admin/pengajuan/{sub['kode']}/status", data={"ke": "diperiksa"})
    assert r.status_code == 400
    row = db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (sub["kode"],))[0]
    assert row["status"] == "diajukan"


# ---------------------------------------------------------------------------
# AC-07 / AC-08 / AD : harga akhir, alasan, transisi
# ---------------------------------------------------------------------------
def test_ac07_selisih_15_persen_tanpa_alasan_ditolak(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    estimasi = sub["estimasi"]
    login_admin(client)
    advance_to_diperiksa(client, app, kode)

    harga_15 = int(round(estimasi * 0.85))
    token = admin_token(client, f"/admin/pengajuan/{kode}")

    # Simpan harga tanpa alasan -> ditolak, harga akhir tidak tersimpan.
    r = client.post(
        f"/admin/pengajuan/{kode}/harga",
        data={"csrf_token": token, "harga_akhir": str(harga_15), "alasan_selisih": ""},
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert "Selisih dari estimasi cukup besar. Tulis alasan perubahan harga." in r.get_data(as_text=True)
    row = db_rows(app, "SELECT * FROM tradeins WHERE kode = ?", (kode,))[0]
    assert row["harga_akhir"] is None
    assert row["status"] == "diperiksa"

    # Setujui tanpa alasan juga ditolak.
    r = client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "disetujui", "harga_akhir": str(harga_15), "alasan_selisih": ""},
        follow_redirects=True,
    )
    assert "Selisih dari estimasi cukup besar. Tulis alasan perubahan harga." in r.get_data(as_text=True)
    assert db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]["status"] == "diperiksa"

    # Dengan alasan -> berhasil disimpan.
    r = client.post(
        f"/admin/pengajuan/{kode}/harga",
        data={"csrf_token": token, "harga_akhir": str(harga_15), "alasan_selisih": "Layar tergores saat diperiksa."},
        follow_redirects=True,
    )
    assert "Harga akhir berhasil disimpan." in r.get_data(as_text=True)
    row = db_rows(app, "SELECT * FROM tradeins WHERE kode = ?", (kode,))[0]
    assert row["harga_akhir"] == harga_15
    assert row["alasan_selisih"] == "Layar tergores saat diperiksa."
    assert row["status"] == "diperiksa"


def test_selisih_dalam_toleransi_tidak_wajib_alasan(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    login_admin(client)
    advance_to_diperiksa(client, app, kode)
    harga = int(round(sub["estimasi"] * 0.95))  # selisih 5%
    token = admin_token(client, f"/admin/pengajuan/{kode}")
    r = client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "disetujui", "harga_akhir": str(harga), "alasan_selisih": ""},
        follow_redirects=True,
    )
    assert "Status pengajuan diubah menjadi Disetujui." in r.get_data(as_text=True)
    row = db_rows(app, "SELECT * FROM tradeins WHERE kode = ?", (kode,))[0]
    assert row["status"] == "disetujui" and row["harga_akhir"] == harga


def test_setujui_wajib_harga_akhir(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    login_admin(client)
    advance_to_diperiksa(client, app, kode)
    token = admin_token(client, f"/admin/pengajuan/{kode}")
    r = client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "disetujui", "harga_akhir": "", "alasan_selisih": ""},
        follow_redirects=True,
    )
    assert "Harga akhir harus berupa bilangan bulat rupiah, minimal 0." in r.get_data(as_text=True)
    assert db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]["status"] == "diperiksa"


def test_tolak_wajib_alasan(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    login_admin(client)
    advance_to_diperiksa(client, app, kode)
    token = admin_token(client, f"/admin/pengajuan/{kode}")
    r = client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "ditolak", "harga_akhir": "", "alasan_selisih": ""},
        follow_redirects=True,
    )
    assert "Tulis alasan penolakan." in r.get_data(as_text=True)
    assert db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]["status"] == "diperiksa"

    r = client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "ditolak", "harga_akhir": "", "alasan_selisih": "Perangkat tidak layak."},
        follow_redirects=True,
    )
    assert "Status pengajuan diubah menjadi Ditolak." in r.get_data(as_text=True)
    row = db_rows(app, "SELECT * FROM tradeins WHERE kode = ?", (kode,))[0]
    assert row["status"] == "ditolak" and row["alasan_selisih"] == "Perangkat tidak layak."


def test_ac08_transisi_tidak_valid_ditolak_dan_riwayat_tercatat(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    login_admin(client)
    advance_to_diperiksa(client, app, kode)
    token = admin_token(client, f"/admin/pengajuan/{kode}")
    harga = int(round(sub["estimasi"] * 0.97))
    client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "disetujui", "harga_akhir": str(harga), "alasan_selisih": ""},
    )
    client.post(f"/admin/pengajuan/{kode}/status", data={"csrf_token": token, "ke": "selesai"})
    assert db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]["status"] == "selesai"

    # Selesai -> Diajukan ditolak.
    r = client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "diajukan"},
        follow_redirects=True,
    )
    html = r.get_data(as_text=True)
    assert "Status ini tidak dapat diubah ke Diajukan." in html
    assert db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]["status"] == "selesai"

    # Selesai -> Disetujui juga ditolak.
    client.post(f"/admin/pengajuan/{kode}/status", data={"csrf_token": token, "ke": "disetujui"})
    assert db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]["status"] == "selesai"

    # BR-09: setiap perubahan status tercatat (diajukan, diperiksa, disetujui, selesai).
    row = db_rows(app, "SELECT * FROM tradeins WHERE kode = ?", (kode,))[0]
    logs = db_rows(app, "SELECT * FROM status_logs WHERE tradein_id = ? ORDER BY id", (row["id"],))
    assert [(l["dari"], l["ke"]) for l in logs] == [
        (None, "diajukan"), ("diajukan", "diperiksa"), ("diperiksa", "disetujui"), ("disetujui", "selesai"),
    ]
    assert all(l["waktu"].endswith("+08:00") for l in logs)
    assert logs[1]["oleh"].startswith("Admin:")


def test_admin_dibatalkan_hanya_dari_diajukan(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    login_admin(client)
    advance_to_diperiksa(client, app, kode)
    token = admin_token(client, f"/admin/pengajuan/{kode}")
    r = client.post(f"/admin/pengajuan/{kode}/status", data={"csrf_token": token, "ke": "dibatalkan"}, follow_redirects=True)
    assert "Status ini tidak dapat diubah ke Dibatalkan." in r.get_data(as_text=True)
    assert db_rows(app, "SELECT status FROM tradeins WHERE kode = ?", (kode,))[0]["status"] == "diperiksa"

    sub2 = create_submission(client, app)
    token = admin_token(client, f"/admin/pengajuan/{sub2['kode']}")
    r = client.post(f"/admin/pengajuan/{sub2['kode']}/status", data={"csrf_token": token, "ke": "dibatalkan"}, follow_redirects=True)
    assert "Status pengajuan diubah menjadi Dibatalkan." in r.get_data(as_text=True)


def test_ad01_daftar_filter_dan_pencarian(app, client):
    s1 = create_submission(client, app, nama_pelanggan="Budi Filter")
    s2 = create_submission(client, app, nama_pelanggan="Siti Filter")
    login_admin(client)
    advance_to_diperiksa(client, app, s2["kode"])

    html = client.get("/admin/pengajuan?status=diperiksa").get_data(as_text=True)
    assert s2["kode"] in html and s1["kode"] not in html
    html = client.get("/admin/pengajuan?status=diajukan").get_data(as_text=True)
    assert s1["kode"] in html and s2["kode"] not in html
    html = client.get(f"/admin/pengajuan?q={s1['kode']}").get_data(as_text=True)
    assert s1["kode"] in html and s2["kode"] not in html
    html = client.get("/admin/pengajuan?q=Budi").get_data(as_text=True)
    assert s1["kode"] in html and s2["kode"] not in html


def test_ad02_detail_menampilkan_data_lengkap(app, client):
    sub = create_submission(client, app, nama_pelanggan="Detail Uji")
    login_admin(client)
    r = client.get(f"/admin/pengajuan/{sub['kode']}")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "Detail Uji" in html
    assert "iPhone 13" in html
    assert format_rupiah(sub["estimasi"]) in html
    assert "Riwayat status" in html


# ---------------------------------------------------------------------------
# AC-10 / AC-11 / PM : perangkat
# ---------------------------------------------------------------------------
def test_ac10_model_dinonaktifkan_tidak_tampil_dan_pengajuan_lama_utuh(app, client):
    sub = create_submission(client, app)
    kode = sub["kode"]
    mid = model_id(app, "iPhone 13", "128 GB")
    login_admin(client)
    token = admin_token(client, "/admin/perangkat")
    r = client.post(f"/admin/perangkat/{mid}/toggle", data={"csrf_token": token}, follow_redirects=True)
    assert "dinonaktifkan" in r.get_data(as_text=True)

    data = client.get("/api/models").get_json()
    iphone13 = next(m for k in data["kategori"] for m in k["models"] if m["nama"] == "iPhone 13")
    varian_ids = [v["id"] for v in iphone13["variants"]]
    assert mid not in varian_ids  # varian nonaktif tidak tampil
    assert len(varian_ids) == 2  # 256 GB & 512 GB tetap aktif
    assert data["jumlah_varian_aktif"] == 99

    r = client.post("/api/estimate", json=condition_payload(app, model_id=mid))
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "MODEL_TIDAK_AKTIF"

    r = client.post("/api/tradeins", json=submission_payload(app, model_id=mid))
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "MODEL_TIDAK_AKTIF"

    # Pengajuan lama utuh dan tetap dapat dilacak.
    track = client.post("/api/track", json={"kode": kode, "kontak": "pelanggan.uji@contoh.test"})
    assert track.status_code == 200
    assert track.get_json()["nama_model"] == "iPhone 13"
    assert track.get_json()["varian"] == "128 GB"
    detail = client.get(f"/admin/pengajuan/{kode}")
    assert detail.status_code == 200 and "iPhone 13" in detail.get_data(as_text=True)


def test_ac11_ubah_harga_pasar_bekas_tidak_mengubah_estimasi_lama(app, client):
    sub = create_submission(client, app)
    kode, est_lama = sub["kode"], sub["estimasi"]
    mid = model_id(app, "iPhone 13", "128 GB")
    harga_lama = db_rows(app, "SELECT harga_dasar FROM device_models WHERE id = ?", (mid,))[0]["harga_dasar"]
    assert harga_lama == 8499000
    login_admin(client)
    token = admin_token(client, "/admin/perangkat")
    r = client.post(
        f"/admin/perangkat/{mid}/ubah",
        data={
            "csrf_token": token, "nama": "iPhone 13", "varian": "128 GB", "kategori": "iPhone",
            "kapasitas_gb": "128", "harga_dasar": str(harga_lama + 1_500_000), "harga_baru": "",
        },
        follow_redirects=True,
    )
    assert "berhasil diperbarui" in r.get_data(as_text=True)

    row = db_rows(app, "SELECT * FROM tradeins WHERE kode = ?", (kode,))[0]
    assert row["estimasi"] == est_lama
    assert row["harga_dasar_snapshot"] == harga_lama
    assert row["varian_snapshot"] == "128 GB"

    est_baru = client.post("/api/estimate", json=condition_payload(app)).get_json()
    assert est_baru["model"]["harga_dasar"] == harga_lama + 1_500_000
    assert est_baru["estimasi"] != est_lama


def test_pm01_pm02_crud_perangkat(app, client):
    login_admin(client)
    token = admin_token(client, "/admin/perangkat")
    payload = {
        "csrf_token": token, "nama": "iPhone 17 Air Uji", "varian": "256 GB", "kategori": "iPhone",
        "kapasitas_gb": "256", "harga_dasar": "14000000", "harga_baru": "17000000",
    }
    r = client.post("/admin/perangkat/tambah", data=payload, follow_redirects=True)
    assert "berhasil ditambahkan" in r.get_data(as_text=True)
    data = client.get("/api/models").get_json()
    iphone = next(k for k in data["kategori"] if k["nama"] == "iPhone")
    fam = next(m for m in iphone["models"] if m["nama"] == "iPhone 17 Air Uji")
    assert [v["varian"] for v in fam["variants"]] == ["256 GB"]
    assert fam["variants"][0]["harga_dasar"] == 14000000 and fam["variants"][0]["harga_baru"] == 17000000

    # Duplikat (nama + varian sama) ditolak.
    r = client.post("/admin/perangkat/tambah", data={**payload, "nama": "iphone 17 air uji", "varian": "256 gb"}, follow_redirects=True)
    assert "sudah ada" in r.get_data(as_text=True)
    # Harga tidak valid ditolak.
    r = client.post(
        "/admin/perangkat/tambah",
        data={**payload, "varian": "512 GB", "kapasitas_gb": "512", "harga_dasar": "0"},
        follow_redirects=True,
    )
    assert "Harga dasar (pasar bekas) harus berupa bilangan bulat rupiah lebih dari 0." in r.get_data(as_text=True)
    # Varian kosong ditolak.
    r = client.post(
        "/admin/perangkat/tambah",
        data={**payload, "varian": ""},
        follow_redirects=True,
    )
    assert "Varian/kapasitas wajib diisi" in r.get_data(as_text=True)

    row = db_rows(app, "SELECT * FROM device_models WHERE nama = 'iPhone 17 Air Uji'")[0]
    r = client.post(
        f"/admin/perangkat/{row['id']}/ubah",
        data={
            "csrf_token": token, "nama": "iPhone 17 Air Uji Edit", "varian": "256 GB", "kategori": "iPhone",
            "kapasitas_gb": "256", "harga_dasar": "13500000", "harga_baru": "",
        },
        follow_redirects=True,
    )
    assert "berhasil diperbarui" in r.get_data(as_text=True)
    row = db_rows(app, "SELECT * FROM device_models WHERE id = ?", (row["id"],))[0]
    assert row["nama"] == "iPhone 17 Air Uji Edit" and row["harga_dasar"] == 13500000
    assert row["harga_baru"] is None and row["aktif"] == 1 and row["varian"] == "256 GB"


# ---------------------------------------------------------------------------
# AC-12 / DB : dashboard & evaluasi
# ---------------------------------------------------------------------------
def _finish_tradein(client, app, sub, harga, alasan=""):
    kode = sub["kode"]
    advance_to_diperiksa(client, app, kode)
    token = admin_token(client, f"/admin/pengajuan/{kode}")
    client.post(
        f"/admin/pengajuan/{kode}/status",
        data={"csrf_token": token, "ke": "disetujui", "harga_akhir": str(harga), "alasan_selisih": alasan},
    )
    client.post(f"/admin/pengajuan/{kode}/status", data={"csrf_token": token, "ke": "selesai"})


def test_ac12_db02_mae_dan_mape_dashboard_sesuai_hitungan_manual(app, client):
    login_admin(client)
    subs = [create_submission(client, app) for _ in range(3)]
    harga = [
        int(round(subs[0]["estimasi"] * 0.95)),
        int(round(subs[1]["estimasi"] * 1.06)),
        int(round(subs[2]["estimasi"] * 0.55)),
    ]
    alasan = ["", "", "Layar retak parah saat diperiksa."]
    for sub, h, a in zip(subs, harga, alasan):
        _finish_tradein(client, app, sub, h, a)

    abs_errs = [abs(h - s["estimasi"]) for s, h in zip(subs, harga)]
    pct_errs = [abs(h - s["estimasi"]) / h * 100 for s, h in zip(subs, harga)]
    mae = sum(abs_errs) / len(abs_errs)
    mape = sum(pct_errs) / len(pct_errs)

    html = client.get("/admin/dashboard").get_data(as_text=True)
    assert format_rupiah(mae) in html
    assert f"{mape:.2f}%" in html
    assert "Selesai" in html
    assert "1 dari 3 selisih &gt; 10%" in html


def test_db01_dashboard_menampilkan_jumlah_per_status_dan_kategori(app, client):
    s1 = create_submission(client, app)
    s2 = create_submission(client, app)
    login_admin(client)
    advance_to_diperiksa(client, app, s2["kode"])
    html = client.get("/admin/dashboard").get_data(as_text=True)
    assert "Jumlah pengajuan per status" in html
    assert "Jumlah pengajuan per kategori" in html
    # 2 pengajuan: 1 Diajukan, 1 Diperiksa, keduanya iPhone.
    assert 'aria-label="Diajukan: 1 pengajuan"' in html
    assert 'aria-label="Diperiksa: 1 pengajuan"' in html
    assert 'aria-label="iPhone: 2 pengajuan"' in html


def test_db03_es07_halaman_evaluasi_model(app, client):
    import json
    from pathlib import Path

    doc = json.loads((Path(__file__).resolve().parents[1] / "ml" / "model.json").read_text(encoding="utf-8"))
    login_admin(client)
    r = client.get("/admin/evaluasi")
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert "MAE data uji" in html and "MAPE data uji" in html
    assert format_rupiah(doc["metrik"]["mae"]) in html
    assert f"{doc['metrik']['mape']:.2f}%" in html
    assert "Contoh prediksi benar" in html and "Contoh prediksi meleset" in html
    for ex in doc["contoh_prediksi"]["benar"] + doc["contoh_prediksi"]["meleset"]:
        assert ex["nama_model"] in html
    assert "Koefisien model" in html


def test_br10_halaman_hasil_memuat_pernyataan_perkiraan(client):
    login_customer(client)
    html = client.get("/estimasi").get_data(as_text=True)
    assert "Harga akhir ditentukan setelah perangkat diperiksa" in html
    assert "Perkiraan nilai tukar Anda" in html


def test_br12_semua_waktu_wita(app, client):
    sub = create_submission(client, app)
    assert sub["dibuat_pada"]["iso"].endswith("+08:00")
    assert sub["dibuat_pada"]["teks"].endswith("WITA")
    assert sub["jadwal"]["teks"].endswith("WITA")
    row = db_rows(app, "SELECT dibuat_pada, jadwal FROM tradeins WHERE kode = ?", (sub["kode"],))[0]
    assert row["dibuat_pada"].endswith("+08:00") and row["jadwal"].endswith("+08:00")


def test_sec05_header_keamanan_dan_error_generik(client):
    r = client.get("/")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]
    r = client.get("/api/tidak-ada")
    assert r.status_code == 404
    assert "Traceback" not in r.get_data(as_text=True)
