"""Replay the A2 AVB chain and pinned preflight locally. No adb/fastboot access."""
import hashlib,json,os,struct,subprocess as sp,sys,tempfile
from pathlib import Path
from safe.first_probe import files,Stop
from safe.installer import digest,require
X,T,B,K,W,V,F,P=[Path(os.environ[k]) for k in ('X','T','B','K','W','V','F','P')]
S=P/'work/ram-review'
os.environ.update(OLD=str(P/'outputs/oriole-no-ufs'),S=str(S))
from lab.avb.pack import pins,pub
require(files(V,interactive=True)==67108864,'display manifest')
for opts in ({},{'display_usb':True},{'display_fix':True},{'interactive':True,'display_fix':True},{'display_fix':True,'display_usb':True},{'timer':7},{'second':True},{'avb_probe':True},{'display_usb':True,'timer':7}):
    try:files(V,**opts)
    except Stop:continue
    raise RuntimeError('wrong kit accepted')
for name,sha in pins.items():require(digest((S/(name+'.img')).read_bytes())==sha,name)
root=(B/'a2-root.avbpubkey').read_bytes()
require(pub((S/'vbmeta.img').read_bytes())==root,'factory root')
raw=(W/'bl.bin').read_bytes()
require(digest(raw)=='d2394ebac2dc4bb53f949403087a4c29aa2065973e9de44336864d665b769895','factory FBPK')
with tempfile.TemporaryDirectory(dir=X) as td:
    d=Path(td)
    extra=[]
    for i,name in enumerate('bl1 pbl bl2 abl bl31 tzsw gsa ldfw'.split()):
        off=112+104*(5+i)
        require(raw[off+4:off+68].split(b'\0')[0].decode()==name,'FBPK entry')
        start,size=struct.unpack_from('<QQ',raw,off+80)
        part=d/name
        part.write_bytes(raw[start:start+size])
        extra.append(part)
    src=B/'avb/libavb'
    sp.run(['gcc','-std=gnu11','-DAVB_COMPILATION','-DAVB_ENABLE_DEBUG','-I',src.parent,'-I',src,'-I',src/'crypto','-O2',
        *sorted(src.glob('*.c')),*sorted((src/'crypto').glob('*.c')),F/'lab/avb/model.c','-o',d/'model'],check=True)
    report=''
    for mode,policy,expected in [('-','unlocked','ERROR_PUBLIC_KEY_REJECTED data=yes'),
                                 ('bx','unlocked','ERROR_PUBLIC_KEY_REJECTED data=yes'),
                                 ('-','strict','ERROR_PUBLIC_KEY_REJECTED data=no')]:
        line=sp.check_output([d/'model',B/'a2-root.avbpubkey',S/'vbmeta.img',S/'vbmeta_system.img',S/'vbmeta_vendor.img',
            V/'boot.img',V/'vendor_boot.img',V/'ram-overlays.img','physical',mode,policy,*extra],
            text=True,stderr=sp.STDOUT)
        require('RESULT '+expected in line and 'trusted A2 root 1' in line,mode)
        if mode=='bx':require('payload boot 67108864' in line and 'Hash of data does not match' not in line,'payload')
        report+='=== '+mode+' '+policy+' ===\n'+line+'\n'
        print(mode,policy,expected)
    (V/'checks/libavb.log').write_text(report)
    for f in ('stock','android','baseline','before','now','return'):
        data=json.loads((P/'logs/timer7.PDACbdrS'/(('now' if f=='return' else f)+'.json')).read_text())
        data['id']=hashlib.sha256(b'SIMULATED').hexdigest()
        (d/(f+'.json')).write_text(json.dumps(data))
    def run(expected,*args):
        q=sp.run([sys.executable,'-m','safe.first_probe','check','SIMULATED',V,d,'--backup-verified',
                  '--recovery-verified','--usb-qualified',*args],capture_output=True,text=True)
        print(args, q.returncode,(q.stdout+q.stderr).splitlines()[-1])
        require(q.returncode==expected,'preflight fixture')
    print('Offline replay: simulated identity and return equal to before')
    run(0,'--interactive')
    run(0,'--interactive','--returning')
    run(2,'--timer','7')
    for f in ('stock','android'):
        x=d/(f+'.json')
        x.write_text(json.dumps(dict(json.loads(x.read_text()),dtbo_idx='1')))
    run(2,'--interactive')
    # Corrupt only a temporary copy. Refuse both key check and manifest.
    target=d/'boot.img'
    image=bytearray((V/'boot.img').read_bytes())
    image[8192]^=1
    target.write_bytes(image)
    q=sp.run(['avbtool','verify_image','--image',target,'--key',V/'test-public.pem'],capture_output=True)
    require(q.returncode!=0 and b'digest' in (q.stdout+q.stderr).lower(),'negative AVB')
    print('PASS damaged kernel rejected by avbtool')
