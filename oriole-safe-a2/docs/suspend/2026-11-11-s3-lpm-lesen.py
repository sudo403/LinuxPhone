#!/usr/bin/env python3
# Register aus Androids pmucal_lpm_init in immer eingeschalteten Blöcken lesen (Soll laut Android in Klammern)
import mmap, os, struct
R = [("CMU_TOP HCHGEN_CLKMUX", 0x1e080850, "Bit0=1"), ("BUS1 HCHGEN_CLKMUX_CMUREF", 0x1f000840, "Bit0=1"),
     ("SYSREG_BUS1 DRCG_EN", 0x1f020104, "ffffffff"), ("SYSREG_BUS1 MEMCLK", 0x1f020108, "Bit0=0"),
     ("BUS0 HCHGEN_CLKMUX_CMUREF", 0x1e800840, "Bit0=1"), ("SYSREG_BUS0 DRCG_EN", 0x1e820104, "ffffffff"),
     ("BUS2 HCHGEN_CLKMUX_CMUREF", 0x20000840, "Bit0=1"), ("SYSREG_BUS2 DRCG_EN", 0x20020104, "ffffffff"),
     ("CORE HCHGEN_CLKMUX_CMUREF", 0x1e000840, "Bit0=1"), ("SYSREG_CORE DRCG_EN0", 0x1e020104, "ffffffff"),
     ("SYSREG_CORE DRCG_EN1", 0x1e020108, "ffffffff")]
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
for n, a, soll in R:
    m = mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=a & ~0xfff)
    print("%-28s %08x: %08x  (Android: %s)" % (n, a, struct.unpack_from("<I", m, a & 0xfff)[0], soll), flush=True)
    m.close()
