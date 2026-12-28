"""Connectivity SquashFS build, never runs NetworkManager on the workstation."""
from pathlib import Path
import hashlib
import os
import sys

here = Path(__file__).resolve().parent
base = here.parents[4]
extra = {
    'filter_ie': 'fdf8b81e6791f09390c77632774c5057d30925ab4aac2453982a0e9cd0b6da85',
    'sarconfig.info': '6334020771da5bbe7758fcf3cb3548227edcd11f285e39738a93109802603440',
}


def inputs():
    source = Path(os.environ.get('NURA_WLAN_AUX', base/'work/ni052/wifi52/factory'))
    for name, digest in extra.items():
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('stock firmware mismatch')
        yield name, data


def install(root):
    root = root.resolve()
    if root == Path('/') or not (root / 'usr/local/sbin/nura-usb').is_file():
        raise ValueError('expected private Connectivity tree')

    def put(path, data, mode=0o644):
        f = root / path
        if not f.resolve().is_relative_to(root) or f.is_symlink():
            raise ValueError('outside tree')
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        f.chmod(mode)

    for name, data in inputs():
        put('usr/lib/firmware/' + name, data)
    etc = root / 'etc/systemd/system'
    wpa = etc/'wpa_supplicant.service'
    if wpa.is_symlink() and wpa.readlink() == Path('/dev/null'):
        wpa.unlink()
    if (not (root/'usr/lib/systemd/system/wpa_supplicant.service').is_file() or
            wpa.is_symlink() or wpa.is_file()):
        raise ValueError('supplicant')
    put('usr/local/bin/nura-wlan52', (here/'guest52.py').read_bytes(), 0o755)
    put('etc/NetworkManager/conf.d/99-nura-wlan.conf',
        (here.parent/'wlan-lab/client.conf').read_bytes() + b"""
[device-nura-wlan0]
match-device=interface-name:wlan0
managed=1
[device-nura-secondary]
match-device=interface-name:wlan1
managed=0
[connection-nura-default]
match-device=type:wifi
ipv4.route-metric=50
[logging]
level=WARN
""")
    put('etc/systemd/system/nura-wlan52.socket', b"""[Unit]
Description=NI-05.2 receive one temporary Wi-Fi profile

[Socket]
ListenStream=/run/nura-wlan52.sock
SocketUser=lab
SocketMode=0600
Accept=yes
MaxConnections=1
RemoveOnStop=yes

[Install]
WantedBy=sockets.target
""")
    put('etc/systemd/system/nura-wlan52@.service', b"""[Unit]
Description=NI-05.2 NetworkManager profile in volatile memory
After=NetworkManager.service
ConditionFileNotEmpty=/run/nura/authorized_keys

[Service]
ExecStart=/usr/bin/python3 -IB /usr/local/bin/nura-wlan52 receive
StandardInput=socket
StandardOutput=socket
StandardError=null
RuntimeMaxSec=13
LimitCORE=0
UMask=0077
NoNewPrivileges=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/run
ProtectHome=yes
""")
    link = etc/'sockets.target.wants/nura-wlan52.socket'
    link.parent.mkdir(parents=True, exist_ok=True)
    if not link.is_symlink():
        link.symlink_to('../nura-wlan52.socket')
    print('WLAN52 supplicant + RAM receiver + factory SAR/filter ready')


if __name__ == '__main__':
    install(Path(sys.argv[1]))
