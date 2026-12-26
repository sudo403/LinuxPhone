import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from arbitration import Readback, ProfileBridge, NORMAL, SAVER, STOCK, plan
from capture import capture
from gpu import events, diagnose
from probe import assess, SECONDS, EVIDENCE
from shadow import Shadow, ZONES, WINDOWS, GAP
from telemetry import records
from topology import CDEV, CPU, SCOPE, runtime


def sample(t=0, **changed):
    return dict(us=t, now_us=t+200, unit='mC', limited=0,
                zones=dict.fromkeys(ZONES,30000)|changed)


def snapshot():
    r=dict(us=1, zones={}, cooling={}, cpu={}, em={}, opp_khz={}, gpu=dict(governor='simple_ondemand'),
           writers=['CPUFreq351'], drivers_ok=True, thermal_faults=[], irq_errors=[],irq={'12':0,'13':2})
    for z in ZONES:
        r['zones'][z]=dict(policy='power_allocator' if z in CPU else 'step_wise')
        if z in CDEV:
            c=CDEV[z]
            r['zones'][z].update(links=[dict(type=c,trip='passive')],budget_mW=200)
            r['cooling'][c]=dict(state=0,max=1,power_actor=True)
            r['cpu'][z]={'governor':'schedutil'}
            r['em'][z]=dict(uW=[40,50],khz=[1,2],artificial=False,cpus=SCOPE.get(z))
            r['opp_khz'][z]=[1,2]
    return r


def packet(stage):
    s=Shadow()
    rows=[]
    for i in range(SECONDS[stage]+1):
        t=i*1000000
        f=sample(t)
        policies=[dict(policy=j,us=t,format='X036',clock_error=False,errno=0,governor=2,state=0,
                       request_khz=m*1000,readback_khz=m*1000,duration_us=25)
                  for j,m in zip((0,4,6),NORMAL)]
        f['telemetry']=dict(usb=True,guard_alive=True,reason=0,battery=50,available_kB=100000,
                            policies=policies)
        rows.append(s.step(f))
    return dict(rows=rows,admitted=True,owner=True,guard=True,caps_preserved=True,
                prior=chr(ord(stage)-1),snapshot=snapshot(),orderly_exit=True,
                identity_unchanged=True,**{EVIDENCE[stage]:True})


class Tests(unittest.TestCase):
    def test_clock_and_unit(self):
        for f,reason in [(sample(1)|dict(now_us=0),'chronology'),
                         (sample()|dict(now_us=GAP+1),'stale'),(sample()|dict(unit='C'),'units'),
                         (sample(g3d=None),'invalid:g3d'),(sample(big=999999),'invalid:big')]:
            r=Shadow().step(f)
            self.assertEqual(r['action'],'INVALID')
            self.assertIn(reason,r['faults'])
        s=Shadow()
        s.step(sample(10))
        for t in (10,9):
            self.assertIn('chronology',s.step(sample(t))['faults'])

    def test_time_weight(self):
        s=Shadow()
        s.step(sample())
        s.step(sample(250000,big=40000))
        a=s.step(sample(1000000,big=32000))['zones']['big']
        self.assertEqual(a['mean'],{1:34})
        self.assertEqual(a['maximum'],{1:40})
        self.assertGreater(a['cooling_C_s'],10)
        r=s.step(sample(2600000))
        self.assertIn('gap',r['faults'])
        self.assertFalse(r['zones']['big']['mean'])

    def test_emergency(self):
        s=Shadow()
        for i in range(61):
            s.step(sample(i*1000000))
        r=s.step(sample(61000000,big=92000,g3d=71000))
        self.assertEqual(r['action'],'STOP')
        self.assertEqual(r['hot'],['big','g3d'])
        self.assertEqual(tuple(r['zones']['big']['mean']),WINDOWS)
        self.assertLess(r['zones']['big']['mean'][60],32)
        self.assertEqual(Shadow().step(sample(bat=46000,tpu=None))['action'],'STOP')
        self.assertEqual(Shadow().step(sample(bat=42000))['action'],'HOLD')

    def test_duration_hysteresis(self):
        s=Shadow()
        results=[s.step(sample(i*1000000,big=v*1000)) for i,v in enumerate((73,72,71,66,66,66,66))]
        self.assertEqual([r['action'] for r in results],['HOLD','HOLD','SUSTAINED','HOLD','HOLD','HOLD','NATIVE'])

    def test_shadow_crash(self):
        # Independent process with no shared descriptors for control.
        p=subprocess.Popen([sys.executable,'-IB',Path(__file__).resolve().with_name('shadow.py')],stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE)
        with p:
            p.stdin.write(b'{}\n')
            p.stdin.flush()
            self.assertEqual(json.loads(p.stdout.readline())['action'],'INVALID')
            p.kill()
            self.assertLess(p.wait(timeout=2),0)
        self.assertEqual(Shadow().step(sample(big=90000))['action'],'STOP')

    def test_profiles(self):
        bridge=ProfileBridge()
        for name in ('power-saver',None,'performance'):
            self.assertEqual(bridge.change(name,STOCK,STOCK,STOCK)['ceiling'],SAVER)
        self.assertEqual(bridge.change('performance',STOCK,SAVER,STOCK,validated=True)['ceiling'],SAVER)
        self.assertEqual(plan('performance',STOCK,STOCK,STOCK)['ceiling'],NORMAL)
        self.assertEqual(plan('performance',SAVER,STOCK,STOCK,qualified=True)['ceiling'],SAVER)
        for opts in ({'owners':2},{'healthy':False}):
            self.assertEqual(plan('balanced',STOCK,STOCK,STOCK,**opts)['state'],'abort')

    def test_qos(self):
        a=Readback()
        self.assertEqual(a.request(1,10,1745),'pending')
        self.assertEqual(a.observe(1,250010,2802),'pending')
        self.assertEqual(a.request(2,250020,1277),'pending')
        self.assertEqual(a.observe(1,300000,1745),'obsolete')
        self.assertEqual(a.observe(2,500000,851),'external')
        self.assertEqual(a.observe(2,600000,1277),'confirmed')
        self.assertEqual(a.observe(2,700000,1745),'abort')
        self.assertEqual(a.observe(2,800000,851),'abort')
        for fail in (lambda q:q.tick(1000020),lambda q:q.observe(1,19,1277),
                     lambda q:q.observe(1,50,1277,'userspace'),lambda q:q.request(2,50,1745)):
            q=Readback()
            q.request(1,20,1277)
            self.assertEqual(fail(q),'abort')

    def test_graph(self):
        r=snapshot()
        self.assertFalse(runtime(r)['faults'])
        for edit in (lambda a:a['zones'].pop('big'),lambda a:a['cooling'].clear(),
                     lambda a:a['zones']['big'].update(links=[]),lambda a:a['em'].clear(),
                     lambda a:a['em']['mid'].update(cpus=[6,7]),lambda a:a['gpu'].clear(),
                     lambda a:a['writers'].append('ppd'),lambda a:a.update(drivers_ok=False),
                     lambda a:a['zones']['big'].update(policy='step_wise'),
                     lambda a:a['cooling'][CDEV['mid']].pop('power_actor'),
                     lambda a:a['irq'].clear(),lambda a:a.update(irq_errors=['timeout'])):
            bad=copy.deepcopy(r)
            edit(bad)
            self.assertTrue(runtime(bad)['faults'])
        self.assertIn('IRQ no progress:12',runtime(r|dict(us=2,expected_irq=['12']),r)['faults'])

    def test_gpu(self):
        g=dict(cur_freq=151000000,max_freq=848000000,governor='simple_ondemand',transitions=2,runtime='active')
        a,b=dict(us=1,gpu=g),dict(us=2000000,gpu=g)
        e=list(events('x 1.001: devfreq_monitor: dev_name=1c500000.gpu    freq=151000000 polling_ms=50 load=60'))
        self.assertIn('inspect-governor-PM-OPP-ACPM',diagnose(a,b,e))
        self.assertIn('endpoint-alias',diagnose(a,dict(us=2,gpu=g|dict(transitions=4)),[]))
        self.assertIn('PM-suspended-at-end',diagnose(a,dict(us=2,gpu=g|dict(runtime='suspended')),[]))
        self.assertIn('low-window-load',diagnose(a,b,[e[0]|dict(load=1)]))
        self.assertEqual(diagnose(a,b|dict(gpu={}),[]),['devfreq-unavailable'])

    def test_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            th=root/'sys/class/thermal/thermal_zone0'
            th.mkdir(parents=True)
            (th/'type').write_text('big-thermal')
            (th/'temp').mkdir()  # never read
            (root/'proc').mkdir()
            (root/'proc/interrupts').write_text('  13: 1 3 GIC 212 tmu\n')
            r=capture(root)
            self.assertEqual(r['irq'],{'13':4})
            self.assertTrue(runtime(r)['faults'])

    def test_stages(self):
        for k in SECONDS:
            a=packet(k)
            self.assertEqual(assess(k,a)['verdict'],'observed')
            self.assertFalse(assess(k,a)['physical_allowed'])
            a[EVIDENCE[k]]=False
            self.assertNotEqual(assess(k,a)['verdict'],'observed')
        for change in (dict(usb=False),dict(available_kB=2048),dict(battery=10),
                       dict(guard_alive=False),dict(policies=[])):
            a=packet('D')
            a['rows'][1]['telemetry'].update(change)
            self.assertEqual(assess('D',a)['verdict'],'stop')
        p=packet('A')
        del p['rows'][2]
        self.assertEqual(assess('A',p)['reason'],'timeline')

    def test_stream(self):
        self.assertEqual(list(records(['{']))[0]['loss'],'malformed')
        self.assertEqual(list(records([json.dumps(dict(source='event',text='disconnected test'))]))[0]['loss'],'USB')
        a=[0]*32
        a[0]=40
        x=a.copy()
        x[11]=-1
        event=dict(source='phone',monotonic_ns=1,text='C351 '+' '.join(map(str,a))+'\nX036 '+' '.join(map(str,x))+'\n')
        self.assertTrue(list(records([json.dumps(event)]))[0]['trailing_policies'][0]['clock_error'])


if __name__=='__main__':
    unittest.main()
