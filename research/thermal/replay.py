"""Offline, stdlib only. Never invoke device tools or read sysfs."""
import argparse
import base64
import json
import math
import re
from pathlib import Path
from statistics import fmean

BASE = Path(__file__).parent
Z = 'big mid little g3d isp tpu'.split()
W = (1, 3, 5, 10, 30, 60)
CAPS = [(1803,1999,1745), (1328,1491,1277), (1098,1197,851), (738,799,500)]
CDEVS = ['cpufreq-cpu0','cpufreq-cpu4','cpufreq-cpu6','devfreq-1c500000.gpu']


def number(v, scale=1):
    if v is None or int(v) == -99999999:
        return None
    return int(v) / scale if scale != 1 else int(v)


def cluster(values):
    return [round(fmean(values[a:b]), 2) if all(x is not None and x >= 0 for x in values[a:b])
            else None for a,b in [(0,4),(4,6),(6,8)]]


def read_session(d):
    name = d.name[3:]
    path = next(d.glob('*/events.jsonl'))
    beats, detail, flights, heat, ops, extra = [], [], {}, {}, {}, {}
    start = None
    progress, gov, runtime, budgets = set(), [], [], {}
    tail = ""
    for line in path.read_text().splitlines():
        e = json.loads(line)
        if e['source']=='event' and e['text'].startswith(('connected ','disconnected ')):
            tail = ''
        if e['source'] != 'phone':
            continue
        if start is None:
            start = e['monotonic_ns']
        rx = round((e['monotonic_ns'] - start) / 1e9, 6)
        chunk = base64.b64decode(e['raw']).decode(errors='replace') if 'raw' in e else e['text']
        lines = (tail + chunk).split('\n')
        tail = lines.pop()
        for s in lines:
            if s.startswith('NURA NI-0') and ' beat=' in s and ' big=' in s:
                f = dict(re.findall(r'(\w+)=([-0-9,]+)', s))
                cpu = [number(v) for v in f['cpu'].split(',')]
                freq = [number(v) for v in f['MHz'].split(',')]
                b = {k:number(f.get(k)) for k in ('beat','reason','limited','mW','mV','mA','charging',
                     'online','gpu_MHz','gpu_busy','cooling','battery','contacts','app')}
                b.update({k:number(f[k],1000) for k in Z})
                b.update(h=int(f['uptime_ms'])/1000, bat=number(f['dC'],10), freq=freq,
                         cpu=cpu, load=cluster(cpu), rx=rx)
                beats.append(b)
            elif s.startswith('NI031 '):
                fields = dict(re.findall(r'(mono_ms|soc_mC|batt_dC)=(-?\d+)',s))
                if len(fields)==3:
                    progress.add((int(fields['mono_ms'])/1000,number(fields['soc_mC'],1000),number(fields['batt_dC'],10)))
            elif s.startswith('NURA DETAIL PM '):
                v=s.split('=')[-1]
                if v in ('ondemand','schedutil','simple_ondemand'):
                    gov.append(v)
                if v in ('active','suspended'):
                    runtime.append(v)
            elif s.startswith('N32 budget '):
                a=list(map(int,s.split()[2:]))
                budgets[a[0]]=[a[0]/1e6,*a[6:12]]
            elif s.startswith('N32 limits ') and beats:
                m,lim,reason,stamp = map(int,s.split()[2:])
                if stamp > 0:
                    beats[-1].update(sensor=stamp/1e6,mask=m)
            elif s.startswith('NURA DETAIL THERMAL '):
                _,_,_,node,kind,v = s.split()
                kind = kind[5:]
                if kind in CDEVS or kind in [x+'-thermal' for x in Z]+['max170xx_battery']:
                    key = kind if kind in CDEVS else ('bat' if kind.startswith('max') else kind.split('-')[0])
                    detail.append([rx,key,number(v.split('=')[1],1 if key in CDEVS else 1000)])
            elif s.startswith('N32 flight '):
                a = list(map(int,s.split()[2:]))
                flights[a[0]] = [a[0]/1e6,*[number(v,1000) for v in a[1:5]],*a[5:8],
                                 number(a[8],1000000),a[9],a[10]/1000,a[11],*cluster(a[12:20])]
            elif s.startswith('N32 thermal '):
                a = list(map(int,s.split()[2:]))
                heat[a[0]] = [a[0]/1e6,*a[1:5],*a[6:10],*a[14:20]]
            elif s.startswith(('C351 ','X352 ')):
                a = list(map(int,s.split()[1:]))
                (ops if s.startswith('C') else extra)[tuple(a[:2])] = a
    if not beats:
        return None
    version = (d/'attempt').read_text().strip()
    assert re.fullmatch(r'NI-0[123](?:\.\d+)*',version)
    samples = []
    for b in beats:
        b['t'] = b.get('sensor',b['h'])
        if samples and b['t'] == samples[-1]['t']:
            assert all(b[k] == samples[-1][k] for k in Z)
            continue
        assert not samples or b['t'] > samples[-1]['t']
        samples.append(b)
    policy = []
    for key,a in sorted(ops.items()):
        x = extra.get(key)
        policy.append([a[0]/1e6,a[1],a[4]/1000,a[5]/1000,a[6]/1000,a[7],
                       x[10] if x else None,x[11] if x else None,a[27]])
    def read(key,file):
        path=d/(file+'.json')
        return json.loads(path.read_text()).get(key) if path.exists() else None
    mode=read('mode','ni03') or '—'
    assert re.fullmatch(r'[a-z—]+',mode)
    android=[number(read('battery.temperature',file+'-details'),10) for file in ('android','after')]
    return dict(mode=mode,android=android,progress=list(map(list,sorted(progress))),gov=gov,runtime=runtime,
                budgets=list(budgets.values()),id=name,version=version,n=len(beats),end=beats[-1]['reason'],s=samples,
                detail=detail,flight=[flights[k] for k in sorted(flights)],ops=policy,
                heat=[heat[k] for k in sorted(heat)])


class Current:
    """thermal35.h transition35, degrees C, us clock, C truncation."""
    def __init__(self):
        self.level = self.then = self.cool = self.peak = self.rate = 0

    def step(self,t,p,bat,invalid=False,limited=False):
        now = round(t*1e6)
        dt = now-self.then
        invalid |= p is None or bat is None or not 0 <= p <= 200 or not -40 <= bat <= 100
        rate = 0
        if self.then and not invalid and 50000 < dt <= 1500000:
            rate = math.trunc(round((p-self.peak)*1000)*1000000/dt)
        self.then,self.peak,self.rate = (0 if invalid else now),p,rate
        if invalid or limited or p >= 70 or bat >= 42:
            want = 3
        elif p >= 55 or bat >= 40 or rate >= 12000:
            want = 2
        else:
            want = int(p >= 45 or bat >= 38 or rate >= 6000)
        if want >= self.level:
            self.level,self.cool = want,0
        elif p >= [0,40,49,60][self.level] or bat >= [0,36,38,40][self.level] or rate >= 3000:
            self.cool = 0
        elif not self.cool:
            self.cool = now
        elif now-self.cool >= 8000000:
            self.level -= 1
            self.cool = 0
        return self.level


def replay(rows):
    """One observed time series, no imputed temperatures or plant model."""
    a = Current()
    segment = []
    hold = cool = None
    hybrid = 0
    for b in rows:
        t,bat = b['t'],b['bat']
        invalid = any(b[k] is None or not 0 <= b[k] <= 200 for k in Z[:4])
        p = max((b[k] for k in Z if b[k] is not None),default=None)
        b['p'] = p
        bad = invalid or bat is None or not -40 <= bat <= 100
        b['A'] = a.step(t,p,bat,bad,bool(b['limited']))
        b['cap'] = CAPS[b['A']]
        if bad or (segment and t-segment[-1]['t'] > 1.5):
            segment = []
            hold = cool = None
        if bad:
            b.update(hard=True,gpuStop=True,Cstop=True,C=3,B=None,D=None,hotD=None)
            continue
        dt = t-segment[-1]['t'] if segment else None
        if dt:
            b['dp'] = round((p-segment[-1]['p'])/dt,4)
            b['db'] = round((b['big']-segment[-1]['big'])/dt,4)
        b['ema'] = p if not dt else p+(segment[-1]['ema']-p)*math.exp(-dt/3)
        segment.append(b)
        for w in W:
            # Right-closed sample window. Never pad a sparse window.
            v = [x['p'] for x in segment if t-x['t'] < w-1e-8]
            if t-segment[0]['t'] >= w-1e-8:
                b['m'+str(w)] = round(fmean(v),4)
                b['max'+str(w)] = max(v)
        hold = (t if hold is None else hold) if p >= 70 else None
        b['span'] = round(t-hold,6) if hold is not None else 0
        b['hard'] = p >= 90 or bat >= 46
        b['gpuStop'] = b['hard'] or p >= 70 or bat >= 42 or bool(b['limited'])
        b['Cstop'] = b['hard'] or bat >= 42 or b['span'] >= 2
        # Experimental soft action. Synthetic parameters, no write side.
        demand = (3 if b['Cstop'] else 2 if p>=70 or bat>=40 or b.get('m3',0)>=55
                  else int(bat>=38 or b['ema']>=45 or (p>=45 and b.get('dp',0)>=6)))
        if demand>=hybrid:
            hybrid,cool = demand,None
        elif p<40 and bat<36:
            if cool is None:
                cool=t
            if t-cool>=3:
                hybrid,cool=demand,None
        else:
            cool=None
        b['C']=hybrid
        # Only switch/target markers, not inferred cooling states.
        def marker(keys,switch,targets):
            return 2 if any(b[k] is not None and b[k]>=c for k,c in zip(keys,targets)) else int(
                any(b[k] is not None and b[k]>=switch for k in keys))
        b['B']=marker(Z[:4],70,[90,90,95,90])
        b['D']=max(b['B'],marker(['tpu'],70,[90]))
        b['hotD']=max(marker(Z[:4],60,[80]*4),marker(['tpu'],70,[90]))
    for b in rows:
        if 'ema' in b:
            b['ema']=round(b['ema'],4)


def load(root):
    sessions=[]
    for d in sorted(root.glob('ni.*')):
        record=read_session(d)
        if record:
            replay(record['s'])
            sessions.append(record)
    return sorted(sessions,key=lambda r:(r['version'],r['id']))


def from_report():
    # Read only the numeric data, never evaluate JS. Drop all derived columns.
    text=(BASE/'thermal.html').read_text().split('const sessions=',1)[1]
    data,_=json.JSONDecoder().raw_decode(text)
    for r in data:
        for b in r['s']:
            for k in list(b):
                if k in {'A','B','C','D','hotD','p','cap','dp','db','ema','span',
                         'hard','gpuStop','Cstop'} or re.fullmatch(r'm(ax)?[0-9]+',k):
                    del b[k]
        replay(r['s'])
    return data


def main():
    p=argparse.ArgumentParser()
    p.add_argument('logs',type=Path,nargs='?',help='NI logs directory, otherwise use bundled measurements')
    p.add_argument('--out',default=BASE,type=Path)
    args=p.parse_args()
    data=load(args.logs) if args.logs else from_report()
    if not data:
        p.error('No physical NI measurements found')
    args.out.mkdir(exist_ok=True,parents=True)
    from tables import report
    (args.out/'MEASUREMENTS.md').write_text(report(data))
    html=(BASE/'template.html').read_text()
    payload=json.dumps(data,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    payload=payload.replace('},{','},\n{').replace('],[','],\n[')
    (args.out/'thermal.html').write_text(html.replace('/*DATA*/',payload))


if __name__=='__main__':
    main()
