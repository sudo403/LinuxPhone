import json
import os
from pathlib import Path
import pty
import select
import subprocess
import tempfile
import tty
import unittest
from lab.interactive import monitor, stability351
from lab.interactive.ni039 import protocol392 as proto, test_suite
from safe.installer import Stop


class Protocol(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)

    def test_pty(self):
        exe=self.root/'pump'
        subprocess.run(['clang','-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        Path(__file__).with_name('test_wire392.c'),'-o',exe],check=True)
        for mode in range(3):
            master,slave=pty.openpty()
            tty.setraw(slave)
            os.set_blocking(slave,False)
            with subprocess.Popen([exe,str(master),str(mode)],pass_fds=[master]) as proc:
                os.close(master)
                if mode==2:
                    os.write(slave,b'wrong\n')
                if mode==0:
                    log=monitor.Log(self.root)
                    wire=monitor.Wire(log,None)
                    reader=monitor.ACMReader(slave)
                    while select.select([reader.notify],[],[],3)[0] and reader.receive(wire):
                        pass
                    reader.close(wire)
                    log.close()
                    frames,windows=proto.read(log.run/'events.jsonl')
                    self.assertEqual([x[0] for x in frames],['F04'])
                    self.assertFalse(windows)
                self.assertEqual(proc.wait(3),0)
                os.close(slave)

    def test_closing(self):
        path=test_suite.synthetic(self.root/'fixture',False)
        data=path.read_text()
        policies,life=stability351.wire_records(path)
        proto.confirm(path,policies,life,False)
        for before,after in [('F04','E392 4'),('19000050','21000000'),('18999990','19000001'),
                             ('F04','F39'),('19000050 19 0','19000050 18 0'),
                             ('19000050 19 0','19000050 19 1')]:
            path.write_text(data.replace(before,after))
            with self.assertRaises(Stop):
                proto.confirm(path,policies,life,False)
        path.write_text(data)
        for k,v in [('pending_max',100),('effective_max',0),('last_validation_us',1)]:
            with self.assertRaises(Stop):
                proto.confirm(path,policies[:-1]+[dict(policies[-1],**{k:v})],life,False)

    def test_native_owner(self):
        from lab.interactive.ni04.policy import native_stock, CFG
        path=test_suite.synthetic(self.root/'fixture',False)
        rows,life=stability351.wire_records(path)
        stock=native_stock(dict(CFG,mode='native'))
        self.assertEqual(stock,{0:1803000,4:2253000,6:2802000})
        self.assertIsNone(stability351.native_limits('NI-04'))
        for p in rows:
            top=stock[p['policy_id']]
            p.update(requested_max=0,last_request_us=0,operation=3,cpuinfo_max=top,original_max=top,
                     original_min=300000,transition_state='CONFIRMED' if p['actual_max']==top else 'EXTERNAL_LIMIT')
        with self.assertRaises(Stop):
            proto.confirm(path,rows,life,False)
        proto.confirm(path,rows,life,False,native=stock)
        for k,v in [('write_bytes',1),('requested_max',500000),('actual_max',2802001),
                    ('thermal_level',1),('operation',2),('governor_changed',1),('last_request_us',1)]:
            with self.assertRaises(Stop):
                proto.confirm(path,rows[:-1]+[dict(rows[-1],**{k:v})],life,False,native=stock)

    def test_windows(self):
        low=151000000
        high=302000000
        scene=(1,2050000,0,120,0,54000000,60,0,0,low,low)
        def analyze(rows):
            return proto.analyze(rows,scene,{low,high},4000000)
        rows=[]
        for i in range(30):
            now=10+i*67000
            fields=[i,0,now,now+67000,i*4,i*4+4,i*1800000,(i+1)*1800000,
                    0,0,low,low,-1,1,2,2200,1200,now,40000,39000,275,0,1]
            rows.append(dict(zip(proto.FIELDS,fields)))
        self.assertFalse(analyze(rows)['active_upshift'])
        extra=dict(rows[-1],index=30,step=1,start=2100000,end=2150000,j0=120,j1=160,
                   b0=54000000,b1=90000000,sensor=2050000)
        self.assertTrue(analyze(rows+[extra])['high_wall_duty'])
        self.assertFalse(analyze(rows+[extra])['active_upshift'])
        rise=dict(extra,t1=1,hz1=high)
        self.assertTrue(analyze(rows+[rise])['active_upshift'])
        self.assertFalse(analyze(rows+[dict(rise,active=0)])['active_upshift'])
        for k,v in [('sensor',1),('allow',0),('cooling',1),('index',31),('j1',1),('t1',0),
                    ('b1',180000000),('gpu',70000),('active',-1),('target',5),('step',3)]:
            with self.assertRaises(Stop):
                analyze(rows+[dict(rise,**{k:v})])
