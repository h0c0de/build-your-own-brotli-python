"""Uji irisan 2: meta-block terkompresi dasar.

Korpus teks & pola berulang pada banyak kualitas
dan mode; perintah insert-and-copy, salinan tumpang
tindih (jarak < panjang salin), jarak khusus ring
buffer. Semua dibandingkan byte-per-byte dengan
data asli (wasit hanya mengompresi).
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


def uji(data, pesan, **kw):
    try:
        hasil = brotlidec.urai(brotli.compress(data, **kw))
    except Exception as e:
        cek(False, "%s (pengecualian %r)" % (pesan, e))
        return
    cek(hasil == data, pesan)


alice = open(os.path.join(REF, "alice29.txt"), "rb").read()
fox = open(os.path.join(REF, "quickfox"), "rb").read()
indo = ("Pemerintah mengumumkan program baru untuk "
        "masyarakat di seluruh Indonesia. Program ini "
        "diharapkan membantu ekonomi rakyat dan membuka "
        "lapangan kerja bagi generasi muda. ").encode()

korpus = [
    ("fox", fox),
    ("fox x50", fox * 50),
    ("alice 5k", alice[:5000]),
    ("alice 60k", alice[:60000]),
    ("a x100k", b"a" * 100000),
    ("pola abc", b"abcababcab" * 3000),
    ("byte 0..255 x40", bytes(range(256)) * 40),
    ("indo x30", indo * 30),
    ("nol 50k", b"\x00" * 50000),
    ("spasi", b" " * 9999),
]
for nama, data in korpus:
    for q in (2, 5, 8, 11):
        uji(data, "%s q=%d" % (nama, q), quality=q)
    uji(data, "%s mode TEXT q=11" % nama,
        quality=11, mode=brotli.MODE_TEXT)
    uji(data, "%s lgwin=16 q=11" % nama, quality=11, lgwin=16)

rng = random.Random(1234)
campur = bytearray()
for _ in range(200):
    campur += rng.choice((b"kata ", b"12345", b"\n",
                          b"umum ", b"xyz"))
uji(bytes(campur), "campur kata acak q=11", quality=11)
uji(bytes(campur), "campur kata acak q=4", quality=4)

print("irisan 2: %d cek, %d gagal" % (total, gagal))
sys.exit(1 if gagal else 0)
