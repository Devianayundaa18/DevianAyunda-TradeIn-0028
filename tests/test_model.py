"""Uji model AI: dataset dummy, pelatihan ulang, metrik, dan batas prediksi (ES-04, ES-06, ES-07)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ML_DIR = ROOT / "ml"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

import generate_dataset  # noqa: E402
import train_model  # noqa: E402

from app.estimator import estimate  # noqa: E402


def test_katalog_sesuai_data_apple_store():
    """Katalog harus memuat produk nyata dengan harga pasar Apple Store (bukan model dummy lama)."""
    from catalog import DEVICE_MODELS, SUMBER_DATA

    assert "Apple Store" in SUMBER_DATA
    assert len(DEVICE_MODELS) == 103
    assert sum(1 for m in DEVICE_MODELS if m["aktif"]) == 100
    assert sum(1 for m in DEVICE_MODELS if not m["aktif"]) == 3
    lookup = {(m["nama"], m["varian"]): m for m in DEVICE_MODELS}
    # Nama model dummy lama tidak boleh tersisa.
    for fiktif in ["iPad Pro 13 inci (M4)", "iPad Air 11 inci (M2)", "MacBook Air 13 inci (M3)", "iPhone 12"]:
        if fiktif == "iPhone 12":
            assert any(m["nama"] == "iPhone 12" for m in DEVICE_MODELS)  # sekarang model nyata, bukan dummy
        else:
            assert not any(m["nama"] == fiktif for m in DEVICE_MODELS), fiktif

    # Sampel harga pasar bekas & baru Apple Store, 23 Des 2026.
    assert lookup[("iPhone 13", "128 GB")]["harga_dasar"] == 8499000
    assert lookup[("iPhone 13", "128 GB")]["harga_baru"] is None
    assert lookup[("iPhone 16", "128 GB")]["harga_dasar"] == 12999000
    assert lookup[("iPhone 16", "128 GB")]["harga_baru"] == 16419000
    assert lookup[("iPhone 17 Pro Max", "512 GB")]["harga_dasar"] == 26499000
    assert lookup[("iPhone 17 Pro Max", "512 GB")]["harga_baru"] == 29399000
    assert lookup[("iPhone 18 Pro Max", "512 GB")]["harga_dasar"] == 34199000
    assert lookup[("iPhone 18 Pro Max", "512 GB")]["harga_baru"] == 34699000
    assert lookup[("iPad 11 inci (2025)", "Wi-Fi · 128 GB")]["harga_dasar"] == 5999000
    assert lookup[("iPad 11 inci (2025)", "Wi-Fi · 128 GB")]["harga_baru"] == 8669000
    assert lookup[("MacBook Neo 13 inci (2026)", "8/256 GB")]["harga_dasar"] == 10199000
    assert lookup[("MacBook Neo 13 inci (2026)", "8/256 GB")]["harga_baru"] == 12619000
    assert lookup[("MacBook Pro 14 inci (M4, 2024)", "16/1 TB")]["harga_dasar"] == 23999000
    assert all(m["harga_dasar"] > 0 for m in DEVICE_MODELS)
    assert all(m["harga_baru"] is None or m["harga_baru"] > 0 for m in DEVICE_MODELS)
    assert all(m["kategori"] in ("iPhone", "iPad", "MacBook") for m in DEVICE_MODELS)


def test_dataset_dummy_500_baris_deterministik():
    rows1 = generate_dataset.generate()
    rows2 = generate_dataset.generate()
    assert len(rows1) == 500
    assert rows1 == rows2
    assert {"usia_bulan", "kapasitas_gb", "kondisi_layar", "kondisi_bodi", "kondisi_kamera", "battery_health", "kelengkapan", "harga_tukar", "varian", "harga_baru"} <= set(rows1[0].keys())
    # Kondisi lensa kamera hanya bervariasi untuk iPhone; kategori lain selalu 0.
    assert all(r["kondisi_kamera"] == 0 for r in rows1 if r["kategori"] != "iPhone")
    assert {r["kondisi_kamera"] for r in rows1 if r["kategori"] == "iPhone"} == {0, 1, 2, 3}
    # Nilai tukar tidak pernah melebihi harga pasar bekas acuan varian.
    assert all(0 <= r["harga_tukar"] <= r["harga_dasar"] for r in rows1)
    # Rentang fitur valid
    assert all(0 <= r["usia_bulan"] <= 120 for r in rows1)
    assert all(0 <= r["kondisi_layar"] <= 3 and 0 <= r["kondisi_bodi"] <= 3 for r in rows1)
    assert all(0 <= r["battery_health"] <= 100 for r in rows1)
    assert all(0 <= r["harga_tukar"] <= r["harga_dasar"] for r in rows1)
    # Empat pilihan kelengkapan (3 lengkap, 2 hanya kotak, 1 hanya charger, 0 perangkat saja).
    assert {r["kelengkapan"] for r in rows1} == {0, 1, 2, 3}


def test_es06_pelatihan_ulang_menghasilkan_model_dan_metrik(tmp_path):
    dataset = tmp_path / "dataset.csv"
    model_path = tmp_path / "model.json"
    rows = generate_dataset.generate()
    generate_dataset.OUTPUT = dataset
    generate_dataset.main()
    assert dataset.exists()

    doc = train_model.train(dataset_path=dataset, model_path=model_path)
    saved = json.loads(model_path.read_text(encoding="utf-8"))
    assert saved["metrik"]["n_train"] == 400
    assert saved["metrik"]["n_test"] == 100
    assert saved["metrik"]["mape"] <= 10.0, "MAPE data uji harus ≤ 10% (target PRD)"
    assert saved["metrik"]["mae"] > 0
    assert set(saved["koefisien"].keys()) == set(train_model.FEATURES)
    assert len(saved["contoh_prediksi"]["benar"]) == 3
    assert len(saved["contoh_prediksi"]["meleset"]) == 3
    # Contoh meleset punya error lebih besar dari contoh benar.
    assert saved["contoh_prediksi"]["meleset"][0]["selisih"] >= saved["contoh_prediksi"]["benar"][-1]["selisih"]


def test_model_json_di_proyek_valid():
    doc = json.loads((ROOT / "ml" / "model.json").read_text(encoding="utf-8"))
    assert doc["metrik"]["mape"] <= 10.0
    assert doc["dataset"]["baris"] == 500
    assert "Apple Store" in doc["acuan_harga"]["sumber"]
    assert doc["contoh_prediksi"]["benar"][0].get("varian")


def test_es04_estimasi_selalu_dibatasi():
    doc = {
        "nama": "uji", "versi": "1", "fitur": train_model.FEATURES,
        "intercept": 10 ** 12,
        "koefisien": {f: 0.0 for f in train_model.FEATURES},
        "metrik": {"mae": 1000},
    }
    kondisi = {"usia_bulan": 0, "kapasitas_gb": 128, "kondisi_layar": 0, "kondisi_bodi": 0, "battery_health": 100, "kelengkapan": 3}
    hasil = estimate(kondisi, 10_000_000, "iPhone", doc)
    assert hasil["estimasi"] == 10_000_000
    assert hasil["terbatas"] is True
    assert hasil["rentang"]["atas"] <= 10_000_000

    doc["intercept"] = -(10 ** 12)
    hasil = estimate(kondisi, 10_000_000, "iPhone", doc)
    assert hasil["estimasi"] == 0
    assert hasil["rentang"]["bawah"] >= 0


def test_es03_faktor_menjelaskan_arah():
    doc = json.loads((ROOT / "ml" / "model.json").read_text(encoding="utf-8"))
    kondisi = {"usia_bulan": 60, "kapasitas_gb": 128, "kondisi_layar": 2, "kondisi_bodi": 1, "battery_health": 70, "kelengkapan": 0}
    hasil = estimate(kondisi, 8_999_000, "iPhone", doc)
    faktor = {f["kode"]: f for f in hasil["faktor"]}
    assert faktor["usia"]["nilai"] < 0 and faktor["usia"]["keterangan"] == "mengurangi nilai"
    assert faktor["layar"]["nilai"] < 0
    assert faktor["baterai"]["nilai"] < 0
    assert faktor["kelengkapan"]["nilai"] < 0
    assert faktor["harga_dasar"]["arah"] == "dasar"
    assert 0 <= hasil["estimasi"] <= 8_999_000
