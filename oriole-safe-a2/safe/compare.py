"""Offline data inventory. Never dlopen or execute a file from a phone image."""
from pathlib import Path
import sys, io, hashlib, json, struct
from elftools.elf.elffile import ELFFile

PARTS=Path(__file__).resolve().parents[1]/'components/oriole-android-parts'
sys.path.insert(0,str(PARTS))
from oriole_android_parts.factory import Factory

def digest(b):
    return hashlib.sha256(b).hexdigest()

def abi(b):
    elf=ELFFile(io.BytesIO(b))
    dynamic=elf.get_section_by_name('.dynamic')
    symbols=elf.get_section_by_name('.dynsym')
    def tags(k,attr):
        return sorted(getattr(t,attr) for t in dynamic.iter_tags(k)) if dynamic else []
    names=sorted((s.name,s['st_info']['type'],s['st_info']['bind'],s['st_other']['visibility'],
                  s['st_shndx']=='SHN_UNDEF') for s in symbols.iter_symbols()) if symbols else []
    return [elf.elfclass,elf['e_machine'],tags('DT_SONAME','soname'),tags('DT_NEEDED','needed'),
            digest(json.dumps(names,separators=(',',':')).encode())]

def inventory(factory):
    items={}
    for src in ['vendor','vendor_dlkm','camera','runtime','tethering']:
        fs=factory.source(src)
        for path,inode in fs.walk('/'):
            name=src+':/'+path
            if inode.is_file():
                data=fs.read(inode)
                items[name]=[digest(data),inode.mode]
            elif inode.is_link():
                items[name]=[digest(fs.readlink(inode).encode()),inode.mode]
    refs={}
    for p in sorted((PARTS/'manifest/packages').glob('*.json')):
        for e in json.loads(p.read_text())['entries']:
            for key in ('copy','slice','edit','props','tree'):
                if key in e:
                    refs.setdefault(e[key],[]).append(p.stem)
    for name in sorted(refs):
        if name not in items and not name.endswith('/carrierconfig'):
            data=factory.read(name)
            items[name]=[digest(data),factory.inode(name)[1].mode]
    return items,refs

def profile(factory):
    items,refs=inventory(factory)
    libs={}
    for name in sorted(items):
        if name not in refs and not ('/hw/' in name or name.endswith('.so')):
            continue
        if items[name][1]&0o170000!=0o100000:
            continue
        b=factory.read(name)
        if b.startswith(b'\x7fELF'):
            libs[name]=abi(b)
    boot={}
    for name in ['boot','vendor_boot','dtbo','vbmeta','vbmeta_vendor','vbmeta_system','pvmfw']:
        b=factory.zip.read(name+'.img')
        params=[]
        if name=='boot':
            params=[struct.unpack_from('<I',b,x)[0] for x in (40,8,12,20)]
        if name=='vendor_boot':
            params=[struct.unpack_from('<I',b,x)[0] for x in (8,12,24,2096,2100,2112,2116,2120,2124)]
        if name=='dtbo':
            params=list(struct.unpack_from('>8I',b))
        if name.startswith('vbmeta'):
            params=list(struct.unpack_from('>QII',b,112))
        boot[name]=[len(b),digest(b),params]
    return dict(items=items,refs=refs,elf=libs,boot=boot)

def save(result,path):
    Path(path).write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')

if __name__=='__main__':
    spec=json.loads((PARTS/'manifest/factory.json').read_text())
    save(profile(Factory(sys.argv[1],spec)),sys.argv[2])
