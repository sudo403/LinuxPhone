"""Offline only. Tests never instantiate a physical transport."""
import base64
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
import zlib
from lab.interactive import report, stability351 as st
from lab.interactive.ni039 import suite as s, evidence as ev
from lab.interactive.host03 import session as net


class TemperatureSeries(unittest.TestCase):
    def test_weighted(self):
        from lab.interactive.ni039.summary import sample_log
        data=[[t,dict(big=30000 if t<500000 else 50000,bat=26000),[],None,0]
              for t in [0,500000,500000,*range(1000000,31000000,1000000),33000000,1000000]]
        rows=list(sample_log(data))
        self.assertEqual(len(rows),len(data)-1)
        self.assertEqual(rows[1][5]['big'],40)
        self.assertEqual(rows[6][6],{'5':dict(big=48000,bat=26000)})
        self.assertEqual(rows[-3][6]['30'],dict(big=49667,bat=26000))
        for r in rows[-2:]:
            self.assertEqual(r[5:],[{},{}])


def synthetic(d,legacy,*,big16=33000):
    # Temporary mock in an isolated directory, never in an admission tree.
    (d/'stream').mkdir(parents=True)
    def put(name,data):
        (d/(name+'.json')).write_text(json.dumps(data))
    label='NI-03.6.1' if legacy else 'NI-04.4'
    put('ni03',dict(mode='power',release=label,transport='physical-usb',wire39='power',
                    revision=ev.PREV if legacy else 'mock',build=ev.OLD_BUILD if legacy else ev.gate34.build34()))
    ident='f'*64
    base=dict(id=ident,product='oriole',slot='a',bootloader=ev.BL,radio=ev.RADIO)
    android=dict(base,transport='adb',virtual_ab='true',dynamic='true',build=ev.BUILD,locked=False,
                 vbstate='unlocked',verified='orange',vbmeta_digest=ev.VBMETA,boot_completed='1',
                 ota='idle',dtbo_idx='0',battery=85,fingerprint='fixture')
    put('stock',dict(android,locked=True,vbstate='locked',verified='green'))
    for k in ('android','after'):
        put(k,android)
        put(k+'-details',{'ro.build.fingerprint':'fixture','update_engine':'UPDATE_STATUS_IDLE'})
    fb=dict(base,transport='fastboot',locked=False,slot_count=2,userspace='no',snapshot='none',
            successfula='yes',successfulb='yes',unbootablea='no',unbootableb='no',max_download=100000000,
            **{'retry-counta':'0','retry-countb':'0'})
    put('before',fb)
    put('now',fb)
    put('baseline',dict(fb,locked=True))
    (d/'result.txt').write_text('fixture')
    (d/'attempt').write_text(label)
    (d/'fb.raw').write_text('mock')
    path=d/'stream/events.jsonl'
    lines=[]
    def event(txt,src='phone'):
        row=dict(source=src,text=txt,monotonic_ns=len(lines),utc='2026-01-01T00:00:00Z')
        if src=='phone' and not legacy:
            row['acm_rx_ns']=len(lines)
        lines.append(json.dumps(row)+'\n')
    event('connected fixture','event')
    ceilings={0:1803000,4:1999000,6:1745000}
    stock={0:1803000,4:2253000,6:2802000}
    if not legacy:
        kmsg=''
        for j,(cpu,cap) in enumerate(ceilings.items()):
            t=8500000+j*1000000
            user=stock[cpu]
            lev=1 if cpu==0 else 2
            kmsg+=f'6,{2*j},{t+500},-;NI04 cold {cpu} 34000 400000 {lev} {t} {user} {cap} {cap} 400000 0 {t+100} {user} 400000 400000 400000 {lev} {t+400} {user} {cap} {cap} 400000 0 0 0\n'
            kmsg+=f'6,{2*j+1},{t+600},-;NI04 polls {cpu} 5 5 5 5 5 5\n'
        kmsg+='6,6,10500650,-;NI04 GPU QoS kHz 848000 762000 848000\n'
        kmsg+='6,7,10500700,-;NI04 bootstrap QoS released\n'
        event(f'ORIOLE KMSG offset=0 bytes={len(kmsg)}\n{kmsg}\n')
    for i in range(2,20):
        t=i*1000000
        event(f'ORIOLE HEARTBEAT 00000000-0000-0000-0000-000000000000 {i}\nNURA NI-03 SUP=1 beat={i} uptime_ms={i*1000} app=0 frames=1 reason=0 limited=0 big={big16 if i==16 else 33000} mid=33000 little=33000 g3d=33000 tpu=33000 isp=33000 dC=250 battery=84 available_kB=5000000 MHz=1,1,1,1,1,1,1,1 cpu=0,0,0,0,0,0,0,0 gpu_MHz=151 cooling=0\n')
        for row in [f'N32 limits 0 0 0 {t}',f'N32 thermal {t} 0 0 0 0 0 100 100 100 7 100 0 100 1 242 35000 35000 0 0 0','N32 state 2 0 0 151 0 35000 6000000 0']:
            event(row+'\n')
            event(row,'performance')
        if not legacy:
            event(f'G391 {t} {t-10} {t-12} 0 {t-20} 0\n')
        if i in (3,8,17) and not legacy:
            from lab.interactive.ni04.policy import CDEV,CFG
            idx=(3,8,17).index(i)
            r=dict(index=idx,wire='power',start_us=t-1,us=t,irq={'0':1,'1':0},
                   native=dict(actors=0,errors=0,irq=[1,0],samples=[i]*6),
                   zones={z:{} for z in ('isp','tpu','bat')},cooling={},opp_khz={},cpu={},
                   gpu=dict(governor='simple_ondemand',runtime='suspended'))
            for z,c in CDEV.items():
                _,_,h,_,_,budget,*_=CFG['a2'][z]
                a=CFG['a2'][z][0]
                links=[dict(type=c,trip='active' if z=='g3d' else 'passive',mC=a)]
                if h:links.append(dict(type=c,trip='active',mC=h))
                r['zones'][z]=dict(policy='step_wise',links=links,budget_mW=budget)
                r['cooling'][c]=dict(max=1,state=0)
                r['cooling'][c]['max']=2
                r['opp_khz'][z]=[151000,762000,CFG['limits_kHz'][z]]
                if z!='g3d':
                    from lab.interactive.ni04.policy import CPU
                    opp=sorted({400000,ceilings[CPU[z]],CFG['limits_kHz'][z]})
                    r['opp_khz'][z]=opp
                    r['cooling'][c]['max']=len(opp)-1
                r['cpu'][z]=dict(governor='schedutil')
            row=f'N39 meta {idx} '+base64.b64encode(zlib.compress(json.dumps(r).encode())).decode()
            event(row+'\n')
            event(row,'ni039')
        for policy,mask in ((0,15),(4,48),(6,192)):
            vals=dict(mono_us=t,policy_id=policy,actual_max=100,requested_max=100,actual_governor=2,
                      detected_cpu_mask=mask,sensor_us=t-1,cached_current=100,effective_max=100,validation_observed_max=100,
                      transition_age_us=100,transition_started_us=1000000,transition_completed_us=1000100,
                      transition_duration_us=100,since_completion_us=t-1000100,transition_deadline_us=2000000,
                      last_confirmed_us=1000100,last_validation_us=t-1,last_request_us=1000000)
            if not legacy:
                cap=ceilings[policy] if i<=10 else stock[policy]
                vals.update(requested_max=0,original_min=400000,original_max=stock[policy],
                            cpuinfo_max=stock[policy],last_request_us=0,operation=3,
                            transition_state=2 if cap<stock[policy] else 0,
                            actual_max=cap,cached_current=cap,effective_max=cap,validation_observed_max=cap)
            for name,cols in [('C351',st.COLUMNS),('X036',st.X_COLUMNS036)]:
                event(name+' '+' '.join(str(vals.get(k,0)) for k in cols)+'\n')
    event('L351 19000100 1000 0 0 1 1 1 2 1\n')
    if not legacy:
        put('ni03',dict(ev.load(d/'ni03.json'),acm_reader=1))
        event('F04 18999990 19000000 19000050 19 0\n')

        size=sum(len(r['text'].encode()) for r in map(json.loads,lines) if r['source']=='phone')
        event(json.dumps(dict(end='tty EOF',bytes=size,last_ns=len(lines)-1,end_ns=len(lines))),'acm-rx')
    event('disconnected fixture','event')
    event('session-stop','event')
    path.write_text(''.join(lines))
    report.one(path,d)
    return path


class Suite(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.logs=self.root/'logs'
        self.logs.mkdir()
        self.app=Mock(P=self.root)
        self.plan=dict(steps=list(s.ORDER))
        self.calls=[]
        self.permit=s.Permit(self.plan,0,lambda _: 'RAM '+s.key(self.plan)[:12])

    def test_stream(self):
        for old in (False,):
            d=self.logs/('ni.old' if old else 'ni.new')
            path=synthetic(d,old)
            stage='power'
            def verify():
                return ev.verify(d,stage,'f'*64,'mock')
            self.assertEqual(len(verify()['samples']),18)
            self.assertEqual(verify()['cold']['cpu']['mid']['policy_max_kHz'],[1999000,400000,1999000])
            raw=path.read_text()
            for before,after in [('848000 762000 848000','848000 762000 762000'),
                    ('848000 762000 848000','848000 848000 848000'),
                    ('NI04 bootstrap QoS released','NI04 missing'),('NI04 cold 4','NI04 cold 0'),('NI04 cold 6','NI04 lost 6'),
                    ('400000 400000 400000 1','400000 400000 400000 0'),
                    ('8500100 1803000','8500100 1000000'),('8500400','8500000'),
                    ('400000 0 0 0','400000 0 0 1'),('big=33000','big=73000'),('dC=250','dC=420'),('session-stop','lost'),
                    ('N32 limits 0 0 0 3000000','N32 limits 0 0 0 1'),('X036 ','corrupt '),
                    ('1 1 1 2 1','1 4 1 2 1'),('connected fixture','connected fixture'),('L351','lost')]:
                if before==after:
                    path.write_text(raw+'{')
                else:
                    path.write_text(raw.replace(before,after,1))
                with self.assertRaises((s.Stop,ValueError,KeyError)):
                    verify()
            path.write_text(raw)
            (d/'after.json').unlink()
            with self.assertRaises(s.Stop):
                verify()

    def test_native_transfer(self):
        d=self.logs/'ni.new'
        path=synthetic(d,False)
        raw=path.read_text()
        kernel=(d/'phone-kmsg.txt').read_text()
        policies,_=st.wire_records(path)
        snapshots=ev.extra(path)[0]
        stock=st.native_limits('NI-04.4')
        ev.cold(kernel,snapshots,policies,native=stock)
        for row in policies:
            if row['policy_id']==6:
                row['actual_max']=1745000
        with self.assertRaisesRegex(ValueError,'stock ceilings'):
            ev.cold(kernel,snapshots,policies,native=stock)
        # Post-handover CPU transients must survive replay, GPU and battery
        # remain independent. Preserve all wire lengths.
        hot=self.logs/'ni.spike'
        synthetic(hot,False,big16=73000)
        self.assertEqual(ev.verify(hot,'power','f'*64,'mock')['samples'][-4][1]['big'],73000)
        for token,replacement in [('big=33000','big=90000'),('g3d=33000','g3d=70000')]:
            start=raw.index('beat=16 ')
            path.write_text(raw[:start]+raw[start:].replace(token,replacement,1))
            with self.assertRaises(s.Stop):
                ev.series(path)

    def test_guard(self):
        d=self.logs/'ni.new'
        path=synthetic(d,False)
        points=ev.admissions(path)
        self.assertEqual(len(points),18)
        self.assertEqual(points[-1]['worker_age_us'],10)
        self.assertEqual(points[-1]['denied'],[])
        raw=path.read_text()
        path.write_text(raw.replace('G391 2000000 1999990','G391 2000000 2000010'))
        with self.assertRaises(s.Stop):
            ev.admissions(path)
        path.write_text(raw.replace('1999988 0 1999980','1999988 2 1999980'))
        self.assertEqual(ev.admissions(path)[0]['denied'],['возраст worker'])

    def test_topology(self):
        from lab.interactive.ni04.policy import topology
        path=synthetic(self.logs/'ni.new',False)
        snaps=ev.extra(path)[0]
        self.assertIn('GPU EM',topology(snaps))
        for mutate in [
                lambda r:r['native'].update(errors=1),lambda r:r['native'].update(actors=7),
                lambda r:r['zones']['g3d']['links'].append(dict(type='devfreq-1c500000.gpu',trip='active',mC=58000)),
                lambda r:r['zones']['mid'].update(policy='power_allocator'),
                lambda r:r['native'].update(samples=[1]*6),
                lambda r:r['cooling'].clear(),lambda r:r['zones']['big']['links'].pop(0),
                lambda r:r['gpu'].update(governor='performance')]:
            copies=json.loads(json.dumps(snaps))
            mutate(copies[-1])
            with self.assertRaises(ValueError):
                topology(copies)
        for r in snaps:
            r['native']['actors']=0
            for z in ('little','mid','big'):r['zones'][z]['policy']='step_wise'
        self.assertIn('PI locked big (step_wise)',topology(snaps))

    def test_html_optional(self):
        with patch.object(s.Journal,'optional_report',side_effect=OSError):
            self.assertEqual(self.simulate().data['status'],'PASS')

    def test_adb_stop_recheck_only(self):
        prior=self.logs/'suite'
        prior.mkdir()
        run=self.logs/'ni.mock'
        events=synthetic(run,False)
        for name in ('attempt','before.json','now.json','result.txt','after.json','fb.raw'):
            (run/name).unlink()
        events.write_text('{"source":"event","text":"kernel-ready"}\n')
        cfg=dict(ev.load(run/'ni03.json'),revision=s.OLD_HOST,mode='gpu',wire39='gpu',
                 direct=True,port='port',pid='4ee7')
        (run/'ni03.json').write_text(json.dumps(cfg))
        (run/'stop.txt').write_text('STOP до передачи образов · образы не отправлены · тайм-аут команды')
        (run/'transition.log').write_text('0.000 s   ADB reboot bootloader requested\n')
        (prior/'gpu').symlink_to(run)
        def plan(host,runner,manifest):
            return dict(desktop=True,baseline='fixed',host_revision=host,kits={'NI-04.4':dict(
                revision=host,sha256={'SHA256SUMS':manifest,'nura-run':runner,'boot.img':'same'})})
        old=plan(s.OLD_HOST,s.OLD_RUNNER,s.OLD_MANIFEST)
        new=plan('new','new','new')
        data=dict(status='STOP',source='physical-program',authorized_steps=['gpu'],program=old,
                  steps=dict(gpu=dict(status='STOP',run=run.name)))
        (prior/'suite.json').write_text(json.dumps(data))
        def review():
            return s.review_adb_stop(self.logs,prior,new,'f'*64)
        self.assertEqual(review()[:2],('port','4ee7'))
        self.assertEqual(new['host_revision'],'new')
        for key in ('boot.img','SHA256SUMS'):
            old['kits']['NI-04.4']['sha256'][key]+='changed'
            (prior/'suite.json').write_text(json.dumps(data))
            with self.assertRaises(s.Stop):review()
            old['kits']['NI-04.4']['sha256'][key]=old['kits']['NI-04.4']['sha256'][key][:-7]
        (prior/'suite.json').write_text(json.dumps(data))
        for marker in ('attempt','before.json','now.json','result.txt','collector-failed'):
            (run/marker).write_text('NI-04.4')
            with self.assertRaises(s.Stop):review()
            (run/marker).unlink()
        events.write_text('{"source":"fastboot"}\n')
        with self.assertRaises(s.Stop):review()

    def test_previous_stop_android(self):
        from lab.interactive import launcher
        d=self.logs/'ni.prior'
        synthetic(d,False)
        (d/'attempt').write_text('NI-03.9.2')
        (d/'after.json').unlink()
        self.app.detect.return_value=('unit','port')
        self.app.usb_mode.return_value=('android','3')
        cfg=ev.load(d/'ni03.json')
        (d/'ni03.json').write_text(json.dumps(dict(cfg,port='port',pid='4ee7')))
        row=ev.load(d/'android.json')
        self.app.capture.return_value={k:v for k,v in row.items() if k not in ('ota','fingerprint')}
        self.app.compare_return=launcher.compare_return
        extra={'battery.health':'2','battery.scale':'100','battery.level':'80',
               'battery.temperature':'327','update_engine':None,'ro.build.fingerprint':'fixture'}
        self.app.android_extra.return_value=extra
        with patch.multiple(s,laptop=Mock(),wait_auth=Mock(),adb=Mock(return_value='Thermal Status: 0')),patch.object(s.time,'sleep'):
            self.assertEqual(s.cool(self.app,'f'*64,lambda:False,Mock(folder=self.logs)),('unit','port'))
            for port,fp in [('port','fixture'),('other','fixture'),('port','changed')]:
                j=Mock(folder=self.logs)
                j.adb_stop=(port,'4ee7',dict(row,fingerprint=fp))
                if (port,fp)==('port','fixture'):
                    self.assertEqual(s.cool(self.app,'f'*64,lambda:False,j),('unit','port'))
                else:
                    with self.assertRaises(s.Stop):
                        s.cool(self.app,'f'*64,lambda:False,j)
            extra['ro.build.fingerprint']='different'
            with self.assertRaises(s.Stop):
                s.cool(self.app,'f'*64,lambda:False,Mock(folder=self.logs))
            self.assertFalse((d/'after.json').exists())

    def test_authorization(self):
        with patch.object(s,'adb',side_effect=['devices\nx unauthorized','devices\nx device']),patch.object(s.time,'sleep'):
            s.wait_auth(self.app,'x',lambda:False)
        self.app.authorized.assert_called_once_with('x')
        with patch.object(s,'adb',return_value='devices\nx device\ny device'),self.assertRaises(s.Stop):
            s.wait_auth(self.app,'x',lambda:False)

    def test_decline_and_scope(self):
        with self.assertRaises(s.Stop):
            s.Permit(self.plan,0,lambda _:'')
        for p,k in [(self.plan,'gpu'),({},'power')]:
            with self.assertRaises(s.Stop):
                self.permit.issue(p,k)
        self.permit.issue(self.plan,'power')
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'power')
        self.permit.advance()
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'power')

    def simulate(self,fail=None):
        j=s.Journal(self.logs,self.plan)
        # Simulate a reverified prefix in the temporary test tree only.
        prior=list(s.ORDER[:self.permit.index])
        for k in prior:
            j.rows[k].update(status='PASS',run='ni.'+k,sources={},stream_sha256='test')
        def launch(app,k,plan,permit,journal,device):
            self.calls.append(k)
            if k==fail:
                raise s.Stop('USB')
            d=self.logs/('ni.'+k)
            d.mkdir()
            (d/'events.jsonl').touch()
            journal.attach(k,d)
            if fail=='interrupt':
                permit.stopped=True
            return d
        def chain(*args):
            return [(k,self.logs/('ni.'+k)) for k in prior+self.calls]
        def proof(*args):
            return dict(samples=[],stream_sha256='test',android=True,
                        acm=None if fail=='missing-acm' else {'end':'tty EOF'})
        with patch.multiple(s,program=lambda _:self.plan,cool=Mock(return_value=('fixture','port')),
                sources=lambda _: {},launch=launch),patch.multiple(ev,chain=chain,verify=proof,
                stream=lambda d:d/'events.jsonl',sha=lambda _:'test'):
            try:
                s.run_steps(self.app,self.plan,self.permit,j,'fixture','mock')
            except s.Stop as exc:
                j.stop(s.ORDER[self.permit.index],str(exc))
        return j

    def test_one_desktop(self):
        self.plan=dict(desktop=True,steps=[['gpu','gpu','Phosh',s.DESKTOP]])
        self.permit=s.Permit(self.plan,0,lambda _:'RAM '+s.key(self.plan)[:12])
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'power')
        with self.assertRaises(s.Stop):
            self.permit.issue(dict(self.plan,desktop=False),'gpu')
        with patch.object(s,'program',return_value=self.plan),patch.object(s,'cool',return_value=('unit','port')), \
             patch.object(s,'launch',return_value=self.root) as launch,patch.object(s,'sources',return_value={}), \
             patch.object(ev,'verify',return_value=dict(samples=[],acm={'end':'tty EOF'})):
            j=s.Journal(self.logs,self.plan)
            s.run_steps(self.app,self.plan,self.permit,j,'fixture','mock')
            self.assertEqual(list(j.rows),['gpu'])
            self.assertEqual(launch.call_count,1)
            self.assertEqual(launch.call_args.args[1],'gpu')
            self.assertEqual(j.data['status'],'PASS')
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'gpu')
        synthetic(self.logs/'ni.old',False)
        with self.assertRaises(s.Stop):
            ev.desktop_chain(self.logs,'f'*64,'mock','gpu')

    def test_complete(self):
        j=self.simulate()
        self.assertEqual(self.calls,list(s.ORDER))
        self.assertEqual(j.data['status'],'PASS')
        self.assertIn('display',(j.folder/'REPORT.html').read_text())
        with self.assertRaises(s.Stop):
            s.restore(self.logs,j.folder,{},'fixture','mock')
        with self.assertRaises(s.Stop):
            s.restore(self.logs,j.folder,self.plan,'fixture','mock')

    def test_missing_receipt_denies_next_stage(self):
        self.permit=s.Permit(self.plan,1,lambda _:'RAM '+s.key(self.plan)[:12])
        j=self.simulate('missing-acm')
        self.assertEqual(self.calls,['devfreq'])
        self.assertEqual(j.rows['devfreq']['status'],'STOP')
        self.assertEqual(j.rows['display']['status'],'BLOCKED')

    def test_devfreq_only(self):
        with self.assertRaises(s.Stop):
            s.Permit(self.plan,1,lambda _:'RAM '+s.key(self.plan)[:12],True)
        with self.assertRaises(s.Stop):
            s.Permit(self.plan,2,lambda _:'',True)
        with self.assertRaises(s.Stop):
            s.main(self.app,['--only-devfreq'])
        self.permit=s.Permit(self.plan,1,lambda _:'RAM '+s.scope(self.plan,1,True)[1][:12],True)
        j=self.simulate()
        self.assertEqual(self.calls,['devfreq'])
        self.assertEqual(j.data['status'],'PAUSED')
        self.assertEqual(j.rows['devfreq']['status'],'PASS')
        self.assertTrue(all(j.rows[k]['status']=='SKIPPED' for k in s.ORDER[2:]))
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'display')

    def test_first_stop_after_power(self):
        self.permit=s.Permit(self.plan,1,lambda _:'RAM '+s.key(self.plan)[:12])
        j=self.simulate('devfreq')
        self.assertEqual(j.data['status'],'STOP')
        self.assertEqual(self.calls,['devfreq'])
        self.assertEqual(j.rows['display']['status'],'BLOCKED')

    def test_loss(self):
        j=self.simulate('devfreq')
        self.assertEqual(j.rows['devfreq']['status'],'STOP')
        self.assertEqual(j.rows['display']['status'],'BLOCKED')
        self.assertEqual(self.calls.count('devfreq'),1)

    def test_interrupt(self):
        j=self.simulate('interrupt')
        self.assertEqual(self.calls,['power'])
        self.assertEqual(j.data['status'],'STOP')

    def test_resume_raw(self):
        d=self.logs/'ni.fixture'
        path=synthetic(d,False)
        j=s.Journal(self.logs,self.plan)
        j.attach('power',d)
        j.rows['power']['sources']=s.sources(d)
        j.result('power',ev.verify(d,'power','f'*64,'mock'))
        self.assertEqual(len(s.restore(self.logs,j.folder,self.plan,'f'*64,'mock')),1)
        path.write_text(path.read_text()+'{')
        with self.assertRaises((ValueError,s.Stop)):
            s.restore(self.logs,j.folder,self.plan,'f'*64,'mock')

    def test_desktop_keeps_network(self):
        d=self.root/'stream'
        d.mkdir()
        (d/'events.jsonl').touch()
        (d/'hosts').touch()
        a=net.Session(self.root,'fixture','gpu',d)
        a.wire39='gpu'
        a.direct=True
        def finish(*args):
            if a.net39.get('https'):
                a.cancel.set()
                return True
            return False
        a.cancel.wait=Mock(side_effect=finish)
        bus=Mock()
        with patch.multiple(net,ROOT=d,interface=lambda _:('test',2),default_safe=lambda _:True,
                activate=Mock(),ready=Mock(return_value=True),
                internet_probe=Mock(return_value=(('DNS',True),('HTTPS APK',True)))), \
                patch('dbus.SystemBus',return_value=bus),patch('dbus.Interface',return_value=Mock(Get=Mock(return_value=2))),patch.object(net.sp,'run',return_value=Mock(returncode=0)):
            a.network(Mock())
        self.assertTrue(all(a.net39[k] for k in ('dns','https','shared','route')))
        bus.close.assert_called_once()

    def test_relink(self):
        d=self.root/'stream'
        d.mkdir()
        (d/'events.jsonl').touch()
        (d/'hosts').touch()
        a=net.Session(self.root,'fixture','gpu',d)
        a.wire39='gpu'
        a.cancel.wait=Mock(side_effect=[False,False,False,False,True])
        buses=[Mock(),Mock()]
        with patch.multiple(net,ROOT=d,interface=lambda _:('test',2),default_safe=lambda _:True,
                activate=Mock(),ready=Mock(side_effect=[True,True,True,False,False,True,True,True]),
                internet_probe=Mock(return_value=(('DNS',True),('HTTPS APK',True)))),\
                patch('dbus.SystemBus',side_effect=buses),patch.object(net.sp,'run',return_value=Mock(returncode=0)):
            a.network(Mock())
        self.assertTrue(a.net39['recovered'])
        for bus in buses:
            bus.close.assert_called_once()


if __name__=='__main__':
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main()
