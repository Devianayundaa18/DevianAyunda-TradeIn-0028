"""Skrip pembuatan dataset dummy 500 baris (ES-06).

Harga acuan (harga pasar bekas varian) berasal dari katalog harga pasar
Apple Store 23 Desember 2026 (`ml/catalog_data.py`). Nilai tukar tambah
disimulasikan dari harga pasar bekas dikali rasio trade-in toko dan
penyesuaian usia/kondisi, ditambah derau acak.

Jalankan:  python ml/generate_dataset.py
Output :  ml/dataset_dummy.csv
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

from catalog import DEVICE_MODELS, skor_kelengkapan

SEED = 42
N_ROWS = 500
OUTPUT = Path(__file__).resolve().parent / "dataset_dummy.csv"

# Asumsi model (dijelaskan di README & halaman evaluasi):
# - Harga pasar bekas Apple Store adalah harga jual retail unit bekas kondisi baik.
# - Toko memberi nilai tukar tambah ~85% dari harga pasar bekas untuk unit kondisi terbaik.
# - Usia, layar, bodi, battery health, dan kelengkapan menyesuaikan dari acuan tersebut.
# - Kelengkapan: lengkap (kotak+charger) skor 1; hanya charger 0,65; hanya kotak 0,5;
#   perangkat saja 0. Kekurangan kelengkapan mengurangi maksimum 4% dari nilai acuan.
# - Kapasitas sudah tercermin pada harga pasar bekas tiap varian (tidak dihitung dua kali).
TRADEIN_BASE_RATIO = 0.85
AGE_MAX_DEP = 0.10
SCREEN_DEP = {0: 0.00, 1: 0.05, 2: 0.12, 3: 0.22}
BODY_DEP = {0: 0.00, 1: 0.03, 2: 0.08, 3: 0.15}
# Kondisi lensa kamera hanya untuk iPhone: 0% / −4% / −10% / −18%.
CAMERA_DEP = {0: 0.00, 1: 0.04, 2: 0.10, 3: 0.18}
BATTERY_REF = 85
BATTERY_DEP_PER_POINT = 0.002
INCOMPLETE_DEP = 0.04  # pengurangan maksimum bila kelengkapan tidak ada sama sekali
NOISE_SD = 0.015  # relatif terhadap nilai teoretis


def nilai_teoretis(harga_bekas: int, usia: int, layar: int, bodi: int,
                   baterai: int, kelengkapan: int, kamera: int = 0,
                   kategori: str = "iPhone") -> float:
    age_dep = min(max(usia, 0), 120) / 120 * AGE_MAX_DEP
    battery_dep = max(0, BATTERY_REF - baterai) * BATTERY_DEP_PER_POINT
    completeness_dep = INCOMPLETE_DEP * (1.0 - skor_kelengkapan(kelengkapan))
    camera_dep = CAMERA_DEP[kamera] if kategori == "iPhone" else 0.0
    factor = (
        1.0
        - age_dep
        - SCREEN_DEP[layar]
        - BODY_DEP[bodi]
        - camera_dep
        - battery_dep
        - completeness_dep
    )
    return harga_bekas * TRADEIN_BASE_RATIO * factor


def generate(seed: int = SEED, n_rows: int = N_ROWS) -> list[dict]:
    rng = random.Random(seed)
    rows: list[dict] = []
    for _ in range(n_rows):
        idx = rng.randrange(len(DEVICE_MODELS))
        model = DEVICE_MODELS[idx]
        kategori = model["kategori"]
        kapasitas = model["kapasitas_gb"]
        usia = rng.randint(0, 120)
        layar = rng.choices([0, 1, 2, 3], weights=[34, 30, 21, 15])[0]
        bodi = rng.choices([0, 1, 2, 3], weights=[36, 30, 20, 14])[0]
        baterai = rng.randint(55, 100)
        kelengkapan = rng.choices([3, 2, 1, 0], weights=[55, 15, 15, 15])[0]
        # Kondisi lensa kamera hanya untuk iPhone; kategori lain selalu 0 (tidak berlaku).
        kamera = rng.choices([0, 1, 2, 3], weights=[40, 28, 20, 12])[0] if kategori == "iPhone" else 0

        teoretis = nilai_teoretis(
            model["harga_dasar"], usia, layar, bodi, baterai, kelengkapan,
            kamera=kamera, kategori=kategori,
        )
        noisy = teoretis * (1 + rng.gauss(0, NOISE_SD))
        harga = int(round(max(0, min(model["harga_dasar"], noisy))))

        rows.append(
            {
                "device_model_id": idx + 1,
                "nama_model": model["nama"],
                "kategori": kategori,
                "varian": model["varian"],
                "harga_dasar": model["harga_dasar"],
                "harga_baru": "" if model["harga_baru"] is None else model["harga_baru"],
                "usia_bulan": usia,
                "kapasitas_gb": kapasitas,
                "kondisi_layar": layar,
                "kondisi_bodi": bodi,
                "kondisi_kamera": kamera,
                "battery_health": baterai,
                "kelengkapan": kelengkapan,
                "harga_tukar": harga,
            }
        )
    return rows


def main() -> None:
    rows = generate()
    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Dataset dummy ditulis: {OUTPUT}")
    print(f"Jumlah baris: {len(rows)} | seed: {SEED} | katalog: {len(DEVICE_MODELS)} varian")


if __name__ == "__main__":
    main()
