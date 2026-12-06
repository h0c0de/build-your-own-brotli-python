# Catatan Build 64 — Dekoder Brotli

## Irisan 1 — Framing

- Jangkar tabel diverifikasi dari RFC itu sendiri:
  CRC-32 Lut0/1/2 (sebagai urutan byte) persis sama
  dengan tabel di §7.1. Ekstraksi LUT + transformasi
  dari teks RFC lolos hitungan 256/256/256/121.
- **Bug loop utama**: sesudah meta-block dengan
  ISLAST=1 selesai, aliran SELESAI — tidak selalu ada
  meta-block kosong penutup. Struktur do-while yang
  membaca header berikutnya berlari keluar aliran.
- **Pohon keputusan WBITS**: pola `1001` (nilai 21)
  berbagi awalan bit (1,0,0) dengan keluarga pola
  7-bit (nilai 10–15, 17). Percabangan harus membaca
  3 bit sebelum memutuskan; versi pertama yang
  bercabang pada 2 bit menolak lgwin=21 sebagai
  "pola tidak sah".

## Irisan 2 — Kode prefix & perintah

- Urutan kode panjang-kode Brotli BUKAN urutan
  DEFLATE: Brotli memakai
  `1,2,3,4,0,5,17,6,16,7,8,9,10,11,12,13,14,15`
  dan alfabet panjang-kodenya hanya 18 simbol —
  tidak ada simbol 18; pengulangan nol hanya
  simbol 17 (3–10 kali).
- **Temuan terbesar irisan ini**: pengulangan
  panjang kode 16/17 tidak boleh dimodelkan sebagai
  "rantai yang disiram saat simbol lain tiba".
  Referensi (ProcessRepeatedCodeLength di
  decode.c) mengisi posisi secara inkremental:
  setiap simbol 16/17 langsung mengisi selisih
  posisinya, dan loop berhenti begitu anggaran
  Kraft habis. Model tunda membaca satu simbol
  terlalu banyak tepat saat Kraft selesai di
  batas rantai — gejala: pohon perintah quickfox
  q=5 terbaca sebagai kode sederhana omong
  kosong (simbol 837 dari alfabet 704). Sesudah
  ditulis ulang persis semantik referensi, semua
  62 cek irisan 2 hijau pada larian pertama.
- Inisialisasi block type: §6 RFC (prev=1, cur=0)
  vs redaksi §10 yang terbalik. Sumber referensi
  (state.c: `block_type_rb = {1,0}` per kategori)
  memenangkan §6.

## Irisan 3 — Fitur penuh

- Kapitalisasi kamus (Ferment) meniru persis
  model "terlalu sederhana" referensi: byte awal
  < 0xC0 → XOR 32 bila a–z (konsumsi 1); < 0xE0 →
  byte kedua XOR 32 (konsumsi 2); selain itu byte
  ketiga XOR 5 (konsumsi 3). Bukan kapitalisasi
  Unicode yang benar — dan memang tidak boleh
  benar, karena wasitnya begitu.
- **Bug escape Appendix B**: RFC mencetak afiks
  transformasi dengan escape gaya C. Ekstraktor
  awal hanya menangani `\"`; transformasi 50
  (suffix `\n\t`) terbaca sebagai 4 byte literal
  `\`, `n`, `\`, `t` alih-alih 2 byte (LF, TAB),
  dan transformasi 102 punya prefix `\xc2\xa0`
  (NBSP UTF-8). Akibatnya kata kamus tertentu
  2 byte lebih panjang dari seharusnya — posisi
  perintah bergeser diam-diam sampai referensi
  kamus lain menabrak batas transformasi > 120.
  Diagnosis: jejak perintahku dibandingkan dengan
  jejak dekoder C referensi yang dibangun dengan
  `BROTLI_ENABLE_LOG=1`; perintah pertama yang
  berbeda menunjuk tepat ke referensi kamus
  (jarak 233444, kata "fashion", transformasi 50).
  Escape lengkap di Appendix B: `\"` ×12, `\n` ×2,
  `\t` ×1, `\xNN` ×2 — semua kini diuraikan.

## Irisan 4 — Korpus penuh

- Semua pasangan `tests/testdata` repo resmi
  (24 pasangan + 2 set potongan) byte-exact.
- Matriks diferensial kualitas 0–11 × 5 korpus,
  lgwin {10,13,18,21,24}, 3 mode — semua cocok.
- Total seri uji: **268 cek, 0 gagal**.

## Catatan penerbitan

- Kamus diterbitkan sebagai `kamus.txt` (base64),
  bukan biner: jalur push seri ini hanya menerima
  berkas teks UTF-8. Byte hasil urai diverifikasi
  SHA-256 di uji irisan 1, jadi representasi teks
  tidak mengubah jaminan isi.

## Kelonggaran yang dinyatakan terbuka

- Kode prefix kompleks yang tidak lengkap (Kraft
  kurang) dengan ≥2 simbol tidak ditolak secara
  ketat; jalur dekode yang tak terdefinisi akan
  gagal saat dipakai, bukan saat dibaca.
- Pemeriksaan "nibble teratas MLEN harus bukan-nol"
  dan "bit pengisi ISLASTEMPTY harus nol" tidak
  ditegakkan — dekoder ini menerima aliran yang
  sedikit lebih longgar daripada referensi.
- Byte sisa sesudah meta-block terakhir tidak
  diperiksa.
- Large-window Brotli (RFC 9841, jendela > 24 bit
  / mode WBITS khusus) di luar cakupan.
