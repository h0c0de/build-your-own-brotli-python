"""Uji irisan 3: fitur penuh.

Kamus statis + 121 transformasi (teks kaya kata umum
dengan variasi kapitalisasi & tanda baca sejak byte
0), block switching + peta konteks (data heterogen
besar q11), banyak meta-block (data > jendela),
jarak jauh, dan teks UTF-8 multibyte (Ferment pada
rune 2/3 byte + mode konteks UTF8/Signed).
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

# --- Kamus + transformasi: kata-kata umum Inggris
# dengan kapitalisasi & tanda baca bervariasi.
kata = ("the of and a to in is you that it he was for on are "
        "as with his they I at be this have from or one had "
        "by word but not what all were we when your can "
        "said there use an each which she do how their if "
        "will up other about out many then them these so "
        "some her would make like him into time has look "
        "two more write go see number no way could people "
        "my than first water been call who oil its now "
        "find long down day did get come made may part "
        "over new sound take only little work know place "
        "year live me back give most very after thing our "
        "just name good sentence man think say great where "
        "help through much before line right too mean old "
        "any same tell boy follow came want show also "
        "around form three small set put end does another "
        "well large must big even such because turn here "
        "why ask went men read need land different home us "
        "move try kind hand picture again change off play "
        "spell air away animal house point page letter "
        "mother answer found study still learn should world "
        "high every near add food between own below country "
        "plant last school father keep tree never start "
        "city earth eye light thought head under story saw "
        "left few while along might close something seem "
        "next hard open example begin life always those both "
        "paper together got group often run").split()
rng = random.Random(99)
kalimat = []
for _ in range(4000):
    w = rng.choice(kata)
    r = rng.random()
    if r < 0.12:
        w = w.capitalize()
    elif r < 0.16:
        w = w.upper()
    akhir = rng.choice(("", "", "", " ", " ", ". ", ", ",
                        ".\n", "? ", "! ", ' " ', ") ", ": "))
    kalimat.append(w + akhir)
teks_kamus = " ".join(kalimat).encode()
uji(teks_kamus, "kamus+transformasi q=11", quality=11)
uji(teks_kamus, "kamus+transformasi q=9", quality=9)
uji(teks_kamus, "kamus mode TEXT q=11", quality=11,
    mode=brotli.MODE_TEXT)
# Kamus sejak byte 0
uji(b"the " * 500, "'the ' x500 q=11", quality=11)
uji(b"The quick brown fox jumps over the lazy dog. " * 100,
    "fox kalimat q=11", quality=11)

# --- UTF-8 multibyte
rusia = ("Москва является крупнейшим городом России. "
         "История города насчитывает много веков. ").encode()
tiongkok = ("北京是中国的首都，有着悠久的历史和文化。"
            "学习中文需要时间和耐心。").encode()
campur_utf = ("Halo dunia! Привет мир! 你好世界！ "
              "Emoji: 🎉🚀✨ teks lanjut. ").encode()
uji(rusia * 60, "rusia q=11", quality=11)
uji(tiongkok * 60, "tiongkok q=11", quality=11)
uji(campur_utf * 40, "campur utf8 q=11", quality=11)
uji(campur_utf * 40, "campur utf8 TEXT q=11", quality=11,
    mode=brotli.MODE_TEXT)

# --- Block switching + peta konteks: data heterogen
heterogen = (alice[:80000] + bytes(30000) + b"\x07" * 20000
             + open(os.path.join(REF, "asyoulik.txt"),
                    "rb").read()[:50000]
             + rng.randbytes(20000) + alice[80000:160000])
uji(heterogen, "heterogen ~280KB q=11", quality=11)
uji(heterogen, "heterogen q=6", quality=6)

# --- Banyak meta-block: data melebihi jendela
besar = alice + alice[::-1] + alice
uji(besar, "alice x3 (~450KB) lgwin=17 q=8", quality=8,
    lgwin=17)
uji(besar, "alice x3 lgwin=22 q=11", quality=11)

# --- Jarak jauh: pola muncul lagi sesudah jeda besar
jeda = bytearray(rng.randbytes(120000))
pola = b"PolaKhusus12345"
data_jauh = pola + bytes(jeda) + pola + b"tengah" + pola
uji(bytes(data_jauh), "jarak jauh 120KB q=9", quality=9)

print("irisan 3: %d cek, %d gagal" % (total, gagal))
sys.exit(1 if gagal else 0)
