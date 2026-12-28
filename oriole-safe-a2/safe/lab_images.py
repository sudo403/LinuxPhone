"""Package only offline development images. Never accepts block device targets."""
import os, sys, subprocess, re, gzip, json, struct, tempfile
from pathlib import Path
from .ramdisk import verify
from .installer import require, digest
from .lab_dt import fdt, unpack
from .prepare import audit_config, REC, ROOT

LAB=ROOT/'lab'
REL='7.3.10-gs101-a2-development'
DM='3e6231f019a6a5c64a688d14070e9aeecde11780e61fe83013f5c5f6f6466df1'
NEED={'ram':['usb_f_acm'],'external':['uas','dm_verity','overlay']}

def cpio(files,*,graphics=False):
    buf=bytearray()
    def pad(n):
        buf.extend(bytes(-len(buf)%n))
    entries=[(s,0o40755,b'',0,0) for s in ('dev','bin','sys','proc','run','modules','tmp')]
    entries.append(('dev/console',0o20600,b'',5,1))
    if graphics:
        entries.extend((s,0o40755,b'',0,0) for s in ('lib','usr','usr/lib','usr/lib/gbm'))
    if graphics and 'lib/modules/bcmdhd4389.ko' in files:
        entries.extend((s,0o40755,b'',0,0) for s in ('lib/firmware','lib/firmware/brcm','lib/modules'))
    for name,data in files.items():
        require((re.fullmatch(r'[A-Za-z0-9_./-]+',name) or (graphics and name in ('usr/lib/libstdc++.so.6','lib/firmware/brcm/BCM4389C1.google,gs101-oriole.hcd'))) and '..' not in name and not name.startswith('/'),'path')
        mode=0o100755 if name.startswith('bin/') or name in ('init','external') or (graphics and name=='lib/ld-musl-aarch64.so.1') else 0o100444
        entries.append((name,mode,data,0,0))
    entries.append(('TRAILER!!!',0,b'',0,0))
    for i,(name,mode,data,major,minor) in enumerate(entries,1):
        attrs=(i,mode,0,0,1,0,len(data),0,0,major,minor,len(name)+1,0)
        buf.extend(('070701'+''.join(f'{v:08x}' for v in attrs)+name+'\0').encode())
        pad(4)
        buf.extend(data)
        pad(4)
    pad(512)
    raw=bytes(buf)
    listing=subprocess.check_output(['cpio','-it','--quiet'],input=raw).decode().splitlines()
    require(listing==[x[0] for x in entries[:-1]],'cpio contents')
    return gzip.compress(raw,compresslevel=9,mtime=0)

def external(log):
    def field(name):
        matches=re.findall('^'+name+r':\s*([0-9a-f]{64})$',log,re.M)
        require(len(matches)==1,name)
        return matches[0]
    s=(LAB/'external').read_text()
    for k,v in dict(SECTORS='5284168',DATASECT='5242880',BLOCKS='655360',
                    HASH=field('Root hash'),SALT=field('Salt')).items():
        require('@'+k+'@' in s,'token')
        s=s.replace('@'+k+'@',v)
    require('@' not in s,'unexpanded')
    return s.encode()

def check_boot(data,kern):
    require(data.startswith(b'ANDROID!') and len(data)<=64<<20,'boot magic/size')
    require(struct.unpack_from('<9I',data,8)==(len(kern),0,0,1584,0,0,0,0,4),'v4')
    require(data[44:4096]==bytes(4096-44),'generic header')
    require(data[4096:]==kern+bytes(-len(kern)%4096),'kernel')
    require(kern[:4]==bytes.fromhex('02214c18'),'legacy LZ4')

def check_vendor(data,ram,dtb,bc,cmd):
    require(data.startswith(b'VNDRBOOT') and len(data)<=64<<20,'vendor size/magic')
    require(struct.unpack_from('<5I',data,8)==(4,2048,0x10008000,0x11000000,len(ram)),'vendor version')
    require(data[28:2076].rstrip(b'\0')==cmd.encode(),'cmdline')
    require(struct.unpack_from('<I16sIIQ4I',data,2076)==
            (0x10000100,bytes(16),2128,len(dtb),0x11f00000,108,1,108,len(bc)),'vendor offsets')
    off=4096
    require(data[2128:off]==bytes(off-2128),'pad')
    table=struct.pack('<3I',len(ram),0,1)+bytes(96)
    for blob in [ram,dtb,table,bc]:
        block=blob+bytes(-len(blob)%2048)
        require(data[off:off+len(block)]==block,'vendor section')
        off+=len(block)
    require(len(data)==off,'trailing data')
    fdt(dtb)

def run(k,b,o,inputs,usb):
    require(o.is_dir() and not o.is_symlink(),'output')
    require((k/'include/config/kernel.release').read_text().strip()==REL,'release')
    audit_config((k/'.config').read_text(),json.loads((ROOT/'profiles/development.json').read_text())['config'])
    cert=(k/'certs/signing_key.x509').read_bytes()
    require(cert in (k/'vmlinux').read_bytes(),'key')
    dt=o/'gs101-oriole.dtb'
    require(dt.read_bytes()==(k/'arch/arm64/boot/dts/exynos/google'/dt.name).read_bytes(),'DTB')
    unpack((o/'offline-only/lab-dtbo.img').read_bytes())
    image=o/'Image.lz4'
    require(subprocess.check_output(['lz4','-dc',image])==(k/'arch/arm64/boot/Image').read_bytes(),'Image')
    require((b/'raw.bytes').read_text().strip()=='2705494016','USB image size')
    import hashlib
    require(usb.is_file() and usb.stat().st_size==2705494016,'raw USB file')
    expected=(b/'raw.sha256').read_text().splitlines()[-1].split()[0]
    with usb.open('rb') as stream:
        require(hashlib.file_digest(stream,'sha256').hexdigest()==expected,'USB build pin')
    with subprocess.Popen(['zstd','-dc',o/'nura-phosh-usb.img.zst'],stdout=subprocess.PIPE) as stream:
        require(hashlib.file_digest(stream.stdout,'sha256').hexdigest()==expected and stream.wait()==0,'zstd')
    script=external((b/'verity.log').read_text())
    root_hash,salt=re.search(rb'sha256 ([a-f0-9]{64}) ([a-f0-9]{64})',script).groups()
    subprocess.run(['veritysetup','verify','--no-superblock','--hash=sha256','--salt='+salt.decode(),
        '--data-block-size=4096','--hash-block-size=4096','--data-blocks=655360','--hash-offset=2684354560',
        usb,usb,root_hash.decode()],check=True)
    dm=(b/'dmsetup.static').read_bytes()
    require(digest(dm)==DM,'dmsetup')
    busy=verify(inputs)
    hashes={path:h for h,path in (s.split() for s in (b/'modules.sha256').read_text().splitlines())}
    require(len(hashes)==788,'modules')
    cmd=' '.join(s for s in (REC/'device-google-oriole/kernel-cmdline.conf').read_text().splitlines() if s and not s.startswith('#'))
    require(cmd=='cma=128M pcie_aspm=off samsung_iommu.durchlass=0','cmdline policy')
    cmd+=' rdinit=/init panic=0 module.sig_enforce=1 bootconfig'
    for mode,wanted in NEED.items():
        out=o/mode
        require(out.is_dir() and not out.is_symlink(),'mode output')
        files={'init':(LAB/'ram-init').read_bytes(),'mode':mode.encode()+b'\n',
               'release':REL.encode()+b'\n','bin/busybox':busy}
        if mode=='external':
            files['external']=script
            files['bin/dmsetup']=dm
        mods=[]
        for name in wanted:
            root=k/'modules-root'
            for line in subprocess.check_output(['modprobe','-C','/dev/null','-d',root,'-S',REL,'--show-depends',name],text=True).splitlines():
                op,path=line.split()
                require(op=='insmod','modprobe command')
                p=Path(path)
                rel=str(p.resolve().relative_to(root.resolve()/'lib/modules'/REL))
                require(hashes.get(rel)==digest(p.read_bytes()),'module digest')
                if p.stem not in mods:
                    files['modules/'+p.stem]=subprocess.check_output(['zstd','-qdc',p])
                    mods.append(p.stem)
        files['load']=(''.join(m+'\n' for m in mods)).encode()
        ram=cpio(files)
        bc=f'oriole.mode = "{mode}"\noriole.release = "{REL}"\n'.encode()
        with tempfile.TemporaryDirectory() as tmp:
            t=Path(tmp)
            (t/'initramfs.cpio.gz').write_bytes(ram)
            (t/'bootconfig').write_bytes(bc)
            subprocess.run(['mkbootimg','--header_version','4','--pagesize','2048','--base','0x10000000',
                '--kernel_offset','0x8000','--ramdisk_offset','0x1000000','--dtb_offset','0x1f00000',
                '--tags_offset','0x100','--kernel',image,'--dtb',dt,'--vendor_cmdline',cmd,
                '--vendor_ramdisk',t/'initramfs.cpio.gz','--vendor_bootconfig',t/'bootconfig',
                '--output',t/'boot.img','--vendor_boot',t/'vendor_boot.img'],check=True)
            check_boot((t/'boot.img').read_bytes(),image.read_bytes())
            check_vendor((t/'vendor_boot.img').read_bytes(),ram,dt.read_bytes(),bc,cmd)
            for filename in ['boot.img','vendor_boot.img','initramfs.cpio.gz','bootconfig']:
                dest=(o if filename=='boot.img' else out)/filename
                buf=(t/filename).read_bytes()
                if dest.exists():
                    require(dest.is_file() and not dest.is_symlink() and dest.read_bytes()==buf,'different file '+str(dest))
                else:
                    with dest.open('xb') as f:
                        f.write(buf)
            print(mode,'round trip OK',mods,len(ram))
if __name__=='__main__':
    os.umask(0o077)
    run(*[Path(x).resolve() for x in sys.argv[1:]])
