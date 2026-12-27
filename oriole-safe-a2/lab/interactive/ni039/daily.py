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


def busy_samples(kernel):
    # Values come from tasks.h, not argv or arbitrary process labels.
    pattern=re.compile(r'\d+,\d+,\d+,[^;]*;NI044 task us=(\d+) dt=(\d+) pid=(\d+) start=(\d+) '
        r'exe=([A-Za-z0-9_. -]{1,32}) comm=([A-Za-z0-9_. -]{1,15}) ppid=(\d+) group=(\d+) threads=(\d+) '
        r'ticks=(\d+) delta=(\d+) hz=(\d+) rssKiB=(\d+) top=(\d+)/([A-Za-z0-9_. -]{1,32})/(\d+),(\d+)/([A-Za-z0-9_. -]{1,32})/(\d+)')
    for line in kernel:
        m=pattern.fullmatch(line)
        if not m:
            continue
        keys='us dt pid start exe comm ppid group threads ticks delta hz rssKiB'.split()
        row={name:(s if name in ('exe','comm') else int(s)) for name,s in zip(keys,m.groups())}
        if not row['dt'] or not row['hz'] or not row['start']:
            continue
        scale=1e8/(row['dt']*row['hz'])
        row.update(cpu_pct=round(row['delta']*scale,1),
                   hot=[dict(tid=int(m[i]),label=m[i+1],cpu_pct=round(int(m[i+2])*scale,1))
                        for i in (14,17) if int(m[i])])
        yield row


def supplement(folder,rows,thermal,detail):
    path=ev.stream(folder)
    flight,invalid=fast(path)
    policies,life=ev.stability351.wire_records(path)
    loss=(folder/'collector-failed').exists()
    usb=0
    with path.open() as f:
        for event in ev.records(f):
            if event.get('loss')=='USB':
                usb+=1
            if event.get('loss') not in (None,'USB'):
                loss=True
    kmsg=folder/'phone-kmsg.txt'
    kernel=kmsg.read_text(errors='replace').splitlines() if kmsg.is_file() and not kmsg.is_symlink() else []
    end=termination(life,loss,kernel)
    times=sorted({r[0] for r in rows})
    gaps=[[a,b] for a,b in zip(times,times[1:]) if b-a>1500000]
    reasons=folder/'reasons-complete.log'
    hints=[]
    if reasons.is_file() and not reasons.is_symlink():
        hints=[s for s in reasons.read_text(errors='replace').splitlines() if s in
               ('ro.boot.bootreason=watchdog,apc,early','sys.boot.reason=watchdog')]
    thermal.update(heartbeat_gaps_us=gaps,usb_losses=usb,transport_loss=loss,
                   bootreason_hints=hints,supervisor_reasons=sorted({r['return_reason'] for r in life if r.get('return_reason')}))
    busy=list(busy_samples(kernel))
    detail['busy_processes']=busy
    thermal['cpu_bursts']=sorted(busy,key=lambda v:v['cpu_pct'],reverse=True)[:5]
    series={}
    controls={}
    for i,z in enumerate(FAST+('isp','tpu','bat')):
        stream=dict((r[0],r[1][z]) for r in rows if type(r[1].get(z)) is int)
        use_fast=i<len(FAST) and bool(flight)
        if use_fast:
            stream.update((t,v[i]) for t,v in flight)
        spikes=[(t,v) for t,key,v in end.get('critical',[]) if key==z]
        if not stream and not spikes:
            continue
        threshold=70000 if i<3 else (42000 if z=='bat' else ev.zone_guards()[z])
        if stream:
            info,series[z]=statistics(sorted(stream.items()),600000 if use_fast else 1500000,threshold)
            info['source']='N32 flight + heartbeat' if use_fast else 'heartbeat'
        else:
            info,series[z]=dict(source='no periodic samples',samples=0,peak_mC=None,threshold_mC=threshold),[]
        if spikes:
            # Isolated IRQ temperatures have no known duration.
            info['periodic_peak_mC']=info['peak_mC']
            info['peak_mC']=max([info['peak_mC'] or 0]+[v for _,v in spikes])
            info['source']+=' + kernel critical (peak only)'
            series[z].extend([t,v,None,None] for t,v in spikes)
            series[z].sort(key=lambda r:r[0])
        thermal['zones'].setdefault(z,{}).update(info)
    for cpu in (0,4,6):
        batch=[p for p in policies if p['policy_id']==cpu and not p['error'] and not p.get('wire_conflict')]
        controls[str(cpu)]=[[p['mono_us'],p['actual_frequency'],p['actual_max']] for p in batch]
    thermal['cpu_kHz']={k:dict(current_peak=max((v[1] for v in seq),default=None),
                             ceilings=sorted({v[2] for v in seq})) for k,seq in controls.items()}
    irq=[]
    for line in kernel:
        m=re.match(r'^\d+,\d+,(\d+),[^;]*;.*NI04 TMU IRQ bank=(\d+)',line)
        if m:irq.append(list(map(int,m.groups())))
    thermal.update(irq_observed=len(irq),invalid_flight=invalid,termination=end,flight_samples=len(flight))
    detail.update(temperature_us_mC_mean5_mean30=series,cpu_us_current_ceiling_kHz=controls,
                  irq_us_bank=irq)
    return end
