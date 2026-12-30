"""Isolated ARM64 hardware-independent smoke tests. Never opens physical devices."""
from pathlib import Path
import sys,os,fcntl,subprocess as sp,tempfile,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from early import make,run,archive,unlock,p,w,out,b,sha

os.umask(0o077)
lock=os.open(p,os.O_RDONLY)
fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
vm=out/'vm'
vm.mkdir(exist_ok=True)
native=out/'native/Image'
virt=p/'work/dependencies/vm/ni03/Image'
busy=(p/'work/build2/guest/initrd/bin/busybox').read_bytes()

def boot(name,image,initrd,mark,disk=None):
    with tempfile.TemporaryDirectory(dir=w) as folder:
        t=Path(folder)
        (t/'ram').write_bytes(initrd)
        cmd=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
             '--ro-bind',p/'work/build2/hostdb','/','--ro-bind',p/'work/dependencies/qmods/usr/lib/qemu','/usr/lib/qemu',
             '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--tmpfs','/var','--dir','/var/tmp','--setenv','TMPDIR','/tmp','--ro-bind',image,'/tmp/Image','--ro-bind',t/'ram','/tmp/ram']
        if disk:
            if not disk.is_file() or disk.is_symlink() or disk.name!='userdata.ext4':
                raise ValueError('virtual disk required')
            cmd+=['--ro-bind',disk,'/tmp/userdata']
        cmd+=['/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max',
              '-accel','tcg,thread=multi','-smp','4','-m','1800','-nodefaults','-no-reboot',
              '-serial','stdio','-display','none','-nic','none','-monitor','none',
              '-kernel','/tmp/Image','-initrd','/tmp/ram','-append',
              'console=ttyAMA0 rdinit=/init loglevel=6 panic=3 module.sig_enforce=1']
        if disk:
            cmd+=['-drive','if=none,file=/tmp/userdata,format=raw,snapshot=on,id=d',
                  '-device','virtio-blk-pci,drive=d,serial=nura060test']
        log=w/(name+'.private.log')
        with log.open('wb') as f:
            sp.run(cmd,stdout=f,stderr=sp.STDOUT,timeout=250,check=True)
        s=log.read_text(errors='replace')
        if mark not in s or any(x in s for x in ('Kernel panic','BUG:','Oops:','initramfs unpacking failed')):
            raise RuntimeError("VM failed: "+name)
        (vm/(name+'.json')).write_text(json.dumps({'kernel':sha(image),'test':name,'observed':mark,
            'machine':'QEMU ARM64 virt','disk':sha(disk) if disk else None},indent=2)+'\n')
        print('PASS',name,mark,flush=True)

if sys.argv[1]=='native':
    boot('foreign',native,(out/'ufs/generic.cpio.lz4').read_bytes(),'NI060 STOP board')
    mod=run('zstd','-qdc',next((b/'stage').rglob('dummy.ko.zst')))
    bad=bytearray(mod)
    bad[len(mod)//2]^=1
    script=b"""#!/bin/busybox sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t devtmpfs devtmpfs /dev || exit 1
insmod /bad.ko && exit 1
test ! -d /sys/module/dummy || exit 1
insmod /good.ko && test -d /sys/module/dummy || exit 1
oriole-fde status /dev/null
test "$?" = 1 || exit 1
udevadm --version && unl0kr --help >/dev/null || exit 1
echo NI060 MODULES PASS
reboot -f
sleep 30
"""
    files={'init':script,'bin/busybox':busy,'bad.ko':bytes(bad),'good.ko':mod}
    unlock(files)
    boot('signatures',native,gzip.compress(archive(files),mtime=0),'NI060 MODULES PASS')
elif sys.argv[1]=='volume':
    disk=Path(sys.argv[2]).resolve()/'userdata.ext4'
    # This VM kernel supports virtio-blk, unlike the native GS101 kernel.
    init,ram=make('vm')
    boot('volume',virt,gzip.compress(run('lz4','-qdc',data=ram),mtime=0),'NI060 VM PASS A',disk)
    corrupt=init.replace(sha(out/'userspace/rootfs.sqfs').encode(),b'0'*64)
    boot('mismatch',virt,gzip.compress(archive({'init':corrupt,'bin/busybox':busy}),mtime=0),'NI060 STOP root.sqfs',disk)
else:
    raise ValueError('expected native or volume')
