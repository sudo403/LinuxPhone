"""Offline replay. Never enumerate USB or invoke a handset client."""
import hashlib,json,os,tempfile,time
from pathlib import Path
from lab.interactive import report,stability351 as s
P=Path(os.environ.get('P',Path.home()/'Apps/LinuxPhone'))
X=P/'work/ni0351'

def main():
    original={}
    names=tuple(os.environ['NI351_SESSIONS'].split(','))
    assert len(names)==7
    out=Path(tempfile.mkdtemp(prefix='replay351.',dir=X))
    aggregate={}
    for name in names:
        root=P/'logs'/('ni.'+name)
        files=[p for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
        before={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        event,=root.glob('*/events.jsonl')
        report.one(event,out/name)
        data=s.read(out/name,'stability',{})
        aggregate[name]=data
        assert before=={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
        original[name]=before
    d=aggregate[names[0]]
    assert d['gpu_state']=='INTERRUPTED' and d['last_confirmed_test']=='G12'
    assert d['jobs_at_least']==43 and d['received_mismatches']==0
    assert d['frames']['1']['received']==48 and d['frames']['2']['received']==0
    assert d['cpufreq']=='ERROR' and all(x['code']==16 for x in d['cpufreq_errors'].values())
    assert d['android_return']=='VERIFIED' and d['reset_origin']=='UNKNOWN'
    assert d['thermal_shutdown']=='NOT OBSERVED'
    assert all(x in (out/names[0]/'session-report.html').read_text() for x in ('INTERRUPTED','at least 43','48/64'))
    # Independent startup can prove activity even if periodic state misses it.
    with tempfile.TemporaryDirectory(dir=X) as t:
        t=Path(t)
        def put(k,v):(t/(k+'.json')).write_text(json.dumps(v))
        put('startup',[dict(mono_us=200,jobs=39,status=10)])
        assert s.evidence(t,True)['gpu_state']=='INTERRUPTED'
        put('gpu-diagnostics',dict(records=[dict(test=12,jobs1=43,mismatches=0,code=0)],process_status=-1))
        assert s.evidence(t,True)['jobs_at_least']==43
        assert s.evidence(t,True,'power')['gpu_state']=='FAIL'
        put('gpu-diagnostics',dict(records=[dict(test=1,jobs1=3,mismatches=1,code=57)],process_status=57))
        assert s.evidence(t,True)['gpu_state']=='FAIL'
        put('gpu-diagnostics',dict(process_status=77))
        put('startup',[])
        assert s.evidence(t,True)['gpu_state']=='NOT STARTED'
        assert not s.power_eligible(t,'fixture','fixture','fixture')
        p=t/'wire'
        line='C351 '+' '.join(str(x) for x in range(32))+'\n'
        p.write_text(''.join(json.dumps(dict(source='phone',text=c))+'\n' for c in (line[:11],line[11:],'L351 1 2 3 4 5 6 7 8 9\n','C351 1 2'))+'{')
        policies,life=s.wire_records(p)
        assert len(policies)==1 and len(life)==1 and policies[0]['sensor_us']==31
        assert not s.power_result(policies,life,[],True)['passed']
        valid=[]
        for policy,mask in ((0,15),(4,48),(6,192)):
            for at in (1000000,17000000):
                valid.append(dict(policy_id=policy,mono_us=at,error=0,actual_max=851000,requested_max=1106000,actual_governor=2,detected_cpu_mask=mask))
        performance=[dict(kind='thermal',errors=0,invalid=0,limited=0),dict(kind='state',status=0)]
        final=[dict(return_reason=1,cpufreq_state=1)]
        assert s.power_result(valid,final,performance,True)['passed']
        for bad in ('error','actual_max','actual_governor','detected_cpu_mask'):
            changed=[dict(r) for r in valid]
            changed[0][bad]={'error':16,'actual_max':2802000,'actual_governor':1,'detected_cpu_mask':1}[bad]
            assert not s.power_result(changed,final,performance,True)['passed']
        assert not s.power_result(valid,final,performance,False)['passed']
        assert not s.power_result(valid,[],performance,True)['passed']

    (X/'checks/log-preservation.private.json').write_text(json.dumps(original,indent=2))
    (X/'checks/replay-summary.json').write_text(json.dumps(aggregate,indent=2))
    (X/'checks/replay-path').write_text(str(out))
    print('PASS seven original sessions unchanged, source merge, partial results, fail-closed eligibility, torn numeric packets',out)
if __name__=='__main__':main()
