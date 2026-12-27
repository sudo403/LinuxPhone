"""NI-04.4.1 offline regression tests. No client, bus or device access."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,struct,subprocess,zlib
from lab.interactive import eligibility341 as el,gate34,gpu_report,report

here=Path(__file__).resolve().parent

def packets():
    values=[0]*48
    values[5]=128
    values[26]=71000
    values[32:36]=[1,7,2,1]
    values[46]=1
    raw=struct.pack('<48q',*values)
    def packet(j):
        return b'G33 29 %d %08x '%(j,zlib.crc32(raw)^(29<<16)^j)+raw.hex().encode()
    c=gpu_report.Capture()
    c.feed(packet(39))
    out={}
    c.export(out.__setitem__)
    r=json.loads(out['startup.json'])[0]
    assert r['mask']==128 and r['top'][0]['unit']=='init.scope'
    assert r['thermal_mC']['big']==71000 and r['limited']==1
    c.feed(packet(40))
    c.feed(packet(0)[:-2])
    c.feed(packet(1)[:-1]+b'1')
    assert c.bad==3
    assert report.perf32(dict(source='performance',text='N32 limits 128 1 0 120000'))['mask']==128

def gates(d):
    assert el.reason({'big':71000},0)=='limited (cause unavailable)'
    assert el.reason({'g3d':71000},0)=='GPU 71°C'
    assert 'GPU missing' in el.reason({},64)
    assert 'CPU Big missing' in el.reason({'big':None},0)
    assert not gate34.thermal_ok([])
    for row in [dict(reason=7,limited=0),dict(reason=0,limited=1),dict(reason=0)]:
        assert not gate34.thermal_ok([row])
    assert gate34.thermal_ok([dict(reason=1,limited=0)])
    kit=d/'oriole-interactive-03.5';kit.mkdir()
    (kit/'REVISION').write_text('lab')
    run=d/'ni.fixture';run.mkdir()
    assert 'no trial' in el.explain(d,'test',kit)
    (run/'attempt').write_text('NI-04.4.1')
    (run/'ni03.json').write_text('{')
    assert 'FAIL · missing or malformed session' in el.explain(d,'test',kit,run)
    assert not gate34.eligible34(d,'test','display','lab')
    utc='2000-01-01T00:00:00+00:00'
    rows=[dict(beat=1,utc=utc,limited=1,reason=0,uptime_ms=52709)]
    perf=[dict(kind='state',utc=utc,status=-1,jobs=0)]
    (run/'power-report.json').write_text(json.dumps([dict(beat=1,big=90000,g3d=34000)]))
    lines='\n'.join(el.timeline(run,rows,perf))
    assert 'CPU Big 90°C at 52.7s · Systemd startup' in lines and 'No · jobs=0' in lines
    perf[0].update(status=10,jobs=4)
    assert 'GPU active at event      Yes' in '\n'.join(el.timeline(run,rows,perf))
    assert all(x in lines for x in el.PHASES)
    (run/'phone-kmsg.txt').write_text('30,1,52300000,-;systemd[1]: Starting Nura Wayland desktop')
    assert 'Graphics preparation' in el.timeline(run,rows,[])[0]
    (run/'startup.json').write_text(json.dumps([dict(mono_us=52700000,status=-1,jobs=0,
        phase='preparation',thermal_mC=dict(big=90000),observer_cpu_us=500,limited=1)]))
    assert 'fast=1 limited=1' in '\n'.join(el.timeline(run,rows,[]))

def stabilization(d):
    # Execute the actual shell window with deterministic virtual time and no probe.
    code=(here/'mobile/startup/nura-diagnostic').read_text().split('# The supervisor allows metrics')[0]
    code=code.replace('cd /run/nura','cd "$1"').replace('exec sleep infinity','exit 77')
    code=code.replace('SECONDS','clock').replace('sleep .25','tick').replace('/proc/uptime','uptime')
    code=code.replace('previous=0','''clock=0
tick(){
 clock=$((clock+1))
 echo "$((clock+100)).00" >uptime
 stamp=$(((clock+100)*1000000))
 peak=36000;allowed=1;limited=0
 case $2 in
  hot) peak=55000;;
  denied) allowed=0;;
  stale) stamp=101000000;;
  limited) limited=1;;
  reset) if ((clock==3)); then limited=1; fi;;
 esac
 echo "$stamp $allowed 220 $peak 0 0 0 $limited" >metrics
}
tick "$@"
previous=0''').replace('tick\n','tick "$@"\n')
    for case,expected in [('hot',77),('denied',77),('stale',77),('limited',77),('reset',0),('ok',0)]:
        f=d/case
        (f/'ux').mkdir(parents=True)
        (f/'mode').write_text('probe')
        r=subprocess.run(['bash','-c',code+'\necho "$clock"','test',f,case],capture_output=True,timeout=3)
        assert r.returncode==expected,(r,case)
        if not expected:assert int(r.stdout)==(6 if case=='reset' else 3)
        else:assert (f/'ux/status').read_text().strip()=='77'

with TemporaryDirectory() as tmp:
    packets()
    gates(Path(tmp))
    stabilization(Path(tmp))
print('PASS NI-04.4.1 startup admission, denied, stale, limit, recovery, masks, phases, G33 and gate failures')
