"""Local evidence from the most recent trials, never a substitute for boot preflight."""
import json,hashlib
from pathlib import Path

def build34():
    root=Path(__file__).resolve().parent
    return hashlib.sha256((root/'images.json').read_bytes()+(root/'root03.digest').read_bytes()).hexdigest()

def accepted34(diag,perf,display):
    steps=list(range(1,28 if display else 17))+[30]
    expected=[(s,event) for s in steps for event in (0,1)]+[(0,4)]
    marks=diag['marks']
    if [(m['step'],m['event']) for m in marks]!=expected:return False
    if any(m['signal'] or m['rc'] or m['index']!=i for i,m in enumerate(marks)):return False
    if diag['process_status']!=0 or diag['conflicts'] or diag['invalid_packets']:return False
    if any(diag['stages'][s]!='PASS' for s in 'ABCDEFGH'):return False
    if not all(diag['frames'][str(j)]['complete'] and diag['frames'][str(j)]['agrees'] for j in (1,2,3)):return False
    if not any('G78' in line and 'Panfrost' in line and 'GL_RENDERER=' in line for line in diag['gl']):return False
    records=diag['records']
    if len(records)!=24 or any(r['code'] or not r['admitted'] or r['limited'] for r in records):return False
    if records[22]['jobs1']-records[11]['jobs0']<12:return False
    return any(r['kind']=='proof' and r['frames']==12 and r['jobs_after']-r['jobs_before']>=12 for r in perf)

def eligible34(logs,identity,mode,revision):
    if mode not in ('gpu','goff','display'):return True
    want='display' if mode!='display' else 'probe'
    def data(d,name):
        f=d/name
        if f.is_symlink():raise ValueError
        return json.loads(f.read_text())
    runs=sorted((x for x in logs.glob('ni.*') if not x.is_symlink() and (x/'attempt').is_file()),
                key=lambda x:(x/'attempt').stat().st_mtime_ns,reverse=True)
    for d in runs:
        try:
            if (d/'attempt').read_text().strip()!='NI-03.4':continue
            cfg=data(d,'ni03.json')
            if cfg['build']!=build34() or cfg['revision']!=revision:continue
            if cfg['mode'] not in ('probe','display','gpu','goff'):continue
            if not (d/'result.txt').is_file() or (d/'stop.txt').exists():return False
            if any(data(d,k+'.json')['id']!=identity for k in ('baseline','android','after')):return False
            if any(r.get('reason') not in (None,0,1) or r.get('limited') for r in data(d,'display-report.json')):return False
            if cfg['mode'] in ('gpu','goff'):
                if not any(r.get('renderer')==2 for r in data(d,'performance.json')):return False
                continue
            if want=='probe' and cfg['mode']=='display' and mode=='display':continue
            if cfg['mode']!=want or not accepted34(data(d,'gpu-diagnostics.json'),data(d,'performance.json'),want=='display'):return False
            if want=='probe':return True
            want='probe'
        except (OSError,ValueError,KeyError,AttributeError,IndexError,TypeError):return False
    return False
