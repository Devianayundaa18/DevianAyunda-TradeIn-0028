# Screening PRD — Apple Trade-In Estimator v1.0

Dokumen ini merangkum hasil **screening** atas `PRD_Apple_Trade-In_Estimator_v1_0.pdf` (24 halaman,
23 Desember 2026) sebelum dan selama implementasi. Tujuannya: memastikan setiap kebutuhan, aturan
bisnis, dan kriteria penerimaan dipahami, keputusan yang masih terbuka diambil secara eksplisit,
lalu dipetakan ke sistem yang dibangun.

> Konsep proyek akademik. Bukan produk resmi Apple Inc. Sejak revisi
> 23 Desember 2026, **model dan harga acuan dikurasi dari Apple Store**
> (https://www.apple.com/, Nasional, diakses 23 Desember 2026) — lihat bagian 10
> dan `docs/SUMBER_DATA_HARGA.md`. Nama, kontak, akun, dan transaksi pelanggan tetap **dummy**.

---

## 1. Ringkasan eksekutif

| Aspek | Hasil screening |
|---|---|
| Inti produk | Website estimasi harga tukar tambah untuk pelanggan (tanpa akun) dan admin toko (login) |
| Fitur AI | Satu model regresi linear (scikit-learn) dari dataset dummy 500 baris yang targetnya disimulasikan dari harga pasar bekas Apple Store per varian → koefisien di `ml/model.json` → dihitung backend saat estimasi |
| Cakupan | Rilis inti sesuai PRD: estimasi, pengajuan, kode & pelacakan, login admin, harga akhir + alasan, status & riwayat, kelola perangkat, dashboard, evaluasi model |
| Di luar cakupan | Akun pelanggan, unggah foto, pembayaran/pencairan, notifikasi email/WhatsApp, integrasi Apple/stok, nomor seri, model non-linear, data nyata |
| Teknologi | Flask (Python 3.12) + SQLite + HTML/CSS/JS tanpa framework frontend dan tanpa build step, tanpa layanan eksternal saat runtime |
| Hasil pengujian | **60 tes otomatis lulus** (`pytest`), termasuk seluruh AC-01 s.d. AC-12 |
| Akurasi model | MAE uji **Rp 202.259**, MAPE uji **2,48%** (target usulan ≤ 10%), RMSE Rp 307.413, R² 0,9950, pembagian 400/100 |
| Katalog produk | **103 varian** nyata (73 iPhone, 16 iPad, 14 MacBook; 100 aktif, 3 nonaktif) dalam **46 keluarga model aktif**, harga pasar Apple Store 23 Des 2026 |

### Catatan lingkungan yang memengaruhi keputusan teknis

1. **Node.js/npm tidak tersedia** di lingkungan pengerjaan, sehingga `uipro`/`npx` tidak dapat
   dipakai dan frontend tidak memakai React/Next. Sistem dibangun dengan **Flask + template
   Jinja + JavaScript vanilla modular** — tetap satu server, tanpa build step.
2. PRD menyatakan koefisien disimpan di `model.json` dan dihitung backend web "sehingga website
   tidak membutuhkan server Python terpisah". Implementasi memenuhi semangat ini: pelatihan
   dijalankan offline lewat skrip (scikit-learn), sedangkan **runtime website hanya Flask** yang
   membaca `ml/model.json` di proses yang sama — tidak ada service ML terpisah yang dipanggil.
3. Tidak ada database eksternal; SQLite dipilih agar sistem bisa langsung dijalankan dan data
   (termasuk riwayat status) tetap ada setelah restart (kriteria Reliability & Integritas data).

---

## 2. Pemeriksaan ruang lingkup (bagian 03 PRD)

### 2.1 Termasuk rilis inti — status implementasi

| # | Kebutuhan | Status | Bukti utama |
|---|---|---|---|
| 1 | Pilih perangkat dan isi kondisi | Selesai | `/estimasi` (wizard 3 langkah), `GET /api/models`, `POST /api/estimate` |
| 2 | Estimasi harga oleh model AI beserta rentang dan faktor | Selesai | `app/estimator.py`, `ml/train_model.py`, `ml/model.json` |
| 3 | Pengajuan trade-in dan jadwal kunjungan | Selesai | `POST /api/tradeins`, form pengajuan di langkah hasil |
| 4 | Pelacakan status dengan kode | Selesai | `/lacak`, `POST /api/track`, `POST /api/tradeins/<kode>/cancel` |
| 5 | Login admin, daftar dan detail pengajuan | Selesai | `/admin/login`, `/admin/pengajuan`, `/admin/pengajuan/<kode>` |
| 6 | Harga akhir, alasan selisih, dan ubah status | Selesai | `POST /admin/pengajuan/<kode>/harga`, `.../status` |
| 7 | Kelola model perangkat dan harga dasar | Selesai | `/admin/perangkat` + 3 endpoint POST |
| 8 | Dashboard dan evaluasi model | Selesai | `/admin/dashboard`, `/admin/evaluasi` |

### 2.2 Di luar rilis inti — dipastikan tidak dikerjakan

Akun pelanggan, login pelanggan, unggah foto, pembayaran/pencairan kredit, notifikasi email/WhatsApp,
integrasi Apple/stok, pembacaan nomor seri, model non-linear, data transaksi nyata — semuanya tidak
diimplementasikan. Tidak ada dependensi eksternal atau kredensial pihak ketiga.

### 2.3 Prioritas (Must-have / High-want / Nice-to-have)

- **Must-have** (1–4) dan **High-want** (1–4: kelola perangkat, dashboard & evaluasi, penjelasan
  faktor, riwayat status) seluruhnya terpenuhi.
- **Penjelasan faktor** sudah termasuk pada hasil estimasi (bukan hanya daftar angka: terdapat
  kalimat "mengurangi nilai"/"menambah nilai"/"tidak berpengaruh signifikan").
- **Nice-to-have** tidak dikerjakan, kecuali fondasi yang sudah mendukungnya (model linear).

---

## 3. Ambiguitas PRD dan keputusan yang diambil

PRD sengaja membuka beberapa keputusan (bagian 10, 12, 13, 20). Berikut keputusan yang dipakai
sistem dan tercermin di kode, UI, maupun tes.

| # | Hal yang ambigu / terbuka | Keputusan | Alasan & lokasi |
|---|---|---|---|
| 1 | Skala kondisi layar/bodi: "0 terbaik atau sebaliknya, ditetapkan di dokumen desain" | **0 = terbaik** (Mulus) s.d. **3 = terburuk** (Rusak parah) | Label jelas di UI & `ml/catalog.py`; koefisien negatif untuk kondisi lebih buruk |
| 2 | Pilihan kelengkapan | **Direvisi:** empat opsi — **Lengkap (kotak dan charger)** = 3, **Hanya kotak** = 2, **Hanya charger** = 1, **Tidak lengkap (perangkat saja)** = 0. Skor kelengkapan 1 / 0,5 / 0,65 / 0 untuk fitur model (charger lebih bernilai daripada kotak). Data lama (`1` = lengkap) dimigrasikan otomatis ke `3` | Permintaan pemilik produk; `KELENGKAPAN_SKOR` di `ml/catalog.py` |
| 3 | Daftar kapasitas per perangkat | **Direvisi:** setiap baris `device_models` adalah **varian** (model + kapasitas/konfigurasi) dengan `kapasitas_gb` dan label `varian` nyata (mis. `128 GB`, `Wi-Fi · 128 GB`, `16/1 TB`). Validasi server mencocokkan `kapasitas_gb` dengan varian terpilih | `ml/catalog_data.py`; katalog Apple Store 23 Des 2026 |
| 4 | Daftar model awal & harga dasar | **Direvisi:** 103 varian Apple nyata (iPhone 11–18 Pro Max, iPad, MacBook) dengan `harga_dasar` = **harga pasar bekas** harga pasar bekas Apple Store dan `harga_baru` = **harga pasar baru** harga pasar baru Apple Store (bila tercantum). 100 aktif; 3 varian lama nonaktif untuk uji BR-01/PM-02 (iPhone 11 64 GB, iPad Pro 12.9 M1 128 GB, MacBook Air M1 8/256) | `ml/catalog_data.py`, `docs/SUMBER_DATA_HARGA.md` |
| 5 | Toleransi selisih harga akhir | **> 10%** dari estimasi mewajibkan alasan; tepat 10% tidak wajib | `parse_final_price`; pesan PRD dipakai persis |
| 6 | Definisi selisih bila estimasi = 0 | Selisih dianggap 100% bila harga akhir > 0, sehingga alasan wajib | Menghindari pembagian nol |
| 7 | Kapan harga akhir boleh diisi | Hanya saat status **Diperiksa**; setelah Disetujui/Selesai harga terkunci | BR-06; `save_price` & template detail |
| 8 | Penolakan oleh admin | Wajib alasan; harga akhir opsional (mis. perangkat tidak layak) | Status Ditolak: "alasan tercatat" (bagian 05) |
| 9 | Pembatalan oleh admin | Hanya dari status **Diajukan** (sebelum diperiksa) | Matriks hak akses bagian 02 + diagram bagian 05 |
| 10 | Siapa yang boleh membatalkan saat Diperiksa | Tidak ada (pelanggan ditolak 409; admin juga tidak bisa) | BR-08 & AC-09 diuji eksplisit |
| 11 | Retensi data pelanggan | Belum dihapus otomatis; data pelanggan dummy; rekomendasi retensi 1 tahun setelah ditutup dicatat di README | PRD menyerahkan ke pemilik data; untuk demo akademik tidak ada data pribadi asli |
| 12 | Status "Diajukan ke Diperiksa" | Admin menekan **Mulai periksa** saat pelanggan datang | AD-04, diagram bagian 05 |
| 13 | Kapan alasan selisih diisi | Bisa saat simpan harga akhir maupun saat Setujui; Tombol **Setujui** memvalidasi ulang aturan 10% | AD-03, BR-06, AC-07 |
| 14 | Rentang estimasi | `estimasi ± MAE`, dibatasi ke [0, harga pasar bekas varian] | ES-03, ES-04, BR-03 |
| 15 | MAE/MAPE dashboard | Hanya pengajuan **Selesai** dengan harga akhir; MAPE = rata-rata `|estimasi − harga akhir| ÷ harga akhir × 100%` | DB-02; ditampilkan juga rincian per pengajuan |
| 16 | ID pengajuan & kode | `TI-YYYY-XXXX` memakai tahun WITA saat dibuat; 4 karakter terakhir **acak alfanumerik** (tanpa 0/O/1/I) sehingga kode bervariasi & berbeda tiap pengajuan, dicek bentrok + UNIQUE di dalam transaksi `BEGIN IMMEDIATE`. Kode 16 pengajuan seed demo tetap deterministik (`TI-2026-0001`–`0016`) agar contoh pelacakan di README valid | BR-05 |
| 17 | Zona waktu | Semua waktu disimpan ISO 8601 dengan offset `+08:00` dan ditampilkan "… WITA" | BR-12; `app/timeutil.py` |
| 18 | Input jadwal kunjungan | Wajib di masa depan, maksimal 60 hari dari sekarang, diinterpretasikan sebagai WITA | Validasi server + `min` pada input |
| 19 | Kontak pelanggan | Email valid ATAU nomor telepon 8–15 digit; pencocokan email case-insensitive & telepon berbasis digit | PG-01, BR-11 |
| 20 | Klik ganda / jaringan terputus | `idempotency_key` unik per sesi form (UUID) + tombol terkunci saat mengirim; retry dengan kunci sama mengembalikan pengajuan yang sama | PG-04; pesan jaringan terputus mengarahkan ke Lacak Status |
| 21 | Model dinonaktifkan saat memilih | Estimasi/pengajuan ditolak 409 `MODEL_TIDAK_AKTIF`; UI menawarkan "Pilih model lain" dan memuat ulang daftar | BR-01 |
| 22 | `model.json` hilang/rusak | Estimasi & pengajuan mengembalikan 503 `MODEL_TIDAK_TERSEDIA` dengan pesan gangguan; halaman lain, pelacakan, admin tetap jalan | ES-04 dependency gagal |
| 23 | Sesi admin 8 jam | Berbasis tidak aktif: setiap request admin memperbarui `last_activity`; > 8 jam → sesi dihapus & diarahkan login | AK-02 |
| 24 | Cookie Secure (SEC-02) | `HttpOnly`, `SameSite=Lax` aktif; flag `Secure` diaktifkan lewat env `COOKIE_SECURE=1` saat dijalankan di HTTPS | Agar demo lokal `http://127.0.0.1` tetap berfungsi |
| 25 | Secret key | Dibaca dari env `SECRET_KEY`; bila tidak ada, dibuat acak dan disimpan di `instance/secret.key` (tidak masuk kode) | SEC-06 |
| 26 | Pembatasan percobaan pelacakan | Maks. 5 kegagalan per 5 menit per IP → HTTP 429 `TERLALU_BANYAK_PERCOBAAN`; login admin 10 kegagalan/5 menit | SEC-04 |
| 27 | CSRF form admin | Token per sesi pada semua form POST admin, divalidasi server | Pertahanan tambahan (SEC-05) |
| 28 | Password admin | Hash Werkzeug (scrypt) + salt; tidak ada password terbaca di DB/log | SEC-01 |
| 29 | Akhiran & kasus kode | Input kode di-trim dan di-uppercase; pelacakan tetap gagal dengan pesan umum bila format/isi salah | LC-02 |
| 30 | Alasan penolakan di pelacakan | Ditampilkan sebagai "Alasan perubahan / penolakan" | Status Ditolak bagian 05 |
| 31 | Tips/toleransi pemulihan isian admin saat sesi habis | Draft harga akhir & alasan disimpan di `sessionStorage` dan dipulihkan setelah login ulang; dihapus setelah sukses | Kondisi gagal bagian 11 |
| 32 | Teks "Perkiraan nilai tukar Anda…" | Dipakai persis di halaman hasil, disclaimer API, dan halaman estimasi | BR-10 |

---

## 4. Ketertelusuran kebutuhan → implementasi → pengujian

Legenda: ✅ diimplementasikan dan diuji otomatis.

### 4.1 Fitur AI (ES) & aturan bisnis (BR)

| ID | Implementasi | Uji otomatis |
|---|---|---|
| ES-01 | `GET /api/models` (hanya aktif), wizard `/estimasi`, kontrol pilihan | `test_br01_daftar_model_hanya_yang_aktif` |
| ES-02 | `POST /api/estimate` → `ModelStore.load()` + `estimate()`; waktu respons terukur | `test_ac01_estimasi_tampil_dengan_rentang_dan_faktor_di_bawah_2_detik` |
| ES-03 | `faktor[]` berisi label, nilai rupiah, arah, keterangan; UI daftar faktor + bar | `test_es03_faktor_menjelaskan_arah`, `test_ac01_...` |
| ES-04 | Clamp `[0, harga_dasar]` di estimator + `terbatas` flag | `test_ac03_...`, `test_es04_estimasi_selalu_dibatasi` |
| ES-05 | Disclaimer pada respons API, halaman hasil, ringkasan | `test_br10_halaman_hasil_memuat_pernyataan_perkiraan` |
| ES-06 | `ml/generate_dataset.py` (500 baris, seed 42, target dari harga pasar bekas Apple Store × 85% + penyesuaian kondisi) dan `ml/train_model.py` (80/20, MAE/MAPE/RMSE/R², tulis `model.json`) | `test_dataset_dummy_500_baris_deterministik`, `test_katalog_sesuai_data_apple_store`, `test_es06_pelatihan_ulang_menghasilkan_model_dan_metrik` |
| ES-07 | `contoh_prediksi.benar/meleset` di `model.json`; halaman `/admin/evaluasi` | `test_db03_es07_halaman_evaluasi_model` |
| BR-01 | Filter `aktif = 1` di API & validasi server | `test_br01_...`, `test_ac10_...` |
| BR-02 | `validate_condition` (usia 0–120, layar/bodi 0–3, battery 0–100) | `test_ac02_...`, `test_br02_batas_input_lainnya` |
| BR-03 | Clamp estimasi + rentang | `test_ac03_...` |
| BR-04 | `tradeins.estimasi` + snapshot `nama_model_snapshot`, `kategori_snapshot`, `harga_dasar_snapshot` | `test_ac11_ubah_harga_dasar_tidak_mengubah_estimasi_lama` |
| BR-05 | `next_tradein_code` dalam transaksi + UNIQUE `kode` | `test_ac04_...` |
| BR-06 | `parse_final_price` (alasan wajib > 10%) | `test_ac07_...`, `test_selisih_dalam_toleransi_tidak_wajib_alasan` |
| BR-07 | `ADMIN_TRANSITIONS` + `change_status` | `test_ac08_...`, `test_admin_dibatalkan_hanya_dari_diajukan` |
| BR-08 | `CUSTOMER_CANCEL_FROM = "diajukan"`; endpoint cancel memeriksa status | `test_ac09_pg05_...` |
| BR-09 | `status_logs` (dari, ke, oleh, waktu, catatan) di setiap transisi | `test_ac08_...` (urutan log) |
| BR-10 | Teks pernyataan pada hasil & API | `test_br10_...` |
| BR-11 | Pelacakan mencocokkan kode + kontak; pesan generik identik untuk semua kegagalan | `test_ac05_...` |
| BR-12 | `iso_wita`, `format_wita`, `+08:00`, "WITA" | `test_br12_semua_waktu_wita` |

### 4.2 Fitur pelanggan (PG, LC), admin (AK, AD, PM, DB), responsif & keamanan

| ID | Implementasi | Uji otomatis |
|---|---|---|
| PG-01 | Form pengajuan dari halaman hasil (nama, kontak, jadwal) | `test_ac04_...`, `test_validasi_pengajuan_server` |
| PG-02 | Server menghitung ulang estimasi saat submit dan menyimpan seluruh input + estimasi | `test_ac04_...` |
| PG-03 | Langkah sukses menampilkan kode `TI-…`, status Diajukan, petunjuk pelacakan | Diverifikasi browser + `test_ac04_...` |
| PG-04 | `idempotency_key` + UNIQUE; UI mengunci tombol | `test_pg04_klik_ganda_tidak_membuat_pengajuan_ganda` |
| PG-05 | `POST /api/tradeins/<kode>/cancel` | `test_ac09_pg05_...` |
| LC-01 | `POST /api/track` mengembalikan status, estimasi, harga akhir, riwayat | `test_ac05_...` |
| LC-02 | Pesan generik "Kode atau kontak tidak cocok…" untuk kode salah maupun kontak salah | `test_ac05_...` |
| LC-03 | Respons hanya berisi data pengajuan yang cocok | `test_lc03_tidak_menampilkan_data_pelanggan_lain` |
| AK-01 | `admin_required` di semua rute admin; redirect ke login | `test_ac06_admin_wajib_login`, `test_admin_login_salah_dan_benar` |
| AK-02 | Logout + batas tidak aktif 8 jam | `test_ak02_logout_dan_sesi_habis_setelah_8_jam_tidak_aktif` |
| AD-01 | Filter status + pencarian kode/nama, urut terbaru | `test_ad01_daftar_filter_dan_pencarian` |
| AD-02 | Halaman detail lengkap + riwayat | `test_ad02_detail_menampilkan_data_lengkap` |
| AD-03 | Harga akhir & alasan wajib > 10% | `test_ac07_...` |
| AD-04 | Transisi status tervalidasi | `test_ac08_...` |
| PM-01 | Tambah/ubah model + validasi (duplikat, harga > 0, kategori) | `test_pm01_pm02_crud_perangkat` |
| PM-02 | Nonaktif tanpa hapus; pengajuan lama utuh | `test_ac10_...` |
| DB-01 | Jumlah per status & per kategori (bar chart + angka) | `test_db01_dashboard_menampilkan_jumlah_per_status_dan_kategori` |
| DB-02 | MAE & MAPE dari pengajuan Selesai | `test_ac12_db02_mae_dan_mape_dashboard_sesuai_hitungan_manual` |
| DB-03 | Metrik latih/uji + contoh prediksi + koefisien | `test_db03_es07_halaman_evaluasi_model` |
| MB-01–05 | Layout mobile-first, tanpa scroll horizontal 390 px (dicek dengan Playwright), target sentuh ≥ 44 px, fokus terlihat, status selalu bertekstur teks, `prefers-reduced-motion`, `aria-live` | Pemeriksaan browser + Lighthouse: beranda & estimasi **Accessibility 100, Best Practices 100, SEO 100** |
| SEC-01 | Hash password (scrypt) | `test_sec01_password_admin_di_hash` |
| SEC-02 | HttpOnly + SameSite + `COOKIE_SECURE` untuk HTTPS; CSP, nosniff, X-Frame-Options | `test_admin_login_salah_dan_benar`, `test_sec05_header_keamanan_dan_error_generik` |
| SEC-03 | Pemeriksaan sesi di server pada setiap request admin | `test_ac06_...`, `test_csrf_wajib_untuk_post_admin` |
| SEC-04 | Rate limit pelacakan/pembatalan & login | `test_sec04_pembatasan_percobaan_pelacakan` |
| SEC-05 | Validasi server, escaping Jinja/`textContent`, error generik tanpa stack trace | `test_validasi_pengajuan_server`, `test_sec05_...` |
| SEC-06 | Secret dari env/berkas instance; tidak ada kredensial di kode selain akun demo seed yang memang publik | Pemeriksaan manual; `.gitignore` |

### 4.3 Kriteria penerimaan (bagian 18)

| AC | Skenario | Status | Tes |
|---|---|---|---|
| AC-01 | Model aktif + kondisi lengkap → estimasi, rentang, faktor ≤ 2 detik | ✅ | `test_ac01_...` |
| AC-02 | Battery health 120 → ditolak, kolom ditandai | ✅ | `test_ac02_...` |
| AC-03 | Perangkat tua kondisi buruk → estimasi tidak negatif | ✅ | `test_ac03_...` |
| AC-04 | Pengajuan valid → kode `TI-` dan status Diajukan | ✅ | `test_ac04_...` |
| AC-05 | Kode benar + kontak salah → ditolak tanpa mengungkap data | ✅ | `test_ac05_...` |
| AC-06 | Belum login membuka halaman admin → diarahkan ke login | ✅ | `test_ac06_...` |
| AC-07 | Status Diperiksa + harga beda 15% tanpa alasan → ditolak | ✅ | `test_ac07_...` |
| AC-08 | Status Selesai → Diajukan ditolak | ✅ | `test_ac08_...` |
| AC-09 | Status Diperiksa → pelanggan membatalkan ditolak | ✅ | `test_ac09_pg05_...` |
| AC-10 | Model dinonaktifkan → hilang dari daftar; pengajuan lama utuh | ✅ | `test_ac10_...` |
| AC-11 | Harga pasar bekas varian diubah → estimasi pengajuan lama tetap | ✅ | `test_ac11_ubah_harga_pasar_bekas_tidak_mengubah_estimasi_lama` |
| AC-12 | Dashboard MAE/MAPE sesuai hitungan manual | ✅ | `test_ac12_db02_...` |

---

## 5. Model data & konsistensi (bagian 10)

Empat tabel inti dibuat sesuai PRD: `device_models`, `admins`, `tradeins`, `status_logs`.
Kolom tambahan yang ditambahkan untuk integritas (tidak mengubah arti tabel):

- `tradeins.nama_model_snapshot`, `kategori_snapshot`, `harga_dasar_snapshot` — menjaga pengajuan lama
  tetap utuh saat model diubah/dinonaktifkan (BR-04, PM-02).
- `tradeins.idempotency_key` (UNIQUE) — mencegah pengajuan ganda (PG-04).
- `status_logs.catatan` — alasan penolakan/pembatalan dan konteks perubahan status.

Seluruh waktu berupa string ISO 8601 dengan offset `+08:00`. Nilai rupiah bilangan bulat.
`kondisi_layar`/`kondisi_bodi` divalidasi 0–3. Status dibatasi CHECK constraint sesuai enam nilai PRD.

## 6. Keputusan visual (referensi apple.com)

- Bahasa visual: minimalis, ruang lega, tipografi sistem besar dengan letter-spacing rapat, aksen biru
  `#0071e3`, latar `#f5f5f7`/putih, panel gelap untuk momen kontras, tombol pil, kartu bersudut besar.
- Design system `ui-ux-pro-max` (`design-system/apple-trade-in-estimator/MASTER.md`) menghasilkan arah
  *Minimalism & Swiss Style*. Palet gelap-emas dan font Cormorant/Montserrat dari generator
  **dioverride** karena user meminta referensi apple.com dan brand reference lebih tinggi prioritasnya
  — keputusan ini dicatat di `design-system/apple-trade-in-estimator/pages/home.md`.
- Tidak memakai logo Apple, gambar, atau aset berhak cipta. Brand mark adalah ikon panah tukar kustom.
- Semua ikon berupa SVG inline (tanpa emoji), fokus keyboard terlihat, animasi menghormati
  `prefers-reduced-motion`, dan setiap status memakai teks (tidak hanya warna).

## 7. Risiko & mitigasi

| Risiko | Dampak | Mitigasi di sistem |
|---|---|---|
| Harga pasar berubah sewaktu-waktu | Estimasi cepat kedaluwarsa | Harga acuan bertanggal (23 Des 2026) dan dapat diperbarui lewat `ml/catalog_data.py` + pelatihan ulang; anomali sumber dicatat di `docs/SUMBER_DATA_HARGA.md` |
| Model linear terlalu sederhana | Kasus ekstrem meleset | Clamp `[0, harga pasar bekas varian]`, rentang MAE, alasan wajib bila selisih > 10% |
| Pelanggan salah mengisi kondisi | Selisih harga besar | Pilihan kondisi berupa kartu berlabel + deskripsi; alasan selisih wajib |
| Estimasi dianggap janji harga | Kekecewaan pelanggan | Disclaimer pada hasil, API, ringkasan; edukasi FAQ |
| Data kontak bocor | Pelanggaran privasi | Pelacakan butuh kode + kontak; pesan generik; rate limit; tidak ada data asli |
| Dua admin bekerja bersamaan | Kode ganda / transisi ganda | `BEGIN IMMEDIATE`, UNIQUE kode, update bersyarat status |
| Sesi admin dicuri | Akses tidak sah | Cookie HttpOnly + SameSite (+ Secure di HTTPS), CSRF token, idle timeout 8 jam |
| `model.json` rusak | Estimasi gagal | 503 dengan pesan ramah; bagian lain jalan; petunjuk pelatihan ulang di halaman evaluasi |

## 8. Keterbatasan yang diakui

1. **Bukan HTTPS di lokal** — Secure cookie diaktifkan lewat `COOKIE_SECURE=1` saat deploy di balik
   reverse proxy HTTPS; server pengembangan Flask bukan server produksi.
2. **Rate limit in-memory per proses** — cukup untuk demo satu toko; produksi sebaiknya memakai penyimpanan
   bersama.
3. **Locale tanggal** — format tanggal ditulis dalam bahasa Indonesia dengan bulan singkat (`Des`) dan WITA;
   input `datetime-local` mengikuti locale browser.
4. **Retensi data otomatis** belum dijadwalkan (keputusan pemilik data, PRD bagian 20).
5. **Belum ada unggah foto/notifikasi/pembayaran** — memang di luar rilis inti.
6. **Target pelatihan tetap simulasi** — harga acuan bekas/baru berasal dari harga pasar Apple Store 23 Des
   2026, tetapi nilai tukar tambah yang dipelajari model (rasio 85% + penyesuaian kondisi; MAPE 2,48%
   pada data uji) adalah simulasi akademik, bukan harga beli resmi Apple dan tidak boleh
   diklaim sebagai akurasi transaksi nyata.

---

## 10. Addendum revisi 23 Desember 2026 — penyesuaian harga pasar Apple Store

Permintaan pemilik produk: menyesuaikan isi website dan estimasi nilai tukar dengan **harga pasar
baru dan bekas produk Apple dari https://www.apple.com/**, serta memastikan produk
dan klasifikasinya sesuai data sesungguhnya.

**Yang berubah:**

1. **Katalog** (`ml/catalog_data.py`) — 103 varian nyata (73 iPhone, 16 iPad, 14 MacBook) dari tab
   Apple Store (diakses 23 Des 2026), menggantikan 15 model dummy.
   Kategori tetap iPhone/iPad/MacBook; Apple Watch & AirPods belum termasuk (Watch memakai ukuran
   mm tanpa kapasitas penyimpanan di pricelist; AirPods tidak punya daftar harga bekas).
2. **Skema data** — `device_models` mendapat kolom `varian`, `kapasitas_gb`, `harga_baru`;
   `tradeins` menyimpan snapshot `varian_snapshot`, `harga_baru_snapshot`. Database lama otomatis
   dimigrasikan dan katalog dummy diganti sekali saat aplikasi dijalankan.
3. **Arti `harga_dasar`** — kini **harga pasar bekas varian** (harga pasar bekas Apple Store), sekaligus batas
   atas estimasi (BR-03 tetap terpenuhi). **Harga pasar baru** (harga pasar baru Apple Store) disimpan di
   `harga_baru` dan ditampilkan sebagai pembanding di halaman estimasi, ringkasan, pelacakan, detail
   admin, dan evaluasi model.
4. **API `/api/models`** — mengelompokkan varian per keluarga model (46 keluarga aktif, 100 varian
   aktif) dengan `harga_dasar`, `harga_baru`, `harga_bekas_min`, `harga_baru_min`.
5. **Dataset & model** — target pelatihan = `harga_bekas × 85% × (1 − depresiasi usia/layar/bodi/
   kamera/baterai/kelengkapan) + derau`; kapasitas tidak dihitung dua kali karena harga bekas tiap varian
   sudah berbeda menurut kapasitas. Metrik uji: MAE Rp 202.259, MAPE 2,48%, RMSE Rp 307.413,
   R² 0,9950.
6. **Admin perangkat** — dikelompokkan per keluarga model; tambah/ubah varian mencakup nama model,
   varian, kategori, kapasitas GB, harga pasar bekas, dan harga pasar baru (opsional).
7. **UI & teks** — label "harga dasar dummy" diganti "harga pasar bekas/baru", sumber harga dan
   disclaimer harga pasar ditampilkan di beranda, estimasi, footer, dan admin.
8. **Tes** — 53 tes lulus; tes baru `test_katalog_sesuai_data_apple_store` mengunci jumlah varian,
   status nonaktif, dan sampel harga nyata (iPhone 13/16/17 Pro Max/18 Pro Max, iPad 11 2025,
   MacBook Neo 2026).

9. **Kelengkapan empat pilihan (revisi lanjutan)** — selain **Lengkap** dan **Tidak lengkap**, pelanggan
   dapat memilih **Hanya kotak** atau **Hanya charger**. Dampak terhadap estimasi (relatif terhadap
   harga pasar bekas): lengkap = 0%; hanya charger ≈ −1,2%; hanya kotak ≈ −1,7%; perangkat saja ≈ −3,4%
   (maksimum pengurangan kelengkapan 4% dari nilai acuan sebelum rasio trade-in 85%).
   Data pengajuan lama dengan `kelengkapan = 1` (lengkap) dipetakan ke `3` lewat `PRAGMA user_version = 2`.

10. **Login pelanggan (revisi lanjutan, override PRD "tanpa akun")** — pelanggan masuk dengan
    **nama, email, dan nomor telepon** di `/login` sebelum memulai estimasi; data disimpan di tabel
    `customers` (email unik, `dibuat_pada`, `terakhir_masuk`) dan pengajuan menyimpan `customer_id`.
    Sesi login pelanggan bertahan 30 hari (cookie sesi), sedangkan sesi admin tetap dibatasi 8 jam
    tidak aktif. Sidebar menampilkan menu **Login** untuk tamu dan nama/email + **Keluar** untuk
    pelanggan yang sudah masuk. Form pengajuan terisi otomatis dari akun pelanggan.

11. **Kondisi lensa kamera khusus iPhone** — pada langkah kondisi, kategori iPhone menampilkan pilihan
    **Kondisi lensa kamera** dengan 4 tingkat kerusakan yang sama: Mulus (0), Lecet halus (1), Retak atau
    goresan dalam (2), Rusak parah (3). Untuk iPad/MacBook pilihan disembunyikan dan nilainya selalu 0.
    Dampak pada target simulasi: 0% / −4% / −10% / −18% dari nilai acuan; kolom `kondisi_kamera`
    ditambahkan di `tradeins` (data lama default 0 = Mulus) dan ditampilkan di detail admin, pelacakan,
    serta contoh evaluasi model.

12. **Riwayat pengajuan per pelanggan (`/akun`)** — setiap pengajuan menyimpan `customer_id`; halaman
    **Pengajuan Saya** (menu sidebar setelah login) menampilkan profil login tersimpan beserta seluruh
    riwayat pengajuan perangkat pelanggan (kode, tanggal, perangkat/varian, estimasi, harga akhir,
    status, tautan detail). Login kembali dengan email yang sama memuat riwayat yang sama; pengajuan
    lama dengan kontak email sama otomatis ditautkan (`customer_id` diisi saat login). Pelanggan lain
    tidak dapat melihat riwayat tersebut.

13. **Kesiapan deploy Vercel** — error `FLASK_ENTRYPOINT_NOT_FOUND` diatasi dengan entrypoint
    eksplisit `api/index.py` (`app = create_app()`) + `vercel.json` (`@vercel/python`), dependensi
    runtime dipisah ke `requirements.txt` (Flask saja) dan dependensi ML ke `requirements-ml.txt`.
    Di lingkungan Vercel, data runtime (SQLite/secret) otomatis memakai `/tmp/tradein-instance`,
    cookie sesi `Secure`, dan `ml/model_embedded.py` menjadi fallback bila `ml/model.json` tidak
    ter-bundle. `.vercelignore` mengecualikan tests/docs/design-system dari bundel.

14. **Sinkronisasi data realtime lintas instance serverless** — `app/shared_store.py` menyimpan
    berkas SQLite (base64) ke Redis/KV (env `KV_REST_API_URL`/`KV_REST_API_TOKEN` atau
    `UPSTASH_REDIS_REST_URL`/`UPSTASH_REDIS_REST_TOKEN`); sebelum tiap request DB ditarik dari KV dan
    setelah request diunggah kembali (journal SQLite `DELETE` agar satu berkas konsisten). Tanpa KV,
    aplikasi jatuh ke `/tmp` lokal (tidak realtime antar instance). Diuji dengan dua instance berbeda
    + KV tiruan (`test_penyimpanan_bersama_antar_instance_serverless_realtime`) dan
    `test_secret_key_stabil_antar_instance_serverless_csrf_admin`.

15. **Dukungan PostgreSQL Neon** — saat env `DATABASE_URL` / `POSTGRES_URL` / `DATABASE_URL_UNPOOLED`
    (integrasi Neon–Vercel) tersedia, `app/db.py` otomatis memakai `psycopg` (wrapper `PgConnection`,
    placeholder `?` → `%s`, `RETURNING id`, tanpa prepared statement agar cocok dengan pooler Neon) dan
    membuat 5 tabel PostgreSQL; tanpa env tersebut tetap SQLite + KV. Diuji end-to-end dengan server
    PostgreSQL lokal (`tests/test_postgres_integration.py`: login pelanggan, estimasi, pengajuan,
    idempotensi, pelacakan, akun, login admin, proses status hingga selesai, dashboard, perangkat,
    evaluasi). Total **62 tes lulus**.

**Detail lengkap:** lihat `docs/SUMBER_DATA_HARGA.md` (metode kurasi, aturan prioritas varian
kanonik, anomali harga sumber, dan tabel 103 varian).

## 9. Rekomendasi lanjutan (di luar rilis inti)

- Fitur retensi/penghapusan data otomatis dan halaman kebijakan privasi.
- Migrasi ke HTTPS + server WSGI produksi (waitress/gunicorn) + penyimpanan rate limit bersama.
- Ekspor laporan evaluasi model (PDF/CSV) untuk lampiran laporan akademik.
- Uji usability formal untuk memverifikasi target ≥ 85% pengajuan selesai tanpa bantuan dan median ≤ 2 menit.
- Bila ingin notifikasi email/WhatsApp atau unggah foto, buat rilis terpisah sesuai prioritas Nice-to-have.
