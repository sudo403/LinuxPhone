"""Host-only admission tests with a synthetic wire and optional read-only physical replay."""
import hashlib, json, os, tempfile
from pathlib import Path
from unittest.mock import patch
from lab.interactive import launcher, report, stability351 as s, power352

def check_wire():
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)/'ni.fixture'
        (d/'stream').mkdir(parents=True)
        def put(k,v):(d/(k+'.json')).write_text(json.dumps(v))
        put('ni03',dict(mode='power',release='NI-04.4.1',revision='test',build='fixture'))
        for name in ('android','after','baseline'):put(name,dict(id='test',boot_completed='1',ota='idle'))
        (d/'result.txt').write_text('verified')
        (d/'attempt').write_text('NI-04.4.1')
        f=d/'stream/events.jsonl'
        def event(v,source='phone'):return json.dumps(dict(source=source,text=v+'\n'))+'\n'
        def encode(tag,cols,values):return event(tag+' '+' '.join(str(values.get(k,0)) for k in cols))
        raw=''
        for sec in range(2,20):
            at=sec*1000000
            for policy,mask in ((0,15),(4,48),(6,192)):
                row=dict(mono_us=at,policy_id=policy,actual_max=100,requested_max=100,actual_governor=2,
                    detected_cpu_mask=mask,sensor_us=at-1,cached_current=100,effective_max=100,
                    transition_age_us=100,transition_started_us=1000000,transition_completed_us=1000100,
                    transition_duration_us=100,since_completion_us=at-1000100,transition_deadline_us=2000000,
                    last_confirmed_us=1000100,last_validation_us=at-1,last_request_us=1000000)
                top=s.native_limits('NI-04.4.1')[policy]
                row.update(requested_max=0,original_min=400000,original_max=top,operation=3,
                           actual_max=top,cached_current=top,effective_max=top,validation_observed_max=top,
                           last_request_us=0,cpuinfo_max=top)
                raw+=encode('C351',s.COLUMNS,row)+encode('X036',s.X_COLUMNS036,row)
            raw+=event(f'N32 thermal {at} 0 0 0 0 0 100 100 100 7 100 0 100 1 242 35000 35000 0 0 0','performance')
        raw+=event('N32 state 2 0 0 151 0 35000 6000000 0','performance')+event('L351 19000100 1000 0 0 1 1 1 2 1')
        f.write_text(raw)
        report.one(f,d)
        def verdict():return s.power_eligible(d.parent,'test','fixture','test')
        assert not verdict()  # a successful synthetic report is not physical evidence
        put('ni03',dict(mode='power',release='NI-04.4.1',revision='test',build='fixture',transport='physical-usb'))
        assert verdict(),s.read(d,'power-probe',{}).get('rejections')
        assert 'Power Probe — PASS' in (d/'session-report.html').read_text()
        assert not s.power_eligible(d.parent,'test','fixture','other')
        assert not s.power_eligible(d.parent,'test','other','test')
        assert not s.power_eligible(d.parent,'other','fixture','test')
        for corrupt in (raw[:-25],raw.replace('X036 ','X035 ',1),raw.replace('C351 ','C35 ',1),
                        raw.replace('C351 2000000','C351 0',1),raw.replace('N32 state 2 0','N32 state 2 8'),
                        raw.replace('X036 2000000','X036 2100000',1),raw.replace('L351','lost'), ''):
            f.write_text(corrupt)
            assert not verdict()
        f.write_text(raw)
        for name in ('performance.json','result.txt','cpufreq-operations.json','power-summary.json','session-status.json','lifecycle.json'):
            p=d/name
            b=p.read_bytes()
            p.write_bytes(b'')
            assert not verdict()
            p.write_bytes(b)
        assert verdict()
        (d/'stop.txt').touch()
        assert not verdict()
        rows,life=s.wire_records(f)
        perf=s.read(d,'performance',[])
        def denied(r=rows,l=life,p=perf):
            assert not s.power_result(r,l,p,True,True,True,native=s.native_limits('NI-04.4.1'))['passed']
        for k,v in (('transition_completed_us',0),('sensor_us',1),('transition_deadline_us',2000001),
                    ('transition_state','FAILED'),('transition_state','UNKNOWN'),('transition_age_us',-1),
                    ('last_validation_us',2000001),('timing_error',1),('wire_conflict',True)):
            denied([dict(rows[0],**{k:v})]+rows[1:])
        denied(rows[:-1]);denied(rows[::-1]);denied(l=life+[dict(life[0],return_source=5)])
        denied(p=perf+[dict(kind='state',status=7)])
        denied(p=perf+[dict(kind='thermal',lost=1)])
        for mode in ('software','gpu'):
            with patch.object(launcher,'V',d),patch.object(launcher,'read',return_value={'id':'test'}),patch.object(launcher,'detect') as detect,patch.object(s,'power_eligible',return_value=True):
                (d/'REVISION').write_text('test')
                try:launcher.locked_trial(None,False,mode)
                except launcher.Stop as exc:assert 'Сетевой' in str(exc)
                else:raise AssertionError('network hold')
                detect.assert_not_called()
        print('PASS host-only X036 positive report, partial/corrupt/lost, STOP, status, lifecycle, identity, network hold')

def replay(src):
    def digests():
        return {p:hashlib.sha256(p.read_bytes()).digest() for p in src.rglob('*') if p.is_file() and not p.is_symlink()}
    before=digests()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        path,=src.glob('*/events.jsonl')
        report.one(path,d)
        rows=s.read(d,'cpufreq-operations',[])
        proof=s.read(d,'power-probe',{})
        out=s.read(d,'power-summary',{})
        assert len(rows)==93 and proof['observed_us']==26369559 and not proof['passed']
        assert out['power_state']=='INCOMPLETE' and out['android_return']=='VERIFIED'
        assert out['rejections']==proof['rejections'] and len(out['rejections'])==5
        assert 'Power Probe — INCOMPLETE' in power352.compact(out) and 'Power Probe — INCOMPLETE' in (d/'session-report.html').read_text()
        assert not s.power_result(rows,s.read(d,'lifecycle',[]),s.read(d,'performance',[]),True,True,True)['passed']
        assert before==digests()
        print(json.dumps(dict(replay=True,records=len(rows),observed_us=proof['observed_us'],unchanged_files=len(before),
            negatives=[[r['mono_us'],r['policy_id'],r['transition_age_us'],r['transition_state']] for r in rows if r['transition_age_us']<0],
            errors=sum(bool(r['error']) for r in rows),levels=list(dict.fromkeys(r['thermal_level'] for r in rows)),state=out['power_state'])))
if __name__=='__main__':
    check_wire()
    if os.getenv('NI036_LOG'):replay(Path(os.environ['NI036_LOG']))
