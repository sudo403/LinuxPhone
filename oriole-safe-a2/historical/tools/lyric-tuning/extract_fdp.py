import sys,re,os
def varint(b,i):
    r=0;s=0
    while True:
        if i>=len(b): raise ValueError
        c=b[i];i+=1;r|=(c&0x7f)<<s;s+=7
        if not c&0x80: return r,i
        if s>63: raise ValueError
LEN_FIELDS={1,2,3,4,5,6,7,8,9,12,13}
VAR_FIELDS={10,11,14}
def parse(b,start):
    i=start;seen1=False
    while i<len(b):
        try: tag,j=varint(b,i)
        except ValueError: break
        fn,wt=tag>>3,tag&7
        if fn==1 and seen1: break
        if wt==2 and fn in LEN_FIELDS:
            try: l,k=varint(b,j)
            except ValueError: break
            if k+l>len(b): break
            if fn==1: seen1=True
            i=k+l
        elif wt==0 and fn in VAR_FIELDS:
            try: _,i=varint(b,j)
            except ValueError: break
        else: break
    return i
out=sys.argv[2]
seen={}
for path in sys.argv[3:]:
    b=open(path,'rb').read()
    for m in re.finditer(rb'\x0a([\x01-\x7f])([A-Za-z0-9_/.\-]{1,126}\.proto)\x12',b):
        if m.group(1)[0]!=len(m.group(2)): continue
        s=m.start();e=parse(b,s)
        name=m.group(2).decode()
        blob=b[s:e]
        if name not in seen or len(blob)>len(seen[name][1]):
            seen[name]=(os.path.basename(path),blob)
fds=bytearray()
def enc(n):
    o=bytearray()
    while True:
        c=n&0x7f;n>>=7
        if n: o.append(c|0x80)
        else: o.append(c);return bytes(o)
for name,(src,blob) in sorted(seen.items()):
    fds+=b'\x0a'+enc(len(blob))+blob
    print(f'{len(blob):8d} {src:40s} {name}')
open(out,'wb').write(fds)
