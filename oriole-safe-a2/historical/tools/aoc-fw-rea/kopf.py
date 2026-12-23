#!/usr/bin/env python3
# Superbin-Kopf und Sektionstabelle von aoc.bin ausgeben
import struct,sys
d=open(sys.argv[1],'rb').read()
b=d[4096:]
names="magic release_type res image_size bl_low bl_high bl_off bl_size uuid_off uuid_size".split()
v=struct.unpack_from("<10I",b,0)
for n,x in zip(names,v): print(f"{n:12s} {x:#x}")
print("ver",b[40:48],b[48:112].split(b'\0')[0])
n2="sect_off sect_esize sect_cnt sram_off repo_off a32_off a32_size ff1_off ff1_size hifi_off hifi_size crc".split()
v2=struct.unpack_from("<12I",b,112)
for n,x in zip(n2,v2): print(f"{n:12s} {x:#x}")
so,se,sc=v2[:3]
for i in range(sc):
    e=b[so+i*se:so+(i+1)*se]
    print(i,e.hex(), struct.unpack_from("<%dI"%(se//4),e))
