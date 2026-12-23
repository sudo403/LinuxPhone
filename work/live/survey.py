from safe.compare import Factory
from oriole_android_parts.ext4 import Ext4
from oriole_android_parts.zipread import FileReader
import collections,struct,stat,os
fs=Ext4(FileReader(os.environ['D']+'/usb.img'))
c=collections.Counter()
for p,i in fs.walk('/'):
 c[stat.S_IFMT(i.mode)]+=1
 a=128+struct.unpack_from('<H',i.raw,128)[0]
 if struct.unpack_from('<I',i.raw,104)[0]:c['ext']+=1
 if i.raw[a:a+4]!=bytes(4):
  c['xattr']+=1
  if c['xattr']<5:print(p,i.raw[a:a+45])
 if not stat.S_ISREG(i.mode) and not i.is_dir() and not i.is_link():print(p,i.mode)
 if 'swap' in p or 'zram' in p or 'fstab' in p or 'gpt-auto' in p: print(p,fs.read(i)[:350] if p=='etc/fstab' else '')
print(c)
