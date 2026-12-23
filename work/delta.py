from pathlib import Path
import struct,zlib,re,hashlib
log=Path('work/compare.log').read_text()
d={k:(int(v),int(c)) for k,v,c in re.findall(r'^(\S+\.(?:txt|img)) (\d+) \d+ (\d+)$',log,re.M)}
for f in ['a1-header','a1-prefix','a1-system']:
 data=Path('work/'+f).read_bytes()
 i=data.index(b'PK\x03\x04',550 if f=='a1-prefix' else 0)
 a,b=struct.unpack_from('<HH',data,i+26)
 name=data[i+30:i+30+a].decode()
 raw=zlib.decompress(data[i+30+a+b:],-15)
 assert (len(raw),zlib.crc32(raw))==d[name]
 print('A1',name,struct.unpack_from('>QII',raw,112),hashlib.sha256(raw).hexdigest())
source=Path('work/verify.py').read_text()
from pathlib import Path
from zipfile import ZipFile
import hashlib,struct,io
p=Path('/home/diezel/Projects/pixel6-linux/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip')
with ZipFile(p) as z:
 for i in z.infolist():
  if i.filename.endswith('.zip'):n=i
with p.open('rb') as f:
 f.seek(n.header_offset+26)
 a,b=struct.unpack('<HH',f.read(4));start=f.tell()+a+b
 assert n.compress_type==0
 class Part(io.RawIOBase):
  def seek(self,x,whence=0):
   return f.seek([start,f.tell(),start+n.file_size][whence]+x)-start
  def tell(self):return f.tell()-start
  def read(self,k=-1):return f.read(min(n.file_size-self.tell(),k if k!=-1 else n.file_size))
 with ZipFile(Part()) as inner:
  for i in inner.infolist():
   if i.filename.startswith('vbmeta'):print('A2',i.filename,hashlib.sha256(inner.read(i)).hexdigest())
  for i in inner.infolist():
   print(i.filename,'same-CRC-size' if d[i.filename]==(i.file_size,i.CRC) else 'different',i.file_size,i.CRC)
