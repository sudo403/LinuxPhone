"""Build a de-identified report from historical journals. Does not forecast."""
import argparse
from collections import Counter
import json
from pathlib import Path
import statistics
import time
import resource
import replay
from shadow import Shadow, WINDOWS, ZONES
from telemetry import records

BASE=Path(__file__).parent
ACTIONS='NATIVE WATCH HOLD SUSTAINED STOP INVALID'.split()


def frame(b):
    return dict(us=round(b['t']*1e6),now_us=round(b['h']*1e6),proxy='sensor' not in b,
                unit='mC',limited=b['limited'],
                zones={z:round(b[z]*1000) if b[z] is not None else None for z in ZONES})


def convert(session, index):
    s=Shadow()
    rows=[]
    counts=Counter()
    for b in session['s']:
        r=s.step(frame(b))
        counts[r['action']]+=1
        stats=[]
        for z in ZONES:
            v=r['zones'].get(z,{})
            stats.append([b[z],v.get('ema'),v.get('dC_s'),v.get('span_us'),
                          *[v.get('mean',{}).get(w) for w in WINDOWS],
                          *[v.get('maximum',{}).get(w) for w in WINDOWS]])
        why=' '.join(k+'='+','.join(r[k]) for k in ('hard','hot','slow','fast','faults') if r[k])
        rows.append([b['t'],b['A'],ACTIONS.index(r['action']),b['cooling'],b['limited'],
                     b['reason'],[b['freq'][i] for i in (0,4,6)]+[b['gpu_MHz']],b['gpu_busy'],
                     r['now_us']-r['us'] if 'sensor'in b else None,why,stats])
    # Flight has four sensors only. Run their rate analysis on their own clock.
    fast=Shadow()
    flight=[]
    for f in session['flight']:
        t=round(f[0]*1e6)
        r=fast.step(dict(us=t,now_us=t,unit='mC',
                    zones={k:round(v*1000) if v is not None else None for k,v in zip(ZONES,f[1:5])}))
        flight.append([f[0],f[9],f[10],f[11],*f[1:5],','.join(r['fast'])])
    policy=[[t,i,request,actual,cur,error,state] for t,i,request,actual,cur,error,state,*_ in session['ops']]
    name=f"{index:02} {session['version']} · {session['mode']}"
    peak=max(rows,key=lambda r:r[-1][0][0])
    line=f"|{name}|{len(rows)}|{sum(r[8] is not None for r in rows)}|{peak[-1][0][0]:g}|{ACTIONS[peak[2]]}|"
    line+='|'.join(str(counts[k]) for k in ACTIONS)+f"|{session['end']}|"
    return dict(name=name,rows=rows,flight=flight,policy=policy),line


def bench(logs):
    frames=[f for path in sorted(logs.glob('ni.*/*/events.jsonl'))
            for f in records(path.open())]
    durations=[]
    size=0
    n=0
    ops=[]
    counts=Counter()
    for f in frames:
        if 'loss' in f:
            counts[f['loss']]+=1
        else:
            ops.extend(f['telemetry']['policies'])
    for _ in range(3):
        observer=Shadow()
        for f in frames:
            if 'loss' in f:
                observer=Shadow()
                continue
            start=time.thread_time_ns()
            out=observer.step(f)
            size+=len(json.dumps(out,separators=(',',':')))+1
            durations.append((time.thread_time_ns()-start)/1000)
            n+=1
    print('heartbeat, policy, clock alarms, loss events',n//3,len(ops),
          sum(bool(p.get('clock_error')) for p in ops),counts)
    print('mean, median, p95 CPU us, B/record, KiB peak RSS (incl input)',
          *[round(x,2) for x in (statistics.mean(durations),statistics.median(durations),
            statistics.quantiles(durations,n=100)[94],size/n,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('logs',type=Path)
    p.add_argument('--out',type=Path,default=BASE)
    p.add_argument('--bench',action='store_true')
    args=p.parse_args()
    if args.bench:
        bench(args.logs)
        raise SystemExit()
    sessions=replay.load(args.logs)
    assert sessions
    data,lines=zip(*(convert(s,i) for i,s in enumerate(sessions,1)))
    for line in lines:
        print(line)
    payload=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    html=(BASE/'template.html').read_text().replace('/*DATA*/',payload)
    (args.out/'index.html').write_text(html)
