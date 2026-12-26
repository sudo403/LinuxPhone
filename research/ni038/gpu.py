"""Offline trace interpretation, never writes tracefs."""
import argparse
import json
import re
from pathlib import Path


def events(text):
    for line in text.splitlines():
        m=re.search(r'(\d+\.\d+): (devfreq_monitor|devfreq_frequency|irq_handler_entry|thermal_temperature|cdev_update): (.*)',line)
        if not m:
            continue
        stamp,kind,payload=m.groups()
        row=dict(us=round(float(stamp)*1e6),event=kind)
        if kind.startswith('devfreq'):
            if '1c500000.gpu' not in payload:
                continue
            row.update({k:int(x) for k,x in re.findall(r'(\w+)=\s*(\d+)\b',payload)})
        elif kind=='irq_handler_entry':
            if 'tmu' not in payload.lower():
                continue
            row.update(irq=int(re.search(r'irq=(\d+)',payload)[1]))
        else:
            row.update({k:int(x) for k,x in re.findall(r'(\w+)=(-?\d+)\b',payload)})
        yield row


def diagnose(a,b,trace):
    if a['us']>=b['us']:
        return ['chronology']
    interval=[x for x in trace if a['us']<=x['us']<=b['us']]
    m=[x for x in interval if x['event']=='devfreq_monitor']
    f=[x for x in interval if x['event']=='devfreq_frequency']
    before,after=a['gpu'],b['gpu']
    if any(x.get('cur_freq') is None or x.get('max_freq') is None for x in (before,after)):
        return ['devfreq-unavailable']
    results=[]
    if any(x.get('governor')!='simple_ondemand' for x in (before,after)):
        results.append('check-governor')
    if after.get('runtime')=='suspended':
        results.append('PM-suspended-at-end')
    x,y=before.get('transitions'),after.get('transitions')
    if None not in (x,y) and y<x:
        return ['counter-reset']
    if f or (None not in (x,y) and y>x):
        results.append('devfreq-transition')
        if before['cur_freq']==after['cur_freq']:
            results.append('endpoint-alias')
    if any(x.get('clk_hz') is not None and x.get('runtime')=='active' and
           x['clk_hz']!=x['cur_freq'] for x in (before,after)):
        results.append('clock-mismatch-check-latency')
    if after['max_freq']<=151000000:
        results.append('check-QoS-limit')
    loads=[r['load'] for r in m if 'load' in r]
    if not loads:
        results.append('no-monitor-evidence')
    elif min(loads)<0 or max(loads)>100:
        results.append('invalid-load')
    elif max(loads)<=40:
        results.append('low-window-load')
    elif max(loads)>45 and not f and x is not None and y==x and after['cur_freq']<after['max_freq']:
        results.append('inspect-governor-PM-OPP-ACPM')
    return results or ['inconclusive']


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('before','after','trace'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    rows=list(events(a.trace.read_text()))
    print(json.dumps(dict(events=rows,findings=diagnose(json.loads(a.before.read_text()),
                                                     json.loads(a.after.read_text()),rows))))
