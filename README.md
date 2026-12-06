# Build Your Own Brotli Decoder — Python

Dekoder **Brotli (RFC 7932)** yang ditulis dari nol
dalam Python murni, mengikuti seri *build-your-own-x*.
RFC 7932 hanya menstandarkan dekoder (enkoder bebas),
jadi proyek ini memang hanya membangun dekoder —
tetapi dekoder yang **penuh**: setiap aliran sah yang
dihasilkan enkoder referensi harus terurai byte-exact.

## Isi

| Berkas | Isi |
|---|---|
| `brotlidec.py` | Dekoder lengkap: bit reader LSB-first, header aliran & meta-block, kode prefix sederhana + kompleks, block switching 3 kategori, peta konteks (RLE + IMTF), 4 mode konteks literal, parameter jarak NPOSTFIX/NDIRECT, ring buffer jarak, kamus statis + transformasi |
| `tabel.py` | Lut0/Lut1/Lut2 (§7.1) + 121 transformasi kata (Appendix B), diekstrak terprogram dari teks RFC 7932 |
| `kamus.txt` | Kamus statis Appendix A dalam base64; byte hasil urainya 122.784 byte, SHA-256 `20e42eb1…35c70` (identik dengan `c/common/dictionary.bin` di repo resmi google/brotli). Format teks dipilih agar repo murni teks; isinya diverifikasi hash di uji irisan 1 |
| `uji_irisan1.py` … `uji_irisan4.py` | 268 pemeriksaan dalam 4 irisan |

## Pakai

```python
import brotlidec

data = brotlidec.urai(aliran_terkompresi)  # -> bytes
```

`brotlidec.BrotliError` dilempar untuk aliran yang
tidak sah atau terpotong.

## Cakupan

- Jendela 10–24 bit (large-window RFC 9841 di luar
  cakupan, dinyatakan terbuka)
- Meta-block terkompresi, tak-terkompresi, dan
  metadata; banyak meta-block per aliran
- Kode prefix sederhana (1–4 simbol) dan kompleks
  (rantai pengulangan 16/17 persis semantik referensi)
- Block type sampai 256 per kategori + block switching
- Peta konteks literal (64 konteks × tipe) dan jarak
  (4 konteks × tipe), RLEMAX + inverse move-to-front
- Mode konteks LSB6 / MSB6 / UTF8 / Signed
- Jarak khusus (16 simbol ring buffer), jarak langsung
  NDIRECT, jarak jauh berparameter NPOSTFIX
- Kamus statis: 13.504 kata, 121 transformasi termasuk
  kapitalisasi ala referensi yang "disederhanakan"
  untuk rune UTF-8 2/3 byte

## Verifikasi — 268 cek, semua lulus

- **Jangkar dari RFC sendiri**: CRC-32 Lut0/1/2 cocok
  dengan nilai yang dicetak RFC §7.1
  (`0x8e91efb7` / `0xd01a32f4` / `0x0dd7a0d6`);
  SHA-256 kamus cocok dengan repo resmi.
- **Korpus resmi**: semua pasangan `tests/testdata`
  dari repo google/brotli terurai byte-exact,
  termasuk gabungan potongan aliran `.00…`.
- **Diferensial melawan wasit** `brotli` 1.1.0
  (binding implementasi referensi C): kualitas 0–11,
  lgwin 10–24, mode GENERIC/TEXT/FONT, data teks,
  JSON, acak, biner campuran, UTF-8 multibyte
  (Sirilik, Tionghoa, emoji), data heterogen ±280 KB
  dengan block switching berat, dan aliran multi
  meta-block — semua byte-exact.
- Aliran terpotong ditolak dengan `BrotliError`.

Dua temuan menarik selama pembangunan (detail di
`CATATAN.md`): semantik pengulangan panjang kode
harus meniru pengisian inkremental referensi, bukan
model rantai yang ditunda; dan Appendix B mencetak
afiks transformasi dengan escape gaya C (`\n`, `\t`,
`\xNN`) yang bila terlewat akan menggeser panjang
keluaran kata kamus secara diam-diam.

## Rujukan

- RFC 7932 — *Brotli Compressed Data Format*
  (Alakuijala & Szabadka, 2016)
- Repo resmi [google/brotli](https://github.com/google/brotli)
  — korpus uji, kamus, dan sumber C sebagai wasit
  baca-saja saat pembangunan
- Paket Python `brotli` 1.1.0 sebagai wasit diferensial

Kode pendidikan — untuk produksi pakai paket `brotli`
resmi.
