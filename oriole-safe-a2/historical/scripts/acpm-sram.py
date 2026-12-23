#!/usr/bin/env python3
# acpm-sram.py – APM-SRAM (0x02039000, Firmware-Adresse = Offset) ab 0x5250 gezielt lesen/schreiben (32-Bit-Wörter).
#   leer <von> <bis>      Bereiche, die jetzt ganz 0 sind (≥ 0x100 Byte), zweimal im Abstand von 2 s gelesen
#   lies <von> <anzahl>   Wörter ausgeben
#   (Schreiben gibt es nicht mehr: jeder Schreibzugriff des AP ins APM-SRAM setzt das Handy sofort zurück,
#    auch mit unverändertem Wert und auch vom Kernel aus – Befund 2026-11-13, tools/sramschreib.)
# NIE unter 0x5250 lesen (geschützter Teil, Handy bleibt stehen).
import mmap, os, sys, time
SRAM, LEN, MIN = 0x02039000, 0x40000, 0x5250
b = sys.argv[1]
fd = os.open('/dev/mem', os.O_RDONLY | os.O_SYNC)
m = mmap.mmap(fd, LEN, mmap.MAP_SHARED, mmap.PROT_READ, offset=SRAM)
w = memoryview(m).cast('I')
def ok(a):
    if a < MIN or a + 4 > LEN or a & 3: raise SystemExit(f'Adresse 0x{a:x} unzulässig')
    return a // 4
if b == 'leer':
    von, bis = int(sys.argv[2], 16), int(sys.argv[3], 16)
    def bild(): return [w[ok(a)] for a in range(von, bis, 4)]
    x = bild(); time.sleep(2); y = bild()
    z = [p == 0 and q == 0 for p, q in zip(x, y)]
    i = 0
    while i < len(z):
        if z[i]:
            j = i
            while j < len(z) and z[j]: j += 1
            if (j - i) * 4 >= 0x100: print(f'0x{von + 4 * i:x}–0x{von + 4 * j:x} ({(j - i) * 4:#x})')
            i = j
        else: i += 1
elif b == 'lies':
    a = int(sys.argv[2], 16)
    for k in range(int(sys.argv[3])): print(f'0x{a + 4 * k:x}: {w[ok(a + 4 * k)]:08x}')
elif b == 'schreib':
    raise SystemExit('Schreiben ins APM-SRAM setzt das Handy sofort zurück (Befund 2026-11-13) – entfernt.')
