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


def synthetic(d,legacy):
    # Temporary mock in an isolated directory, never in an admission tree.
    (d/'stream').mkdir(parents=True)
    def put(name,data):
        (d/(name+'.json')).write_text(json.dumps(data))
    label='NI-03.6.1' if legacy else 'NI-03.9.2'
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
    for i in range(2,20):
        t=i*1000000
        event(f'ORIOLE HEARTBEAT 00000000-0000-0000-0000-000000000000 {i}\nNURA NI-03 SUP=1 beat={i} uptime_ms={i*1000} app=0 frames=1 reason=0 limited=0 big=33000 mid=33000 little=33000 g3d=33000 tpu=33000 isp=33000 dC=250 battery=84 available_kB=5000000 MHz=1,1,1,1,1,1,1,1 cpu=0,0,0,0,0,0,0,0 gpu_MHz=151 cooling=0\n')
        for row in [f'N32 limits 0 0 0 {t}',f'N32 thermal {t} 0 0 0 0 0 100 100 100 7 100 0 100 1 242 35000 35000 0 0 0','N32 state 2 0 0 151 0 35000 6000000 0']:
            event(row+'\n')
            event(row,'performance')
        if not legacy:
            event(f'G391 {t} {t-10} {t-12} 0 {t-20} 0\n')
        if i==3 and not legacy:
            row='N39 meta 0 '+base64.b64encode(zlib.compress(json.dumps(dict(index=0,wire='power',start_us=t-1,us=t)).encode())).decode()
            event(row+'\n')
            event(row,'ni039')
        for policy,mask in ((0,15),(4,48),(6,192)):
            vals=dict(mono_us=t,policy_id=policy,actual_max=100,requested_max=100,actual_governor=2,
                      detected_cpu_mask=mask,sensor_us=t-1,cached_current=100,effective_max=100,validation_observed_max=100,
                      transition_age_us=100,transition_started_us=1000000,transition_completed_us=1000100,
                      transition_duration_us=100,since_completion_us=t-1000100,transition_deadline_us=2000000,
                      last_confirmed_us=1000100,last_validation_us=t-1,last_request_us=1000000)
            for name,cols in [('C351',st.COLUMNS),('X036',st.X_COLUMNS036)]:
                event(name+' '+' '.join(str(vals.get(k,0)) for k in cols)+'\n')
    event('L351 19000100 1000 0 0 1 1 1 2 1\n')
    if not legacy:
        put('ni03',dict(ev.load(d/'ni03.json'),acm_reader=1))
        event('F392 18999990 19000000 19000050 19 0\n')
        event('ACK392 19000000','receipt392')
        event('R392 19000000 19000300\n')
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
        for old in (True,False):
            d=self.logs/('ni.old' if old else 'ni.new')
            path=synthetic(d,old)
            stage='power361' if old else 'power'
            def verify():
                return ev.verify(d,stage,'f'*64,'mock')
            self.assertEqual(len(verify()['samples']),18)
            raw=path.read_text()
            for before,after in [('big=33000','big=73000'),('dC=250','dC=420'),('session-stop','lost'),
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

    def test_recovery_boundary(self):
        from lab.interactive.ni039 import recovery391 as rec
        j=s.Journal(self.logs,self.plan)
        j.stop('thermB','STOP')
        with self.assertRaises(s.Stop):
            rec.old_boundary(self.logs,j.folder,'fixture')
        for k in s.ORDER[:3]:
            j.rows[k]['status']='PASS'
        self.plan['kits']={'NI-03.9':dict(revision=rec.BASE_REV,sha256={'boot.img':'changed'})}
        j.render()
        with self.assertRaisesRegex(s.Stop,'NI-03.9'):
            rec.old_boundary(self.logs,j.folder,'fixture')
        self.plan['kits']['NI-03.9']['sha256']['boot.img']=rec.BASE_BOOT
        j.render()
        with self.assertRaisesRegex(s.Stop,'испытаний'):
            rec.old_boundary(self.logs,j.folder,'fixture')

    def test_host_auth_failure_leaves_checkpoint(self):
        from lab.interactive.ni039 import requalify392 as rec
        self.app.BASE=self.root
        (self.root/'baseline.json').write_text('{"id":"fixture"}')
        prior=self.logs/'hardware-suite-20000101-000001'
        prior.mkdir()
        self.plan['kits']={'NI-03.9.2':{'revision':'mock'}}
        self.app.prepare_usb.side_effect=PermissionError('host only')
        with patch.object(rec,'requalify',return_value=([],{'previous_review':'mock'})),patch.multiple(
                s,program=lambda _:self.plan,offline=Mock(),overview=Mock(),laptop=Mock(),run_steps=Mock()),patch(
                'builtins.input',return_value='RAM '+s.key(self.plan)[:12]),patch.object(
                s.sys.stdin,'isatty',return_value=True),patch.object(s.sys.stdout,'isatty',return_value=True):
            with self.assertRaises(PermissionError):
                s.main(self.app,['--requalify'])
            s.run_steps.assert_not_called()
        self.assertEqual(s.recent(self.logs),prior)
        self.assertTrue((s.recent(self.logs,False)/'offline').exists())

    def test_authorization(self):
        with patch.object(s,'adb',side_effect=['devices\nx unauthorized','devices\nx device']),patch.object(s.time,'sleep'):
            s.wait_auth(self.app,'x',lambda:False)
        self.app.authorized.assert_called_once_with('x')
        with patch.object(s,'adb',return_value='devices\nx device\ny device'),self.assertRaises(s.Stop):
            s.wait_auth(self.app,'x',lambda:False)

    def test_decline_and_scope(self):
        with self.assertRaises(s.Stop):
            s.Permit(self.plan,0,lambda _:'')
        for p,k in [(self.plan,'gpu'),({},'power361')]:
            with self.assertRaises(s.Stop):
                self.permit.issue(p,k)
        self.permit.issue(self.plan,'power361')
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'power361')
        self.permit.advance()
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'power361')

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
            journal.attach(k,d)
            (journal.folder/(k+'.shadow.jsonl')).write_text('{"action":"NATIVE"}\n')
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
                stream=lambda _:None,sha=lambda _:'test'):
            try:
                s.run_steps(self.app,self.plan,self.permit,j,'fixture','mock')
            except s.Stop as exc:
                j.stop(s.ORDER[self.permit.index],str(exc))
        return j

    def test_complete(self):
        j=self.simulate()
        self.assertEqual(self.calls,list(s.ORDER))
        self.assertEqual(j.data['status'],'PASS')
        self.assertIn('thermD',(j.folder/'REPORT.html').read_text())
        with self.assertRaises(s.Stop):
            s.restore(self.logs,j.folder,{},'fixture','mock')
        with self.assertRaises(s.Stop):
            s.restore(self.logs,j.folder,self.plan,'fixture','mock')

    def test_five_after_verified_display(self):
        self.permit=s.Permit(self.plan,8,lambda _:'RAM '+s.key(self.plan)[:12])
        j=self.simulate()
        self.assertEqual(j.data['status'],'PASS')
        self.assertEqual(self.calls,['devfreq','goff','thermG','netprobe','gpu'])

    def test_missing_receipt_denies_next_stage(self):
        self.permit=s.Permit(self.plan,8,lambda _:'RAM '+s.key(self.plan)[:12])
        j=self.simulate('missing-acm')
        self.assertEqual(self.calls,['devfreq'])
        self.assertEqual(j.rows['devfreq']['status'],'STOP')
        self.assertEqual(j.rows['goff']['status'],'BLOCKED')

    def test_review_does_not_grant_consent(self):
        from lab.interactive.ni039 import requalify392
        self.app.BASE=self.root
        (self.root/'baseline.json').write_text('{"id":"fixture"}')
        prior=self.logs/'hardware-suite-20000101-000001'
        prior.mkdir()
        (prior/'suite.json').write_text('{"program":{}}')
        self.plan['kits']={'NI-03.9.2':{'revision':'mock'}}
        with patch.object(requalify392,'requalify',return_value=([None],{'previous_review':'mock'})),patch.multiple(
                s,program=lambda _:self.plan,offline=Mock(),overview=Mock(),show=Mock(),laptop=Mock(),
                run_steps=Mock()),patch('builtins.input',return_value='') as question,patch.object(
                s.sys.stdin,'isatty',return_value=True),patch.object(s.sys.stdout,'isatty',return_value=True):
            s.main(self.app,['--requalify','--dry-run'])
            question.assert_not_called()
            s.laptop.assert_not_called()
            with self.assertRaisesRegex(s.Stop,'смена программы'):
                s.main(self.app,['--resume'])
            question.assert_not_called()
            self.app.prepare_usb.assert_not_called()
            s.run_steps.assert_not_called()

    def test_devfreq_only(self):
        with self.assertRaises(s.Stop):
            s.Permit(self.plan,8,lambda _:'RAM '+s.key(self.plan)[:12],True)
        with self.assertRaises(s.Stop):
            s.Permit(self.plan,9,lambda _:'',True)
        with self.assertRaises(s.Stop):
            s.main(self.app,['--only-devfreq'])
        self.permit=s.Permit(self.plan,8,lambda _:'RAM '+s.scope(self.plan,8,True)[1][:12],True)
        j=self.simulate()
        self.assertEqual(self.calls,['devfreq'])
        self.assertEqual(j.data['status'],'PAUSED')
        self.assertEqual(j.rows['devfreq']['status'],'PASS')
        self.assertTrue(all(j.rows[k]['status']=='SKIPPED' for k in s.ORDER[9:]))
        with self.assertRaises(s.Stop):
            self.permit.issue(self.plan,'goff')

    def test_first_stop_after_display(self):
        self.permit=s.Permit(self.plan,8,lambda _:'RAM '+s.key(self.plan)[:12])
        j=self.simulate('devfreq')
        self.assertEqual(j.data['status'],'STOP')
        self.assertEqual(self.calls,['devfreq'])
        self.assertEqual(j.rows['goff']['status'],'BLOCKED')

    def test_loss(self):
        j=self.simulate('thermC')
        self.assertEqual(j.rows['thermC']['status'],'STOP')
        self.assertEqual(j.rows['thermD']['status'],'BLOCKED')
        self.assertEqual(self.calls.count('thermC'),1)

    def test_interrupt(self):
        j=self.simulate('interrupt')
        self.assertEqual(self.calls,['power361'])
        self.assertEqual(j.data['status'],'STOP')

    def test_resume_raw(self):
        d=self.logs/'ni.fixture'
        path=synthetic(d,True)
        j=s.Journal(self.logs,self.plan)
        j.attach('power361',d)
        shadow=j.folder/'power361.shadow.jsonl'
        shadow.write_text(''.join(json.dumps(dict(action='NATIVE',clock='batch',us=i*1000000))+'\n' for i in range(2,20)))
        j.rows['power361']['sources']=s.sources(d)
        j.result('power361',ev.verify(d,'power361','f'*64,'mock'),shadow)
        self.assertEqual(len(s.restore(self.logs,j.folder,self.plan,'f'*64,'mock')),1)
        path.write_text(path.read_text()+'{')
        with self.assertRaises((ValueError,s.Stop)):
            s.restore(self.logs,j.folder,self.plan,'f'*64,'mock')

    def test_relink(self):
        d=self.root/'stream'
        d.mkdir()
        (d/'events.jsonl').touch()
        (d/'hosts').touch()
        a=net.Session(self.root,'fixture','gpu',d)
        a.wire39='netprobe'
        a.cancel.wait=Mock(side_effect=[False,False,False,False,True])
        buses=[Mock(),Mock()]
        with patch.multiple(net,ROOT=d,interface=lambda _:('test',2),default_safe=lambda _:True,
                activate=Mock(),ready=Mock(side_effect=[True,False,False,True]),
                internet_probe=Mock(return_value=(('DNS',True),('HTTPS APK',True)))),\
                patch('dbus.SystemBus',side_effect=buses),patch.object(net.sp,'run',return_value=Mock(returncode=0)):
            a.network(Mock())
        self.assertTrue(a.net39['recovered'])
        for bus in buses:
            bus.close.assert_called_once()


if __name__=='__main__':
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main()
