from pathlib import Path
from zipfile import ZipFile
import hashlib,struct,io
p=Path('/home/diezel/Projects/pixel6-linux/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip')
with p.open('rb') as f:
 h=hashlib.file_digest(f,'sha256').hexdigest()
 assert h=='3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8'
 print(h,p.name,p.stat().st_size)
with ZipFile(p) as z:
 assert z.testzip() is None
 print('outer CRC OK')
 for i in z.infolist():
  with z.open(i) as f:print(i.filename,i.file_size,hashlib.file_digest(f,'sha256').hexdigest())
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
   print(i.filename,i.file_size)
   if i.filename.endswith('.txt'):print(inner.read(i).decode())
   if i.filename.startswith('vbmeta'):
    buf=inner.read(i)
    print(buf[:4],'index,flags,location',struct.unpack_from('>QII',buf,112))
  assert inner.testzip() is None
  print('inner CRC OK')
