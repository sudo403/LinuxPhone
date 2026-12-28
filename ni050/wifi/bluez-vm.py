"""Use the actual connectivity kernel and Desktop binaries on a QEMU PTY."""
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

HERE=Path(__file__).resolve().parent
W=HERE.parents[2]
P=W.parents[1]
KIT=P/'outputs/oriole-interactive-05.1'
sys.path.insert(0,str(HERE.parents[1]/'oriole-safe-a2'))
from safe.lab_images import cpio
CC='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def prepare(tmp):
    sq=KIT/'desktop/nura.sqfs'
    if sha(sq)!=(KIT/'desktop/root03.digest').read_text().split()[1]:
        raise ValueError('SquashFS')
    tools=P/'work/live/hostdb'
    def unpack(*names):
        sp.run([tools/'lib/ld-musl-x86_64.so.1','--library-path',f'{tools}/lib:{tools}/usr/lib',
                tools/'usr/bin/unsquashfs','-f','-p','1','-no-progress','-d',tmp/'root',sq,*names],
               check=True,stdout=sp.DEVNULL)
    bins=['usr/bin/busybox','usr/bin/dbus-daemon','usr/bin/gdbus','usr/lib/bluetooth/bluetoothd']
    unpack(*bins,'usr/lib/ld-musl-aarch64.so.1','usr/lib/firmware/regulatory.db*')
    paths={f'bin/{Path(f).name}':tmp/'root'/f for f in bins}
    libs=tmp/'root/usr/lib'
    paths['lib/ld-musl-aarch64.so.1']=libs/'ld-musl-aarch64.so.1'
    needed=set()
    todo=list(paths.values())
    while todo:
        path=todo.pop()
        for name in re.findall(r'NEEDED.*?\[(.*?)\]',sp.check_output(['readelf','-d',path],text=True)):
            if name in needed:continue
            if not re.fullmatch('[a-zA-Z0-9_.+-]+',name):raise ValueError(name)
            needed.add(name)
            f=libs/name
            if not f.is_file():unpack('usr/lib/'+name+'*')
            if not f.is_file() or f.resolve().parent!=libs:raise ValueError(name)
            paths['lib/'+name]=f
            todo.append(f)
    files={name:f.read_bytes() for name,f in paths.items()}
    files['bin/sh']=files['bin/busybox']
    files['init']=(HERE/'bluez-init').read_bytes()
    for item in ('regulatory.db','regulatory.db.p7s'):files[item]=(libs/'firmware'/item).read_bytes()
    sp.run([CC,'-static','-Wall','-Werror','-O2','-s',HERE/'h4-fixture.c','-o',tmp/'h4'],check=True)
    files['bin/h4-fixture']=(tmp/'h4').read_bytes()
    (tmp/'rd').write_bytes(cpio(files,graphics=True))
    return {name:hashlib.sha256(data).hexdigest() for name,data in files.items() if name.startswith('bin/')}


def run(tmp):
    binaries=prepare(tmp)
    image=KIT/'wifi-probe/Image'
    if sha(image)!=json.loads((KIT/'checks/wifi-probe.json').read_text())['hashes']['arch/arm64/boot/Image']:
        raise ValueError('kernel')
    log=W/'h4-guest.log'
    with log.open('wb') as out:
        sp.run(['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
                '--ro-bind',P/'work/build2/hostdb','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp',
                '--ro-bind',P/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
                '--ro-bind',image,'/tmp/kernel','--ro-bind',tmp/'rd','/tmp/initrd',
                '/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-smp','2',
                '-m','768','-nodefaults','-display','none','-monitor','none','-no-reboot',
                '-nic','none','-serial','stdio','-kernel','/tmp/kernel','-initrd','/tmp/initrd',
                '-append','console=ttyAMA0 loglevel=6 rdinit=/init panic=1 oops=panic firmware_class.path=/ nura_h4_fixture=1'],
               check=True,timeout=120,stdout=out)
    text=log.read_text(errors='replace')
    checks=['H4 synthetic controller initialized','H4 Adapter1 available','H4 powered on',
            'H4 powered off','H4 removed','H4 PASS virtual PTY only','Power down']
    if not all(c in text for c in checks) or re.search('WARNING:|Kernel panic|Oops:|H4 VM failure|H4 unsupported|Bluetooth: hci0: Opcode',text):
        raise ValueError('inspect private VM log')
    print(json.dumps(dict(controller='simulated H4 over PTY',hardware='NOT TESTED',
                          kernel=sha(image),binaries=binaries,checks=checks),indent=2))


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        if sys.argv[1:]==['--prepare-only']:print(prepare(Path(d)))
        elif len(sys.argv)==1:run(Path(d))
        else:raise SystemExit(2)
