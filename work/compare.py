import hashlib,sys,zipfile,io
s=hashlib.sha256()
inside=hashlib.sha256()
prefix=bytearray()
tail=bytearray()
offset=0
while True:
 b=sys.stdin.buffer.read(2**20)
 if not b:break
 s.update(b)
 if offset<2**20:
  prefix.extend(b)
  start=114+sum(__import__("struct").unpack_from("<HH",prefix,110))
  end=start+3713344150
 if offset+len(b)>3713000000:tail.extend(b)
 if offset<end:inside.update(b[max(start-offset,0):end-offset])
 offset+=len(b)
print('A1 bytes',offset,s.hexdigest(),inside.hexdigest())
assert offset==3759340224 and s.hexdigest()=='1257b58e11a666ecb8fe02330bf196a78d57f2bc85c1427b2aa98d68be50c258'
assert inside.hexdigest()=='a2cf89f51d0bc7e0973dbd36cecdfb9b9d9f0a9c039f7024c2be1c5cff9c6617'
with zipfile.ZipFile(io.BytesIO(tail)) as z:
 for n in z.namelist()[2:]:
  print(n,hashlib.sha256(z.read(n)).hexdigest())
class Reader(io.RawIOBase):
 pos=0
 def seek(self,x,w=0):
  self.pos=[0,self.pos,3713344150][w]+x
  return self.pos
 def tell(self):return self.pos
 def read(self,k=-1):
  i=start+self.pos
  k=min(k if k!=-1 else 3713344150,3713344150-self.pos)
  self.pos+=k
  if i+k<=len(prefix):return bytes(prefix[i:i+k])
  j=i-offset+len(tail)
  if j>=0:return bytes(tail[j:j+k])
  raise ValueError(i)
with zipfile.ZipFile(Reader()) as z:
 for i in z.infolist():
  print(i.filename,i.file_size,i.header_offset,i.CRC)
  if i.filename.endswith('.txt'):print(z.read(i).decode())
