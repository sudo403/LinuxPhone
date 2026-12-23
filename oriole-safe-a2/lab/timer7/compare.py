"""Read-only comparison. Run from project root with PYTHONPATH=. No guest execution."""
import hashlib, struct, subprocess, sys
from pathlib import Path
from safe.first_probe import files

def check(x):
    if not x:
        raise ValueError('unexpected layout or difference')

def diff(a,b):
    check(len(a)==len(b))
    return [i for i,(x,y) in enumerate(zip(a,b)) if x!=y]

def load(p,t):
    check(files(p,timer=t)==67108864)
    elf=(p/'init').read_bytes()
    ram=(p/'generic.cpio.lz4').read_bytes()
    raw=subprocess.check_output(['lz4','-qdc'],input=ram)
    check(subprocess.check_output(['cpio','--quiet','-i','--to-stdout','init'],input=raw)==elf)
    check(len(elf)==5312 and struct.unpack_from('<I',elf,2200)[0]==0x91000108+(t<<10))
    boot=(p/'boot.img').read_bytes()
    check(struct.unpack_from('<II',boot,8)==(13861099,3561))
    check(boot[13869056:13872617]==ram and boot[-64:-60]==b'AVBf')
    meta=boot[13873152:13875264]
    check(meta[:4]==b'AVB0' and struct.unpack_from('>6Q',meta,32)==(0,32,32,512,200,1032))
    check(struct.unpack_from('>2Q',meta,96)==(0,200))
    check(meta[964:968]==b'boot' and hashlib.sha256(meta[968:1000]+boot[:13873152]).digest()==meta[1000:1032])
    check(hashlib.sha256(meta[:256]+meta[832:]).digest()==meta[256:288])
    for name,buf in zip(('init','raw','lz4','boot'),(elf,raw,ram,boot)):
        print(t,name,len(buf),hashlib.sha256(buf).hexdigest())
    print('ELF +2200',elf[2200:2204].hex(),'add x8, x8, #',t)
    return elf,raw,ram,boot,meta

v,d=map(Path,sys.argv[1:])
for f in ('Image.lz4','kernel.config','gs101-oriole.dtb','bootconfig','vendor.cpio.lz4','test-public.pem','test.avbpubkey'):
    check((v/f).read_bytes()==(d/f).read_bytes())
a,b,c,e,m=load(v,7)
for t in (27,43):
    p=d/f'{t}s'
    for f in ('vendor_boot.img','ram-overlays.img'):
        check((p/f).read_bytes()==(v/f).read_bytes())
    aa,bb,cc,ee,mm=load(p,t)
    check(diff(a,aa)==[2201] and diff(b,bb)==[b.index(a)+2201])
    print('7 vs',t,'zero-based ELF',diff(a,aa),'newc',diff(b,bb),'LZ4',diff(c,cc))
    check(e[:13869056]==ee[:13869056] and e[13872617:13873152]==ee[13872617:13873152] and e[13875264:]==ee[13875264:])
    changes=set(diff(m,mm))
    for label,i,j in [('auth',256,288),('signature',288,800),('salt',968,1000),('digest',1000,1032)]:
        region=set(range(i,j))
        print(label,'boot offset',13873152+i,'size',j-i,'changed',len(changes&region))
        changes-=region
    check(not changes)
print('PASS. Header, kernel, padding, key, footer, all other bytes identical.')
