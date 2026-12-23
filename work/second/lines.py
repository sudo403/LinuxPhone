import sys,os,re
from pathlib import Path
p=Path(os.environ['W'])
b=(p/'abl').read_bytes()
lines=(p/'listing').read_text().splitlines()
last={}
for l in lines:
 a=re.match(r' ([a-f0-9]+): (.*)',l)
 if not a:continue
 i=int(a[1],16)
 if i>0xe8000:break
 v=a[2].strip()
 a=re.match(r'adrp (x\d+), 0x([a-f0-9]+)',v)
 if a:last[a[1]]=(i,int(a[2],16))
 a=re.match(r'add x\d+, (x\d+), #0x([0-9a-f]+)',v)
 if a and a[1] in last and i-last[a[1]][0]<96:
  addr=last[a[1]][1]+int(a[2],16)
  if 0xe8000<=addr<0x10c000:
   s=b[addr:addr+140].split(b'\0')[0].decode(errors='replace').strip()
   if re.search(sys.argv[1],s,re.I):print(hex(i),s[:87])
