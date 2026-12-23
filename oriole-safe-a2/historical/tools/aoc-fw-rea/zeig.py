#!/usr/bin/env python3
"""zeig.py <lib> <muster|adresse>... : Funktionen aus dem Dekompilat zeigen (Name per nm -DC, Basis 0x100000); -l nur auflisten"""
import re,subprocess,sys
import os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../quellen/usf-rea')    # von usf-vorbereiten.sh gefüllt
a=sys.argv[1:]; liste='-l' in a; a=[x for x in a if x!='-l']
lib=a[0]; sym={}
for z in subprocess.run(['nm','-DC',f'{D}/vendor/{lib}'],capture_output=True,text=True).stdout.splitlines():
    m=re.match(r'([0-9a-f]{16}) \w (.*)',z)
    if m: sym.setdefault(int(m[1],16)+0x100000,m[2])
t=open(f'{D}/aus/{lib}.c').read()
teile=re.split(r'(?m)^(?=// ===== )',t)
for x in teile:
    m=re.match(r'// ===== (\S+) @ (?:\w+:)?([0-9a-f]+) Größe (\d+)',x)
    if not m: continue
    ad=int(m[2],16); n=sym.get(ad,m[1])
    for p in a[1:]:
        if (re.fullmatch('[0-9a-f]{5,8}',p) and int(p,16)==ad) or (not re.fullmatch('[0-9a-f]{5,8}',p) and re.search(p,n)):
            print(f'//@ {ad:#x} {m[3]} {n}')
            if not liste: print(x)
            break
