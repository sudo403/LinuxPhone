#!/usr/bin/env python3
# Androids pmucal_lpm_init für die immer eingeschalteten Bus-Blöcke nachholen: (Adresse, Maske, Wert)
import mmap, os, struct
W = [(0x1e800840, 1, 1), (0x1f000840, 1, 1), (0x20000840, 1, 1), (0x1e000840, 1, 1),
     (0x1e820104, 0xffffffff, 0xffffffff), (0x1f020104, 0xffffffff, 0xffffffff), (0x20020104, 0xffffffff, 0xffffffff),
     (0x1e020104, 0xffffffff, 0xffffffff), (0x1e020108, 0xffffffff, 0xffffffff),
     (0x1e820108, 1, 0), (0x1f020108, 1, 0), (0x20020108, 1, 0)]
fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
for a, mask, val in W:
    m = mmap.mmap(fd, 0x1000, offset=a & ~0xfff); o = a & 0xfff
    alt = struct.unpack_from("<I", m, o)[0]
    m[o:o+4] = struct.pack("<I", (alt & ~mask) | (val & mask))
    print("%08x: %08x -> %08x" % (a, alt, struct.unpack_from("<I", m, o)[0]), flush=True)
    m.close()
