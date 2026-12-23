#!/usr/bin/env python3
"""reltab.py <lib> <string> [n]: Zeigertabelle um einen String in .data.rel.ro zeigen (RELR/RELA aufgelöst)"""
import struct,sys
d=bytearray(open(sys.argv[1],'rb').read())
ph=struct.unpack_from('<Q',d,32)[0]; n=struct.unpack_from('<H',d,56)[0]
seg=[struct.unpack_from('<IIQQQQQQ',d,ph+56*i) for i in range(n)]
def off(va):
    for t,f,o,v,p,fs,ms,al in seg:
        if t==1 and v<=va<v+fs: return o+va-v
dyn={}
for t,f,o,v,p,fs,ms,al in seg:
    if t==2:
        for i in range(0,fs,16):
            a,b=struct.unpack_from('<QQ',d,o+i); dyn.setdefault(a,b)
ptr=set()
R=36 if 36 in dyn else 0x6fffe000; RS=35 if 36 in dyn else 0x6fffe001
if R in dyn: # RELR (Android: 0x6fffe000)
    base=0
    for i in range(0,dyn[RS],8):
        e=struct.unpack_from('<Q',d,off(dyn[R])+i)[0]
        if e&1==0: ptr.add(e); base=e+8
        else:
            for k in range(63):
                if e>>(k+1)&1: ptr.add(base+8*k)
            base+=63*8
rel=0x6000000f
def s(va):
    o=off(va)
    if o is None: return None
    e=d.find(b'\0',o); x=bytes(d[o:e])
    return x.decode() if 0<len(x)<80 and all(32<=c<127 for c in x) else None
ziel=sys.argv[2].encode(); cnt=int(sys.argv[3]) if len(sys.argv)>3 else 20
pos=[]; i=d.find(b'\0'+ziel+b'\0')
while i>=0:
    for t,f,o,v,p,fs,ms,al in seg:
        if t==1 and o<=i+1<o+fs: pos.append(i+1-o+v)
    i=d.find(b'\0'+ziel+b'\0',i+1)
print('String',[hex(x) for x in pos],'Zeiger',len(ptr))
for p in sorted(ptr):
    o=off(p)
    if o is None: continue
    v=struct.unpack_from('<Q',d,o)[0]
    if v in pos:
        print('Treffer',hex(p))
        for k in range(-cnt,cnt):
            q=p+8*k; o2=off(q)
            if o2 is None: continue
            w=struct.unpack_from('<Q',d,o2)[0]
            print(f'  {q:#x} {w:#018x}',repr(s(w)) if q in ptr else '')
