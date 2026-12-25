#!/usr/bin/env python3
"""Read ZIP central-directory metadata only, including STORED nested ZIP.
No firmware payload extraction; refuse compressed nested archives.
"""
import argparse, io, json, struct, zipfile
p=argparse.ArgumentParser();p.add_argument('factory');a=p.parse_args()
class Window(io.RawIOBase):
 def __init__(self,f,start,size):self.f=f;self.start=start;self.size=size;self.pos=0;self.read_bytes=0
 def seekable(self):return True
 def tell(self):return self.pos
 def seek(self,n,whence=0):
  q=n if whence==0 else self.pos+n if whence==1 else self.size+n
  if not 0<=q<=self.size:raise ValueError('outside bounded ZIP window')
  self.pos=q;return q
 def read(self,n=-1):
  n=self.size-self.pos if n<0 else min(n,self.size-self.pos)
  if self.read_bytes+n>2<<20:raise ValueError('metadata read budget exceeded')
  self.f.seek(self.start+self.pos);b=self.f.read(n);self.pos+=len(b);self.read_bytes+=len(b);return b
with open(a.factory,'rb') as f:
 f.seek(0,2);outer=Window(f,0,f.tell())
 with zipfile.ZipFile(outer) as z:
  candidates=[x for x in z.infolist() if x.filename.rsplit('/',1)[-1].startswith('image-oriole-') and x.filename.endswith('.zip')]
  if len(candidates)!=1:raise SystemExit('ambiguous nested image ZIP')
  x=candidates[0]
  if x.compress_type!=zipfile.ZIP_STORED:raise SystemExit('STOP: compressed nested ZIP; no decompression authorized')
  outer.seek(x.header_offset);header=outer.read(30)
  if header[:4]!=b'PK\x03\x04':raise ValueError('invalid local header')
  namesz,extrasz=struct.unpack_from('<HH',header,26);start=x.header_offset+30+namesz+extrasz
  inner=Window(f,start,x.file_size)
  with zipfile.ZipFile(inner) as zi:
   images={y.filename:{'archive_image_bytes':y.file_size,'compressed_bytes':y.compress_size} for y in zi.infolist() if y.filename.endswith('.img')}
  print(json.dumps({'metadata_only':True,'payload_extracted_bytes':0,'metadata_read_bytes':outer.read_bytes+inner.read_bytes,'nested_zip_stored':True,'init_boot_present':'init_boot.img' in images,'images':images},indent=2))
