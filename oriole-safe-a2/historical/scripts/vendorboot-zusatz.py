#!/usr/bin/env python3
# vendorboot-zusatz.py <vendor_boot.img> <zusatz.cpio> <ausgabe.img>: hängt ein weiteres cpio-Archiv an die (einzige)
# Vendor-Ramdisk eines vendor_boot v4 an (der Kernel entpackt aneinandergehängte Archive nacheinander). Nur für
# RAM-Tests, z. B. ein eigenes rdinit-Skript.
import struct, sys
src, zus, out = sys.argv[1:4]
d = open(src, "rb").read(); z = open(zus, "rb").read()
ps = struct.unpack("<I", d[12:16])[0]; vrs = struct.unpack("<I", d[24:28])[0]
o = 28 + 2048 + 4 + 16
hs, dtbs = struct.unpack("<2I", d[o:o + 8])
vrts, vrten, vrtes, bcs = struct.unpack("<4I", d[o + 16:o + 32])
if d[:8] != b"VNDRBOOT" or vrten != 1:
	sys.exit("nur vendor_boot v4 mit genau einer Ramdisk")
al = lambda x: (x + ps - 1) // ps * ps
o_vr = al(hs); o_dtb = o_vr + al(vrs); o_tab = o_dtb + al(dtbs); o_bc = o_tab + al(vrts)
vr = d[o_vr:o_vr + vrs]
vr += b"\0" * (-len(vr) % 4) + z			# cpio-Archive auf 4 Byte ausgerichtet
kopf = bytearray(d[:o_vr]); kopf[24:28] = struct.pack("<I", len(vr))
tab = bytearray(d[o_tab:o_tab + vrts]); tab[0:4] = struct.pack("<I", len(vr))
pad = lambda b: b + b"\0" * (al(len(b)) - len(b))
neu = bytes(kopf) + pad(vr) + d[o_dtb:o_dtb + al(dtbs)] + pad(bytes(tab)) + d[o_bc:o_bc + al(bcs)]
open(out, "wb").write(neu)
print(f"{out}: Ramdisk {vrs} -> {len(vr)} Byte")
