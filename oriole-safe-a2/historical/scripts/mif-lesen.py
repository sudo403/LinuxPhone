#!/usr/bin/env python3
# MIF-Einträge aus Androids pmucal_lpm_init lesen (nur lesen, ein Wort je Adresse).
# Vor jedem Zugriff Ankündigung + fsync: hängt das Gerät, zeigt die letzte Zeile den Schuldigen.
import mmap, os, sys
R = []
for i, b in enumerate((0x20800000, 0x20900000, 0x20A00000, 0x20B00000)):
    R += [(f"CMU_MIF{i} HCHGEN_CLKMUX_CMUREF", b + 0x850, "Bit0=1"),
          (f"CMU_MIF{i} SHORTSTOP", b + 0x820, "Bit0=1"),
          (f"SYSREG_MIF{i} DRCG_EN", b + 0x20104, "ffffffff"),
          (f"SYSREG_MIF{i} MEMCLK", b + 0x20108, "Bit0=0"),
          (f"SMC{i} PwrMgmtMode", b + 0x4F23C, "Bit31=0")]
nur = sys.argv[2:]
out = open(sys.argv[1], "a")
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
for n, a, soll in R:
    if nur and not any(x in n for x in nur):
        continue
    out.write(f"lese {n} {a:08x} ... "); out.flush(); os.fsync(out.fileno())
    m = mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=a & ~0xfff)
    w = memoryview(m).cast("I")
    v = w[(a & 0xfff) // 4]
    out.write(f"{v:08x} (Android: {soll})\n"); out.flush(); os.fsync(out.fileno())
    w.release(); m.close()
