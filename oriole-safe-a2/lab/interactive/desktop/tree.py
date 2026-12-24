from pathlib import Path
import sys,tarfile,re
src=Path.cwd()
records={}
for line in (src.parent/'inventory').read_text().splitlines():
 fields=line.split(maxsplit=5)
 if len(fields)<6: continue
 path=fields[5].split(' -> ')[0].removeprefix('squashfs-root/')
 if fields[1]!='0/0' or 's' in fields[0]:
  uid,gid=map(int,fields[1].split('/'))
  records[path]=(uid,gid,fields[0])
def clean(t):
 t.uid=t.gid=0
 t.uname=t.gname=''
 t.mtime=1700000000
 path=t.name.removeprefix('./')
 if path in records:
  t.uid,t.gid,flags=records[path]
  if flags[3]=='s': t.mode|=0o4000
  if flags[6]=='s': t.mode|=0o2000
 if path.startswith('home/lab/'): t.uid=t.gid=10000
 return t
with tarfile.open(mode='w|',fileobj=sys.stdout.buffer,bufsize=1048576) as f:
 f.add('.',arcname='.',filter=clean)
