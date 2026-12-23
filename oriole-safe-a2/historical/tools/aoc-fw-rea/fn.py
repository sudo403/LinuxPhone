#!/usr/bin/env python3
# fn.py <hexadresse>... : enthaltende Funktion aus alle.c ausgeben
import re,sys
src=open('/home/user/Projekte/Pixel6/quellen/aoc-fw-rea/alle.c').read()
idx=[]
for f in re.split(r'(?=// ===== )',src):
    m=re.match(r'// ===== (\S+) @ (\S+) Größe (\d+)',f)
    if m: idx.append((int(m.group(2),16),int(m.group(3)),f))
for a in sys.argv[1:]:
    a=int(a,16)&~1
    hit=[f for s,n,f in idx if s<=a<s+max(n,4)]
    print(hit[0] if hit else f'// keine Funktion um {a:x}')
