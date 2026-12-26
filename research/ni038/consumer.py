"""Isolated host process. Optional input watchdog runs only on the laptop."""
import json
import os
import select
import sys
import time
from shadow import Shadow, GAP, ZONES
from telemetry import records


def watched(fd):
    buf=b''
    deadline=time.monotonic_ns()+GAP*1000
    while True:
        remaining=(deadline-time.monotonic_ns())/1e9
        if remaining<=0 or not select.select([fd],[],[],remaining)[0]:
            yield '{"source":"event","text":"disconnected timeout"}'
            return
        chunk=os.read(fd,65536)
        if not chunk:
            if buf:
                yield '{'
            return
        buf+=chunk
        if len(buf)>2**22:
            yield '{'
            return
        lines=buf.split(b'\n')
        buf=lines.pop()
        for line in lines:
            yield line
        deadline=time.monotonic_ns()+GAP*1000


def consume(lines):
    observer=Shadow()
    fast=Shadow()
    last=-1
    for f in records(lines):
        if 'loss' in f:
            observer,fast,last=Shadow(),Shadow(),-1
            yield dict(action='INVALID',faults=[f['loss']],trailing=f.get('trailing_policies'))
            continue
        out=observer.step(f)
        alerts=[]
        for p in f['telemetry']['policies']:
            if p.get('clock_error'):
                alerts.append('policy-clock')
            if p['errno'] or p.get('state')==3:
                alerts.append('policy-error')
            if p.get('state')==1 and (p.get('duration_us') or 0)>1000000:
                alerts.append('QoS-timeout')
        out['policy_alerts']=sorted(set(alerts))
        out['flight']=[]
        for row in f['telemetry'].pop('flight',[]):
            t=row[0]
            if t<=last:  # rolling ring exported more than once
                continue
            last=t
            r=fast.step(dict(us=t,now_us=t,unit='mC',proxy=True,
                             zones=dict(zip(ZONES[:4],row[1:5]))))
            out['flight'].append(dict(us=t,level=row[9],why=row[11],fast=r['fast'],
                                      hard=r['hard'],faults=r['faults'],hot=r['hot']))
        yield out


if __name__=='__main__':
    for row in consume(watched(0) if '--live' in sys.argv else sys.stdin):
        print(json.dumps(row,separators=(',',':'),allow_nan=False),flush=True)
