"""Self-contained ARM64 VM test. Creates only fresh ordinary workspace files."""
import argparse
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'oriole-safe-a2'))
from safe.lab_images import cpio

KERNEL='e2e31c4c9d4820a09a16b2fb52cf1ede1ce1ddcc05050f5f51d8bc9e51646c5e'
BASE='7337012f8b8be8b188f8786082e1e328013c8f9240caaf07694caa384ebe2f63'
CURRENT='3430e9d5353727f59b465443e47f880e1563b9e6057b302e89802104a1448718'
PACKAGES={'APKINDEX.tar.gz':'b8700b3b2d330bb47790b160be90511767c4b4c0b5f5dcde4b7c6025e1b822b0',
          'tree-2.3.2-r0.apk':'3164024cebb52ce0ffcf182299d66658ba364147830b172186e80159c0593429',
          'musl-1.2.6-r7.apk':'7fc44f067557ca23e9cc70cb871a14c0fb27ae8b49f39c1bc68ced109b224b5f'}
PLAN=('first','reject','cut-part','cut-staged','cut-first-1:A:B:1','restore','request','cut-first-2:A:B:0',
      'restore','request','failed-smoke','corrupt-budget','restore','request','failed-smoke',
      'lost-spent','restore','bad-image','rollback','bad-upper','rollback','full','request',
      'cut-first-3:B:-:0','restore','request','commit','confirmed','previous','confirmed-a')


FULL_PLAN=('first','reject','request','failed-smoke','rollback','request','commit','confirmed','previous','confirmed-a')


def sha(path):
    if not path.is_file() or path.is_symlink():raise ValueError('regular files only')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def require(condition,reason):
    if not condition:raise ValueError(reason)


def run(*args):
    sp.run(args,check=True,timeout=60)


def provision(p,tmp,baseline=False,full=False):
    kernel=p/'work/dependencies/vm/ni03/Image'
    image=p/'work'/('ni051' if baseline else 'ni052')/'nura.sqfs'
    source=BASE if baseline else CURRENT
    require(sha(kernel)==KERNEL and sha(image)==source,'unrecognized reference')
    sysup=tmp/'transfer'
    for d in ('definitions','source','installed'):(sysup/d).mkdir(parents=True)
    shutil.copy(HERE/'nura.transfer',sysup/'definitions')
    seed=tmp/'seed'
    for d in ('A/upper','A/work','repo/aarch64'):(seed/d).mkdir(parents=True)
    (seed/'nura051-virtual-only').touch()
    for name,digest in PACKAGES.items():
        src=p/'work/dependencies/apk'/name
        require(sha(src)==digest,'repository changed')
        shutil.copy(src,seed/'repo/aarch64'/name)

    tools=p/'work/live/hostdb'
    loader=[tools/'lib/ld-musl-x86_64.so.1','--library-path',f'{tools}/lib:{tools}/usr/lib']
    mini=tmp/'base'
    run(*loader,tools/'usr/bin/unsquashfs','-p','2','-no-progress','-d',mini,image,
        'usr/bin/busybox','usr/bin/apk','usr/lib/ld-musl-aarch64.so.1','usr/lib/libc.musl-aarch64.so.1',
        'usr/lib/libapk.so*','usr/lib/libz.so*','usr/lib/libssl.so*','usr/lib/libcrypto.so*',
        'etc/apk/keys','usr/share/backgrounds/nura')
    (mini/'etc/apk/repositories').touch()
    (mini/'lib').symlink_to('usr/lib')
    (mini/'bin').symlink_to('usr/bin')
    for d in ('repo','dev','var','tmp','run','home'):(mini/d).mkdir()
    images={}
    for slot,version,directory in [('A',1,'installed'),('B',2,'source')]:
        (mini/'etc/nura-base').write_text(slot+'\n')
        target=sysup/directory/f'nura_{version}.sqfs'
        if full:
            # Keep both release files immutable and unmodified, even in the transfer test.
            run('cp','--reflink=auto',p/'outputs/oriole-interactive-05.1/desktop/nura.sqfs' if slot=='A' else image,target)
            require(sha(target)==(BASE if slot=='A' else CURRENT),'unexpected generation')
        else:
            run(*loader,tools/'usr/bin/mksquashfs',mini,target,'-noappend','-all-root','-no-progress',
                '-processors','2','-mkfs-time','1700000000','-all-time','1700000000','-comp','gzip')
        images[slot]=sha(target)
    run('/bin/bash',HERE/'transfer.sh',sysup)
    require(sha(sysup/'installed/nura_2.sqfs')==images['B'] and
            sha(sysup/'installed/nura_1.sqfs')==images['A'],'transfer mismatch')
    (seed/'installed').mkdir()
    (sysup/'installed/nura_1.sqfs').rename(seed/'A/root.sqfs')
    (sysup/'installed/nura_2.sqfs').rename(seed/'installed/nura_2.sqfs')
    cc='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang'
    run(cc,'-static','-O2','-Wall','-Werror','-s',HERE/'barrier.c','-o',tmp/'barrier')
    # The signing key is ephemeral. Only a test public key enters initramfs.
    signer=Ed25519PrivateKey.generate()
    message=f"nura-virt-arm64:v2:schema2:{images['B']}".encode()
    (seed/'installed/nura_2.sig').write_bytes(signer.sign(message))
    s=p/'work/dependencies/mesa/sysroot'
    run('clang','--target=aarch64-alpine-linux-musl',f'--sysroot={s}',
        f'--gcc-install-dir={s}/usr/lib/gcc/aarch64-alpine-linux-musl/15.2.0',
        f'--ld-path={Path(cc).parent}/ld.lld','-idirafter','/usr/include','-O2','-fPIE','-pie',
        '-Wall','-Werror',HERE/'verify.c',mini/'usr/lib/libcrypto.so.3','-o',tmp/'verify')
    run('/bin/bash',HERE/'profile.sh',tmp)
    profile=(tmp/'home/.config/dconf/user').read_bytes()
    wall=sha(mini/'usr/share/backgrounds/nura/nura-1.png')
    catalogue=f"FULL={int(full)}\nHASH_A={images['A']}\nHASH_B={images['B']}\nWALL={wall}\nDCONF={hashlib.sha256(profile).hexdigest()}\n".encode()
    bb=(mini/'usr/bin/busybox').read_bytes()
    files={'init':(HERE/'init').read_bytes(),'selector.sh':(HERE/'selector.sh').read_bytes(),
           'bin/busybox':bb,'bin/sh':bb,'bin/barrier':(tmp/'barrier').read_bytes(),
           'lib/ld-musl-aarch64.so.1':(mini/'usr/lib/ld-musl-aarch64.so.1').read_bytes(),
           'trusted.pub':signer.public_key().public_bytes_raw(),'profile':profile,
           'lib/libcrypto.so.3':(mini/'usr/lib/libcrypto.so.3').read_bytes(),
           'lib/libc.musl-aarch64.so.1':(mini/'usr/lib/ld-musl-aarch64.so.1').read_bytes(),
           'bin/verify':(tmp/'verify').read_bytes(),'catalog':catalogue}
    (tmp/'initrd').write_bytes(cpio(files,graphics=True))
    with (tmp/'disk.img').open('xb') as f:f.truncate((3072 if full else 64)*1024**2)
    run('mkfs.ext4','-F','-q','-O','^metadata_csum_seed,^orphan_file','-d',seed,tmp/'disk.img')
    return dict(full=full,machine='virt',arch='aarch64',input=source,kernel=KERNEL,initramfs=sha(tmp/'initrd'),
                images=images,transfer='systemd-sysupdate regular-file',boots=[])


def boot(p,tmp,number,scenario,initrd):
    kernel=p/'work/dependencies/vm/ni03/Image'
    require(sha(kernel)==KERNEL and sha(tmp/'initrd')==initrd,'boot pair mismatch')
    path=tmp/'disk.img'
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1,'disk guard')
    serial=tmp/f'boot-{number}.private'
    serial.touch(mode=0o600,exist_ok=False)
    args=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
        '--ro-bind',p/'work/build2/hostdb','/','--ro-bind',p/'work/dependencies/qmods/usr/lib/qemu','/usr/lib/qemu',
        '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',kernel,'/tmp/Image',
        '--ro-bind',tmp/'initrd','/tmp/initrd','--bind',path,'/tmp/disk','--bind',serial,'/tmp/serial',
        '--setenv','PATH','/usr/bin:/bin','/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3',
        '-cpu','max','-accel','tcg,thread=single','-smp','1','-m','384','-nodefaults','-display','none',
        '-nic','none','-serial','file:/tmp/serial','-drive','if=none,id=vd,file=/tmp/disk,format=raw,cache=writeback',
        '-device','virtio-blk-pci,drive=vd,serial=nura051test','-kernel','/tmp/Image','-initrd','/tmp/initrd',
        '-append',f'console=ttyAMA0 rdinit=/init panic=-1 loglevel=4 nura_vm_only=1 scenario={scenario}']
    begin=time.monotonic()
    cut=scenario.startswith('cut-')
    expected='NI051 CUT '+scenario[4:] if cut else 'NI051 PASS '+scenario
    killed=False
    with sp.Popen(args) as proc:
        try:
            while proc.poll() is None:
                if time.monotonic()-begin>600:raise TimeoutError(scenario)
                if cut and expected in serial.read_text(errors='replace'):
                    proc.kill()
                    killed=True
                    break
                time.sleep(.1)
        finally:
            if proc.poll() is None:proc.kill()
            proc.wait(timeout=5)
    rows=serial.read_text(errors='replace').splitlines()
    # PL011 can concatenate the last userspace line and the kernel's
    # power-off printk. Strip only that exact suffix, never arbitrary text.
    flags=[re.sub(r'\[ *[0-9]+\.[0-9]+\] reboot: Power down$','',r)
           for r in rows if r.startswith('NI051 ')]
    require(expected in flags and killed==cut and not any('FAIL' in r for r in flags)
            and (killed or not proc.returncode),f'{scenario} failed {flags}')
    return dict(scenario=scenario,signals=flags,seconds=round(time.monotonic()-begin,3),power_cut=killed)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('workspace',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--baseline',action='store_true',help='test the pinned NI-05.1 input')
    parser.add_argument('--full',action='store_true',help='use both entire release images on a 3 GiB virtual disk')
    args=parser.parse_args()
    if args.full and args.baseline:parser.error('choose one mode')
    plan=FULL_PLAN if args.full else PLAN
    p=args.workspace.resolve()
    out=args.output.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(dir=out,prefix='private-vm-'))
    print(tmp,flush=True)
    result=provision(p,tmp,args.baseline,args.full)
    for number,scenario in enumerate(plan,1):
        record=boot(p,tmp,number,scenario,result['initramfs'])
        print(number,record,flush=True)
        result['boots'].append(record)
        result['passed']=False
        if number==len(plan):
            run('e2fsck','-fn',tmp/'disk.img')
            result['e2fsck']='clean'
            result['passed']=True
        (tmp/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
