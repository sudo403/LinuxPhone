#!/usr/bin/env python3
"""Liest Werte aus resources.arsc einer APK (Androids Overlays): arsc.py MUSTER datei.apk…
Kann dünne (sparse) Tabellen, 16-Bit-Versätze und kompakte Einträge, wie aapt2 sie für Overlays schreibt."""
import re
import struct
import sys
import zipfile


def texte(d, o):
    _, kopf, _, n, _, flags, start, _ = struct.unpack_from("<HHIIIIII", d, o)
    aus = []
    for i in range(n):
        p = o + start + struct.unpack_from("<I", d, o + kopf + 4 * i)[0]
        if flags & 0x100:
            for _ in range(2):      # Länge in Zeichen, Länge in Byte
                n8 = d[p]; p += 1
                if n8 & 0x80:
                    n8 = (n8 & 0x7F) << 8 | d[p]; p += 1
            aus.append(d[p:p + n8].decode("utf-8", "replace"))
        else:
            n16 = struct.unpack_from("<H", d, p)[0]
            aus.append(d[p + 2:p + 2 + 2 * n16].decode("utf-16le", "replace"))
    return aus


def wert(global_, typ, w):
    if typ == 3: return global_[w]
    if typ == 4: return struct.unpack("<f", struct.pack("<I", w))[0]
    if typ == 5: return "dimen:0x%08x" % w
    if typ == 6: return ((w >> 8) - (1 << 24 if w >> 31 else 0)) * [1, 2 ** -7, 2 ** -15, 2 ** -23][w >> 4 & 3]
    if typ == 0x12: return bool(w)
    if typ == 0x10: return struct.unpack("<i", struct.pack("<I", w))[0]
    return "0x%x:0x%08x" % (typ, w)


def lesen(apk):
    """liefert (Typ, Name, Konfiguration, Wert oder Liste)"""
    d = zipfile.ZipFile(apk).read("resources.arsc")
    o, ende = struct.unpack_from("<HHI", d)[1], len(d)
    global_ = None
    while o < ende:
        t, kopf, groesse = struct.unpack_from("<HHI", d, o)
        if t == 1 and global_ is None:
            global_ = texte(d, o)
        elif t == 0x200:
            ts, _, ks = struct.unpack_from("<III", d, o + 268)
            typen, namen = texte(d, o + ts), texte(d, o + ks)
            p = o + kopf
            while p < o + groesse:
                t2, k2, g2 = struct.unpack_from("<HHI", d, p)
                if t2 == 0x201:
                    tid, fl, _, n, start, cfg = struct.unpack_from("<BBHIII", d, p + 8)
                    roh = d[p + 24:p + 20 + cfg].rstrip(b"\0")
                    for i in range(n):
                        if fl & 1:
                            v = struct.unpack_from("<HH", d, p + k2 + 4 * i)[1] * 4
                        elif fl & 2:
                            v = struct.unpack_from("<H", d, p + k2 + 2 * i)[0]
                            v = 0xFFFFFFFF if v == 0xFFFF else v * 4
                        else:
                            v = struct.unpack_from("<I", d, p + k2 + 4 * i)[0]
                        if v == 0xFFFFFFFF:
                            continue
                        e = p + start + v
                        g, ef, key = struct.unpack_from("<HHI", d, e)
                        if ef & 8:          # kompakt: Schlüssel, Flags|Typ, Wert
                            yield typen[tid - 1], namen[g], roh, wert(global_, ef >> 8, key)
                        elif ef & 1:
                            z = struct.unpack_from("<I", d, e + 12)[0]
                            yield typen[tid - 1], namen[key], roh, [
                                wert(global_, d[e + 16 + 12 * j + 7], struct.unpack_from("<I", d, e + 16 + 12 * j + 8)[0]) for j in range(z)]
                        else:
                            yield typen[tid - 1], namen[key], roh, wert(global_, d[e + 11], struct.unpack_from("<I", d, e + 12)[0])
                p += g2
        o += groesse


if __name__ == "__main__":
    m = re.compile(sys.argv[1], re.I)
    for a in sys.argv[2:]:
        for typ, name, cfg, w in lesen(a):
            if m.search(name):
                print(a.split("/")[-1][:30], typ + "/" + name, cfg.hex() or "-", w)
