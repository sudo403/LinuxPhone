#!/usr/bin/env python3
# tmureg.py [top|sub] [ende-hex]: TMU-Register lesen (nur lesend, /dev/mem). TMU_TOP 0x100A0000 (BIG/MID/LITTLE),
# TMU_SUB 0x100B0000 (G3D/ISP/TPU). Android liest dieselben Register vom AP aus (gs_tmu: has_tz_pending_irq, Dumps).
import mmap, os, struct, sys
base = 0x100B0000 if len(sys.argv) > 1 and sys.argv[1] == 'sub' else 0x100A0000
ende = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x400
fd = os.open('/dev/mem', os.O_RDONLY | os.O_SYNC)
m = mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=base)
for o in range(0, ende, 16):
    w = [struct.unpack_from('<I', m, o + i)[0] for i in (0, 4, 8, 12)]
    if any(w): print(f'{o:03x}: ' + ' '.join(f'{x:08x}' for x in w))
