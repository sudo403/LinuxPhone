"""Export the pinned lab ext4 directly as a pax stream, without mounting it."""
import os,struct,tarfile,io,stat,hashlib,sys
from pathlib import Path
from safe.compare import Factory
from oriole_android_parts.ext4 import Ext4
from oriole_android_parts.zipread import FileReader
from safe.installer import require

def export(path):
    require(path.is_file() and not path.is_symlink(),'regular source')
    r=FileReader(path)
    require(hashlib.file_digest(r.f,'sha256').hexdigest()=='63c2f2a456140f09e22f5013e6ffb7988d1e312cbfed6adc12d1430bcee771eb','source')
    fs=Ext4(r)
    seen={}
    caps=0
    with tarfile.open(mode='w|',fileobj=sys.stdout.buffer,format=tarfile.PAX_FORMAT) as archive:
        for name,i in fs.walk('/'):
            require('..' not in Path(name).parts and not name.startswith('/') and '\ufffd' not in name,'path')
            e=tarfile.TarInfo(name)
            e.mode=stat.S_IMODE(i.mode)
            e.uid=int.from_bytes(i.raw[2:4]+i.raw[120:122],'little')
            e.gid=int.from_bytes(i.raw[24:26]+i.raw[122:124],'little')
            e.mtime=int.from_bytes(i.raw[16:20],'little')
            a=128+int.from_bytes(i.raw[128:130],'little')
            require(i.raw[104:108]==bytes(4),'external xattr')
            if i.raw[a:a+4]!=bytes(4):
                require(i.raw[a:a+4]==bytes.fromhex('000002ea'),'xattr header')
                base=a+4
                length,idx,off,ino,n=struct.unpack_from('<BBHII',i.raw,base)
                require(idx==6 and ino==0 and i.raw[base+16:base+16+length]==b'capability' and n==20,'xattr')
                require(i.raw[base+28:base+32]==bytes(4),'additional xattr')
                value=i.raw[base+off:base+off+n]
                e.pax_headers['SCHILY.xattr.security.capability']=value.decode('utf-8','surrogateescape')
                caps+=1
            data=None
            if i.is_dir(): e.type=tarfile.DIRTYPE
            elif i.is_link(): e.type=tarfile.SYMTYPE; e.linkname=fs.readlink(i)
            elif i.is_file():
                if i.ino in seen: e.type=tarfile.LNKTYPE; e.linkname=seen[i.ino]
                else:
                    seen[i.ino]=name
                    e.size=i.size
                    data=io.BytesIO(fs.read(i))
            else: raise ValueError('special inode')
            archive.addfile(e,data)
    require(caps==1,'capability count')
    print('regular inodes:',len(seen),'capabilities:',caps,file=sys.stderr)
if __name__=='__main__': export(Path(sys.argv[1]))
