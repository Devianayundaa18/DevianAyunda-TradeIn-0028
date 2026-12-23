"""Estimator harga: memuat ml/model.json dan menghitung regresi linear.

Backend web membaca koefisien dari model.json (tidak memanggil server Python
terpisah saat runtime). Jika model.json hilang/rusak, estimator melempar
ModelUnavailable dan bagian lain aplikasi tetap berjalan.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ml.catalog import normalisasi_kapasitas, skor_kelengkapan

FEATURE_LABELS = {
    "harga_dasar": "Harga pasar bekas",
    "usia_ternormalisasi": "Usia perangkat",
    "kapasitas_ternormalisasi": "Kapasitas penyimpanan",
    "kondisi_layar_ternormalisasi": "Kondisi layar",
    "kondisi_bodi_ternormalisasi": "Kondisi bodi",
    "kondisi_kamera_ternormalisasi": "Kondisi lensa kamera",
    "battery_health_ternormalisasi": "Battery health",
    "kelengkapan_tidak": "Kelengkapan",
}

FACTOR_ORDER = [
    ("usia_ternormalisasi", "usia", "Usia perangkat"),
    ("kapasitas_ternormalisasi", "kapasitas", "Kapasitas penyimpanan"),
    ("kondisi_layar_ternormalisasi", "layar", "Kondisi layar"),
    ("kondisi_bodi_ternormalisasi", "bodi", "Kondisi bodi"),
    ("kondisi_kamera_ternormalisasi", "kamera", "Kondisi lensa kamera"),
    ("battery_health_ternormalisasi", "baterai", "Battery health"),
    ("kelengkapan_tidak", "kelengkapan", "Kelengkapan (kotak & charger)"),
]


class ModelUnavailable(Exception):
    """model.json tidak ada, tidak terbaca, atau tidak valid."""


class ModelStore:
    """Cache model.json berdasarkan waktu modifikasi berkas."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._mtime: float | None = None
        self._doc: dict | None = None

    def load(self) -> dict:
        try:
            mtime = os.path.getmtime(self.path)
        except OSError as exc:
            # Fallback khusus deploy serverless (Vercel): pakai salinan modul
            # Python bila berkas model.json tidak ikut ter-bundle.
            if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
                try:
                    from ml.model_embedded import MODEL_DOC

                    self._validate(MODEL_DOC)
                    self._doc, self._mtime = MODEL_DOC, None
                    return self._doc
                except Exception:
                    pass
            raise ModelUnavailable("model.json tidak ditemukan") from exc
        if self._doc is None or self._mtime != mtime:
            try:
                doc = json.loads(self.path.read_text(encoding="utf-8"))
                self._validate(doc)
            except ModelUnavailable:
                self._doc, self._mtime = None, None
                raise
            except Exception as exc:  # JSON rusak, encoding salah, dsb.
                self._doc, self._mtime = None, None
                raise ModelUnavailable("model.json tidak dapat dibaca") from exc
            self._doc, self._mtime = doc, mtime
        return self._doc

    @staticmethod
    def _validate(doc: dict) -> None:
        if not isinstance(doc, dict):
            raise ModelUnavailable("struktur model tidak valid")
        koef = doc.get("koefisien")
        fitur = doc.get("fitur")
        if not isinstance(koef, dict) or not isinstance(fitur, list):
            raise ModelUnavailable("koefisien model tidak lengkap")
        if "intercept" not in doc:
            raise ModelUnavailable("intercept model tidak ada")
        for name in fitur:
            if name not in koef or not isinstance(koef[name], (int, float)):
                raise ModelUnavailable(f"koefisien {name} tidak valid")
        float(doc["intercept"])
        mae = doc.get("metrik", {}).get("mae")
        if not isinstance(mae, (int, float)):
            raise ModelUnavailable("MAE model tidak ada")


def build_features(data: dict, harga_dasar: int, kategori: str) -> dict[str, float]:
    base = float(harga_dasar)
    cap_norm = normalisasi_kapasitas(kategori, int(data["kapasitas_gb"]))
    return {
        "harga_dasar": base,
        "usia_ternormalisasi": base * float(data["usia_bulan"]) / 120.0,
        "kapasitas_ternormalisasi": base * cap_norm,
        "kondisi_layar_ternormalisasi": base * float(data["kondisi_layar"]) / 3.0,
        "kondisi_bodi_ternormalisasi": base * float(data["kondisi_bodi"]) / 3.0,
        # Kondisi lensa kamera hanya berlaku untuk iPhone; kategori lain 0.
        "kondisi_kamera_ternormalisasi": base * float(data.get("kondisi_kamera", 0)) / 3.0,
        "battery_health_ternormalisasi": base * (1.0 - float(data["battery_health"]) / 100.0),
        "kelengkapan_tidak": base * (1.0 - skor_kelengkapan(int(data["kelengkapan"]))),
    }


def _keterangan(amount: float, threshold: float) -> str:
    if amount < -threshold:
        return "mengurangi nilai"
    if amount > threshold:
        return "menambah nilai"
    return "tidak berpengaruh signifikan"


def estimate(data: dict, harga_dasar: int, kategori: str, model_doc: dict) -> dict:
    """Hitung estimasi, rentang, dan kontribusi faktor. `data` sudah tervalidasi.

    `harga_dasar` adalah harga pasar bekas varian (batas atas estimasi).
    """
    fitur = build_features(data, harga_dasar, kategori)
    koef = model_doc["koefisien"]
    intercept = float(model_doc["intercept"])

    raw = intercept + sum(float(koef[name]) * value for name, value in fitur.items())
    est = int(round(min(max(raw, 0.0), float(harga_dasar))))

    mae = float(model_doc["metrik"]["mae"])
    bawah = int(round(max(0.0, est - mae)))
    atas = int(round(min(float(harga_dasar), est + mae)))

    harga_dasar_amount = intercept + float(koef["harga_dasar"]) * fitur["harga_dasar"]
    faktor = [
        {
            "kode": "harga_dasar",
            "label": FEATURE_LABELS["harga_dasar"],
            "nilai": int(round(harga_dasar_amount)),
            "arah": "dasar",
            "keterangan": "nilai awal sebelum penyesuaian usia dan kondisi",
        }
    ]
    # Dampak di bawah 0,05% harga pasar dianggap tidak signifikan (mis. kapasitas
    # yang sudah tercermin pada harga pasar bekas tiap varian).
    threshold = max(500.0, 0.0005 * float(harga_dasar))
    for fitur_name, kode, label in FACTOR_ORDER:
        amount = float(koef[fitur_name]) * fitur[fitur_name]
        arah = "naik" if amount > threshold else ("turun" if amount < -threshold else "netral")
        faktor.append(
            {
                "kode": kode,
                "label": label,
                "nilai": int(round(amount)),
                "arah": arah,
                "keterangan": _keterangan(amount, threshold),
            }
        )

    return {
        "estimasi": est,
        "rentang": {"bawah": bawah, "atas": atas, "mae": int(round(mae))},
        "faktor": faktor,
        "terbatas": bool(raw < 0 or raw > harga_dasar),
        "disclaimer": "Perkiraan nilai tukar Anda. Harga akhir ditentukan setelah perangkat diperiksa.",
        "model": {"nama": model_doc.get("nama", "Trade-In Linear Regression"), "versi": model_doc.get("versi", "1.0")},
    }
