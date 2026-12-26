"""NI-03.7 host experiment. No destination parameter, hardware transport or block access."""
import fcntl, hashlib, json, os, shutil, stat, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parents[2]
P = R.parents[1]
LAB = R/'src/oriole-safe-a2/lab/interactive'
OLD = P/'work/ni036'
ROOTS = {
    'A': (OLD/'repack.A8F7x4Cm/oriole-interactive-03.6/nura.sqfs',
          '6c975beac838d25d6f524ef355367bcc1fcb52d36059d4fc7239930f9b13907d'),
    'B': (P/'outputs/oriole-interactive-03.6/nura.sqfs',
          '501bd287984fa9a6582d168817c9c6a5ad485db048edd5b13e4db950b37a8b02')}
# Explicit compatibility list, not an assumption about arbitrary OverlayFS upgrades.
ABI = {digest: 'ni036-apk3-fixture-1' for _, digest in ROOTS.values()}

def regular(p):
    if not stat.S_ISREG(p.lstat().st_mode) or p.resolve()!=p.absolute():
        raise ValueError('regular file without links required')
    return p

def sha(p):
    with regular(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def syncdir(d):
    fd=os.open(d, os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)

def put(d, name, obj):
    with tempfile.NamedTemporaryFile(dir=d, delete=False) as f:
        f.write(json.dumps(obj,sort_keys=True).encode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,d/name)
    syncdir(d)

def load(p):
    return json.loads(regular(p).read_text())

def clone(src,dest,digest):
    if dest.exists() or dest.is_symlink() or dest.parent.resolve()!=dest.parent:
        raise ValueError('new private destination required')
    # No caller-supplied output paths. Never open an existing disk for writes.
    with regular(src).open('rb') as a, dest.open('xb') as b:
        shutil.copyfileobj(a,b,1<<20)
        b.flush()
        os.fsync(b.fileno())
    if sha(dest)!=digest: raise ValueError('copy mismatch')

def check(g):
    if g.is_symlink() or not g.is_dir(): raise ValueError('bad generation')
    meta=load(g/'seal.json')
    if g.name in ROOTS and meta['slot']!=g.name:
        raise ValueError('slot mismatch')
    if meta['root']!=ROOTS[meta['slot']][1] or ABI[meta['root']]!=meta['abi']:
        raise ValueError('unknown base')
    for key,file in [('root','root.sqfs'),('upper','vm/disk.img'),('proof','vm/full-result.json'),('credential','vm/credential.private')]:
        if sha(g/file)!=meta[key]: raise ValueError('bad '+key)
    proof=load(g/'vm/full-result.json')
    if proof['passed'] is not True or proof['physical_gs101'] is not False or proof['root_sha256']!=meta['root']:
        raise ValueError('bad boot evidence')
    return meta

def boot(g, old):
    # Reuse the actual Phosh fixture with additional guest assertions, in private files only.
    fixture=HERE.parent/'permanent-installation'
    tools=g/'scripts'
    tools.mkdir()
    shutil.copyfile(fixture/'download-provenance.json',g/'download-provenance.json')
    for f in ['full-persistent-init.c','run-full-persistent.py','full-desktop-fixture.sh']:
        shutil.copyfile(fixture/'scripts'/f,tools/f)
    subprocess.run([sys.executable,'-B',HERE/'instrument.py',tools],check=True)
    args=[sys.executable,'-Bu',tools/'run-full-persistent.py','--workspace',g/'vm',
          '--squashfs',g/'root.sqfs','--expected-sha256',sha(g/'root.sqfs'),
          '--interactive-source',LAB,'--kernel',P/'work/ni03/virtual/arch/arm64/boot/Image',
          '--hostdb',P/'work/build2/hostdb','--qemu-modules',P/'work/ni03/qmods/usr/lib/qemu',
          '--cc','/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang',
          '--tree-apk',OLD/'persistent/downloads/tree-2.3.2-r0.apk']
    if old: args+=['--reuse-passed-workspace',old/'vm','--capture-network']
    subprocess.run(args,check=True,timeout=1050)
    proof=load(g/'vm/full-result.json')
    if proof['passed'] is not True or proof['root_sha256']!=sha(g/'root.sqfs'):raise ValueError('bad proof')
    for b in proof['boots']:
        if 'NI037_SETTINGS_OK' not in (g/f"vm/boot{b['stage']}.private.log").read_text(errors='replace'):
            raise ValueError('missing application check')

def current(d):
    pointer=load(d/'active.json')
    if pointer['name'] not in ('A','B'):raise ValueError('bad slot')
    g=d/pointer['name']
    if sha(g/'seal.json')!=pointer['seal']:raise ValueError('bad seal')
    check(g)
    return g

def activate(d,g):
    check(g)
    put(d,'active.json',dict(name=g.name,seal=sha(g/'seal.json')))

def install(d,slot):
    src,digest=ROOTS[slot]
    old=current(d) if (d/'active.json').exists() else None
    if old and check(old)['abi']!=ABI[digest]:raise ValueError('migration required')
    if (d/slot).exists():raise ValueError('slot occupied')
    stage=Path(tempfile.mkdtemp(dir=d,prefix='.pending-'))
    clone(src,stage/'root.sqfs',digest)
    boot(stage,old)
    if old:check(old)
    if sha(stage/'root.sqfs')!=digest:raise ValueError('changed lower')
    meta=dict(slot=slot,root=digest,abi=ABI[digest])
    for key,file in [('upper','disk.img'),('proof','full-result.json'),('credential','credential.private')]:
        f=stage/'vm'/file
        meta[key]=sha(f)
        with f.open('rb') as h:os.fsync(h.fileno())
    syncdir(stage/'vm')
    put(stage,'seal.json',meta)
    check(stage)
    stage.rename(d/slot)
    syncdir(d)
    activate(d,d/slot)

def backup(g,d):
    meta=check(g)
    clone(g/'vm/disk.img',d,meta['upper'])
    syncdir(d.parent)
    return meta['upper']

def restore(g,source):
    # Restore only a byte-identical upper paired with the intact base and seal.
    meta=load(g/'seal.json')
    if sha(source)!=meta['upper'] or sha(g/'root.sqfs')!=ROOTS[g.name][1]:
        raise ValueError('incompatible backup')
    temp=Path(tempfile.mkdtemp(dir=g/'vm',prefix='.restore-'))
    clone(source,temp/'disk.img',meta['upper'])
    live=regular(g/'vm/disk.img')
    os.link(live,temp/'old.img',follow_symlinks=False)
    syncdir(temp)
    os.replace(temp/'disk.img',live)
    syncdir(live.parent)
    check(g)

def run():
    if len(sys.argv)!=1 or R.name!='ni037' or R.parent.name!='work' or P.name!='LinuxPhone':
        raise SystemExit('fixed private FILE workspace only')
    os.umask(0o077)
    d=R/'simulation'
    d.mkdir(mode=0o700,exist_ok=True)
    if d.resolve()!=d or d.stat().st_uid!=os.getuid() or d.stat().st_mode&0o077:raise ValueError('private workspace required')
    fd=os.open(d/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(fd,'r+') as lock:
        if not stat.S_ISREG(os.fstat(fd).st_mode):raise ValueError('invalid lock')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (d/'active.json').exists():
            active=current(d)
            if (d/'B').exists():
                print('verified existing selection',active.name)
                return
        for slot in ROOTS:
            if not (d/slot).exists():install(d,slot)
            else:check(d/slot)
            if slot=='A' and not (d/'active.json').exists():activate(d,d/'A')
        if current(d).name!='B':activate(d,d/'B')
        print('verified',current(d).name)

if __name__=='__main__':run()
