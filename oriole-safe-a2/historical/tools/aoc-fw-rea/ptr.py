#!/usr/bin/env python3
# ptr.py <hexadresse>... : 32-Bit-Zeiger und Thumb2-movw/movt-Paare auf die Adresse suchen
import struct,sys
D='/home/user/Projekte/Pixel6/quellen/aoc-fw-rea/'
segs=[(0x40000000,open(D+'a32sram.bin','rb').read()),(0x7800d000,open(D+'dram.bin','rb').read())]
def movw_enc(imm,rd_any=True):
    pass
def dec(h1,h2):
    # Thumb2 MOVW/MOVT: 11110 i 10 x1 00 imm4 | 0 imm3 rd imm8
    if (h1&0xfb70)!=0xf240 or (h2&0x8000): return None
    t=(h1>>7)&1
    imm=((h1&0xf)<<12)|(((h1>>10)&1)<<11)|(((h2>>12)&7)<<8)|(h2&0xff)
    return t,(h2>>8)&0xf,imm
for a in sys.argv[1:]:
    v=int(a,16); w=struct.pack('<I',v)
    for base,d in segs:
        i=d.find(w)
        while i>=0:
            if i%4==0: print(f"{a} Zeiger bei {base+i:08x}")
            i=d.find(w,i+1)
        for i in range(0,len(d)-8,2):
            h1,h2=struct.unpack_from('<HH',d,i)
            r=dec(h1,h2)
            if r and r[0]==0 and r[2]==(v&0xffff):
                # movt innerhalb der nächsten 12 Bytes
                for j in range(i+4,i+16,2):
                    r2=dec(*struct.unpack_from('<HH',d,j))
                    if r2 and r2[0]==1 and r2[1]==r[1]:
                        if r2[2]==(v>>16): print(f"{a} movw/movt r{r[1]} bei {base+i:08x}")
                        break
