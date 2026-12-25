"""Run the native AArch64 receiver over virtual serial with an isolated QEMU guest.
Same header, hash, storage and handoff. No USB devices, ADB, Fastboot or network.
"""
from pathlib import Path
import hashlib,subprocess as sp,os,socket,time,threading,sys,secrets
import delivery
from safe.lab_images import cpio
from safe.build_kernel import NDK
here=Path(__file__).resolve().parent
p=Path.home()/'Apps/LinuxPhone'
w=p/'work/ni03'
if sys.argv[3:] not in ([],["--goff"],["--display"],["--fallback"],["--probe"]):raise SystemExit("VM-NAME SQUASHFS [--fallback or --probe or --display or --goff]")
fallback=sys.argv[3:]==["--fallback"]
probe=sys.argv[3:] in (["--probe"],["--display"])
image=Path(sys.argv[2]).resolve()
if not image.is_file():raise SystemExit("regular SquashFS file required")
if not sys.argv[1].isascii() or not sys.argv[1].replace('-','').replace('_','').isalnum():
    raise SystemExit("invalid VM name")
q=p/'work/ni036/vm'/sys.argv[1]
q.mkdir(mode=0o700,exist_ok=False,parents=True)
a=p/'work/no-ufs-avb/avb/libavb'
with image.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
if os.getenv('NI_VM_UI')=='accept36':
    if (here/'root03.digest').read_text().split()!=[str(image.stat().st_size),digest]:
        raise SystemExit('STOP VM image does not match release')
    if not os.getenv('NI_MTT') or not os.getenv('NI_VM_AUTO') or sys.argv[3:]:
        raise SystemExit('accept36 requires automatic safe mode + multitouch')
(q/'root03.h').write_text(f'#define ROOT_SIZE {image.stat().st_size}\n#define ROOT_HASH "{digest}"\n')
src=(here/'receive03.c').read_text()
src=src[:src.index('  f=open("/dev/ttyGS1"')]+'''  f=open("/dev/vport4p1",O_RDWR|O_CLOEXEC); if(f<0){perror("vport");sleep(2);}else puts("port opened"); fflush(stdout);
  if(f<0||line03(f,buf,sizeof buf)||strcmp(buf,"HELLO"))continue;
'''+src[src.index('  snprintf(buf,sizeof buf,"NURA3'):]
init=(here/'vm03.c').read_text()
src+='\n'+init[:init.index(' CHECK03(mkdir("/backing"')]+'''
 CHECK03(mount(NULL,"/proc",NULL,SAFE03|MS_REMOUNT|MS_BIND|MS_RDONLY,NULL));
 static struct shared s;
 s.delivery=1;s.l.avail=3000000;s.start_ns=mono_ns();s.l.temp=220;s.l.battery=90;s.l.peak=36000;
 for(int j=0;j<4;j++)s.l.zone[j]=36000;
 CHECK03(transfer03(&s));
 sample_guest(&s);
 puts("NURA VM ARM64 digest + mounts OK");fflush(stdout);
'''+init[init.index(' return enter03();'):]
src=src.replace('#include "handoff.h"', '#define _GNU_SOURCE 1\n#include "diag.h"\nstatic void refresh31(struct shared *sh){sh->l.sensors=mono_ns();}\n#include "handoff.h"',1).replace('if(gate31(s,','refresh31(s);if(gate31(s,')
src=src.replace('#include "root03.h"','#include "root03.h"'+chr(10)+'#include "vm-sample.h"')
if os.getenv('NI_VM_UI')=='accept36':
    # RAM fixture only. Exercise the installed helper after chroot under PID 1.
    src=src.replace(' sample_guest(&s);',r'''
 CHECK03(put03(ROOT03 "/etc/systemd/system/nura-vm-status.service",
   "[Unit]\nAfter=nura-desktop.service\n[Service]\nType=oneshot\n"
   "ExecStart=/usr/local/sbin/nura-packages status\n"
   "ExecStart=/bin/echo NURA_VM_PACKAGE_STATUS_OK\n"
   "StandardOutput=journal+console\nStandardError=journal+console\nTimeoutStartSec=40\n"));
 CHECK03(mkdir(ROOT03 "/etc/systemd/system/nura-desktop.target.wants",0755));
 CHECK03(symlink("../nura-vm-status.service",ROOT03 "/etc/systemd/system/nura-desktop.target.wants/nura-vm-status.service"));
 sample_guest(&s);''')
(q/'guest.c').write_text(('#define VM_FALLBACK_TEST 1\n' if fallback else '')+src)
sp.run([NDK/'bin/aarch64-linux-android34-clang','-static','-Wall','-Werror','-O2','-DAVB_COMPILATION','-I',here,'-I',a,'-I',a/'crypto',q/'guest.c',a/'crypto/sha256_impl.c','-o',q/'init'],check=True)
(q/'initrd').write_bytes(cpio({'init':(q/'init').read_bytes()}))
cmd=(here/'vm03.sh').read_text().split('exec bwrap ',1)[1].replace('-drive file=/tmp/root.sqfs,if=virtio,format=raw,readonly=on','-device virtio-serial-pci -chardev socket,id=transfer,path=/tmp/q/link,server=on,wait=off -device virtserialport,nr=1,chardev=transfer,name=nura')
if os.getenv("NI_EIGHT"):cmd=cmd.replace('-smp 4','-smp 8')
if os.getenv("NI_MTT"):
    cmd=cmd.replace('-kernel /tmp/Image','-device virtio-multitouch-pci -kernel /tmp/Image')
if os.getenv("NI_WIDTH")=="432":
    cmd=cmd.replace('720,yres=1600','864,yres=1920')
vm=sp.Popen(['bash','-c','exec bwrap '+cmd,'vm','-',str(image)],env=dict(os.environ,Q=str(q),W=str(w),P=str(p)))
def connect(_):
    if vm.poll()!=None:raise ValueError('QEMU exit')
    s=socket.socket(socket.AF_UNIX)
    s.connect(str(q/'link'))
    time.sleep(1);s.setblocking(False)
    return s.detach()
try:
    delivery.connect=connect
    time.sleep(6)
    code=str(100000+secrets.randbelow(900000))
    delivery.send('virtual',image,'goff' if fallback or sys.argv[3:]==["--goff"] else sys.argv[3][2:] if probe else "safe",'',threading.Event(),code)
    if os.getenv('NI_VM_AUTO') and not (probe or fallback):
        for i in range(200):
            if vm.poll()!=None:break
            if 'NURA_PHOSH_UP' in (q/'serial').read_text(errors='replace'):break
            time.sleep(1)
        time.sleep(6)
        saved=sys.argv
        sys.argv=['touch',saved[1],'up','wait=2','auth','wait=9','home']
        if os.getenv('NI_VM_UI')=='firefox':
            sys.argv.extend(['click=.625,.145','wait=24','browser','wait=24','browser2'])
        if os.getenv('NI_VM_UI')=='network36':
            sys.argv.extend(['click=.375,.145','wait=15','monitor','click=.90,.06','wait=6','network'])
        if os.getenv('NI_VM_UI')=='accept36':
            sys.argv.extend(['click=.625,.145','wait=52','firefox-home',
                             'finger=.42,.40,.42,.40','wait=18','browser-lab',
                             'finger=.25,.59,.25,.59','wait=3','tapped',
                             'hold=.74,.78,.74,.32','wait=4','canvas-touch'])
        if os.getenv('NI_VM_UI')=='settings35':
            sys.argv.extend(['finger=.125,.14,.125,.14','wait=21','text=gnome-control-center background','key=ret','wait=39','panel'])
        if os.getenv('NI_VM_UI')=='thermal35':
            sys.argv.extend(['finger=.375,.145,.375,.145','wait=24','monitor','finger=.06,.185,.06,.185',
                             'wait=6','overlay','finger=.855,.057,.855,.057','wait=4','wall',
                             'finger=.4,.30,.4,.30','wait=6','chosen','edge','wait=5','desktop'])
        if os.getenv('NI_VM_UI')=='monitor':
            sys.argv.extend(['click=.375,.145','wait=10','system','click=.05,.34','wait=3','hud','click=.49,.06','wait=4','tasks','click=.8,.06','wait=2','click=.4,.2','wait=2','test','edge','wait=3','chooser','click=.125,.584','wait=10','term','text=uname -a','key=ret','wait=3','terminal'])
        exec((here/'touch32.py').read_text(),dict(code=code))
        sys.argv=saved
    print('RAM QEMU waiting',flush=True)
    if os.getenv('NI_VM_UI')=='accept36' and os.getenv('NOTIFY_SOCKET'):
        sp.run(['systemd-notify','--ready'],check=True)
    while vm.poll() is None:
        if (q/'retry').exists() and not (probe or fallback):
            (q/'retry').unlink()
            saved=sys.argv
            sys.argv=['touch',saved[1],'auth']
            exec((here/'touch32.py').read_text(),dict(code=code))
            sys.argv=saved
        time.sleep(.5)
finally:
    if vm.poll() is None:vm.terminate()
