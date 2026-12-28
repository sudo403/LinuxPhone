"""Check the two release SquashFS images and optional private H4 proof."""
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys

here=Path(__file__).resolve().parent
project=here.parents[4]
host=project/'work/live/hostdb'
bt='etc/systemd/system/bluetooth.service'
service='usr/lib/systemd/user/pipewire-pulse.service'
socket='usr/lib/systemd/user/pipewire-pulse.socket'
daemon='usr/bin/pipewire-pulse'
pulse='usr/bin/pulseaudio'
wp='etc/wireplumber/wireplumber.conf.d/92-nura.conf'
conf='etc/systemd/system/bluetooth.service.d/92-nura.conf'
paths=[bt,service,socket,daemon,pulse,wp,conf,
       'etc/alsa/conf.d','etc/systemd/user','usr/share/applications/gnome-bluetooth-panel.desktop',
       'usr/share/applications/gnome-sound-panel.desktop','usr/share/wireplumber/wireplumber.conf.d',
       'usr/lib/spa-0.2/bluez5','usr/lib/bluetooth/bluetoothd','usr/bin/pw-cat',
       'etc/systemd/system/dbus-org.bluez.service','etc/systemd/system/multi-user.target.wants/bluetooth.service']


def require(ok, key):
    if not ok:
        raise ValueError(key)


def sq(image,mode,*files):
    return sp.check_output([host/'lib/ld-musl-x86_64.so.1','--library-path',f'{host}/lib:{host}/usr/lib',
                            host/'usr/bin/unsquashfs','-p','1',mode,image,*files])


def listing(image):
    return {line.split(' squashfs-root/',1)[1] for line in sq(image,'-ll',*paths).decode().splitlines()
            if ' squashfs-root/' in line}


def verify(image,radio):
    files=listing(image)
    target='/usr/lib/systemd/system/bluetooth.service' if radio else '/dev/null'
    for item in (service,socket,daemon+' -> pipewire','usr/lib/bluetooth/bluetoothd',bt+' -> '+target,
                 'etc/alsa/conf.d/99-pipewire-default.conf -> /usr/share/alsa/alsa.conf.d/99-pipewire-default.conf',
                 'etc/systemd/user/sockets.target.wants/pipewire-pulse.socket -> /'+socket,
                 'etc/systemd/user/pulseaudio.socket -> /dev/null','etc/systemd/user/pulseaudio.service -> /dev/null',
                 'usr/bin/pw-cat','usr/share/applications/gnome-bluetooth-panel.desktop',
                 'usr/share/applications/gnome-sound-panel.desktop','usr/lib/spa-0.2/bluez5/libspa-bluez5.so'):
        require(item in files,item)
    require(not any(name.split(' -> ')[0].endswith((pulse,'99-pulseaudio-default.conf','51-pulseaudio.conf'))
                    for name in files),'old backend')
    for command in ('nura-audio-send','nura-audio-status'):
        require(sq(image,'-cat','usr/local/bin/'+command)==(here.parent/'audio'/command).read_bytes(),command)
    if radio:
        for key in ('dbus-org.bluez.service','multi-user.target.wants/bluetooth.service'):
            require('etc/systemd/system/'+key+' -> '+target in files,key)
        unit=sq(image,'-cat',conf)
        require(b'ConditionPathExistsGlob=/sys/class/bluetooth/hci[0-9]*' in unit and b'Restart=no' in unit,conf)
        require(b'AutoEnable=false' in sq(image,'-cat','etc/bluetooth/main.conf'),'auto power')
        require(b'bluez5.roles = [ a2dp_source ]' in sq(image,'-cat',wp),'A2DP')
    else:
        require(b'hardware.bluetooth = disabled' in sq(image,'-cat',wp),'stable WP')
    print('PASS external sound stack, Bluetooth profile', 'connectivity' if radio else 'stable')


def fixture(image, folder):
    result=json.loads((folder/'result.json').read_text())
    for file,key in result['binaries'].items():
        require(file in {'usr/bin/'+name for name in
                ('pipewire','wireplumber','wpctl','pw-cli','pw-top','pactl','pacat','busybox','dbus-daemon','gdbus','aplay')}
                or file in ('usr/lib/bluetooth/bluetoothd','usr/lib/ld-musl-aarch64.so.1',
                            'usr/lib/firmware/regulatory.db','usr/lib/firmware/regulatory.db.p7s'),'unexpected path')
        require(hashlib.sha256(sq(image,'-cat',file)).hexdigest()==key,file)
    for file in (wp,'etc/bluetooth/main.conf'):
        require(sq(image,'-cat',file)==(folder/'guest'/file).read_bytes(),file)
    log=(folder/'guest.log').read_text(errors='replace')
    codecs=sorted(set(re.findall(r'Endpoint registered: [^\n]*path=/MediaEndpoint/A2DPSource/(\w+)',log)))
    require(set(codecs)>={'sbc','ldac','aptx','aptx_hd','aac'},'missing codec registration')
    require('A2DPSink/' not in log, 'unexpected receiver')
    print('PASS VM binaries and policy match Connectivity, synthetic A2DP source registrations',*codecs)


if __name__=='__main__':
    old=listing(project/'outputs/oriole-interactive-05.1/desktop/nura.sqfs')
    require(pulse in old and socket in old and service not in old and bt+' -> /dev/null' in old,'baseline')
    print('PASS NI-05.1 PulseAudio with PipeWire socket but missing service, Bluetooth masked')
    stable,combined,*proof=map(Path,sys.argv[1:])
    verify(stable,False)
    verify(combined,True)
    if proof:
        fixture(combined,proof[0])
