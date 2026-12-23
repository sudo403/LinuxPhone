#!/usr/bin/env python3
"""Pegel der Modemleitungen mitschreiben (nur lesend, /dev/mem): pegel.py <Sekunden> (als root)

Braucht CMU_HSI1 (Kernel ab r308) – sonst Busfehler beim Lesen von GPH0/GPH1.
"""
import mmap
import os
import struct
import sys
import time

fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
S = {b: mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ, offset=b)
     for b in (0x11840000, 0x174D0000, 0x174E0000)}
L = [("AP2CP_WAKEUP", 0x11840000, 0x04, 2), ("DUMP_NOTI", 0x11840000, 0x04, 3), ("PERST", 0x11840000, 0x04, 0),
     ("CLKREQ", 0x11840000, 0x04, 1), ("PWR_ON", 0x11840000, 0x24, 0), ("AP_ACTIVE", 0x11840000, 0x24, 1),
     ("NRESET", 0x11840000, 0x24, 3), ("CP2AP_WAKEUP", 0x174E0000, 0x44, 4),
     ("PHONE_ACTIVE", 0x174E0000, 0x44, 5), ("PS_HOLD", 0x174D0000, 0xC4, 5)]
ohne = {"CLKREQ"}


def lies():
    w = {}
    return tuple((w.setdefault((b, o), struct.unpack_from("<I", S[b], o)[0]) >> n) & 1 for _, b, o, n in L)


ende = time.monotonic() + float(sys.argv[1])
alt = None
while time.monotonic() < ende:
    v = lies()
    if alt is None or any(a != b for a, b, l in zip(alt, v, L) if l[0] not in ohne):
        print("%10.3f  %s" % (time.clock_gettime(time.CLOCK_MONOTONIC),
              " ".join(("%s=%d" % (l[0], x)) if alt is None or a != x else "" for l, x, a in
                       zip(L, v, alt or v)).strip()), flush=True)
        alt = v
    time.sleep(0.0005)
