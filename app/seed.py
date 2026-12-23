"""Seed pengajuan demo (data pelanggan dummy) agar dashboard dan daftar admin langsung terisi.

Harga model mengikuti katalog harga pasar Apple Store (lihat ml/catalog_data.py).
"""
from __future__ import annotations

from datetime import timedelta

from flask import current_app

from .db import connect
from .estimator import ModelUnavailable, estimate
from .services import change_status, create_tradein, nama_aktor
from .timeutil import now_wita

# (model, varian, usia, layar, bodi, baterai, lengkap, nama, kontak, hari_lalu, status, faktor_harga, alasan, opsi)
DEMO = [
    ("iPhone 16", "128 GB", 6, 0, 0, 96, 3, "Putu Ayu Lestari", "putu.ayu@contoh.test", 0, "diajukan", None, None, {}),
    ("MacBook Air 15 inci (M3, 2024)", "8/256 GB", 14, 1, 0, 88, 3, "Made Wirawan", "081234560011", 1, "diajukan", None, None, {}),
    ("iPad Air 11 inci (M2, 2024)", "Wi-Fi · 128 GB", 8, 0, 1, 92, 3, "Ni Luh Sari", "niluh.sari@contoh.test", 2, "diajukan", None, None, {}),
    ("iPhone 15", "128 GB", 22, 1, 1, 84, 2, "I Komang Adi", "081234560012", 3, "diperiksa", None, None, {}),
    ("iPhone 16 Pro", "256 GB", 10, 0, 0, 91, 1, "Dewa Ayu Kartika", "dewa.kartika@contoh.test", 2, "diperiksa", 0.96, None, {}),
    ("iPad 11 inci (2025)", "Wi-Fi · 128 GB", 18, 1, 1, 80, 0, "Budi Santoso", "budi.santoso@contoh.test", 5, "disetujui", 0.97, None, {}),
    ("iPhone 14", "256 GB", 30, 0, 1, 87, 3, "Siti Rahma", "081234560013", 4, "disetujui", 1.02, None, {}),
    ("iPhone 16 Pro Max", "512 GB", 7, 0, 0, 99, 3, "Andi Wijaya", "andi.wijaya@contoh.test", 9, "selesai", 0.98, None, {}),
    ("MacBook Pro 14 inci (M4, 2024)", "16/1 TB", 20, 1, 0, 90, 3, "Dewi Lestari", "081234560014", 8, "selesai", 1.04, None, {}),
    ("iPhone 13", "128 GB", 36, 1, 2, 78, 0, "Rizky Pratama", "rizky.pratama@contoh.test", 7, "selesai", 0.89,
     "Layar tergores lebih dalam dari yang dilaporkan dan kelengkapan tidak lengkap.", {}),
    ("iPad Pro 13 inci (M4, 2024)", "Wi-Fi · 256 GB", 14, 0, 1, 93, 3, "Kadek Dwi Permana", "081234560015", 6, "selesai", 1.13,
     "Saat diperiksa, layar ternyata mulus dan kelengkapan lengkap.", {}),
    ("iPhone 16", "256 GB", 12, 2, 1, 75, 3, "Komang Tri Utami", "komang.tri@contoh.test", 5, "selesai", 0.86,
     "Layar retak halus dan battery health di bawah perkiraan awal.", {}),
    ("iPhone 14", "128 GB", 48, 3, 2, 70, 0, "Wayan Sudarma", "081234560016", 6, "ditolak", None,
     "Perangkat tidak layak: layar rusak parah dan tidak dapat dinyalakan.", {}),
    ("iPhone 15", "256 GB", 26, 1, 1, 85, 3, "Luh Gede Intan", "luh.intan@contoh.test", 4, "ditolak", 0.93,
     "Pelanggan menolak harga akhir setelah pemeriksaan.", {}),
    ("iPad 11 inci (2025)", "Wi-Fi · 128 GB", 10, 0, 0, 95, 3, "Ketut Agus Saputra", "081234560017", 3, "dibatalkan", None,
     "Dibatalkan oleh pelanggan.", {"batal_oleh": "pelanggan"}),
    ("MacBook Air 13,6 inci (M2, 2022)", "8/256 GB", 16, 1, 1, 86, 3, "Ni Komang Sri", "komang.sri@contoh.test", 2, "dibatalkan", None,
     "Dibatalkan oleh admin toko.", {"batal_oleh": "admin"}),
]


def seed_demo_tradeins() -> None:
    if not current_app.config.get("SEED_DEMO", True):
        return
    conn_admin = connect(current_app.config["DATABASE"])
    try:
        count = conn_admin.execute("SELECT COUNT(*) FROM tradeins").fetchone()[0]
        if count > 0:
            return
    finally:
        conn_admin.close()

    store = current_app.extensions["model_store"]
    try:
        doc = store.load()
    except ModelUnavailable:
        return  # Aplikasi tetap jalan tanpa data demo bila model belum ada.

    now = now_wita()
    conn_admin = connect(current_app.config["DATABASE"])
    try:
        admin_row = conn_admin.execute("SELECT * FROM admins ORDER BY id LIMIT 1").fetchone()
        admin_name = nama_aktor(admin_row["nama"]) if admin_row else "Admin: Admin Demo Store"

        for idx, spec in enumerate(DEMO):
            (model_nama, varian, usia, layar, bodi, baterai, lengkap,
             nama, kontak, hari_lalu, status_akhir, faktor, alasan, opsi) = spec
            conn = connect(current_app.config["DATABASE"])
            try:
                model_row = conn.execute(
                    "SELECT * FROM device_models WHERE nama = ? AND varian = ?", (model_nama, varian)
                ).fetchone()
                if model_row is None:
                    continue
                kondisi = {
                    "usia_bulan": usia, "kapasitas_gb": model_row["kapasitas_gb"], "kondisi_layar": layar,
                    "kondisi_bodi": bodi, "battery_health": baterai, "kelengkapan": lengkap,
                    "kondisi_kamera": opsi.get("kamera", 0) if model_row["kategori"] == "iPhone" else 0,
                }
                estimasi = estimate(kondisi, model_row["harga_dasar"], model_row["kategori"], doc)["estimasi"]
                t0 = now - timedelta(days=hari_lalu, hours=2 + (idx % 5))
                t0 = t0.replace(minute=(idx * 7) % 60)
                sub = {
                    "nama_pelanggan": nama,
                    "kontak": kontak,
                    "jadwal": t0 + timedelta(days=2, hours=1 + (idx % 4)),
                }
                row, _ = create_tradein(
                    conn, model_row=model_row, kondisi=kondisi, sub=sub,
                    estimasi=estimasi, idempotency_key=f"seed-demo-{idx + 1:04d}",
                    now=t0, oleh="pelanggan",
                    kode=f"TI-{t0.year}-{idx + 1:04d}",  # kode demo seed deterministik untuk contoh pelacakan
                )
                if status_akhir == "diajukan":
                    continue
                t1 = t0 + timedelta(hours=3)
                if status_akhir == "dibatalkan":
                    oleh = "pelanggan" if opsi.get("batal_oleh") == "pelanggan" else admin_name
                    change_status(conn, row, "dibatalkan", oleh, alasan, now=t1,
                                  actor="pelanggan" if opsi.get("batal_oleh") == "pelanggan" else "admin")
                    continue

                row = change_status(conn, row, "diperiksa", admin_name, "Perangkat mulai diperiksa.", now=t1)
                harga = None
                if faktor is not None:
                    harga = int(round(estimasi * faktor))
                    conn.execute(
                        "UPDATE tradeins SET harga_akhir = ?, alasan_selisih = ? WHERE id = ?",
                        (harga, alasan, row["id"]),
                    )
                    row = conn.execute("SELECT * FROM tradeins WHERE id = ?", (row["id"],)).fetchone()

                if status_akhir == "diperiksa":
                    continue

                t2 = t1 + timedelta(hours=2)
                if status_akhir == "disetujui":
                    row = change_status(conn, row, "disetujui", admin_name,
                                        "Harga akhir diterima pelanggan.", now=t2)
                elif status_akhir == "ditolak":
                    row = change_status(conn, row, "ditolak", admin_name, alasan, now=t2)
                elif status_akhir == "selesai":
                    row = change_status(conn, row, "disetujui", admin_name,
                                        "Harga akhir diterima pelanggan.", now=t2)
                    change_status(conn, row, "selesai", admin_name,
                                  "Serah terima perangkat dan harga akhir tercatat.",
                                  now=t2 + timedelta(hours=1))
            finally:
                conn.close()
    finally:
        conn_admin.close()
