# Page Override — Beranda & seluruh halaman publik

> Override ini menggantikan token warna dan tipografi pada `MASTER.md` untuk proyek
> Apple Trade-In Estimator. Alasan: user meminta referensi visual **apple.com**; brand reference
> lebih tinggi prioritasnya daripada rekomendasi generator.

## Arah visual

- Gaya dasar tetap dari Master: **Minimalism & Swiss Style**, variance 3/10 (centered),
  motion 4/10 (standard), density 4/10 (standard).
- Referensi: tipografi besar ala apple.com, ruang lega, kontras tinggi, aksen biru tunggal,
  panel gelap untuk momen statement, kartu bersudut besar, tombol pil, tidak memakai logo/aset Apple.

## Token pengganti

| Role | Nilai | Catatan |
|---|---|---|
| Background | `#f5f5f7` / `#fbfbfd` / `#ffffff` | Latar abu Apple & putih |
| Ink | `#1d1d1f` | Teks utama, bukan hitam murni |
| Ink sekunder | `#6e6e73` | Pastikan kontras ≥ 4.5:1 untuk teks kecil |
| Hairline | `#d2d2d7` / `#e8e8ed` | Garis tipis |
| Accent / CTA | `#0071e3` (hover `#0077ed`) | Biru Apple |
| Link | `#0066cc` | |
| Dark panel | `#161617` → `#000000` | Section statement & stage hero |
| Success / Warning / Error | `#1d8a3c` / `#8a5300` / `#c4261d` | Selalu disertai teks/ikon, bukan warna saja |

## Tipografi

- Font stack sistem: `-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI", Inter, Roboto, sans-serif`
  (tanpa Google Fonts eksternal — runtime offline).
- Heading: weight 700, letter-spacing −0.03 s.d. −0.04em, line-height ~1.05.
- Body: 16–17px, line-height 1.5, warna ink sekunder untuk paragraf pendukung.
- Angka rupiah: `font-variant-numeric: tabular-nums`.

## Efek & gerakan

- Transisi 150–300ms; hover lift kartu `translateY(-4px)`.
- Reveal on scroll via IntersectionObserver (18px translate + opacity), otomatis nonaktif pada
  `prefers-reduced-motion: reduce`.
- Animasi float halus hanya pada visual hero dekoratif.

## Checklist pra-pengiriman

- [x] Ikon SVG (tanpa emoji), `aria-hidden` untuk dekoratif.
- [x] Semua target klik ≥ 44px pada halaman pelanggan.
- [x] Fokus keyboard terlihat (`:focus-visible`).
- [x] Kontras teks ≥ 4.5:1 (diperiksa Lighthouse; lihat README).
- [x] `prefers-reduced-motion` dihormati.
- [x] Responsif 390px, 768px, 1024px, 1440px; tanpa scroll horizontal di 390px untuk halaman pelanggan.
- [x] Status selalu memakai label teks.
