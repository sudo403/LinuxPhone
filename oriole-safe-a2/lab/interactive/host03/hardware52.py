"""Bounded hardware observations. The ACM watchdog never calls SSH."""
import json
import re
import subprocess as sp


def audio(net):
    try:
        p=sp.run(['/usr/bin/ssh','-T',*net.options(),net.target(),'/usr/local/bin/nura-audio-status'],
                 stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=16,check=True)
        if len(p.stdout)>2048: return {}
        result=json.loads(p.stdout)
        if (type(result) is dict and all(re.fullmatch('[a-z0-9_]{1,32}',k) and
                type(v) in (bool,int) and -1<=v<=100000 for k,v in result.items())):
            return result
    except Exception:
        pass
    return {}


def run(owner,net,already):
    radio=getattr(owner,'radio52',False)
    stats={}
    if radio:
        from ni050.wifi import wlan52
        if not already:
            probe=owner.net39.get('probe',{})
            owner.net39['initial_usb_verified']=bool(owner.net39.get('verified')
                and probe.get('usb_route') and probe.get('extended',{}).get('kernel_org',{}).get('usb_route'))
            profile=owner.selection52
            owner.selection52=None
            owner.net39.update(wlan52.provision(profile,net))
            owner.record('Wi-Fi · '+owner.net39['profile'])
        if owner.cancel.is_set():return
        stats['wlan']=wlan52.probe(net)
        owner.record('Wi-Fi · '+('проверен отдельный маршрут' if stats['wlan'].get('ok') else 'нет полного подтверждения'))
        from ni050.bluetooth import status
        if not owner.cancel.is_set():stats['bluetooth']=status.probe(net)
    if owner.cancel.is_set():return
    stats['audio']=audio(net)
    if not owner.cancel.is_set():stats['sensors']=sensors(net)
    owner.net39['hardware52']=stats
    owner.record('HARDWARE52 '+json.dumps(stats,sort_keys=True))


def sensors(net):
    from pathlib import Path
    try:
        payload=Path(__file__).with_name('devices52.py').read_bytes()
        p=sp.run(['/usr/bin/ssh','-T',*net.options(),net.target(),'/usr/bin/python3 -IB -'],
                 input=payload,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=13,check=True)
        data=json.loads(p.stdout)
        if isinstance(data,dict) and len(p.stdout)<2000 and all(
                re.fullmatch('[a-z_]{1,32}',k) and type(v) in (bool,int) and -(1<<31)<=v<(1<<31)
                for k,v in data.items()):
            return data
    except Exception:
        pass
    return {}


def review(directory):
    kernel=directory/'phone-kmsg.txt'
    if kernel.is_file():
        outcomes=re.findall(r';NI052 DHD rc=(-?\d{1,4})$',kernel.read_text(errors='replace'),re.M)
        if outcomes:print('DHD · результат загрузчика',int(outcomes[-1]))
        for subsystem,kind in sorted(set(re.findall(r';NI052 (BT|WLAN|PCIe) ([a-z-]{1,24})$',
                kernel.read_text(errors='replace'),re.M))):
            print('Ядро ·',subsystem,kind)
    events=[]
    messages=directory/'desktop.log'
    if not messages.is_file():return
    for line in messages.read_text(errors='replace').splitlines():
        if ' HARDWARE52 {' not in line:continue
        try:
            events.append(json.loads(line.split(' HARDWARE52 ')[-1]))
        except ValueError:
            continue
    if not events:return
    for tag,keys in [('wlan','controller driver interface associated dhcp route dns https tree traffic irq ok'),
                     ('bluetooth','uart16_bound serdev_bound hci_count hci_uart16 rfkill_count soft_blocked hard_blocked adapter powered'),
                     ('audio','bluez_active hci_count bt_powered bt_paired bt_connected pipewire_pulse wireplumber a2dp_sinks a2dp_default relay_default graph_errors'),
                     ('sensors','upower battery_exported capacity charge_full charge_full_design brightness brightness_max rotate_lock ambient accel anglvel illuminance')]:
        row=events[-1].get(tag,{})
        print(tag,' '.join(k+'='+str(row[k]) for k in keys.split() if type(row.get(k)) in (bool,int)) or 'нет данных')
    states=[e['wlan']['associated'] for e in events if 'associated' in e.get('wlan',{})]
    if states:
        print('Наблюдений Wi-Fi',len(states),'· все проверки одновременно',sum(e.get('wlan',{}).get('ok') is True for e in events),
              '· переходов в подключённое состояние',sum(not a and b for a,b in zip(states,states[1:])))
