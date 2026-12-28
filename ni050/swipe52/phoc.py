"""One synthetic touch test in a private ARM64 Phoc guest, no credential input."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
work = here.parents[2]
project = work.parents[1]
fixture = here.parents[1]/'research/permanent-installation/scripts'
interactive = here.parents[1]/'oriole-safe-a2/lab/interactive'
sys.path.insert(0,str(interactive.parents[1]))
from safe.lab_images import cpio
sys.path.insert(0,str(here))
import phoc_check

cc='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang'
image = work/'nura.sqfs'
kernel = project/'work/ni039/virtual/arch/arm64/boot/Image'
candidate = work/'bt52/swipe'


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('regular input required')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def edit(source, anchor, value):
    if source.count(anchor)!=1:
        raise ValueError('unexpected VM template')
    return source.replace(anchor,value)


def prepare(stage):
    if digest(kernel)!=(interactive/'ni039/vm.sha256').read_text().strip():
        raise ValueError('virtual kernel')
    record=json.loads((candidate/'summary.json').read_text())
    if digest(candidate/'phosh')!=record['shell']['test_sha256'] or digest(candidate/'libphosh-0.45.so.0')!=record['library']['test_sha256']:
        raise ValueError('unexpected candidate')
    init=(fixture/'full-persistent-init.c').read_text()
    init=edit(init,' for(int i=0;i<100&&access("/dev/vdb1",F_OK);i++)usleep(100000);','')
    init=edit(init,' CHECK03(handoff03("safe",VM_ONLY_PIN,""));',r'''
 unsigned int rnd;
 int random=open("/dev/urandom",O_RDONLY);CHECK03(random);
 if(read(random,&rnd,sizeof rnd)!=sizeof rnd)return -1;
 close(random);
 char temporary[7];snprintf(temporary,sizeof temporary,"%06u",100000U+rnd%900000U);
 CHECK03(handoff03("software",temporary,""));
 memset(temporary,0,sizeof temporary);
 CHECK03(put03(ROOT03 "/run/nura/trial39","virtual"));
 CHECK03(chmod(ROOT03 "/run/nura/trial39",0644));
 CHECK03(mount("tmpfs",ROOT03 "/var/cache","tmpfs",MS_NODEV|MS_NOSUID,"mode=0755,size=128m,noswap"));
 CHECK03(mount("tmpfs",ROOT03 "/var/log","tmpfs",MS_NODEV|MS_NOSUID,"mode=0755,size=32m,noswap"));
 CHECK03(mount("tmpfs",ROOT03 "/tmp","tmpfs",MS_NODEV|MS_NOSUID,"mode=1777,size=128m,noswap"));
 CHECK03(unlink(ROOT03 "/usr/libexec/phosh"));
 CHECK03(unlink(ROOT03 "/usr/lib/libphosh-0.45.so.0"));
 copy_file("/shell52",ROOT03 "/usr/libexec/phosh");
 copy_file("/library52",ROOT03 "/usr/lib/libphosh-0.45.so.0");
 CHECK03(chmod(ROOT03 "/usr/libexec/phosh",0755));
 CHECK03(chmod(ROOT03 "/usr/lib/libphosh-0.45.so.0",0755));''')
    init=edit(init,' copy_file("/tree.apk",ROOT03 "/run/nura-fixture-tree.apk");','')
    init=edit(init,'FULLPERSIST current NI036 SquashFS + FILE-ext4 upper + systemd','SWIPE52 SquashFS + tmpfs upper + systemd')
    init=edit(init,'TimeoutStartSec=300','TimeoutStartSec=670')
    (stage/'vm.c').write_text(init)
    sp.run([cc,'-static','-O2','-Wall','-Werror','-I',interactive,stage/'vm.c','-o',stage/'init'],check=True)
    guest=(here/'phoc-guest.sh').read_text()
    guest=guest.replace('@@SHELL@@',digest(candidate/'phosh')).replace('@@LIBRARY@@',digest(candidate/'libphosh-0.45.so.0'))
    sp.run(['bash','-n'],input=guest,text=True,check=True)
    (stage/'initrd').write_bytes(cpio({'init':(stage/'init').read_bytes(),'fixture.sh':guest.encode(),
            'shell52':(candidate/'phosh').read_bytes(),'library52':(candidate/'libphosh-0.45.so.0').read_bytes()}))


def main():
    os.umask(0o077)
    os.sched_setaffinity(0,{10,12})
    before=digest(image)
    if before!=phoc_check.expected:
        raise ValueError('unexpected release image')
    stage=Path(tempfile.mkdtemp(prefix='swp52.',dir='/tmp'))
    try:
        prepare(stage)
        command=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
            '--ro-bind',project/'work/build2/hostdb','/','--ro-bind',project/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
            '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',kernel,'/tmp/Image','--ro-bind',image,'/tmp/root.sqfs',
            '--bind',stage,'/tmp/q','--setenv','PATH','/usr/bin:/bin','/usr/bin/qemu-system-aarch64',
            '-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=multi','-smp','2','-m','2200','-nodefaults',
            '-no-reboot','-display','none','-nic','none','-serial','file:/tmp/q/serial.private',
            '-qmp','unix:/tmp/q/qmp.sock,server=on,wait=off','-device','virtio-gpu-pci,xres=720,yres=1600',
            '-device','virtio-multitouch-pci','-device','virtio-rng-pci',
            '-drive','file=/tmp/root.sqfs,if=virtio,format=raw,readonly=on','-kernel','/tmp/Image',
            '-initrd','/tmp/q/initrd','-append','console=ttyAMA0 rdinit=/init module.sig_enforce=1 systemd.log_level=info systemd.show_status=1 loglevel=6 nura_swipe52=1']
        run(stage,command,before)
    finally:
        shutil.rmtree(stage)


def run(stage,command,before):
    with sp.Popen(command) as proc:
        try:
            sp.run([sys.executable,'-IB',here/'phoc-touch.py',stage],timeout=700,check=True)
            if proc.wait(timeout=60)!=0:
                raise RuntimeError('QEMU stopped abnormally')
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
    if digest(image)!=before:
        raise ValueError('unexpected image change')
    log=(stage/'serial.private').read_text(errors='replace')
    if 'SWP52_END' not in log or 'Kernel panic' in log:
        raise ValueError('incomplete guest')
    phoc_check.save(phoc_check.guest_checks(log))


if __name__=='__main__':
    main()
