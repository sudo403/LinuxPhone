import struct,sys
b=open('bl.bin','rb').read()
def rel(w):
 d=(((w>>5)&0x7ffff)<<2)|((w>>29)&3)
 return (d^0x100000)-0x100000
for i in range(0x96800,0x17f000,4):
 w=struct.unpack_from('<I',b,i)[0]
 if (w&0x9f000000)==0x10000000:
  t=i+rel(w)
  if t in [int(s,16) for s in sys.argv[1:]]:print('adr',hex(i),hex(t))
 if w&0x9f000000!=0x90000000:continue
 for j in range(i+4,i+68,4):
  x=struct.unpack_from('<I',b,j)[0]
  if x&0xffc00000!=0x91000000 or (x>>5)&31!=w&31:continue
  for off in [0,2048,512,1024,1536]:
   t=((i-off)&~4095)+rel(w)*4096+off+((x>>10)&4095)
   if t in [int(s,16) for s in sys.argv[1:]]:print('adrp',hex(i),hex(j),hex(off),hex(t))
