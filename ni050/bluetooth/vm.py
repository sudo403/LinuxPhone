"""Build an offline H4 + A2DP ARM64 fixture from the real Desktop binaries."""
import gzip
import hashlib
import json
import re
import shutil
import subprocess as sp
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
work = here.parents[2]
project = work.parents[1]
sys.path.insert(0,str(here.parents[1]/'oriole-safe-a2'))
from safe.lab_images import cpio

cc='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang'
bins = ['busybox','dbus-daemon','gdbus','pipewire','wireplumber','wpctl','pw-cli','pactl','pacat','aplay','pw-top']
trees = ['usr/lib/spa-0.2','usr/lib/pipewire-0.3','usr/lib/wireplumber-0.5','usr/lib/pulseaudio',
         'usr/share/pipewire','usr/share/wireplumber','usr/share/alsa']


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare(root, dest):
    if dest.exists():
        raise ValueError('new VM directory required')
    dest.mkdir(mode=0o700)
    guest=dest/'guest'
    guest.mkdir()
    for tree in trees:
        shutil.copytree(root/tree,guest/tree,symlinks=True,ignore=shutil.ignore_patterns('libcamera'))
    files = [f'usr/bin/{name}' for name in bins]
    files.extend(['usr/lib/bluetooth/bluetoothd','usr/lib/ld-musl-aarch64.so.1',
                  'usr/lib/firmware/regulatory.db','usr/lib/firmware/regulatory.db.p7s'])
    def copy(name):
        src = (root/name).resolve(strict=True)
        if not src.is_relative_to(root.resolve()):
            raise ValueError('invalid rootfs link')
        target = guest/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy(src,target)
        return target
    for f in files:copy(f)
    pending=list(guest.rglob('*'))
    while pending:
        path=pending.pop()
        if path.is_symlink() or not path.is_file():continue
        with path.open('rb') as f:
            if f.read(4)!=b'\x7fELF':continue
        for name in re.findall(r'NEEDED.*?\[(.*?)\]',sp.check_output(['readelf','-d',path],text=True)):
            if not re.fullmatch('[a-zA-Z0-9_.+-]+',name):raise ValueError(name)
            rel='usr/lib/'+name
            if not (guest/rel).exists() and not (guest/'usr/lib/pulseaudio'/name).exists():
                pending.append(copy(rel))
    # Apply the same service configuration to a private VM staging tree.
    for item in ['etc/systemd/system/systemd-udev-trigger.service.d/80-nura.conf',
                 'usr/local/bin/nura-session','etc/phosh/phoc.ini','usr/bin/bluetoothctl',
                 'usr/bin/pw-dump','usr/bin/python3','usr/bin/busctl','usr/lib/firmware/brcm/BCM4389C1.google,gs101-oriole.hcd']:
        copy(item)
    for item in ['usr/bin/pipewire-pulse','usr/bin/parec','usr/bin/parecord','usr/bin/pa-play','usr/bin/paplay']:
        if (root/item).exists(): (guest/item).symlink_to('pipewire' if item.endswith('pulse') else 'pacat')
    for item in ['pipewire.service','pipewire.socket','pipewire-pulse.service','pipewire-pulse.socket']:
        copy('usr/lib/systemd/user/'+item)
    (guest/'etc/alsa/conf.d').mkdir(parents=True)
    (guest/'etc/bluetooth').mkdir(exist_ok=True)
    (guest/'etc/alsa/conf.d/99-pipewire-default.conf').symlink_to('/usr/share/alsa/alsa.conf.d/99-pipewire-default.conf')
    sp.run(['bash',here.parent/'audio/install.sh',guest,'connectivity'],check=True)
    # The guest has neither a physical UART nor any firmware for it.
    shutil.rmtree(guest/'usr/lib/firmware/brcm')
    (guest/'etc/wireplumber/wireplumber.conf.d/99-vm.conf').write_text(
        'wireplumber.profiles = { main = { monitor.bluez.seat-monitoring = disabled } }\n')
    (guest/'bin').mkdir()
    shutil.copy(guest/'usr/bin/busybox',guest/'bin/sh')
    (guest/'lib').mkdir()
    shutil.copy(guest/'usr/lib/ld-musl-aarch64.so.1',guest/'lib/ld-musl-aarch64.so.1')
    for database in (guest/'usr/lib/firmware').glob('regulatory*'):
        shutil.copy(database,guest/database.name)
    (guest/'init').write_bytes((here/'vm-init').read_bytes())
    (guest/'init').chmod(0o755)
    sp.run([cc,'-static','-Wall','-Werror','-O2','-s',here.parent/'wifi/h4-fixture.c','-o',guest/'bin/h4-fixture'],check=True)
    (dest/'binaries.json').write_text(json.dumps({name:sha(guest/name) for name in files},indent=2))


def run(image, dest):
    guest=dest/'guest'
    shutil.copy(here/'vm-init',guest/'init')
    (guest/'init').chmod(0o755)
    entries=sorted(str(f.relative_to(guest)) for f in guest.rglob('*') if f not in [guest/'bin'])
    prefix=gzip.decompress(cpio({}))
    with (dest/'rd').open('wb') as rd:
        rd.write(prefix)
        rd.flush()
        sp.run(['cpio','-o','-H','newc','--quiet','--owner=0:0'],cwd=guest,
               input=('\n'.join(entries)+'\n').encode(),stdout=rd,check=True)
    log=dest/'guest.log'
    with log.open('wb') as out:
        sp.run(['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
                '--ro-bind',project/'work/build2/hostdb','/','--dev','/dev','--proc','/proc','--tmpfs','/tmp',
                '--ro-bind',project/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
                '--ro-bind',image,'/tmp/kernel','--ro-bind',dest/'rd','/tmp/initrd',
                '/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-smp','2',
                '-m','768','-nodefaults','-display','none','-monitor','none','-no-reboot',
                '-nic','none','-serial','stdio','-kernel','/tmp/kernel','-initrd','/tmp/initrd',
                '-append','console=ttyAMA0 loglevel=6 rdinit=/init panic=1 oops=panic firmware_class.path=/ nura_h4_fixture=1'],
               check=True,timeout=450,stdout=out)
    text=log.read_text(errors='replace')
    checks=['H4 synthetic controller initialized','H4 Adapter1 available','H4 powered on',
            'H4 powered off','H4 removed','H4 PASS virtual PTY only','Power down',
            'AUDIO virtual sink volume mute PASS','AUDIO FIFO PASS','AUDIO A2DP source SBC registered']
    if not all(c in text for c in checks) or re.search('WARNING:|Kernel panic|Oops:|H4 VM failure|H4 unsupported|Bluetooth: hci0: Opcode',text):
        raise ValueError('inspect private VM log')
    codecs=sorted(set(re.findall(r'Endpoint registered: [^\n]*path=/MediaEndpoint/A2DPSource/(\w+)',text)))
    if set(codecs) != {'aac','sbc','ldac','aptx','aptx_hd'} or 'A2DPSink/' in text:
        raise ValueError('unexpected media endpoints')
    result=dict(controller='simulated H4 over PTY',hardware='NOT TESTED',a2dp_source=codecs,
                kernel=sha(image),binaries=json.loads((dest/'binaries.json').read_text()),checks=checks)
    (dest/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS H4 and audio virtual ARM64 fixture')


if __name__=='__main__':
    action, src, target=sys.argv[1:]
    if action=='prepare':prepare(Path(src),Path(target))
    elif action=='run':run(Path(src),Path(target))
    else:raise SystemExit(2)
