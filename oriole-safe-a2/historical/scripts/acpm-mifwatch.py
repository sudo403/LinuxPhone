#!/usr/bin/env python3
# MIF-/INT-Frequenz der ACPM-Firmware (Domänentabelle 0x286D0, +0xC) alle 0,2 s ausgeben, nur bei Änderung
import mmap, os, sys, time
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
m = mmap.mmap(fd, 0x40000, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x02039000)
w = memoryview(m).cast("I")
t0 = time.time(); alt = None
while time.time() - t0 < float(sys.argv[1]):
    v = (w[(0x286D0 + 0xC) // 4], w[(0x286D0 + 0x24 + 0xC) // 4])
    if v != alt:
        print(f"{time.time() - t0:6.1f} s  MIF {v[0]} kHz  INT {v[1]} kHz", flush=True); alt = v
    time.sleep(0.2)
