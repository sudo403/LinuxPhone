#!/usr/bin/env python3
# Baut aus aoc.bin ein ELF für Ghidra: A32-SRAM (0x40000000) + DRAM-Sektion. Der Code läuft an 0x7800d000 (Sprünge aus
# dem SRAM und die Log-Texte verweisen dorthin, 2026-12-15); 0x9800d000 ist derselbe Speicher für Datenzeiger.
# Nur mit 0x98… erkennt Ghidra 4505 statt 7249 Funktionen.
import struct,sys
body=open(sys.argv[1],'rb').read()[4096:]
segs=[(0x40000000, body[0x6f2340:0x6f2340+0xa0000]),
      (0x7800d000, body[0xd000:0xd000+0x6e5340]),
      (0x9800d000, body[0xd000:0xd000+0x6e5340])]
eh=52; ph=32
off=eh+ph*len(segs)
off=(off+0xfff)&~0xfff
phs=b''; data=b''
for va,d in segs:
    phs+=struct.pack('<8I',1,off+len(data),va,va,len(d),len(d),7,0x1000)
    data+=d+b'\0'*((-len(d))&0xfff)
e=b'\x7fELF\x01\x01\x01'+b'\0'*9
e+=struct.pack('<HHIIIIIHHHHHH',2,40,1,0x40000000,eh,0,0x05000200,eh,ph,len(segs),0,0,0)
out=e+phs
out+=b'\0'*(off-len(out))+data
open(sys.argv[2],'wb').write(out)
