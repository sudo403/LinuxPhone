#!/usr/bin/env python3
# Beobachtet (nur lesend) TE-Zähler und DSI-Befehlssperre während eines
# Einschaltversuchs: DECON HW_TE_CNT (0x38), FRAME_COUNT (0x04),
# INT_PEND_EXTRA (0x74), TRIG_CON (0x30); DSIM LINK_STATUS1 (0x0C, Bit 25 =
# CMD_LOCK), CMD_STATUS (0x8C). Alle 20 ms, Ausgabe nur bei Änderung.
# Aufruf als root: python3 te-watch.py SEKUNDEN > log
import mmap, os, sys, time
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
dec = memoryview(mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x1C300000)).cast("I")
dsi = memoryview(mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x1C2C0000)).cast("I")
end = time.time() + float(sys.argv[1])
last = None
t0 = time.time()
while time.time() < end:
    v = (dec[0x38 // 4], dec[0x04 // 4], dec[0x74 // 4], dec[0x30 // 4], dsi[0x0C // 4], dsi[0x8C // 4])
    if v != last:
        print(f"{time.time() - t0:7.3f} TE_CNT 0x{v[0]:08x} FRAMES {v[1]:6d} PEND_EXTRA 0x{v[2]:08x} TRIG 0x{v[3]:04x} LINK1 0x{v[4]:08x} CMDST 0x{v[5]:08x}", flush=True)
        last = v
    time.sleep(0.02)
