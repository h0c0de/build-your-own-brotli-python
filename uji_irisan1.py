"""Uji irisan 1: jangkar tabel + framing meta-block.

Jangkar: CRC-32 Lut0/1/2 persis seperti dicetak
RFC 7932 7.1; SHA-256 kamus = nilai resmi repo
google/brotli. Framing: aliran kosong resmi,
potongan-potongan (chunk) testdata, blok
tak-terkompresi (data acak), semua nilai WBITS.
"""

import hashlib
import os
import random
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import brotli  # wasit

import brotlidec
from tabel import LUT0, LUT1, LUT2, TRANSFORMASI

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


# Jangkar tabel dari RFC
cek(zlib.crc32(bytes(LUT0)) & 0xFFFFFFFF == 0x8E91EFB7, "CRC Lut0")
cek(zlib.crc32(bytes(LUT1)) & 0xFFFFFFFF == 0xD01A32F4, "CRC Lut1")
cek(zlib.crc32(bytes(LUT2)) & 0xFFFFFFFF == 0x0DD7A0D6, "CRC Lut2")
cek(len(TRANSFORMASI) == 121, "121 transformasi")
cek(hashlib.sha256(brotlidec._KAMUS).hexdigest()
    == "20e42eb1b511c21806d4d227d07e5dd06877d8ce7b3a817f378f313653f35c70",
    "SHA-256 kamus")

# Aliran kosong resmi + gabungan potongannya
kosong = open(os.path.join(REF, "empty.compressed"), "rb").read()
cek(brotlidec.urai(kosong) == b"", "empty.compressed")
potongan = b""
i = 0
while os.path.exists(os.path.join(REF, "empty.compressed.%02d" % i)):
    potongan += open(os.path.join(
        REF, "empty.compressed.%02d" % i), "rb").read()
    i += 1
cek(brotlidec.urai(potongan) == b"", "gabungan potongan empty terurai")
cek(brotlidec.urai(brotli.compress(b"")) == b"", "wasit: kosong")

# Blok tak-terkompresi: data acak berbagai ukuran & kualitas
rng = random.Random(64)
for ukuran in (1, 7, 100, 4096, 65536, 200000):
    data = rng.randbytes(ukuran)
    for q in (0, 1, 5):
        cek(brotlidec.urai(brotli.compress(data, quality=q)) == data,
            "acak %d q=%d" % (ukuran, q))

# Semua nilai WBITS lewat lgwin wasit
data = b"halo brotli " * 40
for lgwin in range(10, 25):
    aliran = brotli.compress(data, lgwin=lgwin)
    cek(brotlidec.urai(aliran) == data, "lgwin=%d" % lgwin)

print("irisan 1: %d cek, %d gagal" % (total, gagal))
sys.exit(1 if gagal else 0)
