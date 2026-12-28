"""Self-contained ARM64 VM test. Creates only fresh ordinary workspace files."""
import argparse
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
BASE='b104c37c63e6198a6488bb1b1ed914ee06bde40a992d0c8d0121a0518cd832a2'
PACKAGES={'APKINDEX.tar.gz':'b8700b3b2d330bb47790b160be90511767c4b4c0b5f5dcde4b7c6025e1b822b0',
          'tree-2.3.2-r0.apk':'3164024cebb52ce0ffcf182299d66658ba364147830b172186e80159c0593429',
          'musl-1.2.6-r7.apk':'7fc44f067557ca23e9cc70cb871a14c0fb27ae8b49f39c1bc68ced109b224b5f'}
PLAN=('first','cut-part','cut-staged','cut-first-1:A:B:1','restore','request','cut-first-2:A:B:0',
      'restore','request','failed-smoke','corrupt-budget','restore','request','failed-smoke',
      'lost-spent','restore','bad-image','rollback','bad-upper','rollback','full','request',
      'cut-first-3:B:-:0','restore','request','commit','confirmed')


def sha(path):
    if not path.is_file() or path.is_symlink():raise ValueError('regular files only')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def require(condition,reason):
    if not condition:raise ValueError(reason)


def run(*args):
    sp.run(args,check=True,timeout=60)


def provision(p,tmp):
    kernel=p/'work/ni03/virtual/arch/arm64/boot/Image'
    image=p/'work/ni050/nura.sqfs'
    require(sha(kernel)==KERNEL and sha(image)==BASE,'unrecognized reference')
    sysup=tmp/'transfer'
    for d in ('definitions','source','installed'):(sysup/d).mkdir(parents=True)
    shutil.copy(HERE/'nura.transfer',sysup/'definitions')
    seed=tmp/'seed'
    for d in ('A/upper','A/work','repo/aarch64'):(seed/d).mkdir(parents=True)
    (seed/'nura050-virtual-only').touch()
    for name,digest in PACKAGES.items():
        src=p/'work/ni036/persistent/downloads'/name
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
    for d in ('repo','dev','var','tmp','run'):(mini/d).mkdir()
    images={}
    for slot,version,directory in [('A',1,'installed'),('B',2,'source')]:
        (mini/'etc/nura-base').write_text(slot+'\n')
        target=sysup/directory/f'nura_{version}.sqfs'
        run(*loader,tools/'usr/bin/mksquashfs',mini,target,'-noappend','-all-root','-no-progress',
            '-processors','2','-mkfs-time','1700000000','-all-time','1700000000','-comp','gzip')
        images[slot]=sha(target)
    run('/bin/bash',HERE/'transfer.sh',sysup)
    require(sha(sysup/'installed/nura_2.sqfs')==images['B'] and
            sha(sysup/'installed/nura_1.sqfs')==images['A'],'transfer mismatch')
    (seed/'installed').mkdir()
    shutil.copy(sysup/'installed/nura_1.sqfs',seed/'A/root.sqfs')
    shutil.copy(sysup/'installed/nura_2.sqfs',seed/'installed/nura_2.sqfs')
    cc='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang'
    run(cc,'-static','-O2','-Wall','-Werror','-s',HERE/'barrier.c','-o',tmp/'barrier')
    wall=sha(mini/'usr/share/backgrounds/nura/nura-1.png')
    catalogue=f"HASH_A={images['A']}\nHASH_B={images['B']}\nWALL={wall}\n".encode()
    bb=(mini/'usr/bin/busybox').read_bytes()
    files={'init':(HERE/'init').read_bytes(),'selector.sh':(HERE/'selector.sh').read_bytes(),
           'bin/busybox':bb,'bin/sh':bb,'bin/barrier':(tmp/'barrier').read_bytes(),
           'lib/ld-musl-aarch64.so.1':(mini/'usr/lib/ld-musl-aarch64.so.1').read_bytes(),
           'catalog':catalogue}
    (tmp/'initrd').write_bytes(cpio(files,graphics=True))
    with (tmp/'disk.img').open('xb') as f:f.truncate(64*1024**2)
    run('mkfs.ext4','-F','-q','-O','^metadata_csum_seed,^orphan_file','-d',seed,tmp/'disk.img')
    return dict(machine='virt',arch='aarch64',input=BASE,kernel=KERNEL,initramfs=sha(tmp/'initrd'),
                images=images,transfer='systemd-sysupdate regular-file',boots=[])


def boot(p,tmp,number,scenario,initrd):
    kernel=p/'work/ni03/virtual/arch/arm64/boot/Image'
    require(sha(kernel)==KERNEL and sha(tmp/'initrd')==initrd,'boot pair mismatch')
    path=tmp/'disk.img'
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1,'disk guard')
    serial=tmp/f'boot-{number}.private'
    serial.touch(mode=0o600,exist_ok=False)
    args=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
        '--ro-bind',p/'work/build2/hostdb','/','--ro-bind',p/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
        '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',kernel,'/tmp/Image',
        '--ro-bind',tmp/'initrd','/tmp/initrd','--bind',path,'/tmp/disk','--bind',serial,'/tmp/serial',
        '--setenv','PATH','/usr/bin:/bin','/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3',
        '-cpu','max','-accel','tcg,thread=single','-smp','1','-m','384','-nodefaults','-display','none',
        '-nic','none','-serial','file:/tmp/serial','-drive','if=none,id=vd,file=/tmp/disk,format=raw,cache=writeback',
        '-device','virtio-blk-pci,drive=vd,serial=nura050test','-kernel','/tmp/Image','-initrd','/tmp/initrd',
        '-append',f'console=ttyAMA0 rdinit=/init panic=-1 loglevel=4 nura_vm_only=1 scenario={scenario}']
    begin=time.monotonic()
    cut=scenario.startswith('cut-')
    expected='NI050 CUT '+scenario[4:] if cut else 'NI050 PASS '+scenario
    killed=False
    with sp.Popen(args) as proc:
        try:
            while proc.poll() is None:
                if time.monotonic()-begin>100:raise TimeoutError(scenario)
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
           for r in rows if r.startswith('NI050 ')]
    require(expected in flags and killed==cut and not any('FAIL' in r for r in flags)
            and (killed or not proc.returncode),f'{scenario} failed {flags}')
    return dict(scenario=scenario,signals=flags,seconds=round(time.monotonic()-begin,3),power_cut=killed)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('workspace',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    p=args.workspace.resolve()
    out=args.output.resolve()
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(dir=out,prefix='private-vm-'))
    print(tmp,flush=True)
    result=provision(p,tmp)
    for number,scenario in enumerate(PLAN,1):
        record=boot(p,tmp,number,scenario,result['initramfs'])
        print(number,record,flush=True)
        result['boots'].append(record)
        result['passed']=False
        if number==len(PLAN):
            run('e2fsck','-fn',tmp/'disk.img')
            result['e2fsck']='clean'
            result['passed']=True
        (tmp/'summary.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
