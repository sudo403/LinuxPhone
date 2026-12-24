"""Strictly offline. Never call a client, touch /sys, or start a monitor on a real tty."""
from pathlib import Path
import hashlib, os, tempfile, json
from unittest.mock import patch,Mock
from launcher import detect,transmit,transition,Stop,Attempt
def refused(fn):
    try:fn()
    except (Stop,FileExistsError):return
    raise AssertionError('accepted')
with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    s='SYNTHETIC'
    digest=hashlib.sha256(s.encode()).hexdigest()
    def device(name,s):
        p=d/name;p.mkdir()
        for key,v in [('idVendor','18d1'),('idProduct','4ee0'),('serial',s)]:(p/key).write_text(v)
    device('2-3','different')
    refused(lambda:detect('fastboot',digest,d))
    device('2-4',s)
    assert detect('fastboot',digest,d)==(s,'2-4')
    refused(lambda:detect('adb',digest,d))
    device('2-5',s)
    refused(lambda:detect('fastboot',digest,d))
    log=d/'2-3/events.jsonl'
    log.write_text(''.join(json.dumps(dict(source=src,text=text))+'\n' for src,text in [
        ('event','kernel-ready'),('host-usb','KERNEL[5.1] remove /usb2/2-4 (usb)\nKERNEL[5.3] add /usb2/2-4 (usb)'),
        ('host-kernel',json.dumps(dict(__MONOTONIC_TIMESTAMP='5200000',MESSAGE='usb 2-4: new idVendor=18d1, idProduct=4ee0')))]))
    proc=Mock();proc.poll.return_value=None
    assert transition(proc,d,'2-4',5)==(2,True)
    assert transition(proc,d,'2-3',5)==(0,False)
    assert transition(proc,d,'2-4',6)==(0,False)
    with log.open('a') as out:out.write(json.dumps(dict(source='event',text='kernel stream lost'))+'\n')
    refused(lambda:transition(proc,d,'2-4',5))
    for fail in range(4):
        r=d/str(fail);r.mkdir()
        os.mkfifo(r/'fb.pipe')
        fd=os.open(r/'fb.pipe',os.O_RDONLY|os.O_NONBLOCK)
        calls=[]
        def fake(cmd,**kwargs):
            assert cmd[:3]==['/usr/bin/fastboot','-s',s]
            calls.append((cmd[3],Path(cmd[4]).name))
            bad=len(calls)==fail
            return Mock(returncode=int(bad),stdout=b'FAILED' if bad else b'OKAY\n'+(b'Booting    OKAY\n' if cmd[3]=='boot' else b''))
        with patch('launcher.sp.run',fake):
            test=lambda:transmit(r,s,lambda:None,Attempt())
            if fail:refused(test)
            else:test()
            refused(test)
        assert calls==[('stage','ram-overlays.img'),('stage','vendor_boot.img'),('boot','boot.img')][:(fail or 3)]
        os.close(fd)
print('PASS isolated selection, port, readiness, success, failure at each step, no retry')

from report import report,parse
import base64,html,re
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    (root/'source').mkdir()
    path=root/'source/events.jsonl'
    def wire(msg):
        return json.dumps(dict(source='phone',text=msg,utc='2000-01-01T00:00:00Z'))+'\n'
    prefix='ORIOLE HEARTBEAT 00000000-0000-0000-0000-000000000000 '
    path.write_text(wire(prefix+'1\nNURA NI-02 PID=1 beat=1 uptime_ms=1000 app=18 reason=0 frames=1 idle=1,2,3,4,5,6,7,8 ')+
        wire('mV=4200 mA=-100 dC=254 cpu=2,3,5,6,7,8,9,10 big=42500 gpu_busy=-99999999 '
             'render_us=34000 backend=0 bench=1 eco=1 fg=2 raw=65532 aafv=-90\n'
             'NURA DETAIL PM fg=1 brid=3 raw=65532 rem_mah=-99999999 jobs=12\n'
             'NURA DETAIL THERMAL thermal_zone6 type=fixture mC=35500\n'
             'ORIOLE SNAPSHOT NI-02\nBUS display pm=active\nORIOLE END SNAPSHOT\n'
             'NURA DETAIL GPU </script><script>throw 1</script>\n'
             'NURA DETAIL GPU paced backend=CPU duration_us=8000000 frames=240 fps10=300\n'
             'NURA DETAIL GPU scene=4 backend=GLES target=30 frame_us='+','.join(['25000']*23+['50000'])+'\n'
             'NURA DETAIL GPU scene=8 backend=GLES target=30 frame_us='+','.join(['0']*24)+'\n'
             'NURA DETAIL BENCH backend=CPU frames=10 avg_us=25000\n'
             'NURA DETAIL BENCH backend=GLES frames=10 avg_us=10000\n'))
    import fcntl
    with path.open('rb') as locked,patch('report.time.monotonic',side_effect=[0,6]):
        fcntl.flock(locked,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:report(root)
        except ValueError as exc:assert 'still writing' in str(exc)
        else:raise AssertionError('accepted live journal')
    report(root)
    page=(root/'session-report.html').read_text()
    assert '<td>Куб</td>' in page and '<td>Текст</td>' not in page
    assert '<td>20.0</td><td>1</td>' in page and '<td>8.0</td><td>30.0</td>' in page
    assert page.count('<script>')==1 and 'throw 1&lt;/script&gt;' in page
    code=re.search(r'<script>(.*?)</script>',page,re.S)[1]
    assert 'sha256-'+base64.b64encode(hashlib.sha256(code.encode()).digest()).decode() in page
    stats=json.loads(html.unescape(re.search(r'<div id="stats" hidden>(.*?)</div>',page)[1]))
    charts=stats['charts']
    drivers=json.loads((root/'driver-report.json').read_text())[0]
    assert drivers['drivers']==['BUS display pm=active']
    assert drivers['pm_detail']['rem_mah'] is None and drivers['pm_detail']['jobs']==12
    assert charts['Зоны thermal_zone · °C · группа 1']['6 · fixture']==[35.5]
    assert charts['Температура, °C']['big']==[42.5]
    assert charts['Расчётная мощность АКБ, мВт']['mW']==[-420]
    assert charts['Простой CPU, %']['idle7']==[8]
    assert not charts['Загрузка GPU, %']
    assert '<th>GLES</th>' in page and '<td>100.0</td>' in page
    assert json.loads((root/'power-report.json').read_text())[0]['raw']==65532
    path.write_text(wire(prefix+'1\nNURA NI-01 PID=1 beat=1 uptime_ms=500 app=8 reason=0 frames=2\n'))
    assert parse(path)[0][0]['app']==8
    try:report(root)
    except ValueError as e:assert 'refuse overwrite' in str(e)
    else:raise AssertionError('modified extraction')
    assert (root/'session-report.html').read_text()==page
print('PASS NI-01 compatibility, NI-02 split telemetry, signed power, idle array, GPU N/A, benchmark tables, CSP, escaping, no overwrite')

from report import evidence,evidence_section
test_events=[
    'T0 GPU begin cmd=1 target=30',
    'T1 GPU completed_before=8 completed_after=27 frames=12',
    'T2 GPU begin cmd=1 target=30',
    'T3 GPU FAIL stale pixel stage=4 EGL=0x3000 GL=0x0',
    'T4 GPU end cmd=1 state=3 stage=4 displayed=0 stop=0 fault=0 backend=CPU',
    'T5 GPU begin cmd=1 target=30',
    'T6 GPU readback=PASS frames=12 renderer=HARDWARE',
    'T7 GPU completed_before=27 completed_after=52 frames=12',
    'T8 GPU end cmd=1 state=2 stage=4 displayed=1 stop=0 fault=0 backend=CPU']
d=evidence([dict(beat=8),dict(beat=10,pm_detail=dict(brid=3,fg=-19,raw=65532))],
           test_events,['panfrost default','panfrost timeout <bad>'])
assert d['missing_between']==1 and d['cell'] is None and d['raw']==65532
a,b,c=d['attempts']
assert a['state'] is None and a['jobs']==19 and 'jobs' not in b and 'stale' in b['issue']
assert c['jobs']==25 and c['displayed']==1 and c['state']==2
assert len(d['possible_graphics_errors'])==1 and '&lt;bad&gt;' in evidence_section(d)
assert evidence([dict(beat=1,pm_detail=dict(brid=2,fg=1))],[],[])['cell']=='Coslight'
assert evidence([],[],[])['missing_between'] is None
print('PASS partial run, separate GPU requests, stale result, unknown BRID and fault screening')
