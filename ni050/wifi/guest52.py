#!/usr/bin/python3 -I
"""Connectivity guest. No secret-bearing diagnostics, argv or environment."""
import ctypes
import ipaddress
import json
import os
from pathlib import Path
import re
import resource
import socket
import subprocess as sp
import sys
import tempfile
import uuid

DEV = 'wlan0'
IF = Path('/sys/class/net') / DEV
EP = Path('/sys/bus/pci/devices/0000:01:00.0')
SOCK = '/run/nura-wlan52.sock'
NM = 'org.freedesktop.NetworkManager'
BASE = '/org/freedesktop/NetworkManager'
WIFI = '802-11-wireless'
SECURITY = WIFI + '-security'
MIRROR = 'dl-cdn.alpinelinux.org'
ENV = {'PATH': '/usr/bin:/usr/sbin:/bin:/sbin', 'LC_ALL': 'C', 'HOME': '/nonexistent'}


def run(*args, timeout=6):
    return sp.check_output(args, stdin=sp.DEVNULL, stderr=sp.DEVNULL,
                           timeout=timeout, env=ENV, text=True).strip()


def require(value):
    if not value:
        raise ValueError('unavailable')


def value(path):
    return path.read_text().strip()


def hardware(row):
    pci = EP.resolve(strict=True)
    row['controller'] = ('14520000.pcie' in pci.parts and value(EP/'vendor') == '0x14e4'
                         and value(EP/'device') == '0x4441' and value(EP/'class') == '0x028000')
    require(row['controller'])
    row['driver'] = ((EP/'driver').resolve(strict=True).name == 'pcieh' and
                     (EP/'driver/module').resolve(strict=True).name == 'bcmdhd4389' and
                     value(Path('/proc/sys/kernel/modules_disabled')) == '1')
    require(row['driver'])
    row['interface'] = ((IF/'device').samefile(EP) and (IF/'phy80211').exists()
                        and run('nmcli', '-g', 'GENERAL.TYPE', 'device', 'show', DEV) == 'wifi')
    require(row['interface'])


def settings(payload):
    from gi.repository import GLib
    v = GLib.Variant
    raw, method, pmf, psk = json.loads(payload)
    ssid = bytes.fromhex(raw)
    require(1 <= len(ssid) <= 32 and ssid.decode().isprintable() and ssid.decode().strip())
    require(method in ('sae', 'wpa-psk') and type(pmf) is int and 0 <= pmf <= 3)
    require(type(psk) is str and psk.isprintable() and
            (8 <= len(psk.encode()) <= 63 or
             (method == 'wpa-psk' and re.fullmatch('[0-9a-fA-F]{64}', psk))))
    return {'connection': {'type': v('s', WIFI), 'id': v('s', 'Nura WLAN'),
                           'uuid': v('s', str(uuid.uuid4())), 'interface-name': v('s', DEV),
                           'autoconnect': v('b', True), 'autoconnect-retries': v('i', 1)},
            WIFI: {'ssid': v('ay', ssid), 'mode': v('s', 'infrastructure'),
                   'assigned-mac-address': v('s', 'preserve')},
            SECURITY: {'key-mgmt': v('s', method), 'psk': v('s', psk),
                       'proto': v('as', ['rsn']), 'pmf': v('i', 3 if method == 'sae' else pmf)},
            'ipv4': {'method': v('s', 'auto'), 'route-metric': v('x', 50),
                     'dns-priority': v('i', -50)},
            'ipv6': {'method': v('s', 'disabled')}}


def activate(payload):
    from gi.repository import Gio, GLib
    conn = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

    def invoke(path, iface, method, fmt, args):
        return conn.call_sync(NM, path, iface, method, GLib.Variant(fmt, args), None,
                              Gio.DBusCallFlags.NONE, 4000, None).unpack()
    dev, = invoke(BASE, NM, 'GetDeviceByIpIface', '(s)', (DEV,))
    # NM_SETTINGS_ADD_CONNECTION2_FLAG_IN_MEMORY | BLOCK_AUTOCONNECT.
    # Block only until ActivateConnection to prevent parallel activation.
    new, _ = invoke(BASE+'/Settings', NM+'.Settings', 'AddConnection2',
                    '(a{sa{sv}}ua{sv})', (settings(payload), 0x22, {}))
    try:
        invoke(BASE, NM, 'ActivateConnection', '(ooo)', (new, dev, '/'))
    except Exception:
        conn.call_sync(NM, new, NM+'.Settings.Connection', 'Delete', None, None,
                       Gio.DBusCallFlags.NONE, 4000, None)
        raise


def read_profile():
    payload = sys.stdin.buffer.read(2049)
    require(0 < len(payload) <= 2048)
    return payload


def accept():
    require(os.geteuid() == 0 and not Path('/run/nura-wlan52.used').exists())
    hardware({})
    data = read_profile()
    with open('/run/nura-wlan52.used', 'xb'):
        pass
    activate(data)
    print('ACCEPTED')


def submit():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(10)
        s.connect(SOCK)
        s.sendall(read_profile())
        s.shutdown(socket.SHUT_WR)
        require(s.makefile('rb').read(20) == b'ACCEPTED\n')
        print('ACCEPTED')


def irq_count():
    irq = value(EP/'irq')
    require(irq.isdecimal() and int(irq) > 0)
    for line in Path('/proc/interrupts').read_text().splitlines():
        if line.lstrip().startswith(irq+':'):
            fields = line.split()[1:]
            counts = []
            for item in fields:
                if not item.isdecimal():
                    break
                counts.append(int(item))
            # GIC SPI 509 has the Linux hardware INTID 509 + 32.
            require(counts and '541' in fields[len(counts):] and 'Level' in fields)
            return sum(counts)
    raise ValueError('IRQ')


def counters():
    return tuple(int(value(IF/'statistics'/name)) for name in ('rx_bytes', 'tx_bytes'))


def lookup():
    data = run('resolvectl', '--interface='+DEV, '--protocol=dns', '--cache=no',
               '-4', 'query', MIRROR)
    match = re.search(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', data)
    require(match)
    address = ipaddress.IPv4Address(match.group())
    require(address.is_global and not address.is_multicast)
    return str(address)


def download(ip, name, dest):
    url = 'https://' + MIRROR + '/alpine/edge/main/aarch64/' + name
    result = run('curl', '--disable', '--silent', '--fail', '--noproxy', '*', '-4',
                 '--max-time', '8', '--max-filesize', '12582912', '--interface', 'if!'+DEV,
                 '--resolve', MIRROR+':443:'+ip, '--output', str(dest), '--write-out',
                 '%{http_code} %{ssl_verify_result} %{remote_ip}', url, timeout=10)
    require(result == '200 0 '+ip and dest.stat().st_size > 0)


def tree(ip, directory, row):
    # The signed index and its package closure travel via the bound sockets.
    # apk's own dependency resolution and installation have NO network access.
    repo = directory / 'repo'
    dest = repo / 'aarch64'
    root = directory / 'db'
    root.mkdir()
    dest.mkdir(parents=True)
    download(ip, 'APKINDEX.tar.gz', dest/'APKINDEX.tar.gz')
    row['https'] = True
    args = ['apk', '--root', str(root), '--keys-dir', '/etc/apk/keys',
            '--arch', 'aarch64', '--no-network', '--no-cache',
            '--repositories-file', '/dev/null', '-X', str(repo)]
    urls = run(*args, '--simulate', 'fetch', '--recursive', '--url', 'tree').splitlines()
    require(1 <= len(urls) <= 5)
    for url in urls:
        name = url.rsplit('/', 1)[-1]
        require(re.fullmatch('[A-Za-z0-9.+_-]{1,120}\\.apk', name))
        download(ip, name, dest/name)
    run(*args, '--usermode', '--initdb', '--no-scripts', 'add', 'tree')
    run(str(root/'usr/bin/tree'), '--version')


def probe():
    row = dict.fromkeys(('controller', 'driver', 'interface', 'associated', 'dhcp', 'route',
                         'dns', 'https', 'tree', 'traffic', 'irq', 'ok'), False)
    row['transport'] = True
    try:
        hardware(row)
        row['associated'] = run('nmcli', '-g', 'GENERAL.STATE', 'device', 'show', DEV).split()[0] == '100'
        require(row['associated'])
        row['dhcp'] = bool(run('nmcli', '-g', 'DHCP4.OPTION', 'device', 'show', DEV))
        require(row['dhcp'])
        irq = irq_count()
        rx, tx = counters()
        addr = lookup()
        row['dns'] = True
        row['route'] = json.loads(run('ip', '-4', '-j', 'route', 'get', addr))[0]['dev'] == DEV
        require(row['route'] and run('stat', '-f', '-c', '%T', '/run') == 'tmpfs')
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            require(run('stat', '-f', '-c', '%T', tmp) == 'tmpfs')
            tree(addr, Path(tmp), row)
            row['tree'] = True
        end_rx, end_tx = counters()
        row['traffic'] = end_rx > rx and end_tx > tx
        row['irq'] = irq_count() > irq
        hardware(row)
        row['ok'] = all(v for k, v in row.items() if k != 'ok')
    except Exception:
        pass
    print(json.dumps(row, sort_keys=True))


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    require(ctypes.CDLL(None).prctl(4, 0, 0, 0, 0) == 0)
    os.umask(0o077)
    if sys.argv[1:] == ['receive']:
        accept()
    elif sys.argv[1:] == ['import']:
        submit()
    elif sys.argv[1:] == ['probe']:
        probe()
    elif sys.argv[1:] == ['present']:
        hardware({})
        print('READY')


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('UNAVAILABLE')
