"""Build the self-contained, pre-root portion of each ARM64 profile."""
from pathlib import Path
import hashlib, json, os, re, subprocess as sp, tarfile
here=Path(__file__).resolve().parent
w=here.parents[1]
p=w.parents[1]
deps=p/'work/dependencies'
guest=deps/'guest'
out=p/'outputs/oriole-interactive-06.0'
b=Path((w/'native.path').read_text().strip())
rel='7.3.11-gs101-r339-ni060'
if not (b/'stage/usr/lib/modules'/rel/'modules.dep').is_file():
    raise ValueError('expected verified r339 module stage')

def sha(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def run(*args,data=None):
    return sp.check_output(args,input=data)

def archive(files):
    """Stable newc, with explicit parent directories and an early console."""
    buf=bytearray()
    dirs={'bin','dev','sys','proc','run','modules','tmp','etc'}
    for file in files:
        if not re.fullmatch(r'[a-zA-Z0-9_+.,/-]+',file) or '..' in file or file.startswith('/'):
            raise ValueError(file)
        dirs.update(str(d) for d in Path(file).parents if str(d)!='.')
    entries=[(d,0o40755,b'',0,0) for d in sorted(dirs)]
    entries.append(('dev/console',0o20600,b'',5,1))
    entries.extend((n,0o100755,data,0,0) for n,data in sorted(files.items()))
    entries.append(('TRAILER!!!',0,b'',0,0))
    for i,(name,mode,data,major,minor) in enumerate(entries,1):
        fields=(i,mode,0,0,1,0,len(data),0,0,major,minor,len(name)+1,0)
        buf.extend(('070701'+''.join(f'{x:08x}' for x in fields)+name+'\0').encode())
        buf.extend(bytes(-len(buf)%4))
        buf.extend(data)
        buf.extend(bytes(-len(buf)%4))
    buf.extend(bytes(-len(buf)%512))
    return bytes(buf)

def unlock(files):
    package=deps/'oriole-packages/aarch64/oriole-fde-0.1.3-r0.apk'
    if sha(package)!='3707e97e1a7085167e5dd6d3362e124ac9e688a303860f4b1e8039c03dd31f96':
        raise ValueError('FDE')
    with tarfile.open(package,ignore_zeros=True) as apk:
        files['bin/oriole-fde']=apk.extractfile('usr/bin/oriole-fde').read()
    def add(name,file):
        if not file.resolve().is_relative_to(guest):
            raise ValueError(file)
        files[name]=file.read_bytes()
    for exe in ['udevadm','unl0kr']:
        add('bin/'+exe,guest/'usr/bin'/exe)
    files['bin/systemd-udevd']=files['bin/udevadm']
    for mask in ('lib/udev/libinput-*','lib/udev/rules.d/60-input-id.rules',
                 'lib/udev/rules.d/80-libinput*.rules','share/unl0kr/*conf',
                 'share/libinput/*.quirks','share/X11/xkb/**/*'):
        for file in (guest/'usr').glob(mask):
            if file.is_file():
                add(str(file.relative_to(guest)),file)
    add('lib/ld-musl-aarch64.so.1',guest/'usr/lib/ld-musl-aarch64.so.1')
    pending=list(files.values())
    while pending:
        data=pending.pop()
        if not data.startswith(b'\x7fELF'):
            continue
        # readelf requires seekable input. Never run target binaries to discover dependencies.
        fd=os.memfd_create('elf')
        try:
            os.write(fd,data)
            dyn=run('readelf','-d',f'/proc/{os.getpid()}/fd/{fd}').decode()
        finally:
            os.close(fd)
        for lib in re.findall(r'NEEDED.*?\[(.*?)\]',dyn):
            key='lib/'+lib
            if key in files:
                continue
            file=next(d/lib for d in (guest/'usr/lib',guest/'usr/lib/systemd') if (d/lib).exists())
            add(key,file)
            pending.append(files[key])

def make(mode,slot='A'):
    if mode not in ('ufs','installed','live','vm') or slot not in ('A','B'):
        raise ValueError(mode)
    busy=p/'work/build2/guest/initrd/bin/busybox'
    if sha(busy)!='09f52d938190b3b101505c4011ee1a611c5a61ea745008aa6b37bc8f3cdc0345':
        raise ValueError('busybox')
    files={'bin/busybox':busy.read_bytes()}
    if mode=='installed':
        unlock(files)
    if mode=='ufs':
        files['bin/nura-gpt']=(out/'storage/nura-gpt-arm64').read_bytes()
    load=[]
    pins=json.loads((out/"native/modules.json").read_text())
    if mode!='vm':
        names=['exynos_mailbox']
        if mode in ('installed','live'):
            names+=['gsa_aoc','panel_samsung_s6e3fc3','gs101_drm']
        for name in names:
            res=run('modprobe','-C','/dev/null','-d',b/'stage/usr','-S',rel,'--show-depends',name)
            for line in res.decode().splitlines():
                op,path=line.split()
                file=Path(path)
                if op!='insmod' or not file.is_relative_to(b/'stage/usr') or file.suffix!='.zst':
                    raise ValueError(line)
                name_in_tree=str(file.relative_to(b/'stage/usr/lib/modules'/rel))
                if sha(file)!=pins.get(name_in_tree):
                    raise ValueError('unverified early module '+name_in_tree)
                key='modules/'+file.stem
                if key not in files:
                    files[key]=run('zstd','-qdc',file)
                    load.append('insmod /'+key+' || stop '+name)
    values=dict(MODE=mode,SLOT=slot,LOW=slot.lower(),RELEASE=rel,LOAD='\n'.join(load) or ':')
    for token,file in [('ROOT',out/'userspace/rootfs.sqfs'),('MOD',out/'native/modules.sqfs')]:
        values[token]=sha(file) if mode!='ufs' else 'none'
        values[token+'SIZE']=str(file.stat().st_size) if mode!='ufs' else '0'
    if int(values['ROOTSIZE'])%4096:
        raise ValueError('squashfs alignment')
    values['BLOCKS']=str(int(values['ROOTSIZE'])//4096)
    script=(here/'init').read_text()
    for key,val in values.items():
        script=script.replace('@'+key+'@',val)
    if re.search('@[A-Z]+@',script):
        raise ValueError('unexpanded token')
    files['init']=script.encode()
    run('sh','-n',data=files['init'])
    return files['init'],run('lz4','-ql9c',data=archive(files))
