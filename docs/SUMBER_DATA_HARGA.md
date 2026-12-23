# Sumber Data Harga & Katalog Perangkat

**Sumber:** Apple Store (apple.com), 23 Desember 2026  
**Tanggal data:** 2026-12-23  
**URL:** https://www.apple.com/ (harga pasar baru & bekas perangkat Apple)

Dokumen ini menjelaskan bagaimana katalog perangkat dan estimasi nilai tukar pada sistem disesuaikan dengan data harga pasar dari Apple Store, serta memuat daftar lengkap produk yang terdaftar.

---
## 1. Ringkasan katalog

| Kategori | Keluarga model | Varian (baris) | Varian aktif | Varian nonaktif | Rentang harga pasar bekas |
|---|---|---|---|---|---|
| iPhone | 26 | 73 | 72 | 1 | Rp 4.699.000 – Rp 37.599.000 |
| iPad | 11 | 16 | 15 | 1 | Rp 5.999.000 – Rp 17.849.000 |
| MacBook | 11 | 14 | 13 | 1 | Rp 6.999.000 – Rp 23.999.000 |
| **Total** | **48** | **103** | **100** | **3** | |

Kategori mengikuti pengelompokan lini produk Apple Store (iPhone, iPad, MacBook). Setiap **varian** = kombinasi model + kapasitas/konfigurasi (mis. `128 GB`, `Wi-Fi · 128 GB`, `16/1 TB`) dan memiliki harga pasar bekas serta harga pasar baru sendiri.

## 2. Metode kurasi data

1. **Pengambilan data.** Data harga pasar baru dan bekas diambil dari website resmi Apple Store (https://www.apple.com/) pada 23 Desember 2026 untuk kategori iPhone, iPad, dan MacBook.
2. **Klasifikasi harga bekas.** Untuk setiap kombinasi model + kapasitas dipilih satu varian kanonik dengan prioritas kualitas penawaran: **Resmi** (garansi resmi, tanpa embel-embel Premium Package) → reguler → Resmi Premium Package → BeaCukai → AllOperator.
3. **Klasifikasi harga baru.** Harga pasar baru dipetakan ke model + kapasitas yang sama. Bila beberapa warna/cabang berbeda harga, dipakai harga terendah yang tercantum (harga mulai dari); harga PROMO dihindari bila ada harga reguler. Bila model/kapasitas tidak lagi dijual baru, `harga_baru` dibiarkan kosong (ditampilkan "belum tersedia untuk dijual baru").
4. **Kapasitas.** `128 GB`, `256 GB`, `512 GB`, `1 TB` → 128/256/512/1024 GB; `2 TB` → 2048 GB. Untuk MacBook, konfigurasi RAM/penyimpanan (mis. `16/1 TB`) dipertahankan sebagai label varian dan penyimpanan (1024 GB) dipakai untuk fitur kapasitas model.
5. **Pengecualian.** Aksesoris (Apple Pencil, keyboard), iMac (bukan MacBook), unit **No Box**, dan model yang hanya tersedia baru tanpa harga bekas (mis. iPhone Duo, MacBook Air M5 2026) tidak dimasukkan ke katalog trade-in karena tidak memiliki harga pasar bekas.
6. **Nonaktif.** Tiga varian lama dinonaktifkan (`aktif=0`) untuk mendemonstrasikan BR-01/PM-02: iPhone 11 64 GB, iPad Pro 12.9 inci (M1, 2021) Wi-Fi 128 GB, dan MacBook Air 13 inci (M1, 2020) 8/256 GB. Produk dan harganya tetap sesuai data Apple Store.
7. **Harga berubah.** Harga pasar bersifat dinamis. Untuk memperbarui: ubah `ml/catalog_data.py`, lalu jalankan `python ml/generate_dataset.py` dan `python ml/train_model.py`.

## 3. Penyesuaian estimasi nilai tukar

- **Dasar harga:** `harga_dasar` = harga pasar **bekas** Apple Store untuk varian tersebut. Nilai ini menjadi batas atas estimasi (BR-03: estimasi tidak negatif dan tidak melebihi harga dasar).
- **Harga pasar baru** disimpan sebagai `harga_baru` dan ditampilkan sebagai informasi pembanding (tidak dipakai sebagai dasar nilai tukar karena unit bekas bersaing dengan harga bekas).
- **Rumus target pelatihan (data dummy 500 baris):** `nilai = harga_bekas × 85% × (1 − depresiasi_usia − depresiasi_layar − depresiasi_bodi − depresiasi_kamera − depresiasi_baterai − depresiasi_kelengkapan) + derau acak (σ = 1,5%)`.
  - Usia 0–120 bulan: maksimum −10% (relatif terhadap harga bekas, bukan harga baru).
  - Layar (0–3): 0% / −5% / −12% / −22%; Bodi (0–3): 0% / −3% / −8% / −15%.
  - Lensa kamera (0–3, khusus iPhone): 0% / −4% / −10% / −18%; kategori iPad/MacBook selalu 0 (tidak berlaku).
  - Battery health di bawah 85%: −0,2% per poin (maksimum −17% pada 0%).
  - Kelengkapan: lengkap (kotak + charger) skor 1; hanya charger 0,65; hanya kotak 0,5; perangkat saja 0. Kekurangan kelengkapan mengurangi maksimum −4% (hanya charger ≈ −1,4%; hanya kotak ≈ −2%; perangkat saja −4%).
  - Kapasitas **tidak** dihitung dua kali karena harga bekas tiap varian sudah berbeda menurut kapasitas (koefisien kapasitas pada model ≈ 0).
- **Model AI:** regresi linear scikit-learn dilatih pada 80% data (400 baris) dan diuji pada 20% (100 baris); koefisien disimpan di `ml/model.json` dan dipakai backend untuk menghitung estimasi.
- **Rentang estimasi:** `estimasi ± MAE` dibatasi ke [0, harga pasar bekas].
- **Disclaimer:** estimasi adalah simulasi akademik nilai tukar tambah, bukan penawaran resmi Apple Inc. Harga akhir ditentukan setelah pemeriksaan.

## 4. Catatan kualitas data

Beberapa harga dapat tidak monoton terhadap kapasitas dan nilai tetap dipertahankan sesuai data sumber:

- `iPhone 16 512 GB` harga bekas Rp 13.999.000, lebih rendah dari 256 GB (Rp 14.599.000).
- `iPhone 18 Pro 256 GB` dan `iPhone 18 Pro Max 256 GB` harga bekas Rp 26.199.000 / Rp 28.599.000 sedikit di atas harga baru terendah (Rp 26.089.000 / Rp 28.499.000). Karena estimasi memakai rasio trade-in 85%, estimasi tetap di bawah harga baru maupun harga bekas.
- Harga dapat berbeda antar warna dan cabang; tabel memakai harga terendah/representatif.
- Status ketersediaan stok tidak dicatat; fokus katalog adalah harga pasar.

## 5. Daftar lengkap produk & harga pasar

### iPhone

| Model | Varian | Harga pasar bekas (Rp) | Harga pasar baru (Rp) | Status |
|---|---|---:|---:|---|
| iPhone 11 | 64 GB | Rp 4.699.000 | — | Nonaktif |
| iPhone 11 | 128 GB | Rp 5.399.000 | — | Aktif |
| iPhone 11 | 256 GB | Rp 6.899.000 | — | Aktif |
| iPhone 11 Pro | 64 GB | Rp 5.549.000 | — | Aktif |
| iPhone 11 Pro | 256 GB | Rp 6.299.000 | — | Aktif |
| iPhone 11 Pro | 512 GB | Rp 7.299.000 | — | Aktif |
| iPhone 11 Pro Max | 64 GB | Rp 5.999.000 | — | Aktif |
| iPhone 11 Pro Max | 256 GB | Rp 6.699.000 | — | Aktif |
| iPhone 11 Pro Max | 512 GB | Rp 7.499.000 | — | Aktif |
| iPhone 12 | 64 GB | Rp 5.549.000 | — | Aktif |
| iPhone 12 | 128 GB | Rp 6.499.000 | — | Aktif |
| iPhone 12 | 256 GB | Rp 6.799.000 | — | Aktif |
| iPhone 12 Pro | 128 GB | Rp 7.499.000 | — | Aktif |
| iPhone 12 Pro | 256 GB | Rp 8.399.000 | — | Aktif |
| iPhone 12 Pro | 512 GB | Rp 8.399.000 | — | Aktif |
| iPhone 12 Pro Max | 128 GB | Rp 8.599.000 | — | Aktif |
| iPhone 12 Pro Max | 256 GB | Rp 8.999.000 | — | Aktif |
| iPhone 12 Pro Max | 512 GB | Rp 9.299.000 | — | Aktif |
| iPhone 13 | 128 GB | Rp 8.499.000 | — | Aktif |
| iPhone 13 | 256 GB | Rp 8.899.000 | — | Aktif |
| iPhone 13 | 512 GB | Rp 9.499.000 | — | Aktif |
| iPhone 13 Pro | 128 GB | Rp 9.199.000 | — | Aktif |
| iPhone 13 Pro | 256 GB | Rp 10.399.000 | — | Aktif |
| iPhone 13 Pro | 512 GB | Rp 11.299.000 | — | Aktif |
| iPhone 13 Pro Max | 128 GB | Rp 9.699.000 | — | Aktif |
| iPhone 13 Pro Max | 256 GB | Rp 10.699.000 | — | Aktif |
| iPhone 13 Pro Max | 512 GB | Rp 11.599.000 | — | Aktif |
| iPhone 14 | 128 GB | Rp 8.799.000 | — | Aktif |
| iPhone 14 | 256 GB | Rp 9.599.000 | — | Aktif |
| iPhone 14 Plus | 128 GB | Rp 9.149.000 | — | Aktif |
| iPhone 14 Plus | 256 GB | Rp 9.749.000 | — | Aktif |
| iPhone 14 Pro | 128 GB | Rp 11.999.000 | — | Aktif |
| iPhone 14 Pro | 256 GB | Rp 13.049.000 | — | Aktif |
| iPhone 14 Pro | 512 GB | Rp 13.699.000 | — | Aktif |
| iPhone 14 Pro | 1 TB | Rp 13.999.000 | — | Aktif |
| iPhone 14 Pro Max | 128 GB | Rp 12.399.000 | — | Aktif |
| iPhone 14 Pro Max | 256 GB | Rp 13.599.000 | — | Aktif |
| iPhone 14 Pro Max | 512 GB | Rp 14.799.000 | — | Aktif |
| iPhone 14 Pro Max | 1 TB | Rp 15.399.000 | — | Aktif |
| iPhone 15 | 128 GB | Rp 10.099.000 | Rp 12.129.000 | Aktif |
| iPhone 15 | 256 GB | Rp 11.349.000 | Rp 15.749.000 | Aktif |
| iPhone 15 Plus | 128 GB | Rp 10.699.000 | — | Aktif |
| iPhone 15 Plus | 256 GB | Rp 11.999.000 | — | Aktif |
| iPhone 15 Pro | 128 GB | Rp 13.899.000 | — | Aktif |
| iPhone 15 Pro | 256 GB | Rp 14.799.000 | — | Aktif |
| iPhone 15 Pro | 512 GB | Rp 15.799.000 | — | Aktif |
| iPhone 15 Pro Max | 256 GB | Rp 15.899.000 | — | Aktif |
| iPhone 15 Pro Max | 512 GB | Rp 16.499.000 | — | Aktif |
| iPhone 15 Pro Max | 1 TB | Rp 17.099.000 | — | Aktif |
| iPhone 16 | 128 GB | Rp 12.999.000 | Rp 16.419.000 | Aktif |
| iPhone 16 | 256 GB | Rp 14.599.000 | — | Aktif |
| iPhone 16 | 512 GB | Rp 13.999.000 | — | Aktif |
| iPhone 16 Plus | 128 GB | Rp 13.799.000 | — | Aktif |
| iPhone 16 Plus | 256 GB | Rp 14.849.000 | — | Aktif |
| iPhone 16 Plus | 512 GB | Rp 16.999.000 | Rp 18.999.000 | Aktif |
| iPhone 16 Pro | 128 GB | Rp 15.899.000 | — | Aktif |
| iPhone 16 Pro | 256 GB | Rp 17.299.000 | — | Aktif |
| iPhone 16 Pro | 512 GB | Rp 18.299.000 | — | Aktif |
| iPhone 16 Pro Max | 256 GB | Rp 17.649.000 | — | Aktif |
| iPhone 16 Pro Max | 512 GB | Rp 19.799.000 | — | Aktif |
| iPhone 16 Pro Max | 1 TB | Rp 20.499.000 | — | Aktif |
| iPhone 17 | 256 GB | Rp 15.799.000 | Rp 19.079.000 | Aktif |
| iPhone 17 | 512 GB | Rp 20.499.000 | Rp 23.399.000 | Aktif |
| iPhone 17 Pro | 256 GB | Rp 20.999.000 | — | Aktif |
| iPhone 17 Pro | 512 GB | Rp 25.499.000 | Rp 27.499.000 | Aktif |
| iPhone 17 Pro | 1 TB | Rp 29.599.000 | — | Aktif |
| iPhone 17 Pro Max | 256 GB | Rp 22.549.000 | Rp 24.799.000 | Aktif |
| iPhone 17 Pro Max | 512 GB | Rp 26.499.000 | Rp 29.399.000 | Aktif |
| iPhone 17 Pro Max | 1 TB | Rp 28.349.000 | Rp 32.810.000 | Aktif |
| iPhone 17 Pro Max | 2 TB | Rp 37.599.000 | Rp 41.490.000 | Aktif |
| iPhone 18 Pro | 256 GB | Rp 26.199.000 | Rp 26.089.000 | Aktif |
| iPhone 18 Pro Max | 256 GB | Rp 28.599.000 | Rp 28.499.000 | Aktif |
| iPhone 18 Pro Max | 512 GB | Rp 34.199.000 | Rp 34.699.000 | Aktif |

### iPad

| Model | Varian | Harga pasar bekas (Rp) | Harga pasar baru (Rp) | Status |
|---|---|---:|---:|---|
| iPad 11 inci (2025) | Wi-Fi · 128 GB | Rp 5.999.000 | Rp 8.669.000 | Aktif |
| iPad 11 inci (2025) | Wi-Fi · 256 GB | Rp 7.099.000 | Rp 10.779.000 | Aktif |
| iPad 11 inci (2025) | Wi-Fi + Cellular · 128 GB | Rp 7.199.000 | — | Aktif |
| iPad 11 inci (2025) | Wi-Fi + Cellular · 256 GB | Rp 8.699.000 | — | Aktif |
| iPad Air 11 inci (M4, 2026) | Wi-Fi · 128 GB | Rp 12.499.000 | Rp 14.984.000 | Aktif |
| iPad mini 7 (A17 Pro, 2024) | Wi-Fi · 128 GB | Rp 7.899.000 | — | Aktif |
| iPad mini 7 (A17 Pro, 2024) | Wi-Fi · 512 GB | Rp 10.799.000 | — | Aktif |
| iPad Pro 11 inci (M1, 2021) | Wi-Fi · 256 GB | Rp 9.999.000 | — | Aktif |
| iPad Pro 12.9 inci (M1, 2021) | Wi-Fi · 128 GB | Rp 10.499.000 | — | Nonaktif |
| iPad Pro 11 inci (M2, 2022) | Wi-Fi · 128 GB | Rp 10.649.000 | — | Aktif |
| iPad Pro 11 inci (M2, 2022) | Wi-Fi · 256 GB | Rp 9.899.000 | — | Aktif |
| iPad Pro 11 inci (M4, 2024) | Wi-Fi · 256 GB | Rp 13.999.000 | — | Aktif |
| iPad Air 11 inci (M2, 2024) | Wi-Fi · 128 GB | Rp 8.499.000 | — | Aktif |
| iPad Pro 11 inci (M5, 2025) | Wi-Fi · 256 GB | Rp 15.399.000 | — | Aktif |
| iPad Pro 13 inci (M4, 2024) | Wi-Fi · 256 GB | Rp 17.849.000 | — | Aktif |
| iPad Air 11 inci (M3, 2025) | Wi-Fi · 128 GB | Rp 7.399.000 | — | Aktif |

### MacBook

| Model | Varian | Harga pasar bekas (Rp) | Harga pasar baru (Rp) | Status |
|---|---|---:|---:|---|
| MacBook Air 13 inci (M1, 2020) | 8/256 GB | Rp 6.999.000 | — | Nonaktif |
| MacBook Air 13,6 inci (M2, 2022) | 8/256 GB | Rp 11.899.000 | — | Aktif |
| MacBook Air 13,6 inci (M2, 2022) | 16/256 GB | Rp 11.399.000 | — | Aktif |
| MacBook Air 13,6 inci (M2, 2024) | 16/256 GB | Rp 11.450.000 | — | Aktif |
| MacBook Air 15 inci (M2, 2023) | 8/256 GB | Rp 13.299.000 | — | Aktif |
| MacBook Air 15 inci (M3, 2024) | 8/256 GB | Rp 12.499.000 | — | Aktif |
| MacBook Air 15 inci (M3, 2024) | 16/256 GB | Rp 13.999.000 | — | Aktif |
| MacBook Air 13 inci (M4, 2025) | 16/256 GB | Rp 14.749.000 | — | Aktif |
| MacBook Air 13 inci (M4, 2025) | 24/512 GB | Rp 18.249.000 | — | Aktif |
| MacBook Pro 13 inci (M2, 2022) | 8/256 GB | Rp 14.499.000 | — | Aktif |
| MacBook Pro 14 inci (M3, 2024) | 8/512 GB | Rp 18.199.000 | — | Aktif |
| MacBook Pro 14 inci (M4, 2024) | 16/1 TB | Rp 23.999.000 | — | Aktif |
| MacBook Pro 14 inci (M4 Pro, 2024) | 16/1 TB | Rp 23.999.000 | — | Aktif |
| MacBook Neo 13 inci (2026) | 8/256 GB | Rp 10.199.000 | Rp 12.619.000 | Aktif |

---
*Dokumen ini dihasilkan dari `ml/catalog_data.py`. Sumber harga: Apple Store (https://www.apple.com/), diakses 23 Desember 2026.*
