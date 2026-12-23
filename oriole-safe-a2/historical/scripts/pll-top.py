#!/usr/bin/env python3
"""pll-top.py: Zustand der PLLs in CMU_TOP (SHARED0–3, SPARE) nur lesend, als root.
CMU_TOP (0x1e080000) liegt in der immer eingeschalteten TOP-Domäne; der Takttreiber liest sie laufend.
PLL_CON0: Bit 31 ENABLE, Bit 29 STABLE, Bit 4 MUX_SEL (1 = PLL-Ausgang statt OSCCLK); CON3: M/P/S."""
import mmap, os, struct
m = mmap.mmap(os.open("/dev/mem", os.O_RDONLY | os.O_SYNC), 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x1e080000)
r = lambda o: struct.unpack_from("<I", m, o)[0]
for n, o in [("SHARED0", 0x100), ("SHARED1", 0x140), ("SHARED2", 0x180), ("SHARED3", 0x1c0), ("SPARE", 0x200)]:
    c0, c3 = r(o), r(o + 0xc)
    M, P, S = (c3 >> 16) & 0x3ff, (c3 >> 8) & 0x3f, c3 & 7
    f = 24.576 * M / (P << S) if P else 0
    print("%-8s CON0 %08x (ENABLE %d, STABLE %d, MUX_SEL %d)  CON3 %08x -> %.0f MHz"
          % (n, c0, c0 >> 31 & 1, c0 >> 29 & 1, c0 >> 4 & 1, c3, f))
