"""Identify the exact stock file for the documented offline protocol review."""
import struct, os, zipfile
from pathlib import Path
from safe.installer import digest, BL, BUILD, check_factory, require

p=Path(os.environ['P'])/'recovery'/('oriole-'+BUILD.lower()+'-factory-3213dfd8.zip')
check_factory(p)
with zipfile.ZipFile(p) as z:
    raw=z.read('oriole-'+BUILD.lower()+'/bootloader-oriole-'+BL+'.img')
require(raw[:4]==b'FBPK' and struct.unpack_from('<I',raw,4)[0]==2,'FBPK')
header,stride=struct.unpack_from('<II',raw,8)
n,total=struct.unpack_from('<II',raw,104)
require((header,stride,n,total)==(112,104,14,len(raw)),'table structure')
entries=[i for i in range(header,header+stride*n,stride) if raw[i+4:i+8]==b'abl\0']
require(len(entries)==1,'unique ABL')
start,size=struct.unpack_from('<QQ',raw,entries[0]+80)
abl=raw[start:start+size]
require(len(abl)==size and digest(abl)=='119f76955aae765b6ac000d13502661397ed71ffa430d938b2c1481de136b4be','different ABL')
print(BUILD,BL,'FBPK',len(raw),digest(raw))
print('abl',hex(start),size,digest(abl))
for msg in (b'staging vendor boot image',b'staging dtbo image',b'vendor_boot size %zu bigger than staging area %u'):
    print(hex(abl.index(msg)),msg.decode())
print('Identical input for manual ABL analysis. Not a phone execution test.')
