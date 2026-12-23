"""Katalog perangkat & konstanta model untuk Apple Trade-In Estimator.

Sumber harga: Apple Store (https://www.apple.com/), harga pasar bekas dan
harga pasar baru per varian, diakses 23 Desember 2026. Data katalog ada di
`catalog_data.py`.

Istilah:
- `harga_dasar` : harga pasar BEKAS untuk varian tersebut (batas atas estimasi).
- `harga_baru`  : harga pasar BARU bila model masih dijual baru (None bila tidak tersedia).
- `varian`      : kapasitas/konfigurasi, mis. "128 GB", "Wi-Fi · 256 GB", "16/1 TB".
"""
from __future__ import annotations

try:  # sebagai paket `ml.catalog`
    from .catalog_data import DEVICE_MODELS, DIPERBARUI, SUMBER_DATA, TANGGAL_DATA
except ImportError:  # dijalankan langsung dari folder ml/
    from catalog_data import DEVICE_MODELS, DIPERBARUI, SUMBER_DATA, TANGGAL_DATA

KATEGORI = ["iPhone", "iPad", "MacBook"]

KAPASITAS_PER_KATEGORI = {
    kat: sorted({m["kapasitas_gb"] for m in DEVICE_MODELS if m["kategori"] == kat})
    for kat in KATEGORI
}
KAPASITAS_MIN = {kat: min(v) for kat, v in KAPASITAS_PER_KATEGORI.items()}
KAPASITAS_MAX = {kat: max(v) for kat, v in KAPASITAS_PER_KATEGORI.items()}


def normalisasi_kapasitas(kategori: str, kapasitas_gb: int) -> float:
    """Normalisasi kapasitas 0..1 relatif terhadap rentang katalog kategorinya."""
    lo, hi = KAPASITAS_MIN[kategori], KAPASITAS_MAX[kategori]
    if hi == lo:
        return 0.0
    return (float(kapasitas_gb) - lo) / (hi - lo)


# 0 = kondisi terbaik. Disepakati pada screening PRD.
KONDISI_LAYAR = {
    0: "Mulus",
    1: "Lecet halus",
    2: "Retak atau goresan dalam",
    3: "Rusak parah / tidak berfungsi",
}
KONDISI_BODI = {
    0: "Mulus",
    1: "Lecet halus",
    2: "Penyok atau baret dalam",
    3: "Rusak parah",
}
# Kondisi lensa kamera (khusus kategori iPhone), skala 0 = terbaik s.d. 3 = terburuk.
KONDISI_KAMERA = {
    0: "Mulus",
    1: "Lecet halus",
    2: "Retak atau goresan dalam",
    3: "Rusak parah",
}
KELENGKAPAN = {
    3: "Lengkap (kotak dan charger)",
    2: "Hanya kotak",
    1: "Hanya charger",
    0: "Tidak lengkap (perangkat saja)",
}
# Skor kelengkapan 0..1 untuk fitur model (1 = paling lengkap).
KELENGKAPAN_SKOR = {3: 1.0, 2: 0.5, 1: 0.65, 0: 0.0}


def skor_kelengkapan(kode: int) -> float:
    return KELENGKAPAN_SKOR[int(kode)]

# Dummy admin seed.
DEFAULT_ADMIN = {
    "nama": "Admin Demo Store",
    "email": "admin@demo.test",
    "password": "AdminDemo#2026",
}
