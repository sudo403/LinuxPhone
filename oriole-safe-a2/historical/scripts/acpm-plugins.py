#!/usr/bin/env python3
# Plugin-Tabelle der laufenden ACPM-Firmware (nur die Verwaltungsstrukturen, wie acpm-flexpmu.py puffer)
import mmap, os
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
m = mmap.mmap(fd, 0x40000, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x02039000)
w = memoryview(m).cast("I")
u = lambda o: w[o // 4]
pl, n = u(0xA000), u(0xA004)
print("initdata:", " ".join(f"{u(0xA000 + 4 * i):x}" for i in range(24)))
for i in range(n):
    p = pl + 48 * i
    ops = u(p + 12)
    print(i, "id", u(p), "base %x aops %x pops %x secmask %x extmask %x size %x" % (u(p + 4), u(p + 8), ops, u(p + 16), u(p + 20), u(p + 36)),
          "ops:", " ".join(f"{u(ops + 4 * j):x}" for j in range(4)) if ops else "-")
