"""Uji irisan 4: korpus resmi penuh + matriks diferensial.

1. Semua pasangan berkas uji resmi repo google/brotli
   (tests/testdata): X.compressed harus terurai persis
   menjadi X; gabungan potongan .00.. juga diuji.
2. Matriks diferensial melawan wasit `brotli` 1.1.0:
   korpus x kualitas 0..11 x lgwin x mode.
3. Aliran rusak: terpotong harus ditolak dengan
   BrotliError, bukan menggantung atau crash lain.
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brotli

import brotlidec

REF = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "..", "brotli-ref", "repo", "tests", "testdata")

gagal = 0
total = 0


def cek(kondisi, pesan):
    global gagal, total
    total += 1
    if not kondisi:
        gagal += 1
        print("GAGAL:", pesan)


# 1. Korpus resmi
nama = sorted(os.listdir(REF))
pasangan = 0
for n in nama:
    if n.endswith(".compressed"):
        asli = open(os.path.join(REF, n[:-len(".compressed")]),
                    "rb").read()
        aliran = open(os.path.join(REF, n), "rb").read()
        cek(brotli.decompress(aliran) == asli,
            "wasit mengurai " + n)
        try:
            hasil = brotlidec.urai(aliran)
        except Exception as e:
            cek(False, "korpus %s (pengecualian %r)" % (n, e))
            continue
        cek(hasil == asli, "korpus " + n)
        pasangan += 1
cek(pasangan >= 20, "pasangan korpus >= 20 (%d)" % pasangan)

# Gabungan potongan aliran (chunk untuk dekoder streaming)
for dasar in ("empty", "x"):
    gabung = b""
    i = 0
    while os.path.exists(
            os.path.join(REF, "%s.compressed.%02d" % (dasar, i))):
        gabung += open(os.path.join(
            REF, "%s.compressed.%02d" % (dasar, i)), "rb").read()
        i += 1
    if gabung:
        asli = open(os.path.join(REF, dasar), "rb").read()
        cek(brotlidec.urai(gabung) == asli,
            "gabungan potongan " + dasar)

# 2. Matriks diferensial
alice = open(os.path.join(REF, "alice29.txt"), "rb").read()
rng = random.Random(2026)
korpus = [
    ("alice 30k", alice[:30000]),
    ("teks indo", ("Berita hari ini: pemerintah kota "
                   "mengumumkan jadwal baru. " * 300).encode()),
    ("json", ('{"nama":"vero","kota":"Samarinda",'
              '"aktif":true,"skor":[1,2,3]}' * 200).encode()),
    ("acak 20k", rng.randbytes(20000)),
    ("campuran", alice[:10000] + rng.randbytes(5000)
     + b"\x00" * 5000 + alice[10000:20000]),
]
for nama_k, data in korpus:
    for q in range(12):
        try:
            hasil = brotlidec.urai(brotli.compress(data, quality=q))
        except Exception as e:
            cek(False, "%s q=%d (pengecualian %r)" % (nama_k, q, e))
            continue
        cek(hasil == data, "%s q=%d" % (nama_k, q))
    for lgwin in (10, 13, 18, 21, 24):
        hasil = brotlidec.urai(
            brotli.compress(data, quality=7, lgwin=lgwin))
        cek(hasil == data, "%s lgwin=%d" % (nama_k, lgwin))
    for mode, mn in ((brotli.MODE_GENERIC, "GENERIC"),
                     (brotli.MODE_TEXT, "TEXT"),
                     (brotli.MODE_FONT, "FONT")):
        hasil = brotlidec.urai(
            brotli.compress(data, quality=9, mode=mode))
        cek(hasil == data, "%s mode %s" % (nama_k, mn))

# 3. Aliran rusak
utuh = brotli.compress(alice[:5000], quality=9)
for potong in (1, 3, len(utuh) // 2, len(utuh) - 1):
    try:
        brotlidec.urai(utuh[:potong])
        cek(False, "terpotong %d diterima" % potong)
    except brotlidec.BrotliError:
        cek(True, "terpotong %d ditolak" % potong)
    except Exception as e:
        cek(False, "terpotong %d pengecualian lain %r"
            % (potong, e))

print("irisan 4: %d cek, %d gagal" % (total, gagal))
sys.exit(1 if gagal else 0)
