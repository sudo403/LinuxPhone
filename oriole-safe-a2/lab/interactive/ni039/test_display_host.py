"""Host-only negative tests. No samples from the owner's private logs in git."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from lab.interactive import gate34, stability351, report
from lab.interactive.ni039 import display_replay, evidence as ev, suite
from shadow import Shadow, ZONES, GAP


def trace(display):
    steps=list(range(1,28 if display else 17))+[30]
    marks=[dict(step=s,event=e,signal=0,rc=0,index=i,mono_us=100+i)
           for i,(s,e) in enumerate([(s,e) for s in steps for e in (0,1)]+[(0,4)])]
    return dict(marks=marks,stages=dict.fromkeys('ABCDEFGH','PASS'),invalid_packets=0,
                conflicts=[],process_status=0,gl=['GL_RENDERER=Mali-G78 (Panfrost)'],
                frames={str(i):dict(complete=True,agrees=True) for i in (1,2,3)},
                records=[dict(test=i,mismatches=0,code=0,admitted=1,limited=0,jobs0=i,jobs1=i+1)
                         for i in range(24)])


class Host(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        self.perf=[dict(kind='proof',frames=12,jobs_before=2,jobs_after=35)]
        self.put('performance',self.perf)

    def put(self,name,body):
        (self.d/(name+'.json')).write_text(json.dumps(body))

    def test_output_context_never_selects_mode(self):
        for mode,count,wrong in [('probe',35,'display'),('display',57,'probe')]:
            g=trace(mode=='display')
            self.assertEqual(len(g['marks']),count)
            self.put('gpu-diagnostics',g)
            self.put('ni03',dict(mode=wrong))
            self.assertEqual(stability351.evidence(self.d,True,mode)['gpu_state'],'PASS')
            (self.d/'ni03.json').unlink()
            self.assertEqual(stability351.evidence(self.d,True,mode)['gpu_state'],'PASS')
            self.assertNotEqual(stability351.evidence(self.d,True,wrong)['gpu_state'],'PASS')

    def test_bad_trace(self):
        for display in [False,True]:
            for change in ['truncated','corrupt','reordered','clock','conflict','record','pixels','exit','type']:
                g=trace(display)
                m=g['marks']
                if change=='truncated':m.pop()
                if change=='corrupt':g['invalid_packets']=1
                if change=='reordered':m[1],m[2]=m[2],m[1]
                if change=='clock':m[-1]['mono_us']=1
                if change=='conflict':g['conflicts']=[28]
                if change=='record':g['records'][3]['test']=1
                if change=='pixels':g['records'][2]['mismatches']=1
                if change=='exit':m[-1]['rc']=77
                if change=='type':m[0]['step']=True
                self.assertFalse(gate34.accepted34(g,self.perf,display),change)

    def test_stage_binding(self):
        cfg=dict(mode='display',wire39='display')
        snap=dict(wire='display',index=0,start_us=3,us=4)
        ev.check_mode('display',cfg,[snap],[])
        for stage,c,shots,scene in [
                ('probe',cfg,[snap],[]),('display',cfg,[],[]),('display',cfg,[snap],[(0,)]),
                ('display',dict(cfg,mode='probe'),[snap],[]),
                ('display',dict(cfg,wire39='probe'),[snap],[]),
                ('display',cfg,[dict(snap,wire='probe')],[]),
                ('display',cfg,[snap,snap],[])]:
            with self.assertRaises(suite.Stop):
                ev.check_mode(stage,c,shots,scene)

    def test_context_substitution(self):
        path=self.d/'wire/events.jsonl'
        path.parent.mkdir()
        path.touch()
        for body in ('{"mode":"display","mode":"probe"}','{"mode":"probe"}','[]','{'):
            (self.d/'ni03.json').write_text(body)
            with self.assertRaises(ValueError):
                report.one(path,self.d/'out',expected=dict(mode='display'))

    def test_bad_manifest(self):
        statuses=['PASS']*7+['STOP']+['BLOCKED']*5
        reason='расхождение session-status'
        plan=dict(steps=[[k,*ev.PLAN[k]] for k in ev.ORDER],
                  kits={'NI-03.9.1':dict(revision=display_replay.BASE)})
        saved=dict(source='physical-program',status='STOP',reason=reason,program=plan,
                   steps={k:dict(status=v,reason=reason) for k,v in zip(ev.ORDER,statuses)})
        display_replay.boundary(saved,dict(plan,host_revision='test'))
        for bad in [dict(saved,reason='GPU error'),dict(saved,program=dict(plan,steps=[])),
                    dict(saved,source='offline'),dict(saved,status='PASS')]:
            with self.assertRaises(suite.Stop):
                display_replay.boundary(bad,plan)

    def test_ota(self):
        self.put('android',dict(ota='idle'))
        self.put('after',dict(ota=None))
        for k in ['android-details','after-details']:self.put(k,dict(update_engine=None))
        self.assertEqual(ev.ota_status(self.d),['UNKNOWN','UNKNOWN'])
        for value in ['ambiguous','UPDATE_STATUS_DOWNLOADING','UPDATE_STATUS_UPDATED_NEED_REBOOT',
                      'UPDATE_STATUS_IDLE']:
            self.put('after-details',dict(update_engine=value))
            with self.assertRaises(suite.Stop):ev.ota_status(self.d)
        self.put('after',dict(ota='idle'))
        self.assertEqual(ev.ota_status(self.d)[1],'UPDATE_STATUS_IDLE')

    def test_duplicate_clock(self):
        f=dict(us=3000000,now_us=3001000,proxy=False,unit='mC',limited=0,zones=dict.fromkeys(ZONES,32000))
        o=Shadow()
        o.step(f)
        repeat=dict(f,now_us=3051000)
        r=o.step(repeat)
        self.assertEqual(r['action'],'REPEAT')
        self.assertEqual(r['zones']['big']['age_us'],51000)
        self.assertEqual(len(o.series['big'].samples),1)
        for change in [f,dict(repeat,us=2900000),dict(repeat,now_us=3000001),
                       dict(repeat,zones=dict(f['zones'],big=31000)),dict(repeat,unit='C'),
                       dict(repeat,now_us=f['us']+GAP+1)]:
            o=Shadow()
            o.step(f)
            self.assertEqual(o.step(change)['action'],'INVALID')
        o=Shadow()
        o.step(f)
        self.assertEqual(o.step(dict(repeat,limited=1))['action'],'HOLD')
        self.assertEqual(o.step(dict(repeat,zones=dict(f['zones'],big=96000)))['action'],'STOP')

    def test_scene(self):
        scene=[2000000,4100000,85,200,1000,4000000,60,2,4,151000000,151000000]
        rows=[[1000000,{},[],151],[3100000,{},[],151],[5000000,{},[],151]]
        def check(seq,inside):
            return ev.scene_evidence(seq,[dict(opp_khz={'g3d':[151000,302000]})],
                                     rows,[dict(mono_us=4200000)],inside)
        flight=[[3000000]+[0]*7+[302000000]]
        self.assertEqual(check(scene,flight)['transitions_delta'],2)
        for i,val in [(0,0),(1,4999999),(3,85),(5,-1),(6,59),(8,1),(10,151)]:
            bad=scene.copy()
            bad[i]=val
            with self.assertRaises(suite.Stop):check(bad,flight)
        for rows2 in [[],flight+[[3000000]+[0]*7+[151000000]]]:
            with self.assertRaises(suite.Stop):check(scene,rows2)


if __name__=='__main__':unittest.main()
