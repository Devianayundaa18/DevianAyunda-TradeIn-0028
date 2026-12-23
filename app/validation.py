"""Validasi input di sisi server (SEC-05, BR-02, BR-12, PG-01)."""
from __future__ import annotations

import re
from datetime import datetime

from .timeutil import now_wita, parse_local_input

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PHONE_ALLOWED_RE = re.compile(r"^[0-9+\-\s().]+$")
KODE_RE = re.compile(r"^TI-\d{4}-[A-Z0-9]{4,}$")


def _to_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        return None
    if isinstance(value, str):
        s = value.strip()
        if re.fullmatch(r"-?\d+", s):
            return int(s)
    return None


def normalize_contact(value: str) -> str:
    value = (value or "").strip()
    if "@" in value:
        return value.lower()
    digits = re.sub(r"\D", "", value)
    return digits


def is_valid_contact(value: str) -> bool:
    value = (value or "").strip()
    if not value or len(value) > 120:
        return False
    if "@" in value:
        return bool(EMAIL_RE.fullmatch(value))
    if not PHONE_ALLOWED_RE.fullmatch(value):
        return False
    digits = re.sub(r"\D", "", value)
    return 8 <= len(digits) <= 15


def normalize_code(value: str) -> str:
    return (value or "").strip().upper()


def validate_condition(data: dict, model_row) -> tuple[dict, dict, str | None]:
    """Validasi input kondisi. Mengembalikan (clean, errors, special_code).

    model_row: sqlite3.Row / dict model perangkat yang dipilih (atau None).
    special_code: 'MODEL_TIDAK_AKTIF' bila model ada tetapi nonaktif.
    """
    errors: dict[str, str] = {}
    clean: dict = {}
    special: str | None = None

    if model_row is None:
        errors["model_id"] = "Model perangkat tidak ditemukan."
        return clean, errors, special
    if not model_row["aktif"]:
        special = "MODEL_TIDAK_AKTIF"
        errors["model_id"] = "Model yang dipilih sudah tidak tersedia. Silakan pilih model lain yang aktif."

    clean["model_id"] = model_row["id"]

    usia = _to_int(data.get("usia_bulan"))
    if usia is None or not (0 <= usia <= 120):
        errors["usia_bulan"] = "Usia perangkat harus antara 0 dan 120 bulan."
    else:
        clean["usia_bulan"] = usia

    kapasitas = _to_int(data.get("kapasitas_gb"))
    if kapasitas is None or kapasitas != model_row["kapasitas_gb"]:
        errors["kapasitas_gb"] = "Kapasitas tidak sesuai dengan varian model yang dipilih."
    else:
        clean["kapasitas_gb"] = kapasitas

    layar = _to_int(data.get("kondisi_layar"))
    if layar is None or layar not in (0, 1, 2, 3):
        errors["kondisi_layar"] = "Pilih kondisi layar."
    else:
        clean["kondisi_layar"] = layar

    bodi = _to_int(data.get("kondisi_bodi"))
    if bodi is None or bodi not in (0, 1, 2, 3):
        errors["kondisi_bodi"] = "Pilih kondisi bodi."
    else:
        clean["kondisi_bodi"] = bodi

    # Kondisi lensa kamera hanya untuk kategori iPhone; kategori lain selalu 0.
    if model_row["kategori"] == "iPhone":
        kamera = _to_int(data.get("kondisi_kamera"))
        if kamera is None or kamera not in (0, 1, 2, 3):
            errors["kondisi_kamera"] = "Pilih kondisi lensa kamera."
        else:
            clean["kondisi_kamera"] = kamera
    else:
        clean["kondisi_kamera"] = 0

    battery = _to_int(data.get("battery_health"))
    if battery is None or not (0 <= battery <= 100):
        errors["battery_health"] = "Battery health harus antara 0 dan 100."
    else:
        clean["battery_health"] = battery

    kelengkapan_raw = data.get("kelengkapan")
    if isinstance(kelengkapan_raw, bool):
        kelengkapan = 1 if kelengkapan_raw else 0
    else:
        kelengkapan = _to_int(kelengkapan_raw)
    if kelengkapan not in (0, 1, 2, 3):
        errors["kelengkapan"] = "Pilih kelengkapan perangkat."
    else:
        clean["kelengkapan"] = kelengkapan

    return clean, errors, special


def validate_submission(data: dict) -> tuple[dict, dict]:
    errors: dict[str, str] = {}
    clean: dict = {}

    nama = (data.get("nama_pelanggan") or "").strip() if isinstance(data.get("nama_pelanggan"), str) else ""
    if not (2 <= len(nama) <= 80):
        errors["nama_pelanggan"] = "Nama wajib diisi (2–80 karakter)."
    else:
        clean["nama_pelanggan"] = nama

    kontak = data.get("kontak") if isinstance(data.get("kontak"), str) else ""
    if not is_valid_contact(kontak):
        errors["kontak"] = "Masukkan email atau nomor telepon yang valid."
    else:
        clean["kontak"] = kontak.strip()

    jadwal_raw = data.get("jadwal")
    jadwal = parse_local_input(jadwal_raw) if isinstance(jadwal_raw, str) else None
    if jadwal is None:
        errors["jadwal"] = "Jadwal kunjungan wajib diisi."
    else:
        now = now_wita()
        if jadwal <= now:
            errors["jadwal"] = "Jadwal kunjungan harus di masa depan."
        elif (jadwal - now).days > 60:
            errors["jadwal"] = "Jadwal kunjungan maksimal 60 hari dari sekarang."
        else:
            clean["jadwal"] = jadwal

    key = data.get("idempotency_key")
    if not isinstance(key, str) or not (8 <= len(key.strip()) <= 100):
        errors["idempotency_key"] = "idempotency_key wajib diisi (8–100 karakter)."
    else:
        clean["idempotency_key"] = key.strip()

    return clean, errors


def parse_final_price(data: dict, estimasi: int) -> tuple[dict, dict]:
    """Validasi harga akhir (BR-06): bilangan bulat >= 0; alasan wajib bila selisih > 10%."""
    errors: dict[str, str] = {}
    clean: dict = {}

    harga = _to_int(data.get("harga_akhir"))
    if harga is None or harga < 0:
        errors["harga_akhir"] = "Harga akhir harus berupa bilangan bulat rupiah, minimal 0."
    elif harga > 0 and harga > 10_000_000_000:
        errors["harga_akhir"] = "Harga akhir tidak masuk akal."
    else:
        clean["harga_akhir"] = harga

    alasan = data.get("alasan_selisih") if isinstance(data.get("alasan_selisih"), str) else ""
    alasan = alasan.strip()
    if len(alasan) > 500:
        errors["alasan_selisih"] = "Alasan maksimal 500 karakter."

    if "harga_akhir" in clean:
        harga = clean["harga_akhir"]
        if estimasi > 0:
            selisih_persen = abs(harga - estimasi) / estimasi * 100.0
        else:
            selisih_persen = 0.0 if harga == 0 else 100.0
        clean["selisih_persen"] = round(selisih_persen, 2)
        if selisih_persen > 10.0 and not alasan:
            errors["alasan_selisih"] = "Selisih dari estimasi cukup besar. Tulis alasan perubahan harga."
        clean["alasan_selisih"] = alasan or None
    return clean, errors


def parse_model_form(data: dict) -> tuple[dict, dict]:
    from ml.catalog import KATEGORI

    errors: dict[str, str] = {}
    clean: dict = {}

    nama = data.get("nama") if isinstance(data.get("nama"), str) else ""
    nama = " ".join(nama.split())
    if not (2 <= len(nama) <= 80):
        errors["nama"] = "Nama model wajib diisi (2–80 karakter)."
    else:
        clean["nama"] = nama

    kategori = data.get("kategori") if isinstance(data.get("kategori"), str) else ""
    if kategori not in KATEGORI:
        errors["kategori"] = "Pilih kategori yang tersedia."
    else:
        clean["kategori"] = kategori

    varian = data.get("varian") if isinstance(data.get("varian"), str) else ""
    varian = " ".join(varian.split())
    if not (1 <= len(varian) <= 40):
        errors["varian"] = "Varian/kapasitas wajib diisi (mis. 128 GB atau 8/256 GB)."
    else:
        clean["varian"] = varian

    kapasitas = _to_int(data.get("kapasitas_gb"))
    if kapasitas is None or not (16 <= kapasitas <= 8192):
        errors["kapasitas_gb"] = "Kapasitas penyimpanan (GB) harus antara 16 dan 8192."
    else:
        clean["kapasitas_gb"] = kapasitas

    harga = _to_int(data.get("harga_dasar"))
    if harga is None or harga <= 0 or harga > 100_000_000_000:
        errors["harga_dasar"] = "Harga dasar (pasar bekas) harus berupa bilangan bulat rupiah lebih dari 0."
    else:
        clean["harga_dasar"] = harga

    raw_baru = data.get("harga_baru")
    if raw_baru is None or (isinstance(raw_baru, str) and raw_baru.strip() == ""):
        clean["harga_baru"] = None
    else:
        baru = _to_int(raw_baru)
        if baru is None or baru <= 0 or baru > 100_000_000_000:
            errors["harga_baru"] = "Harga pasar baru harus kosong atau bilangan bulat rupiah lebih dari 0."
        else:
            clean["harga_baru"] = baru
    return clean, errors


def valid_future_datetime(dt: datetime) -> bool:
    return dt > now_wita()
