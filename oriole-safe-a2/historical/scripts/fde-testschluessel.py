#!/usr/bin/env python3
"""fde-testschluessel.py <vendor_boot.img> <schluesseldatei> <ausgabe.img> [--rueckfall] [--datei=<Pfad im Initramfs>=<Datei>]

Nur für RAM-Starts (scripts/ram-boot.sh): hängt an die Ramdisk eines vendor_boot (Header v4, eine Ramdisk) ein
zweites, unkomprimiertes cpio-Archiv mit /oriole-fde-test.key an; der Kernel entpackt verkettete Archive nacheinander.
Der Initramfs-Hook von oriole-fde öffnet die Wurzel damit ohne PIN (mit --rueckfall erst nach 120 s ohne Eingabe).
--datei legt eine ausführbare Datei dazu oder ersetzt eine vorhandene (z. B. den Hook mit anderer Wartezeit).
Die Schlüsseldatei liegt nur auf x1/zweitrechner (~/.config/pixel6/fde-test.key) – so ein Abbild nie flashen."""
import struct
import sys


def al(n, p):
    return (n + p - 1) // p * p


def newc(name, data, mode=0o100600):
    name = name.encode() + b"\0"
    kopf = b"070701" + b"".join(b"%08X" % v for v in (
        0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0))
    teil = kopf + name
    teil += b"\0" * (al(len(teil), 4) - len(teil))
    teil += data + b"\0" * (al(len(data), 4) - len(data))
    return teil


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) != 3:
        sys.exit(__doc__)
    quelle, schluessel, ziel = a
    d = open(quelle, "rb").read()
    if d[:8] != b"VNDRBOOT" or struct.unpack("<I", d[8:12])[0] != 4:
        sys.exit("kein vendor_boot mit Header v4")
    page, _, _, rsize = struct.unpack("<IIII", d[12:28])
    o = 28 + 2048 + 4 + 16
    hsize, dtbsize = struct.unpack("<II", d[o:o + 8])
    o += 16
    tsize, tnum, _, bcsize = struct.unpack("<IIII", d[o:o + 16])
    if tnum != 1:
        sys.exit("erwartet genau eine Ramdisk")
    p = al(hsize, page)
    rd = d[p:p + rsize]
    p += al(rsize, page)
    dtb = d[p:p + dtbsize]
    p += al(dtbsize, page)
    tab = bytearray(d[p:p + tsize])
    p += al(tsize, page)
    bc = d[p:p + bcsize]
    zusatz = newc("oriole-fde-test.key", open(schluessel, "rb").read())
    if "--rueckfall" in sys.argv:
        zusatz += newc("oriole-fde-test.fallback", b"")
    for x in sys.argv:
        if x.startswith("--datei="):
            name, pfad = x[8:].split("=", 1)
            zusatz += newc(name, open(pfad, "rb").read(), 0o100755)
    zusatz += newc("TRAILER!!!", b"", 0)
    neu = rd + b"\0" * (al(len(rd), 4) - len(rd)) + zusatz
    tab[0:4] = struct.pack("<I", len(neu))
    kopf = bytearray(d[:al(hsize, page)])
    kopf[24:28] = struct.pack("<I", len(neu))
    pad = lambda b: b + b"\0" * (al(len(b), page) - len(b))
    open(ziel, "wb").write(bytes(kopf) + pad(neu) + pad(dtb) + pad(bytes(tab)) + pad(bc))
    print(f"{ziel}: Testschlüssel angehängt ({len(rd)} → {len(neu)} Bytes Ramdisk)")


main()
