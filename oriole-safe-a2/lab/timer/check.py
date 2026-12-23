"""Local cross-check against original A2, previous AVB boot and the opposite timer."""
import os,subprocess as sp,struct
from pathlib import Path
from safe.first_probe import files, Stop
from safe.installer import digest, require
from safe.build_kernel import NDK
from lab.avb.pack import pins,pub
X,T,B,K,W,D,F,S=[Path(os.environ[k]) for k in ('X','T','B','K','W','D','F','S')]
require(files(T,avb_probe=True)==67108864,'AVB reference')
for n,sha in pins.items():require(digest((S/(n+'.img')).read_bytes())==sha,n)
root=(B/'a2-root.avbpubkey').read_bytes()
require(pub((S/'vbmeta.img').read_bytes())==root,'factory root')
raw=(W/'bl.bin').read_bytes()
require(digest(raw)=='d2394ebac2dc4bb53f949403087a4c29aa2065973e9de44336864d665b769895','factory FBPK')
extra=[]
for i,name in enumerate('bl1 pbl bl2 abl bl31 tzsw gsa ldfw'.split()):
    off=112+104*(5+i)
    require(raw[off+4:off+68].split(b'\0')[0].decode()==name,'FBPK entry')
    start,size=struct.unpack_from('<QQ',raw,off+80)
    part=X/name
    part.write_bytes(raw[start:start+size])
    extra.append(part)
src=B/'avb/libavb'
sp.run(['gcc','-std=gnu11','-DAVB_COMPILATION','-DAVB_ENABLE_DEBUG','-I',src.parent,'-I',src,'-I',src/'crypto','-O2',
        *sorted(src.glob('*.c')),*sorted((src/'crypto').glob('*.c')),F/'lab/avb/model.c','-o',X/'model'],check=True)
for name in ('Image.lz4','gs101-oriole.dtb','kernel.config','bootconfig','vendor.cpio.lz4','test.avbpubkey','test-public.pem'):
    data=(D/name).read_bytes()
    require(data==(T/name).read_bytes(),name)
    print('unchanged',name,digest(data))
for obj in ('max77759_fg_model','max1720x_battery'):
    p=K/f'drivers/power/supply/{obj}.o'
    refs=sp.check_output([NDK/'bin/llvm-nm','-u',p])
    require(b'nvmem_device_write' not in refs and b'nvmem_cell_write' not in refs,'battery storage write')
    print(obj,'no nvmem write reference')
seven=os.environ.get('ONLY_TIMER7')=='1'
for t in ((7,) if seven else (27,43)):
    kit=D if seven else D/f'{t}s'
    require(files(kit,timer=t)==67108864,'timer manifest')
    for options in ({},{'avb_probe':True},{'second':True},*({'timer':n} for n in (7,27,43) if n!=t)):
        try:files(kit,**options)
        except Stop:continue
        raise RuntimeError('wrong kit accepted')
    old=(T/'boot.img').read_bytes()
    data=(kit/'boot.img').read_bytes()
    require(data[:12]==old[:12] and data[16:13869056]==old[16:13869056],'kernel or header')
    for k in ('vendor_boot.img','ram-overlays.img'):
        require((kit/k).read_bytes()==(T/k).read_bytes(),k)
    sp.run(['avbtool','verify_image','--image',kit/'boot.img','--key',D/'test-public.pem'],check=True)
    report=''
    for mode,policy,expected in [('-','unlocked','ERROR_PUBLIC_KEY_REJECTED data=yes'),
                                  ('bx','unlocked','ERROR_PUBLIC_KEY_REJECTED data=yes'),
                                  ('-','strict','ERROR_PUBLIC_KEY_REJECTED data=no')]:
        line=sp.check_output([X/'model',B/'a2-root.avbpubkey',S/'vbmeta.img',S/'vbmeta_system.img',S/'vbmeta_vendor.img',
                  kit/'boot.img',kit/'vendor_boot.img',kit/'ram-overlays.img','physical',mode,policy,*extra],
                  text=True,stderr=sp.STDOUT)
        require('RESULT '+expected in line and 'trusted A2 root 1' in line,mode)
        if mode=='bx':require('payload boot 67108864' in line and 'Hash of data does not match' not in line,'payload')
        report+='=== '+mode+' '+policy+' ===\n'+line+'\n'
        print(t,mode,policy,expected)
    (D/f'checks/{t}s-libavb.log').write_text(report)
