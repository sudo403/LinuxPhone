"""Offline, advisory breakdown. Only eligible34 decides the cross-trial gates."""
from datetime import datetime
import hashlib
import json
import re
from .ni04.policy import CFG, zone_guards
from .gate34 import accepted34,build34,eligible34

PHASES=('Early boot','Rootfs transfer + SHA','Systemd startup','Graphics preparation',
        'GPU active','Completion','Android return','Desktop startup','Desktop ready','Desktop idle','Desktop interactive','Desktop shutdown')
ZONES=('big','mid','little','g3d','isp','tpu')
LABELS=('CPU Big','CPU Mid','CPU Little','GPU','ISP','TPU')
MASK=('battery temperature missing','capacity missing',f"battery ≥{CFG['qualification']['battery_dC']/10:g}°C",
      *(name+' missing' for name in LABELS[:4]),*(f'{name} ≥{zone_guards()[z]/1000:g}°C' for z,name in zip(ZONES,LABELS)))
ERRORS=(OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError)

def data(d,name,default=None):
    p=d/(name+'.json')
    if p.is_symlink():raise ValueError
    if not p.is_file() and default is not None:return default
    return json.loads(p.read_text())

def reason(r,mask):
    causes=[]
    for i,(key,name) in enumerate(zip(ZONES,LABELS)):
        value=r.get(key)
        if value is not None and value>=zone_guards()[key]:causes.append(f'{name} {value/1000:g}°C')
        elif i<4 and key in r and value is None:causes.append(name+' missing')
    if r.get('dC') is not None and r['dC']>=CFG['qualification']['battery_dC']:causes.append(f"battery {r['dC']/10:g}°C")
    for key in ('dC','battery'):
        if key in r and r[key] is None:causes.append(key+' missing')
    if mask:causes.append('policy: '+', '.join(name for i,name in enumerate(MASK) if mask>>i&1))
    return ', '.join(causes) or 'limited (cause unavailable)'

def timeline(d,rows,perf):
    power={r['beat']:r for r in data(d,'power-report',[])}
    trace=data(d,'startup',[])
    stamps={}
    if (d/'desktop.log').is_file():
        for k,t in re.findall(r'stage=(Receive|Systemd) .*?mono_ms=(\d+)',(d/'desktop.log').read_text()):
            stamps.setdefault(k,int(t))
    # Historical trials lack the phase marker. Use the desktop service start
    # only as a preparation boundary, never as proof of renderer activity.
    kmsg=d/'phone-kmsg.txt'
    if not trace and kmsg.is_file():
        m=re.search(rb'^\d+,\d+,(\d+),[^;]*;systemd\[1\]: Starting Nura Wayland desktop',
                    kmsg.read_bytes()[:4194304],re.M)
        if m:stamps['Preparing']=int(m[1])//1000
    def nearest(kind,utc):
        if not utc:return {}
        def distance(r):return abs((datetime.fromisoformat(utc)-datetime.fromisoformat(r['utc'])).total_seconds())
        return min((r for r in perf if r['kind']==kind and distance(r)<.25),key=distance,default={})
    try:desktop=data(d,'ni03',{}).get('mode') in ('goff','gpu','safe','software')
    except ERRORS:desktop=False
    seen=set()
    ready=False
    groups=[[] for _ in PHASES]
    events=[]
    for row in rows:
        r=power.get(row.get('beat'),{})
        ms=row.get('uptime_ms')
        if ms is None:continue
        state=nearest('state',row.get('utc'))
        snap=min((x for x in trace if x['mono_us']<=ms*1000 and ms*1000-x['mono_us']<350000),
                 key=lambda x:ms*1000-x['mono_us'],default={})
        code=snap.get('status',state.get('status'))
        jobs=snap.get('jobs',state.get('jobs'))
        boot=nearest('boot',row.get('utc'))
        frame=nearest('frame',row.get('utc'))
        thermal=nearest('thermal',row.get('utc'))
        previous=ready
        ready=ready or boot.get('phase')==8 or bool(frame)
        if desktop and row.get('reason'):phase=11
        elif desktop and ready:
            phase=8 if not previous else 10 if thermal.get('mode') in (1,2,3) or frame.get('samples') else 9
        elif desktop and (boot.get('phase',0)>=5 or code==0):phase=7
        elif code==10:phase=4
        elif code is not None and code>=0:phase=5
        elif snap.get('desktop_phase') in (2,3) or snap.get('phase')=='preparation' or (jobs or 0)>0 or ms>=stamps.get('Preparing',float('inf')):phase=3
        elif state or ms>=stamps.get('Systemd',float('inf')):phase=2
        elif ms>=stamps.get('Receive',float('inf')):phase=1
        else:phase=0
        groups[phase].append((row,r))
        if row.get('limited') or row.get('reason') not in (0,1):
            limit=nearest('limits',row.get('utc'))
            mask=limit.get('mask')
            key=(limit.get('sensor_us') or row.get('beat'),row.get('reason'),mask)
            if key in seen:continue
            seen.add(key)
            why=reason(r,mask) if row.get('limited') else ''
            if row.get('reason') not in (0,1):why+=' return reason '+str(row.get('reason'))
            active='Yes' if code==10 else 'No' if jobs==0 and code==-1 else 'unknown'
            events.extend([f"Reason                   {why} at {ms/1000:.1f}s · {PHASES[phase]}",
                           f"GPU active at event      {active} · jobs={jobs} status={code}"])
    def peak(values):
        v=max((t for t in values if t is not None),default=None)
        return 'N/A' if v is None else f'{v/1000:g}°C'
    events.append('Maximum GPU temperature  '+peak(r.get('g3d') for r in power.values())+' (heartbeat)')
    for name,items in zip(PHASES,groups):
        events.append(f'{name:25}beats={len(items)} limited={sum(bool(x.get("limited")) for x,_ in items)} '
                      +'SoC max '+peak(r.get('peak_mC') for _,r in items))
    if trace:
        for i,name in enumerate(('systemd','preparation','active','completion')):
            samples=[x for x in trace if x['phase']==name or x.get('desktop_phase') in ((1,),(2,3),(4,),(5,6,7,8))[i]]
            name='Desktop startup' if desktop and i==3 else PHASES[i+2]
            events.append(f'  {name:23}fast={len(samples)} limited={sum(x["limited"]==1 for x in samples)} '
                          +'Big max '+peak(x['thermal_mC'].get('big') for x in samples))
        events.append(f'Startup trace            {len(trace)} samples · observer CPU {trace[-1]["observer_cpu_us"]/1000:.2f} ms')
        events.append('GPU max (fast samples)   '+peak(x['thermal_mC'].get('g3d') for x in trace))
    return events

def details(d,identity,kit):
    cfg=data(d,'ni03')
    marker=(d/'attempt').read_text().strip()
    if marker not in ('NI-03.4','NI-03.4.1','NI-03.4.2','NI-03.5','NI-03.5.1','NI-03.5.2','NI-03.6','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2'):raise ValueError
    old=kit.parent/('oriole-interactive-'+marker[3:])
    digest=hashlib.sha256((old/'images.json').read_bytes()+(old/'root03.digest').read_bytes()).hexdigest()
    out=[d.name+' · '+marker]
    def check(name,func):
        try:ok=bool(func())
        except ERRORS:ok=False
        out.append(f'{name:25}'+('PASS' if ok else 'FAIL'))
    check('Build identity',lambda:cfg['build']==digest and cfg['revision']==(old/'REVISION').read_text().strip())
    check('Current build match',lambda:marker=='NI-05.2' and cfg['build']==build34() and cfg['revision']==(kit/'REVISION').read_text().strip())
    check('Device identity',lambda:all(data(d,k)['id']==identity for k in ('baseline','android','after')))
    check('Android return',lambda:(d/'result.txt').is_file() and not (d/'stop.txt').exists() and data(d,'after')['id']==identity)
    if cfg.get('mode')=='power':
        from .stability351 import verified_power
        check('Power Probe',lambda:marker=='NI-05.2' and verified_power(d,identity))
        return out
    diag=data(d,'gpu-diagnostics',{})
    perf=data(d,'performance',[])
    rows=data(d,'display-report',[])
    rec=diag.get('records',[])
    denied=bool(rec and rec[0].get('code')==77 and not rec[0].get('admitted') and rec[0].get('jobs0')==rec[0].get('jobs1')==0)
    absent=not rec and any(r.get('kind')=='boot' and r.get('stop') and r.get('phase',0)<=3 for r in perf)
    if absent:
        out.append('GPU validation           NOT STARTED · stabilization timeout')
    if denied:
        out.append('GPU validation           NOT STARTED · admission denied · jobs=0')
        out.append('Renderer / desktop       NOT REACHED')
    check('GPU renderer',lambda:any('GL_RENDERER=' in v and 'G78' in v and 'Panfrost' in v for v in diag['gl']))
    check('GPU jobs',lambda:rec[22]['jobs1']-rec[11]['jobs0']>=12)
    check('GLES frames',lambda:any(r['kind']=='proof' and r['frames']==12 and r['jobs_after']-r['jobs_before']>=12 for r in perf))
    check('DMA-BUF',lambda:diag['stages']['H']=='PASS' and rec[23]['code']==0)
    check('Control images',lambda:all(diag['frames'][str(i)]['complete'] and diag['frames'][str(i)]['agrees'] for i in (1,2,3)))
    check('GPU process exit',lambda:diag['process_status']==0)
    check('Packets',lambda:not diag['invalid_packets'] and not diag['conflicts'])
    check('24 admitted records',lambda:len(rec)==24 and all(r['admitted'] and not r['limited'] and not r['code'] for r in rec))
    check('A–H and trace/exit',lambda:accepted34(diag,perf,cfg['mode']=='display'))
    if denied or absent:
        out[:]=[x for x in out if not x.startswith(('GPU renderer','GPU jobs','GLES frames','DMA-BUF','Control images','24 admitted','A–H'))]
    if absent:out[:]=[x for x in out if not x.startswith('GPU process exit')]
    if cfg['mode'] in ('gpu','goff'):
        proof=data(d,'composition',{})
        out.append('Desktop composition      '+('CORRELATED' if proof.get('correlated') else 'UNCONFIRMED'))
    check('Thermal history',lambda:rows and all(r.get('limited')==0 for r in rows))
    check('Return reasons',lambda:rows and all(r.get('reason') in (0,1) for r in rows))
    out.extend(timeline(d,rows,perf))
    return out

def explain(logs,identity,kit,run=None):
    lines=['Offline eligibility · NI-05.2']
    if run is None:
        trials=sorted((d for d in logs.glob('ni.*') if not d.is_symlink() and (d/'attempt').is_file()),
                      key=lambda d:(d/'attempt').stat().st_mtime_ns,reverse=True)
        for d in trials:
            try:
                if (d/'attempt').read_text().strip() not in ('NI-03.4','NI-03.4.1','NI-03.4.2','NI-03.5','NI-03.5.1','NI-03.5.2','NI-03.6','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2'):continue
                if data(d,'ni03')['mode'] in ('power','probe','display','gpu','goff'):
                    run=d
                    break
            except ERRORS:continue
    if run:
        try:lines.extend(details(run,identity,kit))
        except ERRORS:lines.append('Evidence                 FAIL · missing or malformed session')
    else:lines.append('Evidence                 FAIL · no trial')
    rev=(kit/'REVISION').read_text().strip()
    from .stability351 import power_eligible
    power=power_eligible(logs,identity,build34(),rev)
    lines.append('Current gate power       '+('PASS' if power else 'FAIL · matching Power Probe required'))
    allowed={}
    for mode in ('display','gpu'):
        issues=[] if power else ['matching Power Probe required']
        allowed[mode]=power and eligible34(logs,identity,mode,rev,issues)
        lines.append(f'Current gate {mode:12}'+('PASS' if allowed[mode] else 'FAIL · '+' '.join(issues)))
    lines.append('Next permitted mode      '+('GPU desktop offline' if allowed['gpu'] else 'GPU Display Probe' if allowed['display'] else 'GPU Probe' if power else 'Power Probe'))
    return '\n'.join(lines)
