import re
x={}
for line in open('listing'):
 a=re.search(r'^ ([a-f0-9]+): adrp (x\d+), 0x2f4000',line)
 if a:x[a[2]]=int(a[1],16)
 b=re.search(r'^ ([a-f0-9]+): .*(?:\[|, )(x\d+), #0x1([89ab][08])\b',line)
 if b and int(b[1],16)-x.get(b[2],-300)<180: print('%x'%x[b[2]],line.strip())
