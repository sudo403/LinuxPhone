#!/usr/bin/env python3
"""such.py <text>... : Code-Stellen (movw) zeigen, die AoC-Strings laden; gibt ungerade Thumb-Adressen für Dekomp.java aus"""
import struct,sys
import os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../quellen/usf-rea')    # von usf-vorbereiten.sh gefüllt
d=open(D+'/vendor/aoc.bin','rb').read()[4096:]
A=d[0x6f2340:0x6f2340+0xa0000]
def enc(op,imm,rd):
    return struct.pack('<HH',op|(imm>>11&1)<<10|imm>>12,(imm>>8&7)<<12|rd<<8|imm&255)
for s in sys.argv[1:]:
    i=-1; n=0
    while n<6:
        i=d.find(s.encode(),i+1)
        if i<0: break
        n+=1; j=d.rfind(b'\0',0,i)+1; v=0x78000000+j; r=[]
        for base,buf in ((0x78000000,d[:0x6f2340]),(0x40000000,A)):
            for rd in range(13):
                lo=enc(0xf240,v&0xffff,rd); hi=enc(0xf2c0,v>>16,rd); k=buf.find(lo)
                while k>=0:
                    if buf.find(hi,k,k+60)>=0: r.append(base+k)
                    k=buf.find(lo,k+1)
            k=buf.find(struct.pack('<I',v))
            while k>=0: r.append(-(base+k)); k=buf.find(struct.pack('<I',v),k+1)
        e=d.find(b'\0',j); print(hex(v),repr(d[j:e].decode(errors='replace')[:70]),' '.join(('D' if x<0 else '')+f'{abs(x)|(x>0):x}' for x in r))
