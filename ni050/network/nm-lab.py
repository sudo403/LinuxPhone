"""Run only through nm-lab.sh with private /run, system bus, /sys and veth."""
import os
from pathlib import Path
import subprocess as sp
import sys
import time

import dbus
from lab.interactive.host03 import session as net

if os.readlink('/proc/self/ns/net')==os.environ['PREVIOUS'] or os.getuid()!=0:
    raise SystemExit('namespace required')


def out(*args):
    return sp.check_output(args,text=True,timeout=4).strip()


def wait(test,label):
    for _ in range(100):
        if test():return
        time.sleep(.1)
    raise TimeoutError(label)


def activate():
    bus=dbus.SystemBus(private=True)
    mgr=dbus.Interface(bus.get_object(net.NM,'/org/freedesktop/NetworkManager'),net.NM)
    path=mgr.GetDeviceByIpIface('usbtest',timeout=3)
    req=net.settings('usbtest')
    profile,active,_=mgr.AddAndActivateConnection2(req,path,'/',
                                {'persist':'volatile','bind-activation':'dbus-client'},timeout=10)
    saved=dbus.Interface(bus.get_object(net.NM,profile),net.NM+'.Settings.Connection').GetSettings(timeout=3)
    net.check_profile(saved,req)
    return bus


def clean():
    return (not out('ip','route') and not out('nft','list','tables')
            and 'nura-ni03' not in out('nmcli','-t','-f','NAME','connection','show'))


def active():
    return (bool(out('ip','route')) and net.ready('usbtest') and net.default_safe('usbtest') and
            'masquerade' in out('nft','list','ruleset') and
            'nura-ni03' in out('nmcli','-t','-f','NAME','connection','show','--active'))


def watch_current():
    # Exercise the exact function embedded in the Nura service script,
    # substituting the VM's Ethernet interface and temporary profile.
    src=Path('/project/lab/interactive/host03/overlay/usr/local/sbin/nura-usb').read_text()
    body=src[src.index('profile_active() {'):src.index('while kill -0 "$child"')]
    script='iface=usbtest; ifindex=$1; uuid=$2\n'+body+'profile_active\n'
    index=Path('/sys/class/net/usbtest/ifindex').read_text().strip()
    uuid=out('nmcli','-g','connection.uuid','con','show','id','nura-ni03')
    def check(value=index):
        return sp.run(['sh','-c',script,'sh',value,uuid],timeout=12).returncode==0
    assert check() and not check('0')
    return check


def check_stale():
    script=Path('/project/lab/interactive/host03/overlay/usr/local/sbin/nura-usb').read_text()
    block=script[script.index('owner=/run/nura-usb.owner'):script.index('uuid=$(cat /proc/sys/kernel/random/uuid)')]
    path=Path('/run/nura-usb.owner')
    def reclaim(uid):
        path.write_text(uid+'\n')
        return sp.run(['sh','-eu','-c',block],timeout=15).returncode==0
    def add(name):
        out('nmcli','con','add','save','no','type','ethernet','ifname','usbtest',
            'con-name',name,'connection.autoconnect','no')
        return out('nmcli','-g','connection.uuid','con','show','id',name)
    foreign=add('fixture')
    assert not reclaim('incomplete')
    assert not reclaim(foreign)
    assert out('nmcli','-g','connection.id','con','show','uuid',foreign)=='fixture'
    out('nmcli','con','delete','uuid',foreign)
    assert reclaim(foreign) and not path.exists()  # vanished with daemon
    old=add('nura-ni03')
    own=add('nura03')
    assert reclaim(own) and not path.exists()
    assert out('nmcli','-g','connection.id','con','show','uuid',old)=='nura-ni03'
    out('nmcli','con','delete','uuid',old)
    assert not out('nmcli','-t','-f','NAME','con','show').startswith('nura')
    print('PASS Nura stale UUID cleanup, missing and foreign profiles, malformed marker',flush=True)


def start():
    daemon=sp.Popen(['NetworkManager','--no-daemon','--config=/etc/NetworkManager/NetworkManager.conf'],
                    stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    wait(lambda:sp.run(['nmcli','-t','general'],capture_output=True,timeout=2).returncode==0,'NM start')
    return daemon


def link():
    out('ip','link','add','usbtest','address',net.MAC,'type','veth','peer','name','peer')
    out('ip','link','set','peer','up')
    time.sleep(.6)


if len(sys.argv)==2 and sys.argv[1]=='--client':
    client=activate()
    time.sleep(60)
else:
    if set(os.listdir('/sys/class/net'))!={'lo'}:raise SystemExit('nonempty network')
    forward=Path('/proc/sys/net/ipv4/ip_forward')
    initial=forward.read_text()
    daemon=start()
    try:
        link()
        assert clean()
        check_stale()
        bus=activate()
        wait(active,'shared')
        nat = out('nft','-n','list','table','ip','nm-shared-usbtest')
        assert '10.77.0.0/29 ip daddr != 10.77.0.0/29 masquerade' in nat
        print('PASS NM table and NAT predicate used by forward51',flush=True)
        check=watch_current()
        bus.close()
        wait(clean,'close')
        assert not check()
        print('PASS Nura service detects changed ifindex and lost UUID',flush=True)
        print('PASS real NM volatile profile, route and masquerade creation and removal',flush=True)
        with sp.Popen([sys.executable,'-B',__file__,'--client']) as proc:
            try:wait(active,'runner')
            finally:proc.kill()
        wait(clean,'SIGKILL')
        print('PASS SIGKILL of D-Bus owner removes connection, route and nftables',flush=True)
        bus=activate()
        wait(active,'link up')
        out('ip','link','del','usbtest')
        wait(clean,'link gone')
        bus.close()
        link()
        bus=activate()
        wait(active,'new ifindex')
        print('PASS veth removed and recreated, new shared lease',flush=True)
        daemon.terminate()
        daemon.wait(timeout=5)
        bus.close()
        daemon=start()
        time.sleep(1)
        print('NM restart',bool(out('ip','route')),bool(out('nft','list','tables')),
              'nura-ni03' in out('nmcli','-t','-f','NAME','connection','show'),flush=True)
        wait(clean,'restart')
        bus=activate()
        wait(active,'restart activation')
        bus.close()
        wait(clean,'restart cleanup')
        print('PASS NM restart and new volatile profile',flush=True)
        print('ip_forward',initial.strip(),forward.read_text().strip())
        assert initial==forward.read_text()
    finally:
        daemon.terminate()
        daemon.wait(timeout=6)
