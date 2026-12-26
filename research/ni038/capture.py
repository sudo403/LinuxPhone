"""Single read-only metadata snapshot. No temperature, debugfs or trace controls."""
import argparse
import json
import re
import time
from pathlib import Path
from topology import CPU


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def integer(path):
    try:
        return int(read(path))
    except (ValueError, TypeError):
        return None


def capture(root):
    start=time.monotonic_ns()//1000
    base=root/'sys/class/thermal'
    zones,cooling,cpu,opp={},{},{},{}
    irq={}
    faults=[]
    for d in base.glob('thermal_zone[0-9]*'):
        kind=read(d/'type') or d.name
        key='bat' if kind=='max170xx_battery' else kind.removesuffix('-thermal')
        links=[]
        for link in d.glob('cdev[0-9]*'):
            if not re.fullmatch('cdev[0-9]+',link.name):
                continue
            i=integer(d/(link.name+'_trip_point'))
            links.append(dict(type=read(link/'type'),index=i,trip=read(d/f'trip_point_{i}_type'),
                              mC=integer(d/f'trip_point_{i}_temp')))
        if key in zones:
            faults.append('duplicate:'+key)
        zones[key]=dict(policy=read(d/'policy'),links=links,budget_mW=integer(d/'sustainable_power'))
    for d in base.glob('cooling_device[0-9]*'):
        name=read(d/'type') or d.name
        if name in cooling:
            faults.append('duplicate:'+name)
        cooling[name]=dict(state=integer(d/'cur_state'),max=integer(d/'max_state'))
    for name,i in CPU.items():
        d=root/f'sys/devices/system/cpu/cpufreq/policy{i}'
        cpu[name]=dict(governor=read(d/'scaling_governor'),max_khz=integer(d/'scaling_max_freq'),
                       cur_khz=integer(d/'scaling_cur_freq'),driver=read(d/'scaling_driver'))
        opp[name]=sorted(map(int,(read(d/'scaling_available_frequencies') or '').split()))
    d=root/'sys/class/devfreq/1c500000.gpu'
    opp['g3d']=sorted(int(x)//1000 for x in (read(d/'available_frequencies') or '').split())
    gpu={k:integer(d/k) for k in ('cur_freq','min_freq','max_freq','target_freq','polling_interval')}
    gpu.update(runtime=read(d/'device/power/runtime_status'),governor=read(d/'governor'))
    stats=read(d/'trans_stat') or ''
    total=re.search(r'Total transition\s*:\s*(\d+)',stats)
    gpu['transitions']=int(total[1]) if total else None
    gpu['residency_ms']={f:int(ms) for f,ms in re.findall(r'^[* ]\s*(\d+):.*?\s+(\d+)$',stats,re.M)}
    for line in (read(root/'proc/interrupts') or '').splitlines():
        m=re.match(r'\s*(\d+):((?:\s+\d+)+)\s+.*tmu',line,re.I)
        if m:
            irq[m[1]]=sum(map(int,m[2].split()))
    return dict(start_us=start,us=time.monotonic_ns()//1000,irq=irq,zones=zones,cpu=cpu,opp_khz=opp,
                gpu=gpu,cooling=cooling,capture_faults=faults)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path,help='root of the exported fixture')
    print(json.dumps(capture(p.parse_args().root)))
