"""Offline H, crash isolation, host gates and reports. No device clients."""
from pathlib import Path
import os,sys,subprocess as sp,tempfile,json,struct,signal,zlib
from types import SimpleNamespace as NS
import gpu_report as gp,report,test33,gate34
from lab.interactive import launcher
from lab.interactive.host03.session import failure34
from unittest.mock import patch
here=Path(__file__).resolve().parent
def proof():
    diag=dict(stages=dict.fromkeys('ABCDEFGH','PASS'),invalid_packets=0,conflicts=[],process_status=0,
      frames={str(n):dict(complete=True,agrees=True) for n in (1,2,3)},
      gl=['GL_RENDERER=Mali-G78 (Panfrost)'],
      records=[dict(test=i,mismatches=0,code=0,admitted=1,limited=0,jobs0=i,jobs1=i+1) for i in range(24)])
    perf=[dict(kind='proof',frames=12,jobs_after=35,jobs_before=2)]
    for display in (True,False):
        diag['marks']=[dict(step=s,event=e,index=i,signal=0,rc=0)
            for i,(s,e) in enumerate([(x,y) for x in list(range(1,28 if display else 17))+[30] for y in (0,1)]+[(0,4)])]
        assert gate34.accepted34(diag,perf,display)
        with tempfile.TemporaryDirectory() as tmp:
            logs=Path(tmp)
            def fixture(mode,marks):
                d=logs/('ni.'+mode);d.mkdir()
                (d/'attempt').write_text('NI-03.9.2')
                (d/'result.txt').write_text('OK')
                for name,value in [('ni03',dict(release='NI-03.9.2',build=gate34.build34(),revision='lab',mode=mode,wire39=mode)),
                  ('gpu-diagnostics',dict(diag,marks=marks)),('performance',perf),('display-report',[dict(reason=1,limited=0)])]:
                    (d/(name+'.json')).write_text(json.dumps(value))
                for key in ('baseline','android','after'):(d/(key+'.json')).write_text(json.dumps(dict(id='fixture')))
                os.utime(d/'attempt',(2 if mode=='display' else 1,)*2)
            if display:
                fixture('probe',diag['marks'][:32]+[dict(x,index=32+i) for i,x in enumerate(diag['marks'][-3:])])
                assert gate34.eligible34(logs,'fixture','display','lab')
                assert not gate34.eligible34(logs,'fixture','goff','lab')
                fixture('display',diag['marks'])
                assert gate34.eligible34(logs,'fixture','goff','lab')
                assert not gate34.eligible34(logs,'fixture','goff','other')
                assert not gate34.eligible34(logs,'other','gpu','lab')
                meta=logs/'ni.display/ni03.json'
                original=meta.read_text()
                meta.write_text(original.replace('NI-03.9.2','NI-03.5.2'))
                assert not gate34.eligible34(logs,'fixture','gpu','lab')
                meta.write_text(original)
                (logs/'ni.display/stop.txt').touch()
                assert not gate34.eligible34(logs,'fixture','gpu','lab')
        assert not gate34.accepted34(diag,perf,not display)
        for bad in [dict(process_status=139),dict(gl=['GL_RENDERER=llvmpipe']),dict(marks=diag['marks'][:-1]),dict(invalid_packets=1)]:
            assert not gate34.accepted34(dict(diag,**bad),perf,display)
    print('PASS simulated eligibility, software, crash, missing exit, invalid packet')
def main(d):
    proof()
    for i in range(-1,260):
        assert report.session_reason(i) and report.gpu_reason(i)
    assert 'SIGSEGV' in report.gpu_reason(139) and report.session_reason(7)=='GUI'
    assert failure34(NS(stage='Systemd'),False)=='userspace'
    assert 'GPU' in failure34(NS(gpu_status=139),False)
    assert not gate34.eligible34(d,None,'goff','test')
    (d/'result.txt').write_text('matched')
    with patch.object(launcher,'report',side_effect=KeyError(7)):launcher.finish(None,d)
    assert (d/'result.txt').read_text()=='matched' and (d/'report-error.txt').exists()
    opts='clang -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all'.split()
    sp.run([*opts,*sp.check_output(['pkg-config','--cflags','libdrm'],text=True).split(),here/'test34.c','-o',d/'fixture'],check=True)
    sp.run([*opts,'-DNI33_PTY','-DFILES33="."',here/'usb_pty.c','-o',d/'pty'],check=True)
    for n,expected in [(0,0),(60,68),(61,61),(62,62),(26,26),(67,67),(68,68),(77,77),(6,134),(7,135),(11,139)]:
        p=d/str(n);p.mkdir()
        proc=sp.run([d/'fixture',str(n)],cwd=p,capture_output=True,timeout=5)
        assert proc.returncode==expected and not proc.stderr,(n,proc.returncode,proc.stderr[:300])
        data=(p/'trace').read_bytes()
        rows=list(struct.iter_unpack('<21q',data))
        assert rows[-1][1]==4 and rows[-1][15]==expected
        if expected>=128:assert rows[-2][1]==3 and rows[-2][16]==n
        if n in (0,11):
            packets=test33.replay(d/'pty',p)
            result=json.loads((p/'report/gpu-diagnostics.json').read_text())
            assert len(result['marks'])==len(rows) and result['marks'][-1]['rc']==expected
            if not n:assert len(rows)==31
            c=gp.Capture()
            c.feed(packets[0][:-2]+b'zz')
            assert c.bad
    p=d/'timeout';p.mkdir()
    with sp.Popen([d/'fixture','124'],cwd=p,start_new_session=True) as child:
        try:child.wait(.4);raise AssertionError()
        except sp.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL)
    print('PASS H loop ASan UBSan padded BGRX, small size, stride, modifier, map/export/import errors, thermal, timeout, signals & PTY')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:main(Path(root))
