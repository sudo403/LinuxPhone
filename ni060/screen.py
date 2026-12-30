"""Capture the first local login prompt on a volatile QEMU virt disk snapshot."""
from pathlib import Path
import secrets, os, sys, json, tempfile, subprocess as sp, fcntl, time, socket, gzip
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
from early import make,p,w,out,archive,sha,run
os.umask(0o077)
lock=os.open(p,os.O_RDONLY)
fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
disk=Path(sys.argv[1]).resolve()/'userdata.ext4'
kernel=p/'work/dependencies/vm/ni039/Image'
if (not disk.is_file() or disk.is_symlink() or sha(kernel)!=(w/'src/oriole-safe-a2/lab/interactive/ni039/vm.sha256').read_text().strip()):
    raise ValueError('VM inputs')
script,_=make('vm')
# Proceed through switch_root instead of stopping after apk info. The optional provisioning test is confined to this throwaway guest.
script=script[:script.rindex(b'if [ "$mode" = vm ]')]+script[script.index(b'umask 022'):]
busy=(p/'work/build2/guest/initrd/bin/busybox').read_bytes()
with tempfile.TemporaryDirectory(dir=w) as folder:
    t=Path(folder)
    (t/'ram').write_bytes(gzip.compress(archive({'init':script,'bin/busybox':busy}),mtime=0))
    cmd=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
        '--ro-bind',p/'work/build2/hostdb','/','--ro-bind',p/'work/dependencies/qmods/usr/lib/qemu','/usr/lib/qemu',
        '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--tmpfs','/var','--dir','/var/tmp','--setenv','TMPDIR','/tmp','--ro-bind',kernel,'/tmp/Image','--bind',t,'/tmp/q',
        '--ro-bind',disk,'/tmp/disk','--setenv','PATH','/usr/bin:/bin',
        '/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg,thread=multi',
        '-smp','8','-m','2400','-nodefaults','-no-reboot','-serial','stdio','-display','none','-nic','none',
        '-qmp','unix:/tmp/q/qmp,server=on,wait=off','-device','virtio-gpu-pci,xres=720,yres=1600',
        '-device','virtio-tablet-pci','-device','virtio-keyboard-pci','-device','virtio-rng-pci',
        '-drive','if=none,file=/tmp/disk,format=raw,snapshot=on,id=d','-device','virtio-blk-pci,drive=d,serial=nura060test',
        '-kernel','/tmp/Image','-initrd','/tmp/q/ram','-append',
        'console=ttyAMA0 rdinit=/init panic=3 module.sig_enforce=1 systemd.show_status=1 loglevel=5']
    if '--journal' in sys.argv:
        cmd[-1]+=' systemd.journald.forward_to_console=1 systemd.journald.max_level_console=info'
    log=w/('diagnostic.private.log' if '--journal' in sys.argv else 'gui.private.log')
    with log.open('wb') as f,sp.Popen(cmd,stdout=f,stderr=sp.STDOUT) as proc:
        try:
            for _ in range(100):
                if (t/'qmp').is_socket() or proc.poll() is not None: break
                time.sleep(.1)
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(15)
                sock.connect(str(t/'qmp'))
                feed=sock.makefile('rb')
                json.loads(feed.readline())
                def qmp(command,**args):
                    sock.sendall(json.dumps(dict(execute=command,arguments=args)).encode()+b'\n')
                    while True:
                        reply=json.loads(feed.readline())
                        if 'return' in reply: return
                        if 'error' in reply: raise ValueError(reply)
                qmp('qmp_capabilities')
                for i in range(60):
                    time.sleep(4)
                    if proc.poll() is not None: raise RuntimeError('VM stopped')
                    qmp('screendump',filename='/tmp/q/prompt.ppm')
                    with Image.open(t/'prompt.ppm') as im:
                        if im.size==(720,1600) and len(im.getcolors(1<<20) or [])>30:
                            im.save(w/'prompt.png')
                            print('Screen captured, review locally')
                            break
                else: raise RuntimeError('no graphical prompt')
                if '--provision' in sys.argv:
                    # Do not capture input, store credentials, or log keystrokes.
                    pin=''.join(secrets.choice('123456789') for _ in range(9))
                    for token in (pin,''.join(secrets.choice('abcdefghijklmnpqrstuvwxyz') for _ in range(16))):
                        for _ in range(2):
                            time.sleep(2)
                            for ch in [*token, 'ret']:
                                qmp('send-key',keys=[dict(type='qcode',data=ch)],**{'hold-time':55})
                                time.sleep(.19)
                    del token
                    for _ in range(30):
                        time.sleep(3)
                        state=log.read_text(errors='replace')
                        if 'Finished' in state and any('Finished' in l and 'independent Nura' in l for l in state.splitlines()):
                            print('PASS local provisioning')
                            # Wait for greetd before sending test input. Fail closed on a missing session.
                            for _ in range(60):
                                if any(
                                    'Started' in row and 'Session c1 of User greetd' in row
                                    for row in log.read_text(errors='replace').splitlines()):
                                    break
                                time.sleep(2)
                            else:
                                raise RuntimeError('missing greetd session')
                            time.sleep(22)
                            qmp('screendump',filename='/tmp/q/login.ppm')
                            Image.open(t/'login.ppm').save(w/'login.png')
                            if '--login' in sys.argv:
                                for ch in [*pin, 'ret']:
                                    qmp('send-key',keys=[dict(type='qcode',data=ch)],**{'hold-time':85})
                                    time.sleep(.35)
                                time.sleep(90)
                                if not any('Started' in l and 'User Manager for UID 10000' in l
                                           for l in log.read_text(errors='replace').splitlines()):
                                    raise RuntimeError('lab user manager not confirmed')
                                qmp('screendump',filename='/tmp/q/desktop.ppm')
                                Image.open(t/'desktop.ppm').save(w/'desktop.png')
                                print('PASS user manager, review desktop locally')
                                if '--unlock' in sys.argv:
                                    with Image.open(t/'desktop.ppm') as im:
                                        if im.size!=(720,1600) or max(im.getpixel((360,y))[0] for y in range(1515,1540))<200:
                                            raise RuntimeError('lock screen not confirmed')
                                    # Pair press and release in one QMP event batch. An emulated
                                    # key held across slow rendering generated autorepeat on virt.
                                    def tap(code):
                                        qmp('input-send-event',events=[
                                            dict(type='key',data=dict(down=down,key=dict(type='qcode',data=code)))
                                            for down in (True,False)])
                                    tap('ret')
                                    time.sleep(6)
                                    for ch in [*pin,'ret']:
                                        tap(ch)
                                        time.sleep(.85)
                                    time.sleep(30)
                                    qmp('screendump',filename='/tmp/q/session.ppm')
                                    Image.open(t/'session.ppm').save(w/'session.png')
                                del pin
                            break
                    else:
                        raise RuntimeError('local provisioning not confirmed')
                qmp('quit')
                proc.wait(timeout=8)
        finally:
            if proc.poll() is None: proc.terminate()
