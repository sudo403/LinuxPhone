#!/usr/bin/env python3
"""vendorboot-dtb.py <vendor_boot.img> <neu.dtb> <ausgabe.img>

Tauscht nur den Gerätebaum in einem vendor_boot (Header v4) aus, Ramdisk, Kernel-Zeile und Tabelle bleiben Byte für
Byte gleich. Für RAM-Tests eines neuen Gerätebaums mit dem geflashten Kernel (fastboot stage/boot)."""
import struct
import sys


def al(n, p):
    return (n + p - 1) // p * p


quelle, dtb, ziel = sys.argv[1:]
d = open(quelle, "rb").read()
n = open(dtb, "rb").read()
if d[:8] != b"VNDRBOOT" or struct.unpack("<I", d[8:12])[0] != 4 or n[:4] != b"\xd0\x0d\xfe\xed":
    sys.exit("kein vendor_boot v4 oder kein DTB")
page, _, _, rsize = struct.unpack("<IIII", d[12:28])
o = 28 + 2048 + 4 + 16
hsize, dsize = struct.unpack("<II", d[o:o + 8])
ab = al(hsize, page) + al(rsize, page)
if d[ab:ab + 4] != b"\xd0\x0d\xfe\xed":
    sys.exit("DTB nicht an der erwarteten Stelle")
rest = d[ab + al(dsize, page):]
kopf = d[:o + 4] + struct.pack("<I", len(n)) + d[o + 8:ab]
open(ziel, "wb").write(kopf + n + b"\0" * (al(len(n), page) - len(n)) + rest)
print(f"DTB {dsize} -> {len(n)} Bytes")
