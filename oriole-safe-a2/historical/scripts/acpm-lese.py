#!/usr/bin/env python3
# einzelne Wörter aus dem APM-SRAM: lese.py <offset-hex> [anzahl]
import mmap, os, sys
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
m = mmap.mmap(fd, 0x40000, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x02039000)
w = memoryview(m).cast("I")
o = int(sys.argv[1], 16) & ~3; n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
print(f"{o:x}:", " ".join(f"{w[o // 4 + i]:08x}" for i in range(n)))
