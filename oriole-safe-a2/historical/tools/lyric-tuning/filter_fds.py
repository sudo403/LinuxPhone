import sys
def varint(b,i):
    r=0;s=0
    while True:
        c=b[i];i+=1;r|=(c&0x7f)<<s;s+=7
        if not c&0x80: return r,i
def enc(n):
    o=bytearray()
    while True:
        c=n&0x7f;n>>=7
        if n: o.append(c|0x80)
        else: o.append(c);return bytes(o)
def entries(b):
    i=0
    while i<len(b):
        t,i=varint(b,i);l,i=varint(b,i);yield b[i:i+l];i+=l
def name(e):
    t,i=varint(e,0);l,i=varint(e,i);return e[i:i+l].decode()
src,wkt,out=sys.argv[1:4]
drop=set(sys.argv[4:])
res=bytearray();names=set()
for e in entries(open(wkt,'rb').read()):
    names.add(name(e));res+=b'\x0a'+enc(len(e))+e
for e in entries(open(src,'rb').read()):
    n=name(e)
    if n.startswith('/') or n.startswith('google/protobuf/') or n in names or n in drop: continue
    names.add(n);res+=b'\x0a'+enc(len(e))+e
open(out,'wb').write(res);print(len(names))
