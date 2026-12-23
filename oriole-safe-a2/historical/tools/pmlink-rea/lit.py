import struct,sys,re
d=open('/home/user/Projekte/Pixel6/quellen/acpm-fw/acpm-sram.bin','rb').read()
src=open('/home/user/Projekte/Pixel6/quellen/acpm-fw/acpm-dekomp.c').read()
fn=sorted((int(m.group(2),16),int(m.group(3))) for m in re.finditer(r'// ===== (\S+) @ (\S+) Größe (\d+)',src))
def owner(a):
    c=[f for f in fn if f[0]<=a]
    return hex(c[-1][0]) if c else '?'
lo,hi=int(sys.argv[1],16),int(sys.argv[2],16)
for a in range(0,len(d)-3,4):
    v=struct.unpack_from('<I',d,a)[0]
    if lo<=v<=hi: print(hex(a),hex(v),'FUN',owner(a))
