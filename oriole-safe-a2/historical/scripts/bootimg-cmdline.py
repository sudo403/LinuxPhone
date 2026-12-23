#!/usr/bin/env python3
# bootimg-cmdline.py <boot.img> <ausgabe.img> "<parameter>": Kopie eines boot.img (Header v3/v4) mit gesetztem
# Kommandozeilenfeld (Offset 44, 1536 Byte). Der Bootloader hängt es an die vendor_boot-Befehlszeile an. Nur für
# RAM-Tests (fastboot stage vendor_boot.img; fastboot boot <ausgabe.img>); Kernel und Ramdisk bleiben unverändert.
import struct, sys
quelle, ziel, zusatz = sys.argv[1], sys.argv[2], sys.argv[3].encode()
d = bytearray(open(quelle, "rb").read())
if d[:8] != b"ANDROID!" or struct.unpack("<I", d[40:44])[0] not in (3, 4):
	sys.exit("kein boot.img mit Header v3/v4")
if len(zusatz) >= 1536:
	sys.exit("Parameter zu lang")
d[44:44 + 1536] = zusatz + b"\0" * (1536 - len(zusatz))
open(ziel, "wb").write(d)
print(f"{ziel}: Befehlszeile {zusatz.decode()!r}")
