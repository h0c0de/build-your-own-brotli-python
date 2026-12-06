"""Dekoder Brotli (RFC 7932) dalam Python murni.

Mengimplementasikan dekoder penuh format Brotli:
jendela 10..24 bit, meta-block terkompresi /
tak-terkompresi / metadata, kode prefix sederhana
dan kompleks, block switching untuk tiga kategori
(literal, insert-and-copy, jarak), peta konteks
dengan RLE + inverse move-to-front, empat mode
konteks literal, parameter jarak NPOSTFIX/NDIRECT,
ring buffer empat jarak terakhir, dan kamus statis
122.784 byte beserta 121 transformasi katanya.

Enkoder sengaja tidak dibuat: RFC 7932 hanya
menstandarkan dekoder. Berkas pendamping:
  kamus.txt -- kamus statis Appendix A dalam
               base64; byte hasil urainya SHA-256
               20e42eb1...35c70, identik dengan
               c/common/dictionary.bin repo resmi
  tabel.py  -- Lut0/1/2 (7.1) + transformasi (App. B),
               diekstrak terprogram dari teks RFC;
               CRC-32 ketiga Lut cocok dengan nilai
               yang dicetak RFC.

Peringatan: ini kode pendidikan. Untuk produksi
pakai paket `brotli` resmi.
"""

import base64
import os

from tabel import LUT0, LUT1, LUT2, TRANSFORMASI

__all__ = ["urai", "BrotliError"]


class BrotliError(Exception):
    """Aliran Brotli tidak sah atau terpotong."""


# --- Tabel panjang kode (basis, bit ekstra) dari RFC 7932 ---

# Kode panjang sisip (5) dan panjang salin (5)
_PANJANG_SISIP = (
    (0, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 0), (6, 1), (8, 1),
    (10, 2), (14, 2), (18, 3), (26, 3), (34, 4), (50, 4), (66, 5),
    (98, 5), (130, 6), (194, 7), (322, 8), (578, 9), (1090, 10),
    (2114, 12), (6210, 14), (22594, 24),
)
_PANJANG_SALIN = (
    (2, 0), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0), (8, 0), (9, 0),
    (10, 1), (12, 1), (14, 2), (18, 2), (22, 3), (30, 3), (38, 4),
    (54, 4), (70, 5), (102, 5), (134, 6), (198, 7), (326, 8),
    (582, 9), (1094, 10), (2118, 24),
)
# Kode panjang blok (6)
_PANJANG_BLOK = (
    (1, 2), (5, 2), (9, 2), (13, 2), (17, 3), (25, 3), (33, 3),
    (41, 3), (49, 4), (65, 4), (81, 4), (97, 4), (113, 5),
    (145, 5), (177, 5), (209, 5), (241, 6), (305, 6), (369, 7),
    (497, 8), (753, 9), (1265, 10), (2289, 11), (4337, 12),
    (8433, 13), (16625, 24),
)
# Sel kode insert-and-copy (5): (basis kode sisip, basis kode
# salin, jarak implisit 0) -- 11 sel x 64 kode = 704.
_SEL_PERINTAH = (
    (0, 0, True), (0, 8, True),
    (0, 0, False), (0, 8, False), (8, 0, False), (8, 8, False),
    (0, 16, False), (16, 0, False), (8, 16, False),
    (16, 8, False), (16, 16, False),
)
# Urutan kode panjang-kode untuk kode kompleks (3.5)
_URUTAN_PANJANG_KODE = (
    1, 2, 3, 4, 0, 5, 17, 6, 16, 7, 8, 9, 10, 11, 12, 13, 14, 15,
)
# Kamus statis (8): bit ukuran per panjang kata + offset
_KAMUS_BIT = (
    0, 0, 0, 0, 10, 10, 11, 11, 10, 10, 10, 10, 10, 9, 9, 8,
    7, 7, 8, 7, 7, 6, 6, 5, 5, 0, 0, 0, 0, 0, 0, 0,
)
_KAMUS_OFFSET = (
    0, 0, 0, 0, 0, 4096, 9216, 21504, 35840, 44032, 53248, 63488,
    74752, 87040, 93696, 100864, 104704, 106752, 108928, 113536,
    115968, 118528, 119872, 121280, 122016, 122784, 122784, 122784,
    122784, 122784, 122784, 122784,
)
_DIR = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_DIR, "kamus.txt"), "r") as _f:
    _KAMUS = base64.b64decode(_f.read())
if len(_KAMUS) != 122784:
    raise BrotliError("kamus harus 122.784 byte")


# --- Pembaca bit LSB-first ---

class _Bit:
    __slots__ = ("data", "i", "acc", "nbits")

    def __init__(self, data):
        self.data = data
        self.i = 0        # byte berikutnya yang akan dimuat
        self.acc = 0      # akumulator bit (LSB = bit berikutnya)
        self.nbits = 0    # jumlah bit sah dalam akumulator

    def baca(self, n):
        """Baca n bit sebagai bilangan (bit pertama = LSB)."""
        acc = self.acc
        nbits = self.nbits
        data = self.data
        i = self.i
        while nbits < n:
            if i >= len(data):
                raise BrotliError("aliran terpotong")
            acc |= data[i] << nbits
            i += 1
            nbits += 8
        self.i = i
        self.acc = acc >> n
        self.nbits = nbits - n
        return acc & ((1 << n) - 1)

    def bit(self):
        return self.baca(1)

    def sejajarkan(self):
        """Buang bit sampai batas byte terdekat."""
        sisa = self.nbits % 8
        self.acc >>= sisa
        self.nbits -= sisa

    def ambil_mentah(self, n):
        """Ambil n byte mentah; posisi harus sejajar byte."""
        if self.nbits % 8:
            raise BrotliError("ambil_mentah pada posisi tak sejajar")
        keluar = bytearray()
        while self.nbits and len(keluar) < n:
            keluar.append(self.acc & 0xFF)
            self.acc >>= 8
            self.nbits -= 8
        kurang = n - len(keluar)
        if kurang:
            if self.i + kurang > len(self.data):
                raise BrotliError("aliran terpotong")
            keluar += self.data[self.i:self.i + kurang]
            self.i += kurang
        return bytes(keluar)

    def lewati_mentah(self, n):
        self.ambil_mentah(n)


# --- Kode prefix (Huffman kanonis) ---

_BIT_TABEL = 9  # lebar tabel intip untuk dekode cepat


class _Kode:
    """Kode prefix kanonis; mendukung kode satu-simbol
    (panjang 0, dekode tanpa membaca bit)."""

    __slots__ = ("tunggal", "tabel", "peta", "maks")

    def __init__(self, panjang):
        hitung = {}
        for simbol, p in enumerate(panjang):
            if p:
                hitung.setdefault(p, []).append(simbol)
        if not hitung:
            raise BrotliError("kode prefix tanpa simbol")
        if len(hitung) == 1 and len(next(iter(hitung.values()))) == 1:
            # Satu simbol saja: dekode tanpa bit (3.4/3.5).
            self.tunggal = next(iter(hitung.values()))[0]
            self.tabel = None
            self.peta = None
            self.maks = 0
            return
        self.tunggal = None
        # Penomoran kanonis: urut (panjang, simbol).
        peta = {}
        kode = 0
        maks = max(hitung)
        for p in range(1, maks + 1):
            for simbol in sorted(hitung.get(p, ())):
                peta[(p, kode)] = simbol
                kode += 1
            kode <<= 1
        self.peta = peta
        self.maks = maks
        # Tabel intip _BIT_TABEL bit (bit dibalik: bit pertama
        # yang dibaca adalah LSB kunci tabel).
        tabel = [None] * (1 << _BIT_TABEL)
        for (p, kode), simbol in peta.items():
            if p <= _BIT_TABEL:
                balik = _balik_bit(kode, p)
                langkah = 1 << p
                for kunci in range(balik, 1 << _BIT_TABEL, langkah):
                    tabel[kunci] = (simbol, p)
        self.tabel = tabel

    def urai(self, br):
        if self.tunggal is not None:
            return self.tunggal
        # Intip bit tanpa mengonsumsi.
        while br.nbits < _BIT_TABEL and br.i < len(br.data):
            br.acc |= br.data[br.i] << br.nbits
            br.i += 1
            br.nbits += 8
        if br.nbits == 0:
            raise BrotliError("aliran terpotong")
        kunci = br.acc & ((1 << _BIT_TABEL) - 1)
        entri = self.tabel[kunci]
        if entri is not None:
            simbol, p = entri
            br.acc >>= p
            br.nbits -= p
            return simbol
        # Jalur lambat: bit demi bit.
        kode = 0
        for p in range(1, self.maks + 1):
            kode = (kode << 1) | br.bit()
            simbol = self.peta.get((p, kode))
            if simbol is not None:
                return simbol
        raise BrotliError("kode prefix tidak sah")


def _balik_bit(kode, panjang):
    """Balik urutan bit: kode kanonis ditulis MSB-pertama,
    sedangkan aliran Brotli dibaca LSB-pertama."""
    balik = 0
    for _ in range(panjang):
        balik = (balik << 1) | (kode & 1)
        kode >>= 1
    return balik


def _baca_varlen(br):
    """Kode panjang-variabel 1..256 untuk cacah (9.2)."""
    if br.bit() == 0:
        return 1
    s = br.baca(3)
    basis = (2, 3, 5, 9, 17, 33, 65, 129)[s]
    if s == 0:
        return 2
    return basis + br.baca(s)


def _baca_wbits(br):
    """Ukuran jendela (9.1); pola dari tabel RFC."""
    if br.bit() == 0:
        return 16
    b2 = br.bit()
    b3 = br.bit()
    b4 = br.bit()
    if (b2, b3, b4) != (0, 0, 0):
        return {(1, 0, 0): 18, (0, 1, 0): 19, (1, 1, 0): 20,
                (0, 0, 1): 21, (1, 0, 1): 22, (0, 1, 1): 23,
                (1, 1, 1): 24}[(b2, b3, b4)]
    b5 = br.bit()
    b6 = br.bit()
    b7 = br.bit()
    peta = {(0, 0, 0): 17, (0, 1, 0): 10, (1, 1, 0): 11,
            (0, 0, 1): 12, (1, 0, 1): 13, (0, 1, 1): 14,
            (1, 1, 1): 15}
    if (b5, b6, b7) not in peta:
        raise BrotliError("pola WBITS terlarang 0010001")
    return peta[(b5, b6, b7)]


# --- Membaca kode prefix dari aliran (3.4 / 3.5) ---

def _baca_kode(br, ukuran_alfabet):
    dua = br.baca(2)
    if dua == 1:
        return _baca_kode_sederhana(br, ukuran_alfabet)
    return _baca_kode_kompleks(br, ukuran_alfabet, dua)


def _baca_kode_sederhana(br, ukuran_alfabet):
    nsym = br.baca(2) + 1
    bit_alfabet = max(1, (ukuran_alfabet - 1).bit_length())
    simbol = [br.baca(bit_alfabet) for _ in range(nsym)]
    if max(simbol) >= ukuran_alfabet or len(set(simbol)) != nsym:
        raise BrotliError("kode sederhana tidak sah")
    panjang = [0] * ukuran_alfabet
    if nsym == 1:
        panjang[simbol[0]] = 1  # ditandai satu-simbol oleh _Kode
    elif nsym == 2:
        for s in simbol:
            panjang[s] = 1
    elif nsym == 3:
        for s, p in zip(simbol, (1, 2, 2)):
            panjang[s] = p
    else:
        if br.bit() == 0:
            for s in simbol:
                panjang[s] = 2
        else:
            for s, p in zip(simbol, (1, 2, 3, 3)):
                panjang[s] = p
    return _Kode(panjang)


def _baca_panjang_kode_kode(br):
    """Satu panjang (0..5) dari kode variabel 3.5."""
    if br.bit() == 0:
        return 0 if br.bit() == 0 else 3
    if br.bit() == 0:
        return 4
    if br.bit() == 0:
        return 2
    return 1 if br.bit() == 0 else 5


def _baca_kode_kompleks(br, ukuran_alfabet, hskip):
    # Panjang-panjang untuk kode atas alfabet panjang-kode (18).
    panjang_kk = [0] * 18
    ruang = 32
    terbaca = 0
    for pos in range(hskip, 18):
        p = _baca_panjang_kode_kode(br)
        panjang_kk[_URUTAN_PANJANG_KODE[pos]] = p
        terbaca += 1
        if p:
            ruang -= 32 >> p
            if ruang == 0:
                break
            if ruang < 0:
                raise BrotliError("kode panjang-kode kelebihan")
    if ruang != 0 and sum(1 for p in panjang_kk if p) != 1:
        raise BrotliError("kode panjang-kode tidak lengkap")
    kode_kk = _Kode(panjang_kk)

    # Urutan panjang kode untuk alfabet sasaran. Semantik
    # mengikuti persis ProcessSingleCodeLength /
    # ProcessRepeatedCodeLength di referensi: setiap
    # simbol 16/17 langsung mengisi selisih (delta)
    # posisi, dan loop berhenti begitu anggaran Kraft
    # habis -- simbol berikutnya milik struktur lain.
    panjang = [0] * ukuran_alfabet
    pos = 0
    ulangan = 0          # total rantai pengulangan berjalan
    nilai_ulang = 0      # panjang yang sedang diulang
    prev = 8             # panjang bukan-nol terakhir (awal 8)
    ruang2 = 32768       # anggaran Kraft alfabet sasaran
    while pos < ukuran_alfabet and ruang2 > 0:
        sim = kode_kk.urai(br)
        if sim < 16:
            ulangan = 0
            if sim:
                panjang[pos] = sim
                prev = sim
                ruang2 -= 32768 >> sim
            pos += 1
            continue
        bit_ekstra = 2 if sim == 16 else 3
        delta = br.baca(bit_ekstra)
        nilai_baru = prev if sim == 16 else 0
        if nilai_ulang != nilai_baru:
            ulangan = 0
            nilai_ulang = nilai_baru
        lama = ulangan
        if ulangan > 0:
            ulangan = (ulangan - 2) << bit_ekstra
        ulangan += delta + 3
        isi = ulangan - lama
        if pos + isi > ukuran_alfabet:
            raise BrotliError("pengulangan melewati alfabet")
        for _ in range(isi):
            panjang[pos] = nilai_ulang
            pos += 1
            if nilai_ulang:
                ruang2 -= 32768 >> nilai_ulang
    if ruang2 != 0 and sum(1 for p in panjang if p) != 1:
        raise BrotliError("kode kompleks tidak lengkap")
    return _Kode(panjang)


# --- Peta konteks (7.3) ---

def _baca_peta_konteks(br, ukuran, ntrees):
    if br.bit() == 0:
        rlemax = 0
    else:
        rlemax = br.baca(4) + 1
    kode = _baca_kode(br, ntrees + rlemax)
    peta = []
    while len(peta) < ukuran:
        sim = kode.urai(br)
        if sim == 0:
            peta.append(0)
        elif sim <= rlemax:
            jml = (1 << sim) + br.baca(sim)
            if len(peta) + jml > ukuran:
                raise BrotliError("peta konteks kelebihan")
            peta.extend([0] * jml)
        else:
            peta.append(sim - rlemax)
    if br.bit():  # IMTF
        mtf = list(range(256))
        for i, idx in enumerate(peta):
            nilai = mtf[idx]
            peta[i] = nilai
            for j in range(idx, 0, -1):
                mtf[j] = mtf[j - 1]
            mtf[0] = nilai
    return peta


# --- Konteks literal (7.1) ---

def _konteks_literal(mode, p1, p2):
    if mode == 0:
        return p1 & 0x3F
    if mode == 1:
        return p1 >> 2
    if mode == 2:
        return LUT0[p1] | LUT1[p2]
    return (LUT2[p1] << 3) | LUT2[p2]


# --- Transformasi kata kamus (8 + Appendix B) ---

def _huruf_besar(word, i):
    """ToUpperCase ala referensi; mengembalikan panjang
    rune yang dikonsumsi (1..3)."""
    b0 = word[i]
    if b0 < 0xC0:
        if 0x61 <= b0 <= 0x7A:
            word[i] = b0 ^ 32
        return 1
    if b0 < 0xE0:
        word[i + 1] ^= 32
        return 2
    word[i + 2] ^= 5
    return 3


def _terapkan_transformasi(kata, tid):
    pre, op, n, suf = TRANSFORMASI[tid]
    w = bytearray(kata)
    if op == "buang_awal":
        w = w[n:] if n < len(w) else bytearray()
    elif op == "buang_akhir":
        w = w[:len(w) - n] if n < len(w) else bytearray()
    elif op == "huruf_besar_pertama":
        if w:
            _huruf_besar(w, 0)
    elif op == "huruf_besar_semua":
        i = 0
        while i < len(w):
            i += _huruf_besar(w, i)
    return bytes(pre) + bytes(w) + bytes(suf)


# --- Keadaan blok (satu kategori block type) ---

class _Blok:
    __slots__ = ("ntypes", "tipe", "prev", "sisa",
                 "pohon_tipe", "pohon_panjang")

    def __init__(self):
        self.ntypes = 1
        self.tipe = 0
        self.prev = 1
        self.sisa = 1 << 24
        self.pohon_tipe = None
        self.pohon_panjang = None

    def baca_awal(self, br):
        self.ntypes = _baca_varlen(br)
        if self.ntypes >= 2:
            self.pohon_tipe = _baca_kode(br, self.ntypes + 2)
            self.pohon_panjang = _baca_kode(br, 26)
            self.sisa = self._baca_panjang(br)

    def _baca_panjang(self, br):
        kode = self.pohon_panjang.urai(br)
        basis, ekstra = _PANJANG_BLOK[kode]
        return basis + br.baca(ekstra)

    def ganti(self, br):
        sim = self.pohon_tipe.urai(br)
        if sim == 1:
            baru = self.tipe + 1
        elif sim == 0:
            baru = self.prev
        else:
            baru = sim - 2
        if baru >= self.ntypes:
            baru -= self.ntypes
        self.prev, self.tipe = self.tipe, baru
        self.sisa = self._baca_panjang(br)


# --- Dekoder utama ---

def urai(data):
    """Urai satu aliran Brotli lengkap menjadi bytes."""
    br = _Bit(data)
    wbits = _baca_wbits(br)
    ukuran_jendela = (1 << wbits) - 16
    keluar = bytearray()
    cincin = [16, 15, 11, 4]  # jarak ke-4..terakhir (4)

    while True:
        islast = br.bit()
        if islast and br.bit():
            break  # ISLASTEMPTY
        mnibbles = br.baca(2)
        if mnibbles == 3:  # nilai tersimpan 0 = meta-block metadata
            if br.bit() != 0:
                raise BrotliError("bit cadangan metadata bukan 0")
            mskipbytes = br.baca(2)
            mskiplen = 0
            if mskipbytes:
                mskiplen = br.baca(mskipbytes * 8) + 1
            br.sejajarkan()
            br.lewati_mentah(mskiplen)
            continue
        n_nib = (4, 5, 6)[mnibbles]
        mlen = br.baca(n_nib * 4) + 1
        if not islast and br.bit():  # ISUNCOMPRESSED
            br.sejajarkan()
            keluar += br.ambil_mentah(mlen)
        else:
            _urai_terkompresi(br, mlen, keluar, cincin,
                              ukuran_jendela)
        if islast:
            break
    return bytes(keluar)


def _urai_terkompresi(br, mlen, keluar, cincin, ukuran_jendela):
    awal = len(keluar)
    target = awal + mlen

    blok_l = _Blok()
    blok_i = _Blok()
    blok_d = _Blok()
    blok_l.baca_awal(br)
    blok_i.baca_awal(br)
    blok_d.baca_awal(br)

    npostfix = br.baca(2)
    ndirect = br.baca(4) << npostfix
    alfabet_jarak = 16 + ndirect + (48 << npostfix)

    mode_konteks = [br.baca(2) for _ in range(blok_l.ntypes)]

    ntreesl = _baca_varlen(br)
    if ntreesl >= 2:
        cmap_l = _baca_peta_konteks(br, 64 * blok_l.ntypes, ntreesl)
    else:
        cmap_l = [0] * (64 * blok_l.ntypes)
    ntreesd = _baca_varlen(br)
    if ntreesd >= 2:
        cmap_d = _baca_peta_konteks(br, 4 * blok_d.ntypes, ntreesd)
    else:
        cmap_d = [0] * (4 * blok_d.ntypes)

    pohon_l = [_baca_kode(br, 256) for _ in range(ntreesl)]
    pohon_i = [_baca_kode(br, 704) for _ in range(blok_i.ntypes)]
    pohon_d = [_baca_kode(br, alfabet_jarak)
               for _ in range(ntreesd)]

    postfix_mask = (1 << npostfix) - 1

    while len(keluar) < target:
        if blok_i.sisa == 0:
            blok_i.ganti(br)
        blok_i.sisa -= 1
        kode = pohon_i[blok_i.tipe].urai(br)
        sel, sisa_kode = divmod(kode, 64)
        basis_i, basis_c, implisit = _SEL_PERINTAH[sel]
        kode_i = basis_i + (sisa_kode >> 3)
        kode_c = basis_c + (sisa_kode & 7)
        b_i, e_i = _PANJANG_SISIP[kode_i]
        b_c, e_c = _PANJANG_SALIN[kode_c]
        ilen = b_i + br.baca(e_i)
        clen = b_c + br.baca(e_c)

        for _ in range(ilen):
            if len(keluar) >= target:
                raise BrotliError("sisipan melewati MLEN")
            if blok_l.sisa == 0:
                blok_l.ganti(br)
            blok_l.sisa -= 1
            p1 = keluar[-1] if keluar else 0
            p2 = keluar[-2] if len(keluar) >= 2 else 0
            cid = _konteks_literal(mode_konteks[blok_l.tipe], p1, p2)
            pohon = pohon_l[cmap_l[64 * blok_l.tipe + cid]]
            keluar.append(pohon.urai(br))

        if len(keluar) == target:
            break  # salinan perintah terakhir diabaikan (9.3)

        # Jarak
        if implisit:
            jarak = cincin[3]
            dorong = False
        else:
            if blok_d.sisa == 0:
                blok_d.ganti(br)
            blok_d.sisa -= 1
            cid_d = 0 if clen == 2 else 1 if clen == 3 else \
                2 if clen == 4 else 3
            pohon = pohon_d[cmap_d[4 * blok_d.tipe + cid_d]]
            dcode = pohon.urai(br)
            if dcode < 16:
                dasar = (cincin[3], cincin[2], cincin[1], cincin[0],
                         cincin[3], cincin[3], cincin[3], cincin[3],
                         cincin[3], cincin[3], cincin[2], cincin[2],
                         cincin[2], cincin[2], cincin[2], cincin[2])
                geser = (0, 0, 0, 0, -1, 1, -2, 2, -3, 3,
                         -1, 1, -2, 2, -3, 3)
                jarak = dasar[dcode] + geser[dcode]
                if jarak <= 0:
                    raise BrotliError("jarak khusus <= 0")
                dorong = dcode != 0
            elif dcode < 16 + ndirect:
                jarak = dcode - 15
                dorong = True
            else:
                ndistbits = 1 + ((dcode - ndirect - 16)
                                 >> (npostfix + 1))
                dextra = br.baca(ndistbits)
                hcode = (dcode - ndirect - 16) >> npostfix
                lcode = (dcode - ndirect - 16) & postfix_mask
                offset = ((2 + (hcode & 1)) << ndistbits) - 4
                jarak = ((offset + dextra) << npostfix) + lcode \
                    + ndirect + 1
                dorong = True

        maks_jarak = min(ukuran_jendela, len(keluar))
        if jarak > maks_jarak:
            # Referensi kamus statis (8)
            if not 4 <= clen <= 24:
                raise BrotliError("panjang kata kamus di luar 4..24")
            word_id = jarak - (maks_jarak + 1)
            ndbits = _KAMUS_BIT[clen]
            nwords = 1 << ndbits
            indeks = word_id % nwords
            tid = word_id >> ndbits
            if tid > 120:
                raise BrotliError("transformasi kamus > 120")
            off = _KAMUS_OFFSET[clen] + indeks * clen
            kata = _KAMUS[off:off + clen]
            hasil = _terapkan_transformasi(kata, tid)
            if len(keluar) + len(hasil) > target:
                raise BrotliError("kata kamus melewati MLEN")
            keluar += hasil
        else:
            if len(keluar) + clen > target:
                raise BrotliError("salinan melewati MLEN")
            mulai = len(keluar) - jarak
            if jarak >= clen:
                keluar += keluar[mulai:mulai + clen]
            else:
                for k in range(clen):
                    keluar.append(keluar[mulai + k])
            if dorong:
                cincin[0], cincin[1], cincin[2], cincin[3] = \
                    cincin[1], cincin[2], cincin[3], jarak
    if len(keluar) != target:
        raise BrotliError("panjang meta-block tidak cocok")
