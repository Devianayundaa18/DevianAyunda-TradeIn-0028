"""Pelatihan model regresi linear untuk estimator tukar tambah (ES-06, ES-07).

Langkah:
  1. Muat dataset dummy (ml/dataset_dummy.csv) yang harga acuannya adalah
     harga pasar bekas Apple Store per varian (lihat ml/catalog_data.py).
  2. Bagi 80% latih / 20% uji (acak deterministik, seed 42).
  3. Latih LinearRegression (scikit-learn) pada fitur yang dibentuk dari
     harga pasar bekas dan kondisi perangkat.
  4. Hitung MAE, MAPE, RMSE, R2 pada data uji.
  5. Simpan koefisien + metrik + contoh prediksi benar/meleset ke ml/model.json.

Jalankan:  python ml/train_model.py
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from catalog import SUMBER_DATA, TANGGAL_DATA, normalisasi_kapasitas, skor_kelengkapan

BASE_DIR = Path(__file__).resolve().parent
DATASET = BASE_DIR / "dataset_dummy.csv"
MODEL_PATH = BASE_DIR / "model.json"

WITA = timezone(timedelta(hours=8))
SEED = 42
TEST_SIZE = 0.2

# Urutan fitur harus sama dengan yang dipakai backend (app/estimator.py).
FEATURES = [
    "harga_dasar",
    "usia_ternormalisasi",
    "kapasitas_ternormalisasi",
    "kondisi_layar_ternormalisasi",
    "kondisi_bodi_ternormalisasi",
    "kondisi_kamera_ternormalisasi",
    "battery_health_ternormalisasi",
    "kelengkapan_tidak",
]


def build_features(row: dict) -> list[float]:
    base = float(row["harga_dasar"])
    cap_norm = normalisasi_kapasitas(row["kategori"], int(row["kapasitas_gb"]))
    return [
        base,
        base * float(row["usia_bulan"]) / 120.0,
        base * cap_norm,
        base * float(row["kondisi_layar"]) / 3.0,
        base * float(row["kondisi_bodi"]) / 3.0,
        base * float(row.get("kondisi_kamera", 0)) / 3.0,
        base * (1.0 - float(row["battery_health"]) / 100.0),
        # 1 - skor kelengkapan: 0 = lengkap, 0.35 = hanya charger, 0.5 = hanya kotak, 1 = tidak ada
        base * (1.0 - skor_kelengkapan(int(row["kelengkapan"]))),
    ]


def load_dataset(path: Path = DATASET) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for key in (
            "harga_dasar", "usia_bulan", "kapasitas_gb", "kondisi_layar",
            "kondisi_bodi", "battery_health", "kelengkapan", "harga_tukar",
        ):
            r[key] = int(r[key])
        r["kondisi_kamera"] = int(r.get("kondisi_kamera") or 0)
        r["harga_baru"] = int(r["harga_baru"]) if str(r.get("harga_baru", "")).strip() else None
    return rows


def mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    mask = y_true != 0
    return float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)


def train(dataset_path: Path = DATASET, model_path: Path = MODEL_PATH) -> dict:
    rows = load_dataset(dataset_path)
    if len(rows) < 20:
        raise SystemExit("Dataset terlalu kecil untuk dilatih.")

    rng = np.random.default_rng(SEED)
    order = rng.permutation(len(rows))
    n_test = int(round(len(rows) * TEST_SIZE))
    test_idx = set(order[:n_test].tolist())

    train_rows = [r for i, r in enumerate(rows) if i not in test_idx]
    test_rows = [r for i, r in enumerate(rows) if i in test_idx]

    X_train = np.array([build_features(r) for r in train_rows], dtype=float)
    y_train = np.array([r["harga_tukar"] for r in train_rows], dtype=float)
    X_test = np.array([build_features(r) for r in test_rows], dtype=float)
    y_test = np.array([r["harga_tukar"] for r in test_rows], dtype=float)

    reg = LinearRegression()
    reg.fit(X_train, y_train)

    pred_train = np.clip(reg.predict(X_train), 0, y_train * 0 + np.array([r["harga_dasar"] for r in train_rows]))
    pred_test_raw = reg.predict(X_test)
    base_test = np.array([r["harga_dasar"] for r in test_rows], dtype=float)
    pred_test = np.clip(pred_test_raw, 0, base_test)

    metrics = {
        "mae": round(float(mean_absolute_error(y_test, pred_test)), 2),
        "mape": round(mape(y_test, pred_test), 4),
        "rmse": round(float(np.sqrt(mean_squared_error(y_test, pred_test))), 2),
        "r2": round(float(r2_score(y_test, pred_test)), 4),
        "n_train": len(train_rows),
        "n_test": len(test_rows),
        "mae_train": round(float(mean_absolute_error(y_train, pred_train)), 2),
        "mape_train": round(mape(y_train, pred_train), 4),
    }

    # Contoh prediksi benar (error terkecil) dan meleset (error terbesar).
    scored = []
    for r, y_true, y_pred in zip(test_rows, y_test, pred_test):
        abs_err = abs(float(y_true) - float(y_pred))
        pct_err = abs_err / float(y_true) * 100.0 if y_true else 0.0
        scored.append(
            {
                "nama_model": r["nama_model"],
                "kategori": r["kategori"],
                "varian": r.get("varian", ""),
                "harga_dasar": r["harga_dasar"],
                "harga_baru": r.get("harga_baru"),
                "usia_bulan": r["usia_bulan"],
                "kapasitas_gb": r["kapasitas_gb"],
                "kondisi_layar": r["kondisi_layar"],
                "kondisi_bodi": r["kondisi_bodi"],
                "kondisi_kamera": r.get("kondisi_kamera", 0),
                "battery_health": r["battery_health"],
                "kelengkapan": r["kelengkapan"],
                "aktual": int(y_true),
                "prediksi": int(round(float(y_pred))),
                "selisih": int(round(abs_err)),
                "persen_selisih": round(pct_err, 2),
            }
        )
    scored.sort(key=lambda x: x["selisih"])
    examples_accurate = scored[:3]
    scored.sort(key=lambda x: x["selisih"], reverse=True)
    examples_missed = scored[:3]

    model_doc = {
        "nama": "Trade-In Linear Regression",
        "versi": "1.0",
        "dibuat_pada": datetime.now(WITA).isoformat(timespec="seconds"),
        "metode": "LinearRegression (scikit-learn)",
        "fitur": FEATURES,
        "intercept": float(reg.intercept_),
        "koefisien": {name: float(coef) for name, coef in zip(FEATURES, reg.coef_)},
        "batas": {"minimum": 0, "maksimum": "harga_dasar (harga pasar bekas varian)"},
        "acuan_harga": {
            "dasar": "Harga pasar bekas varian (Apple Store)",
            "harga_baru": "Harga pasar baru varian (Apple Store), bila tersedia",
            "sumber": SUMBER_DATA,
            "tanggal_data": TANGGAL_DATA,
        },
        "metrik": metrics,
        "contoh_prediksi": {
            "benar": examples_accurate,
            "meleset": examples_missed,
        },
        "dataset": {
            "baris": len(rows),
            "sumber": "ml/dataset_dummy.csv",
            "seed": SEED,
            "pembagian": f"{int((1 - TEST_SIZE) * 100)}/{int(TEST_SIZE * 100)}",
            "catatan": (
                "Target dummy disimulasikan dari harga pasar bekas Apple Store per varian "
                "(rasio trade-in toko 85%) + penyesuaian usia/kondisi + derau acak. "
                "Harga pasar dapat berubah sewaktu-waktu."
            ),
        },
    }

    model_path.write_text(json.dumps(model_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    # Salinan modul Python untuk fallback deploy serverless (mis. Vercel) bila
    # ml/model.json tidak ikut ter-bundle. Sumber utama tetap ml/model.json.
    embedded_path = model_path.parent / "model_embedded.py"
    embedded_path.write_text(
        '"""Salinan otomatis ml/model.json sebagai modul Python (fallback deploy serverless).\n\n'
        'Dihasilkan oleh ml/train_model.py — jangan diedit manual.\n"""\n'
        "import json\n\n"
        f"MODEL_JSON = {json.dumps(model_doc, ensure_ascii=False)!r}\n"
        "MODEL_DOC = json.loads(MODEL_JSON)\n",
        encoding="utf-8",
    )
    return model_doc


def main() -> None:
    doc = train()
    m = doc["metrik"]
    print("=" * 58)
    print("SELESAI MELATIH MODEL REGRESI LINEAR")
    print("=" * 58)
    print(f"Dataset          : {doc['dataset']['baris']} baris ({doc['dataset']['pembagian']} latih/uji)")
    print(f"Latih / Uji      : {m['n_train']} / {m['n_test']} baris")
    print(f"MAE (uji)        : Rp {m['mae']:,.0f}".replace(",", "."))
    print(f"MAPE (uji)       : {m['mape']:.2f}%")
    print(f"RMSE (uji)       : Rp {m['rmse']:,.0f}".replace(",", "."))
    print(f"R2 (uji)         : {m['r2']:.4f}")
    print(f"MAE / MAPE latih : Rp {m['mae_train']:,.0f} / {m['mape_train']:.2f}%".replace(",", "."))
    print(f"Model tersimpan  : {MODEL_PATH}")
    print("-" * 58)
    print("Contoh prediksi BENAR (error terkecil):")
    for e in doc["contoh_prediksi"]["benar"]:
        print(f"  {e['nama_model']} | aktual Rp {e['aktual']:,} | prediksi Rp {e['prediksi']:,} | selisih {e['persen_selisih']}%".replace(",", "."))
    print("Contoh prediksi MELESET (error terbesar):")
    for e in doc["contoh_prediksi"]["meleset"]:
        print(f"  {e['nama_model']} | aktual Rp {e['aktual']:,} | prediksi Rp {e['prediksi']:,} | selisih {e['persen_selisih']}%".replace(",", "."))


if __name__ == "__main__":
    main()
