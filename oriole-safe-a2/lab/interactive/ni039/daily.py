"""Report-only decoding of the existing NI-04 wire. Never used to authorize boot."""
import base64
import json
import re
from . import evidence as ev

from lab.interactive.diagnosis35 import termination

FAST = ('big','mid','little','g3d')


def fast(path):
    # The stream includes history retransmissions. Same timestamps must agree.
    series={}
    rejects=set()
    tail=b''
    with path.open() as f:
        for line in f:
            event=json.loads(line)
            if event['source']=='event' and event.get('text','').startswith(('connected','disconnected')):
                tail=b''
            if event['source']!='phone':
                continue
            raw=base64.b64decode(event['raw'],validate=True) if 'raw' in event else event['text'].encode()
            lines=(tail+raw).split(b'\n')
            tail=lines.pop()[-8192:]
            for part in lines:
                if not part.startswith(b'N32 flight '):
                    continue
                r=ev.report.perf32(dict(source='performance',text=part.decode(errors='replace')))
                if not r or r['us']<=0:
                    continue
                t=r['us']
                values=(r['big'],r['mid'],r['little'],r['gpu'])
                if not all(0<=v<=150000 for v in values) or series.setdefault(t,values)!=values:
                    rejects.add(t)
    return [(t,series[t]) for t in sorted(series.keys()-rejects)],len(rejects)


def statistics(points,gap,threshold):
    from .summary import sample_log
    pairs=list(zip(points,points[1:]))
    valid=[(a[1],b[0]-a[0]) for a,b in pairs if 0<b[0]-a[0]<=gap]
    duration=sum(dt for v,dt in valid)
    rows=list(sample_log(([t,{'v':v}] for t,v in points),gap))
    trace=[[r[0],r[1]['v'],r[-1].get('5',{}).get('v'),r[-1].get('30',{}).get('v')] for r in rows]
    return dict(peak_mC=max(v for _,v in points),samples=len(points),
                mean_mC=round(sum(v*dt for v,dt in valid)/duration) if duration else None,
                max_mean5_mC=max((r[2] for r in trace if r[2] is not None),default=None),
                max_mean30_mC=max((r[3] for r in trace if r[3] is not None),default=None),
                gap_count=len(pairs)-len(valid),coverage_s=round(duration/1e6,3),
                threshold_mC=threshold,at_or_above_s=round(sum(dt for v,dt in valid if v>=threshold)/1e6,3)),trace


def supplement(folder,rows,thermal,detail):
    path=ev.stream(folder)
    flight,invalid=fast(path)
    policies,life=ev.stability351.wire_records(path)
    loss=(folder/'collector-failed').exists()
    with path.open() as f:
        for event in ev.records(f):
            if event.get('loss') not in (None,'USB'):
                loss=True
    end=termination(life,loss)
    series={}
    controls={}
    for i,z in enumerate(FAST+('isp','tpu','bat')):
        stream=dict((r[0],r[1][z]) for r in rows if type(r[1].get(z)) is int)
        use_fast=i<len(FAST) and bool(flight)
        if use_fast:
            stream.update((t,v[i]) for t,v in flight)
        if not stream:
            continue
        threshold=70000 if i<3 else (42000 if z=='bat' else ev.zone_guards()[z])
        info,series[z]=statistics(sorted(stream.items()),600000 if use_fast else 1500000,threshold)
        info['source']='N32 flight + heartbeat' if use_fast else 'heartbeat'
        thermal['zones'].setdefault(z,{}).update(info)
    for cpu in (0,4,6):
        batch=[p for p in policies if p['policy_id']==cpu and not p['error'] and not p.get('wire_conflict')]
        controls[str(cpu)]=[[p['mono_us'],p['actual_frequency'],p['actual_max']] for p in batch]
    thermal['cpu_kHz']={k:dict(current_peak=max((v[1] for v in seq),default=None),
                             ceilings=sorted({v[2] for v in seq})) for k,seq in controls.items()}
    irq=[]
    kmsg=folder/'phone-kmsg.txt'
    if kmsg.is_file():
        for line in kmsg.read_text(errors='replace').splitlines():
            m=re.match(r'^\d+,\d+,(\d+),[^;]*;.*NI04 TMU IRQ bank=(\d+)',line)
            if m:irq.append(list(map(int,m.groups())))
    thermal.update(irq_observed=len(irq),invalid_flight=invalid,termination=end,flight_samples=len(flight))
    detail.update(temperature_us_mC_mean5_mean30=series,cpu_us_current_ceiling_kHz=controls,
                  irq_us_bank=irq)
    return end
