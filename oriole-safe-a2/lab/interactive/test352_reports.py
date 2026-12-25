"""CPUFreq/Power scoped replay; original logs never modified or published."""
import hashlib,json,os,subprocess,sys,tempfile,time,resource
from pathlib import Path
from lab.interactive import report,stability351 as s,power352,delivery
P=Path(os.environ['P']);X=Path(os.environ['X']);here=Path(__file__).resolve().parent

def main():
    root=Path(os.environ['NI352_LOG'])
    files=[p for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
    before={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    dest=Path(tempfile.mkdtemp(prefix='power-replay.',dir=X))
    event,=root.glob('*/events.jsonl')
    report.one(event,dest)
    power=json.loads((dest/'power-summary.json').read_text())
    assert power['power_state']=='FAIL' and power['cpufreq']=='VALIDATION ERROR'
    assert power['return_requested_by']=='CPUFreq controller'
    assert power['thermal_shutdown']=='NO' and power['android_return']=='VERIFIED'
    assert power['hardware_reset_origin']=='UNKNOWN'
    assert json.loads((dest/'power-probe.json').read_text())['passed'] is False
    assert 'Power Probe — FAIL' in (dest/'session-report.html').read_text()
    assert 'GPU · тест GLES' not in (dest/'session-report.html').read_text()
    # Feed real captured events to the actual Journal; exercise live presentation.
    messages=[]
    j=delivery.Journal(root,messages.append)
    try:j.poll()
    except RuntimeError as exc:assert str(exc)=='target stopped'
    text='\n'.join(messages)
    assert 'Power · проверка CPUFreq' in text and 'schedutil активирован' in text
    assert 'Power · WARM → NORMAL' in text
    assert 'CPUFreq validation failed' in text
    assert not any(x in text for x in ('GPU ·','ошибка пробы GPU','Phoc ·'))
    # New extension matching is exact by policy+device-clock, not by arrival order.
    with tempfile.TemporaryDirectory(dir=X) as tmp:
        d=Path(tmp);wire=d/'events';c=list(range(32));c[0]=100;c[1]=6
        x=[0]*28;x[0]=100;x[1]=6;x[2]=1277000;x[3]=1277000;x[4]=1745000;x[5]=1277000;x[6]=1277000;x[7]=2802000;x[8]=1745000;x[9]=1;x[10]=1;x[17]=6
        lines=['C351 '+' '.join(map(str,c))+'\n','X352 '+' '.join(map(str,x))+'\n']
        wire.write_text(''.join(json.dumps(dict(source='phone',text=line))+'\n' for line in lines))
        rows,_=s.wire_records(wire)
        assert rows[0]['pending_max']==1745000 and rows[0]['transition_state']=='PENDING'
        assert rows[0]['previous_confirmed_max']==1277000
        x[0]=101
        wire.write_text(json.dumps(dict(source='phone',text=lines[0]+'X352 '+' '.join(map(str,x))+'\n'))+'\n')
        rows,_=s.wire_records(wire);assert 'pending_max' not in rows[0]
    # New releases never accept a legacy/missing extension as a complete probe.
    valid=[]
    for policy,mask,normal in ((0,15,1803000),(4,48,1999000),(6,192,1745000)):
        for at in (1000000,17000000):
            valid.append(dict(policy_id=policy,mono_us=at,sensor_us=at,error=0,actual_max=normal,requested_max=normal,actual_governor=2,detected_cpu_mask=mask,diagnostic_version='NI-03.5.2',transition_state='CONFIRMED',pending_max=0,cached_current=normal,effective_max=normal))
    perf=[dict(kind='thermal',errors=0,invalid=0,limited=0),dict(kind='state',status=0)]
    final=[dict(return_reason=1,return_source=1,cpufreq_state=1)]
    proof=s.power_result(valid,final,perf,True,True);assert proof['passed']
    legacy=[{k:v for k,v in row.items() if k!='diagnostic_version'} for row in valid]
    assert not s.power_result(legacy,final,perf,True,True)['passed']
    pending=[dict(row) for row in valid]
    pending[0].update(transition_state='PENDING',pending_max=1328000,requested_max=1328000,pending_from=1803000,superseded_max=0,transition_age_us=250000)
    assert s.power_result(pending,final,perf,True,True)['passed']
    pending[0]['transition_age_us']=1000001
    assert not s.power_result(pending,final,perf,True,True)['passed']
    pending[0].update(transition_age_us=250000,actual_max=2802000)
    assert not s.power_result(pending,final,perf,True,True)['passed']
    assert not s.power_result(valid,final,perf,False,True)['passed']
    after={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    assert before==after
    (X/'checks/log-original.private.json').write_text(json.dumps(before,sort_keys=True,indent=2))
    (X/'checks/replay-path').write_text(str(dest))
    (X/'checks/power-replay-summary.json').write_text(json.dumps(power,indent=2))
    print('PASS original log unchanged; Power FAIL/CPUFreq validation/controller return/Android verified/hardware UNKNOWN; live messages contain no false GPU result; exact extension clock binding')
if __name__=='__main__':main()
