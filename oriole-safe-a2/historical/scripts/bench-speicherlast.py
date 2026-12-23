#!/usr/bin/env python3
# zwei grobe Alltagsproben: großes Wörterbuch (viele Cache-Fehlgriffe) und zlib über 64 MiB
import os, random, time, zlib
random.seed(1)
d = {i: i for i in range(3_000_000)}
k = [random.randrange(3_000_000) for _ in range(2_000_000)]
t = time.perf_counter(); s = 0
for x in k: s += d[x]
t1 = time.perf_counter() - t
buf = os.urandom(1 << 20) * 64
t = time.perf_counter(); zlib.crc32(buf); zlib.compress(buf[: 16 << 20], 1); t2 = time.perf_counter() - t
print(f"dict {t1:.2f} s  zlib {t2:.2f} s")
