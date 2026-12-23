#!/usr/bin/env python3
# sa.py <muster>... : Zeichenketten (grep -E) im Abbild suchen, Laufzeitadresse ausgeben
import re,sys
for l in open('/home/user/Projekte/Pixel6/quellen/aoc-fw-rea/strings.txt'):
    off=int(l[:7],16); s=l[8:].rstrip('\n')
    if any(re.search(p,s) for p in sys.argv[1:]):
        if 0x6f2340<=off<0x6f2340+0xa0000: a=0x40000000+off-0x6f2340
        elif 0xd000<=off<0x6f2340: a=0x78000000+off
        else: continue
        print(f"{a:08x} {s}")
