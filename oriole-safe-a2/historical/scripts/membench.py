#!/usr/bin/env python3
# grober Speicherdurchsatz: 256 MiB kopieren, bester von 5 Läufen
import time
a = bytearray(256 << 20)
b = bytearray(256 << 20)
best = 0
for _ in range(5):
    t = time.perf_counter(); b[:] = a; d = time.perf_counter() - t
    best = max(best, 256 / d)
print(f"memcpy {best:.0f} MiB/s")
