"""Read-only split evidence from captured Nura ACM streams, without personal data."""
import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'oriole-safe-a2'))
from lab.interactive.ni039 import evidence as e
from lab.interactive import stability351 as st

def replay(d,window=None):
    stream=e.stream(d)
    digest=e.sha(stream)
    with stream.open() as f:
        frames=list(e.records(f))
    samples=[r for r in frames if 'loss' not in r and not r['proxy']]
    losses=[r['loss'] for r in frames if 'loss' in r]
    label=(d/'attempt').read_text().strip()
    def delta(a,b,key):
        return b[key]-a[key]
    gaps=[]
    cpus,_=st.wire_records(stream)
    for a,b in zip(samples,samples[1:]):
        if not 0<=delta(a,b,'us')<=1500000:
            rows=[r for r in cpus if a['us']<r['sensor_us']<b['us'] and
                not any(r.get(k) for k in ('error','errors','timing_error','wire_conflict')) and
                0<=r['mono_us']-r['sensor_us']<=1500000]
            covered=sorted({r['sensor_us'] for r in rows if
                    {v['policy_id'] for v in rows if v['sensor_us']==r['sensor_us']}=={0,4,6}})
            stamps=[a['us'],*covered,b['us']]
            gaps.append(dict(beat=a['telemetry']['beat'],sensor_gap_us=delta(a,b,'us'),
                   publication_gap_us=delta(a,b,'now_us'),observed_cpu_stamps=covered,
                   largest_observed_gap_us=max(y-x for x,y in zip(stamps,stamps[1:]))))
    def measure(field):
        nums=[r['telemetry'][field] for r in samples if r['telemetry'][field] is not None and
              (window is None or window[0]<=r['now_us']<window[1])]
        if not nums:return None
        return dict(n=len(nums),min=min(nums),median=statistics.median(nums),max=max(nums))
    result=dict(release=label,source_sha256=digest,frames=len(samples),losses=losses,
                gaps=gaps,battery={k:measure(k) for k in ('mA','mV','mW','online')},
                max_age_us=max((x['now_us']-x['us'] for x in samples),default=None),
                android=e.load(d/'session-status.json').get('android_verified'))
    if label=='NI-05.0':
        with stream.open() as f:
            result['max_host_queue_ns']=e.receipt(f)['lag_ns']
        assert cpus==e.load(d/'cpufreq-operations.json')
        assert len(gaps)==6 and len(samples)==728 and all(
            g['observed_cpu_stamps'] and g['largest_observed_gap_us']<=1500000 for g in gaps)
        try:e.series(stream)
        except Exception as exc:
            if str(exc)!='пропуск датчика':raise
            result['thermal_series']='STOP'
        else:raise RuntimeError('historical gap accepted')
        net=[]
        with (d/'desktop.log').open() as f:
            for line in f:
                if ' NCM probe {' not in line:continue
                row=json.loads(line.split('NCM probe ')[1])
                ext=row['extended']
                net.append(dict(dns=row['dns_rc']==0,alpine=row['http'],kernel=ext['kernel_org']['http'],
                                verified=ext['ok'],host=ext['host']['http']))
        assert [r['verified'] for r in net]==[False]*8+[True]*3
        result['network']=net
        result['graph']=[[x['now_us']//1000000,x['zones']['big'],x['zones']['g3d'],x['zones']['bat']]
                         for x in samples]
    if e.sha(stream)!=digest:raise RuntimeError('source changed')
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('logs',nargs='+',type=Path)
    parser.add_argument('--window-us',type=int,nargs=2)
    args=parser.parse_args()
    print(json.dumps([replay(p,args.window_us) for p in args.logs],ensure_ascii=False))
