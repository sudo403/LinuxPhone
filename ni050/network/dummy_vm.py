"""ARM64 private VM, unmodified read-only NI-05 SquashFS, no NICs or USB passthrough."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'oriole-safe-a2'))
from safe.lab_images import cpio


def sha(path):
    if not path.is_file() or path.is_symlink():raise ValueError('regular files only')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def run(*args):
    sp.run(args,check=True,timeout=30,stdout=sp.DEVNULL,stderr=sp.DEVNULL)


def fixture(p,tmp,image):
    tools=p/'work/live/hostdb'
    mini=tmp/'base'
    run(tools/'lib/ld-musl-x86_64.so.1','--library-path',f'{tools}/lib:{tools}/usr/lib',
        tools/'usr/bin/unsquashfs','-p','2','-no-progress','-d',mini,image,
        'usr/bin/busybox','usr/lib/ld-musl-aarch64.so.1')
    key=tmp/'tls.local'
    cert=tmp/'tls.cert'
    run('openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','2','-subj','/CN=Nura-Test-CA',
        '-addext','basicConstraints=critical,CA:TRUE','-keyout',tmp/'ca.local','-out',tmp/'ca.crt')
    run('openssl','req','-newkey','rsa:2048','-nodes','-subj','/CN=nura.test',
        '-addext','subjectAltName=DNS:nura.test','-keyout',key,'-out',tmp/'req')
    run('openssl','x509','-req','-in',tmp/'req','-CA',tmp/'ca.crt','-CAkey',tmp/'ca.local',
        '-copy_extensions','copy','-days','1','-out',cert)
    run('certutil','-N','--empty-password','-d','sql:'+str(tmp))
    run('certutil','-A','-d','sql:'+str(tmp),'-n','Nura VM only','-t','C,,','-i',tmp/'ca.crt')
    bb=(mini/'usr/bin/busybox').read_bytes()
    files={'init':(HERE/'dummy-init').read_bytes(),'guest':(HERE/'dummy-net.sh').read_bytes(),
           'server.py':(HERE/'server.py').read_bytes(),'service':(HERE/'service-vm.sh').read_bytes(),
           'filter.nft':(HERE.parents[1]/'oriole-safe-a2/lab/interactive/ni039/filter.nft').read_bytes(),
           'bin/busybox':bb,'bin/sh':bb,
           'lib/ld-musl-aarch64.so.1':(mini/'usr/lib/ld-musl-aarch64.so.1').read_bytes(),
           'tls.local':key.read_bytes(),'tls.cert':cert.read_bytes()+(tmp/'ca.crt').read_bytes(),
           'cert9.db':(tmp/'cert9.db').read_bytes()}
    if '--candidate' in sys.argv[2:]:
        files['bin/test-usb']=(HERE.parents[1]/'oriole-safe-a2/lab/interactive/host03/overlay/usr/local/sbin/nura-usb').read_bytes()
    (tmp/'initrd').write_bytes(cpio(files,graphics=True))


def main(p,service):
    kernel=p/'work/ni037n/kernel/arch/arm64/boot/Image'
    image=p/'work/ni050/nura.sqfs'
    if (sha(kernel)!='cb603c0306e777cdbb9926c1f32e8d6e9b7217fb85ac91910151dd279120871d' or
        sha(image)!='b104c37c63e6198a6488bb1b1ed914ee06bde40a992d0c8d0121a0518cd832a2'):
        raise ValueError('unknown input')
    with tempfile.TemporaryDirectory() as directory:
        tmp=Path(directory)
        fixture(p,tmp,image)
        args=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
            '--ro-bind',p/'work/build2/hostdb','/','--ro-bind',p/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
            '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',kernel,'/tmp/Image',
            '--ro-bind',tmp/'initrd','/tmp/initrd','--ro-bind',image,'/tmp/root',
            '--setenv','PATH','/usr/bin:/bin','/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3',
            '-cpu','max','-accel','tcg,thread=multi','-smp','3','-m','2304','-nodefaults','-display','none',
            '-nic','none','-serial','stdio','-drive','if=none,id=vd,file=/tmp/root,format=raw,readonly=on',
            '-device','virtio-blk-pci,drive=vd,serial=nura050net','-kernel','/tmp/Image','-initrd','/tmp/initrd',
            '-append','console=ttyAMA0 rdinit=/init panic=-1 loglevel=4']
        if service:args[-1]+=' nura_service_only=1'
        signals=[]
        with sp.Popen(args,stdout=sp.PIPE,stderr=sp.STDOUT,text=True,errors='replace') as proc:
            timer=threading.Timer(740,proc.kill)
            timer.start()
            try:
                for line in proc.stdout:
                    if line.startswith('NET50 '):
                        signals.append(line.strip())
                    print(line.rstrip(),flush=True)
            finally:
                timer.cancel()
                if proc.poll() is None:
                    try:proc.wait(timeout=5)
                    except sp.TimeoutExpired:proc.kill()
        expected='NET50 client cleanup' if service else 'NET50 Firefox TLS JS'
        if proc.returncode or expected not in signals or 'NET50 PASS' not in signals:
            raise RuntimeError('virtual NCM test incomplete')


if __name__=='__main__':main(Path(sys.argv[1]).resolve(),'--service-only' in sys.argv[2:])
