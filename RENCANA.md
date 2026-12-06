# Rencana Build 64 — Dekoder Brotli (RFC 7932)

Panduan: RFC 7932 (teks resmi dibekukan di
../brotli-ref/rfc7932.txt). Wasit: paket `brotli`
1.1.0 (binding resmi implementasi referensi C) +
korpus resmi repo google/brotli `tests/testdata`
(pasangan asli ↔ .compressed).

Data spek yang menyertai dekoder:
- `kamus.bin` — kamus statis RFC 7932 Appendix A,
  122.784 byte, SHA-256
  20e42eb1b511c21806d4d227d07e5dd06877d8ce7b3a817f378f313653f35c70
  (identik dengan c/common/dictionary.bin repo resmi).
- `tabel.py` — LUT konteks literal §7.1 (Lut0/1/2)
  + 121 transformasi kata Appendix B, diekstrak
  terprogram dari teks RFC (penghitung terverifikasi:
  256/256/256/121; kutip ter-escape pada 12 baris
  suffix terbukti perlu penanganan khusus).

Lingkup: DEKODER penuh RFC 7932 — jendela s.d. 24
bit (large-window RFC 9841 di luar lingkup, dinyatakan
terbuka), meta-block terkompresi/tak-terkompresi/
metadata, kode prefix sederhana + kompleks, tiga
kategori block type dengan block switching, peta
konteks (RLE + inverse move-to-front), mode konteks
literal LSB6/MSB6/UTF8/Signed, parameter jarak
NPOSTFIX/NDIRECT, ring buffer jarak, kamus statis +
121 transformasi. Enkoder TIDAK dibangun (RFC
memang hanya menstandarkan dekoder).

## Irisan

1. **Framing** — bit reader LSB, ukuran jendela §9.1,
   header meta-block §9.2, blok tak-terkompresi +
   metadata + aliran kosong.
2. **Kode prefix + perintah** — kode sederhana &
   kompleks §3.4–3.5, meta-block terkompresi satu
   block type per kategori, perintah insert-and-copy,
   jarak pendek ring buffer.
3. **Fitur penuh** — block switching, peta konteks,
   parameter jarak jauh, kamus statis + transformasi.
4. **Korpus penuh** — semua pasangan testdata resmi +
   diferensial wasit lintas kualitas 0–11, mode, dan
   ukuran jendela; pagar ditutup.

## Pagar selesai

- [x] Irisan 1 lulus uji
- [x] Irisan 2 lulus uji
- [x] Irisan 3 lulus uji
- [x] Irisan 4 lulus uji
- [x] README + CATATAN lengkap
- [x] Total 268 cek, semua lulus
