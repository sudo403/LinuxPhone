#!/usr/bin/env python3
"""fw.py <adresse|text>... : AoC-Funktion(en) aus aus/a32b.c zeigen; Strings (0x78…/0x98…/0x40…) als Kommentar auflösen. -l = nur Kopfzeilen, -x = Aufrufer"""
import re,sys,bisect
import os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../quellen/usf-rea')    # von usf-vorbereiten.sh gefüllt
a=sys.argv[1:]; L='-l' in a; X='-x' in a; a=[x for x in a if x not in('-l','-x')]
t=open(D+'/aus/a32b.c').read(); d=open(D+'/vendor/aoc.bin','rb').read()[4096:]
F=[]
for x in re.split(r'(?m)^(?=// ===== )',t):
    m=re.match(r'// ===== (\S+) @ ([0-9a-f]+) Größe (\d+)',x)
    if m: F.append((int(m[2],16),int(m[3]),m[1],x))
F.sort(key=lambda f:f[0]); S=[f[0] for f in F]
def txt(v):
    if 0x7800d000<=v<0x7800d000+0x6e5340: o=v-0x78000000
    elif 0x9800d000<=v<0x9800d000+0x6e5340: o=v-0x98000000
    elif 0x40000000<=v<0x400a0000: o=v-0x40000000+0x6f2340
    else: return None
    e=d.find(b'\0',o,o+160)
    s=d[o:e] if e>0 else b''
    return s.decode() if len(s)>3 and all(32<=c<127 or c in(9,10) for c in s) else None
def zeig(x):
    for z in x.splitlines():
        k=[s for s in (txt(int(h,16)) for h in re.findall(r'(?:0x|_)([479][08][0-9a-f]{6})\b',z)) if s]
        print(z[:200]+('   // '+' | '.join(repr(s) for s in k) if k else ''))
for q in a:
    if re.fullmatch('[0-9a-fx]{8,10}',q):
        v=int(q,16)&~1
        if X:
            n=[f'FUN_{v:08x}',f'{v:08x}',f'{v|1:08x}']
            for f in F:
                if f[0]!=v and any(k in f[3] for k in n): print(f'{f[0]:08x} {f[1]} {f[2]}')
            continue
        i=bisect.bisect(S,v)-1
        if L: print(f'{F[i][0]:08x} {F[i][1]} {F[i][2]}')
        else: zeig(F[i][3])
