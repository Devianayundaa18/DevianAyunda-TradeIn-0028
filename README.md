# Apple Trade-In Estimator

Website estimasi harga tukar tambah perangkat dengan model prediksi harga (regresi linear) untuk
**pelanggan** dan **admin toko** — dibangun dari
`PRD_Apple_Trade-In_Estimator_v1_0.pdf` (23 Desember 2026).

> **Konsep proyek akademik.** Bukan produk, dokumen, atau komunikasi resmi Apple Inc. Tidak ada
> afiliasi dengan Apple Inc. Apple Trade-In Demo Store adalah toko fiktif.
> **Model dan harga mengikuti harga pasar [Apple Store](https://www.apple.com/)
> (diakses 23 Desember 2026)** — harga pasar bekas dan harga pasar baru perangkat Apple. Nama, kontak, dan pengajuan pelanggan pada demo ini adalah **data dummy**.
> Estimasi nilai tukar adalah simulasi akademik, bukan penawaran resmi.

---

## Daftar isi

- [Fitur](#fitur)
- [Tangkapan layar alur](#alur-penggunaan)
- [Menjalankan aplikasi](#menjalankan-aplikasi)
- [Akun demo](#akun-demo)
- [Melatih ulang model](#melatih-ulang-model)
- [Menjalankan pengujian](#menjalankan-pengujian)
- [Struktur proyek](#struktur-proyek)
- [Dokumentasi PRD & screening](#dokumentasi-prd--screening)
- [Desain UI/UX](#desain-uiux)
- [Konfigurasi & produksi](#konfigurasi--produksi)
- [Ringkasan API](#ringkasan-api)
- [Keterbatasan](#keterbatasan)

---

## Fitur

### Pelanggan
- **Login pelanggan** di `/login`: nama lengkap, email, dan nomor telepon. Data disimpan di tabel
  `customers` (email unik; login ulang dengan email sama memperbarui data) dan sesi login bertahan
  30 hari. Menu **Login** tersedia di sidebar; setelah masuk sidebar menampilkan nama, email, menu
  **Pengajuan Saya**, dan tombol **Keluar**. Tombol "Mulai estimasi" di beranda mengarah ke halaman
  login ini bila belum masuk.
- **Pengajuan Saya** (`/akun`): halaman akun pelanggan yang menampilkan data login tersimpan dan
  **riwayat seluruh pengajuan perangkat** milik pelanggan tersebut (kode, tanggal, perangkat, estimasi,
  harga akhir, status, tautan ke pelacakan) — tetap tampil saat pelanggan login kembali dengan email
  yang sama. Pengajuan lama dengan kontak email sama otomatis ditautkan ke akun.
- **Beranda** bergaya apple.com: hero, cara kerja, kategori perangkat, fitur, FAQ.
- **Estimasi 3 langkah** di `/estimasi`: pilih kategori → model aktif → kapasitas/konfigurasi → usia;
  isi kondisi layar, bodi, lensa kamera (khusus iPhone), battery health, kelengkapan (lengkap, hanya kotak, hanya charger, atau perangkat saja); lihat **estimasi, rentang (± MAE), harga
  pasar bekas & baru acuan, dan faktor kontribusi** (usia, kapasitas, layar, bodi, baterai,
  kelengkapan).
- **Ajukan trade-in** dari halaman hasil: nama, kontak (email/telepon dummy), jadwal kunjungan.
  Mendapat kode unik dan acak `TI-YYYY-XXXX` (4 karakter alfanumerik, mis. `TI-2026-X7K2`)
  dan status **Diajukan** — kode berbeda untuk setiap pengajuan.
- **Lacak status** di `/lacak` dengan kode + kontak: status, estimasi, harga akhir, alasan
  perubahan/penolakan, rincian perangkat, dan riwayat status.
- **Batalkan pengajuan** selama status masih **Diajukan**.

### Admin (login)
- **Login** aman (password ter-hash, sesi 8 jam tidak aktif, cookie HttpOnly + SameSite, CSRF token).
- **Daftar pengajuan**: filter status, pencarian kode/nama, urut terbaru.
- **Detail pengajuan**: data pelanggan & perangkat, estimasi vs harga akhir, isi harga akhir,
  alasan wajib bila selisih > 10%, tombol **Setujui / Tolak**, **Tandai selesai**, **Batalkan**,
  serta riwayat status lengkap.
- **Kelola perangkat**: tambah, ubah, nonaktifkan/aktifkan varian model beserta kapasitas, harga
  pasar bekas, dan harga pasar baru. Varian nonaktif hilang dari pilihan pelanggan; pengajuan lama
  tetap utuh.
- **Dashboard**: jumlah pengajuan per status & kategori, MAE dan MAPE dari pengajuan **Selesai**,
  rincian selisih per pengajuan.
- **Evaluasi model**: MAE, MAPE, RMSE, R², informasi dataset, contoh prediksi benar & meleset,
  tabel koefisien, dan perintah pelatihan ulang.

### Katalog & harga pasar (Apple Store)

- **103 varian** produk nyata: **73 varian iPhone** (iPhone 11 s.d. iPhone 18 Pro Max), **16 varian
  iPad**, **14 varian MacBook** (MacBook Air M1–M4, MacBook Pro M2–M4 Pro, MacBook Neo 2026).
  Total **46 keluarga model aktif**; 3 varian lama dinonaktifkan untuk demo (BR-01/PM-02).
- Setiap varian memiliki **harga pasar bekas** (`harga_dasar`, harga pasar bekas Apple Store) dan **harga
  pasar baru** (`harga_baru`, harga pasar baru Apple Store, bila masih tersedia). Contoh:
  - iPhone 13 128 GB — bekas Rp 8.499.000 · baru tidak tercantum
  - iPhone 16 128 GB — bekas Rp 12.999.000 · baru Rp 16.419.000
  - iPhone 17 Pro Max 512 GB — bekas Rp 26.499.000 · baru Rp 29.399.000
  - iPhone 18 Pro Max 256 GB — bekas Rp 28.599.000 · baru Rp 28.499.000
  - iPad 11 inci (2025) Wi-Fi 128 GB — bekas Rp 5.999.000 · baru Rp 8.669.000
  - MacBook Neo 13 inci (2026) 8/256 GB — bekas Rp 10.199.000 · baru Rp 12.619.000
- Detail metode kurasi, aturan pemilihan varian, anomali data, dan tabel lengkap ada di
  **[`docs/SUMBER_DATA_HARGA.md`](docs/SUMBER_DATA_HARGA.md)**.

### Model AI
- Dataset dummy **500 baris** (`ml/generate_dataset.py`, seed 42): target disimulasikan dari **harga
  pasar bekas Apple Store per varian × rasio trade-in toko 85%** dan penyesuaian usia/kondisi + derau.
- Regresi linear scikit-learn, pembagian **80/20** (`ml/train_model.py`): 400 latih / 100 uji.
- Hasil saat ini: **MAE Rp 202.259 · MAPE 2,48% · RMSE Rp 307.413 · R² 0,9950** (target PRD MAPE ≤ 10%).
- Koefisien disimpan di `ml/model.json`, dibaca backend Flask saat estimasi (tanpa service ML terpisah).
- Estimasi selalu dibatasi `[0, harga pasar bekas varian]` dan disertai pernyataan bahwa harga akhir
  ditentukan setelah pemeriksaan. **Harga pasar baru** ditampilkan sebagai pembanding.

---

## Alur penggunaan

1. **Pelanggan**: buka `/` → **Mulai estimasi** → pilih perangkat → isi kondisi → **Hitung estimasi**
   → **Ajukan trade-in** → catat kode → **Lacak status** di `/lacak`.
2. **Admin**: buka `/admin` → login → buka pengajuan → **Mulai periksa** → isi harga akhir & alasan
   (bila selisih > 10%) → **Setujui** atau **Tolak** → **Tandai selesai**.

---

## Menjalankan aplikasi

**Prasyarat:** Python 3.10+ (diuji pada Python 3.12). Node.js **tidak diperlukan**.

```powershell
# 1. (opsional) buat virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. pasang dependensi runtime
pip install -r requirements.txt

# 3. jalankan
python run.py
```

Untuk melatih ulang model dan menjalankan tes, pasang juga dependensi ML:
```powershell
pip install -r requirements-ml.txt
```

Buka **http://127.0.0.1:5000**.

Saat pertama dijalankan, aplikasi otomatis:
- membuat `instance/tradein.sqlite` (skema 4 tabel + seed **103 varian perangkat** dari katalog
  Apple Store, 1 akun admin, dan 16 pengajuan demo dengan berbagai status);
- membaca model `ml/model.json` (sudah tersedia di repositori);
- membuat `instance/secret.key` bila `SECRET_KEY` tidak diset.

**Migrasi dari versi katalog dummy lama:** bila `instance/tradein.sqlite` lama masih ada (katalog
tanpa kolom `varian`), aplikasi menambahkan kolom baru lalu otomatis mengganti katalog & data demo
sekali dengan katalog harga pasar Apple Store.

**Reset data demo:** hentikan server, hapus folder `instance/`, lalu jalankan ulang `python run.py`.

Port dapat diubah lewat env `PORT` (default `5000`) dan host lewat `HOST` (default `127.0.0.1`).

---

## Akun demo

| Peran | Email | Password |
|---|---|---|
| Admin toko | `admin@demo.test` | `AdminDemo#2026` |

Akun ini di-seed untuk demo dan tercantum pada halaman login (data dummy). Tidak ada registrasi publik;
akun admin baru hanya dapat dibuat lewat seed/kode.

Contoh data pelacakan hasil seed (semua dummy):
- Kode `TI-2026-0008` dengan kontak `andi.wijaya@contoh.test` (status Selesai)
- Kode `TI-2026-0001` dengan kontak `putu.ayu@contoh.test` (status Diajukan)
- Kode `TI-2026-0005` dengan kontak `dewa.kartika@contoh.test` (status Diperiksa, sudah ada harga akhir)

---

## Melatih ulang model

```powershell
python ml/generate_dataset.py   # menulis ulang ml/dataset_dummy.csv (500 baris, deterministik)
python ml/train_model.py        # membagi 80/20, melatih regresi linear, mencetak MAE & MAPE,
                                # menulis ulang ml/model.json (koefisien, metrik, contoh prediksi)
```

Backend memuat ulang `ml/model.json` otomatis saat berkas berubah (berdasarkan mtime), sehingga
estimasi berikutnya memakai model baru tanpa mengubah kode.

> `ml/model.json` boleh dihapus untuk menguji ketahanan: estimator akan menampilkan pesan gangguan
> (HTTP 503 `MODEL_TIDAK_TERSEDIA`), sementara pelacakan, halaman publik, dan admin tetap berjalan.

---

## Menjalankan pengujian

```powershell
python -m pytest tests -q
```

Hasil: **62 tes lulus** (termasuk 2 tes integrasi PostgreSQL via `pgserver` bila paket itu terpasang; lihat `docs/SCREENING_PRD.md` untuk peta AC → tes).

- `tests/test_acceptance.py` — AC-01 s.d. AC-12, aturan bisnis BR, keamanan, sesi, CSRF, rate limit,
  dashboard, evaluasi, perangkat.
- `tests/test_model.py` — dataset deterministik, pelatihan ulang, MAPE ≤ 10%, batas prediksi,
  kontribusi faktor.

---

## Struktur proyek

```
.
├── run.py                      # entry point lokal: python run.py
├── api/index.py                # entrypoint serverless Vercel (WSGI app)
├── vercel.json                 # konfigurasi deploy Vercel (@vercel/python)
├── .vercelignore
├── requirements.txt            # dependensi runtime (Flask)
├── requirements-ml.txt         # dependensi pelatihan model & pengujian
├── app/
│   ├── __init__.py             # factory Flask, filter rupiah/waktu, security headers, error handler
│   ├── db.py                   # skema SQLite 4 tabel, seed katalog & admin, transisi status
│   ├── seed.py                 # seed 16 pengajuan demo berbagai status
│   ├── estimator.py            # pemuatan model.json + perhitungan regresi & faktor
│   ├── services.py             # create_tradein (idempoten), change_status, serialisasi, metrik
│   ├── validation.py           # validasi server kondisi, pengajuan, harga akhir, model
│   ├── ratelimit.py            # pembatas percobaan beruntun (pelacakan & login)
│   ├── timeutil.py             # WITA (UTC+8), format tanggal Indonesia
│   ├── routes_public.py        # /, /estimasi, /lacak
│   ├── routes_api.py           # /api/models, /api/estimate, /api/tradeins, /api/track, cancel
│   ├── routes_admin.py         # login, daftar, detail, aksi, perangkat, dashboard, evaluasi
│   ├── shared_store.py         # sinkronisasi SQLite ke Vercel KV/Upstash Redis (serverless)
│   ├── templates/              # base, index, estimasi, lacak, error, admin/*
│   └── static/
│       ├── css/app.css         # design system (referensi apple.com)
│       ├── css/admin.css       # gaya halaman admin
│       ├── js/app.js           # navigasi, reveal, toast, copy
│       ├── js/estimasi.js      # wizard estimasi → ajukan
│       ├── js/lacak.js         # pelacakan & pembatalan
│       └── js/admin.js         # konfirmasi, draft, selisih harga, cegah klik ganda
├── ml/
│   ├── catalog_data.py         # 103 varian Apple + harga pasar bekas & baru (Apple Store, 23 Des 2026)
│   ├── catalog.py              # loader katalog, kategori, rentang kapasitas, konstanta kondisi
│   ├── generate_dataset.py     # pembuat dataset dummy 500 baris (target dari harga pasar bekas)
│   ├── train_model.py          # pelatihan & evaluasi → model.json
│   ├── dataset_dummy.csv
│   └── model.json
├── tests/                      # pytest (conftest, test_acceptance, test_model)
├── docs/
│   ├── SCREENING_PRD.md        # hasil screening PRD, keputusan, traceability
│   └── SUMBER_DATA_HARGA.md    # sumber, metode kurasi, anomali, & tabel lengkap 103 varian
├── design-system/              # output skill ui-ux-pro-max + override referensi apple.com
└── instance/                   # dibuat saat runtime: tradein.sqlite, secret.key (tidak di-commit)
```

---

## Dokumentasi PRD & screening

- **[`docs/SCREENING_PRD.md`](docs/SCREENING_PRD.md)** — ringkasan screening PRD: cakupan, keputusan
  atas ambiguitas/keputusan terbuka, peta kebutuhan ES/PG/LC/AK/AD/PM/DB/BR/MB/SEC → implementasi → tes,
  kriteria penerimaan AC-01..AC-12, risiko, keterbatasan, dan rekomendasi lanjutan.
- **[`docs/SUMBER_DATA_HARGA.md`](docs/SUMBER_DATA_HARGA.md)** — sumber harga Apple Store,
  metode kurasi 103 varian, penyesuaian estimasi nilai tukar, anomali data, dan tabel lengkap produk.
- PDF PRD asli berada di `C:\Users\Devian Ayunda\Downloads\PRD_Apple_Trade-In_Estimator_v1_0.pdf`.

---

## Desain UI/UX

Arah visual mengacu pada **apple.com**: minimalis, ruang lega, tipografi sistem berukuran besar,
aksen biru `#0071e3`, latar `#f5f5f7`/putih, panel gelap untuk momen kontras, tombol pil, dan kartu
bersudut besar. Tidak ada logo, gambar, atau aset berhak cipta Apple yang dipakai; brand mark adalah
ikon panah tukar kustom.

- Design system dihasilkan oleh skill `ui-ux-pro-max` → `design-system/apple-trade-in-estimator/MASTER.md`.
- Token warna/tipografi dari generator (gelap-emas, Cormorant/Montserrat) dioverride sesuai referensi
  apple.com; alasannya dicatat di `design-system/apple-trade-in-estimator/pages/home.md`.
- Aksesibilitas: kontras teks ≥ 4.5:1, fokus keyboard terlihat, target sentuh ≥ 44 px, status selalu
  bertekstur teks, `aria-live` untuk hasil/error, `prefers-reduced-motion` dihormati, tanpa scroll
  horizontal pada lebar 390 px untuk halaman pelanggan.
- Responsif: 390 / 768 / 1024 / 1440 px.

---

## Konfigurasi & produksi

| Env | Default | Keterangan |
|---|---|---|
| `PORT` | `5000` | Port server |
| `HOST` | `127.0.0.1` | Host bind |
| `FLASK_DEBUG` | `0` | `1` untuk mode debug pengembangan |
| `SECRET_KEY` | dibuat di `instance/secret.key` | Kunci tanda tangan sesi |
| `COOKIE_SECURE` | `0` | Set `1` saat berjalan di balik HTTPS agar cookie sesi bertanda `Secure` (SEC-02) |
| `DATABASE` (config) | `instance/tradein.sqlite` | Lokasi SQLite |
| `MODEL_PATH` (config) | `ml/model.json` | Berkas koefisien model |

### Deploy ke Vercel

Proyek sudah dilengkapi konfigurasi serverless Vercel:

- **`vercel.json`** — build `api/index.py` dengan `@vercel/python`, `includeFiles` untuk `app/**`,
  `ml/catalog*.py`, `ml/model.json`, `ml/model_embedded.py`, dan route semua path ke `api/index.py`.
- **`api/index.py`** — entrypoint WSGI (`app = create_app()`) yang dikenali Vercel, menggantikan
  deteksi otomatis `run.py` yang memicu error `FLASK_ENTRYPOINT_NOT_FOUND`.
- **`requirements.txt`** — `Flask` + `psycopg[binary]` (driver PostgreSQL untuk Neon); scikit-learn/numpy/pytest
  dipindah ke `requirements-ml.txt` (tidak dibutuhkan saat runtime).
- **Database Neon (PostgreSQL)** — bila env `DATABASE_URL` / `POSTGRES_URL` / `DATABASE_URL_UNPOOLED`
  (atau `PGHOST/PGUSER/PGPASSWORD/PGDATABASE`) tersedia dari integrasi **Neon–Vercel**, aplikasi otomatis
  memakai PostgreSQL (`app/db.py`, wrapper `PgConnection`), membuat 5 tabel (`CREATE TABLE IF NOT EXISTS`),
  dan mengisi katalog/admin/demo bila kosong. Tanpa env tersebut, aplikasi memakai SQLite (lokal) atau
  sinkronisasi Redis/KV (fallback serverless).
- **Penyimpanan serverless** — bila env `VERCEL`/`VERCEL_ENV` terdeteksi, aplikasi otomatis memakai
  `/tmp/tradein-instance` untuk SQLite/secret key (filesystem proyek read-only) dan cookie sesi
  bertanda `Secure`. Database di `/tmp` bersifat sementara (ter-seed ulang saat cold start).
- **Fallback model** — `ml/model_embedded.py` (dihasilkan otomatis oleh `ml/train_model.py`)
  dipakai bila `ml/model.json` tidak ikut ter-bundle di serverless.
- **`.vercelignore`** — mengecualikan `tests/`, `docs/`, `design-system/`, `instance/`, dan berkas
  pelatihan dari bundel deploy.

Langkah deploy: push ke GitHub → Vercel **Add New Project → Import Git Repository** → pilih repo →
Deploy (tanpa Build Command/Output Directory, framework preset Flask/Python terdeteksi dari
`vercel.json`). Disarankan menambahkan env `SECRET_KEY` di pengaturan proyek Vercel.

> **Data realtime pelanggan ↔ admin di Vercel (wajib untuk data konsisten):** setiap instance
> serverless punya `/tmp` sendiri, sehingga SQLite lokal tidak terlihat oleh instance lain (pengajuan
> pelanggan bisa 404 di halaman admin). Aplikasi otomatis memakai database bersama bila env berikut ada:
> 1. **Neon Postgres (disarankan)** — di Vercel → project → **Storage / Marketplace → Neon** →
>    Connect database ke project (mis. `neon-coffee-garden`). Biarkan env `DATABASE_URL` /
>    `POSTGRES_URL` / `DATABASE_URL_UNPOOLED` terisi otomatis, lalu **Redeploy**. Tabel dan data awal
>    dibuat otomatis saat koneksi pertama (`CREATE TABLE IF NOT EXISTS` + seed katalog/admin/demo).
>    Semua instance kini membaca/menulis PostgreSQL yang sama → pengajuan pelanggan langsung tampil di
>    admin dan tidak hilang saat cold start.
> 2. **Alternatif tanpa Postgres: Vercel KV / Upstash Redis** — env `KV_REST_API_URL` +
>    `KV_REST_API_TOKEN` atau `UPSTASH_REDIS_REST_URL` + `UPSTASH_REDIS_REST_TOKEN`; SQLite dikirim
>    base64 ke Redis setiap request (key `tradein:sqlite:v1`, batas nilai 1 MB).
> Tanpa keduanya, aplikasi tetap jalan tetapi data hanya tersimpan per instance `/tmp`
> (tidak realtime antar instance). Bila Neon/KV terhubung namun situs belum berubah, pastikan
> sudah **Redeploy** commit terbaru dan env tersedia untuk environment **Production**.

> **Penting untuk pengajuan di Vercel:** setiap instance serverless memiliki `/tmp` sendiri. Bila
> pengajuan dikirim ke instance yang baru (cold start), akun pelanggan dari cookie sesi mungkin belum
> ada di database lokal instance tersebut. Aplikasi otomatis membuat ulang baris `customers` lokal
> berdasarkan data sesi sebelum menyimpan pengajuan, sehingga foreign key `customer_id` tidak gagal
> (tidak lagi muncul "Terjadi kesalahan pada server").

> **Penting untuk admin di Vercel:** setiap instance serverless memiliki `/tmp` sendiri, sehingga
> `secret.key` acak per instance membuat cookie sesi & token CSRF admin tidak cocok (halaman
> **400 "Permintaan tidak valid"** saat login admin). Karena itu, bila `SECRET_KEY` tidak diset di
> Vercel, aplikasi memakai kunci fallback stabil (`VERCEL_FALLBACK_SECRET`) agar semua instance
> berbagi kunci sesi yang sama. Untuk produksi nyata, set Environment Variable `SECRET_KEY`
> (string acak panjang) di Vercel → Settings → Environment Variables lalu redeploy.

Simulasi lokal lingkungan Vercel:
```powershell
$env:VERCEL="1"; $env:DATA_DIR="$env:TEMP\tradein-vercel"
python -c "import api.index as m; c=m.app.test_client(); print(c.get('/').status_code, c.get('/estimasi').status_code)"
```

Catatan produksi umum:
- Jalankan di balik reverse proxy HTTPS (mis. Nginx/Caddy) dan set `COOKIE_SECURE=1` + `SECRET_KEY`.
- Gunakan server WSGI produksi (mis. `waitress-serve --listen=127.0.0.1:8000 run:app` atau gunicorn)
  alih-alih server pengembangan Flask.
- Rate limiter (pelacakan & login) saat ini in-memory per proses — cukup untuk demo satu toko;
  untuk multi-worker gunakan penyimpanan bersama.

---

## Ringkasan API

| Metode | Endpoint | Akses | Fungsi |
|---|---|---|---|
| GET | `/api/models` | Publik | Daftar model aktif per kategori + pilihan kapasitas |
| POST | `/api/estimate` | Publik | Hitung estimasi, rentang, faktor (validasi server) |
| POST | `/api/tradeins` | Publik | Buat pengajuan (butuh `idempotency_key`) → kode `TI-…` |
| POST | `/api/track` | Publik | Lacak pengajuan (kode + kontak), rate-limited |
| POST | `/api/tradeins/<kode>/cancel` | Publik | Batalkan pengajuan milik sendiri saat masih Diajukan |
| GET/POST | `/admin/login`, POST `/admin/logout` | Publik/Admin | Autentikasi admin |
| GET | `/admin/pengajuan`, `/admin/pengajuan/<kode>` | Admin | Daftar (filter/cari) & detail |
| POST | `/admin/pengajuan/<kode>/harga` | Admin | Simpan harga akhir & alasan (status Diperiksa) |
| POST | `/admin/pengajuan/<kode>/status` | Admin | Transisi status tervalidasi |
| GET/POST | `/admin/perangkat`, `/tambah`, `/<id>/ubah`, `/<id>/toggle` | Admin | Kelola model perangkat |
| GET | `/admin/dashboard`, `/admin/evaluasi` | Admin | Statistik & evaluasi model |

Format error konsisten: `{"error": {"code": "...", "message": "...", "fields": {...}}}`.
Contoh kode: `VALIDASI`, `MODEL_TIDAK_AKTIF`, `MODEL_TIDAK_TERSEDIA`, `TIDAK_COCOK`,
`TERLALU_BANYAK_PERCOBAAN`, `TIDAK_DAPAT_DIBATALKAN`, `TRANSISI_TIDAK_VALID`, `KESALAHAN_SERVER`.

---

## Keterbatasan

- **Harga acuan pasar nyata, target pelatihan tetap simulasi** — harga bekas/baru berasal dari
  Apple Store (23 Des 2026) dan dapat berubah; nilai tukar tambah yang dipelajari model
  (MAPE 2,48% pada data uji) adalah simulasi akademik dengan rasio trade-in 85%, bukan penawaran
  harga beli resmi Apple.
- **Cakupan kategori** — trade-in mencakup iPhone, iPad, dan MacBook (kategori dengan harga per
  kapasitas di Apple Store). Apple Watch dan AirPods belum termasuk karena struktur variannya
  berbeda dan AirPods tidak memiliki daftar harga bekas di Apple Store.
- **Bukan HTTPS di lokal** — aktifkan `COOKIE_SECURE=1` saat deploy HTTPS.
- **Rate limit in-memory** per proses.
- **Retensi data otomatis** belum dijadwalkan (keputusan pemilik data; usulan PRD 1 tahun setelah
  pengajuan ditutup).
- Fitur di luar rilis inti (akun pelanggan, unggah foto, pembayaran/pencairan, notifikasi,
  integrasi Apple/stok) memang tidak dibuat.
