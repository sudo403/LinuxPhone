#!/usr/bin/env python3
# ACPM-Protokollringe roh auslesen (nur die Ringe selbst, keine Textzeiger verfolgen).
# logroh.py <ausgabedatei>; je Eintrag: Puffer Index Kopf a0 a1 a2 (hex)
import mmap, os, sys
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
m = mmap.mmap(fd, 0x40000, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x02039000)
w = memoryview(m).cast("I")
u = lambda o: w[o // 4]
out = open(sys.argv[1], "w")
for name, o_rear, o_front, o_data, o_len in (("n", 0xA034, 0xA038, 0xA03C, 0xA044), ("v", 0xA0A8, 0xA0AC, 0xA0B0, 0xA0B4)):
    rear_p, front_p, data, n = u(o_rear), u(o_front), u(o_data), u(o_len)
    if not (0x38000 <= data < 0x40000 and 0 < n <= 0x400 and data + 16 * n <= 0x40000 and 0x38000 <= front_p < 0x40000):
        out.write(f"# {name}: unplausibel {rear_p:x} {front_p:x} {data:x} {n:x}\n"); continue
    out.write(f"# {name}: daten {data:x} laenge {n} front {u(front_p)} rear {u(rear_p)}\n")
    for i in range(n):
        o = data + 16 * i
        out.write(f"{name} {i} {u(o):08x} {u(o + 4):08x} {u(o + 8):08x} {u(o + 12):08x}\n")
        if i % 64 == 0:
            out.flush(); os.fsync(out.fileno())
out.flush(); os.fsync(out.fileno())
