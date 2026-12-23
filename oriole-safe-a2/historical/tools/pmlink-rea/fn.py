import re,sys,struct
src=open('/home/user/Projekte/Pixel6/quellen/acpm-fw/acpm-dekomp.c').read()
d=open('/home/user/Projekte/Pixel6/quellen/acpm-fw/acpm-sram.bin','rb').read()
funcs={}
for f in re.split(r'(?=// ===== )',src):
    m=re.match(r'// ===== (\S+) @ (\S+)',f)
    if m: funcs[int(m.group(2),16)]=f
def sub(m):
    a=int(m.group(2),16)
    v=struct.unpack_from('<I',d,a)[0]
    return '%s{%08x}'%(m.group(0),v)
lim=int(sys.argv[1])
for a in sys.argv[2:]:
    f=funcs[int(a,16)]
    f=re.sub(r'(PTR_DAT|DAT)_([0-9a-f]{8})',sub,f)
    print(f[:lim])
