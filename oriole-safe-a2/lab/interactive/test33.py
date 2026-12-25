"""Only a Mesa software namespace, a PTY and a synthetic fixture. No USB clients."""
from pathlib import Path
import hashlib, json, os, pty, select, shutil, subprocess as sp, sys, tempfile, tty, time, zlib, struct
from PIL import Image
import gpu_report as gp
import report,monitor
here=Path(__file__).resolve().parent
base='cbf1ed2b646598b1621f108c328c006d0f9726ea'
def check(args,**kw):
    return sp.run(args,check=True,**kw)
def compile_gl(src,binary):
    libs=sp.check_output('pkg-config --cflags --libs egl glesv2 gbm libdrm'.split(),text=True).split()
    check(['cc','-O2','-std=gnu11','-Wall','-Wextra','-Werror','-DOFFLINE_GL','-I',here,src,'-o',binary,*libs,'-lm'])
def run(binary,d,inject='',args=(),want=0):
    d.mkdir()
    cmd='bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --tmpfs /tmp --proc /proc --dev /dev'.split()
    cmd += ['--ro-bind',binary,'/test','--bind',d,'/out','--chdir','/out','--setenv','LIBGL_ALWAYS_SOFTWARE','1','--setenv','GALLIUM_DRIVER','llvmpipe','--setenv','LP_NUM_THREADS','2','--setenv','NI33_INJECT',inject,'/test',*args]
    p=sp.run(cmd,text=True,capture_output=True,timeout=35)
    assert p.returncode==want,(inject,p.returncode,p.stderr[-300:],p.stdout[-300:])
    return p.stdout
def replay(binary,d):
    # Feed the actual nonblocking ACM writer through a raw PTY into Wire.ingest.
    master,slave=pty.openpty()
    tty.setraw(slave)
    log=monitor.Log(d/'wire')
    wire=monitor.Wire(log,None);buffer=bytearray()
    try:
        with sp.Popen([binary,str(master),'1100'],cwd=d,pass_fds=(master,),stdout=sp.PIPE) as proc:
            while select.select([slave],[],[],.12)[0] or proc.poll() is None:
                if not select.select([slave],[],[],.04)[0]:continue
                raw=os.read(slave,3071)
                if not raw:break
                wire.ingest(raw,False);buffer.extend(raw)
            assert proc.wait(timeout=5)==0
    finally:
        os.close(master);os.close(slave);os.close(log.fd)
    assert b'ORIOLE HEARTBEAT' in buffer
    report.one(log.run/'events.jsonl',d/'report')
    return [line for line in buffer.splitlines() if line.startswith(b'G33 ')]
def expect_bad(rows):
    c=gp.Capture()
    for row in rows:c.feed(row)
    results={}
    c.export(results.__setitem__)
    assert 'gpu-actual.png' not in results
    return c
def main(d,save):
    for renderer,jobs in [(1,0),(2,5),(3,0)]:
        rows=[]
        for i in range(2):
            rows.extend([dict(kind='state',gpu_mode=1,status=0,jobs=50+5*i),
                         dict(kind='frame',renderer=renderer,flips=7+i,us=1000+20*i)])
        assert report.composition33(rows)['jobs']==jobs
    partial=d/'lost'/'partial'
    partial.mkdir(parents=True)
    (partial.parent/'ni03.json').write_text(json.dumps(dict(release='NI-03.3',mode='probe')))
    report.one(partial/'events.jsonl',partial.parent)
    missing=json.loads((partial.parent/'gpu-diagnostics.json').read_text())
    assert set(missing['stages'].values())=={'NOT OBSERVED'}
    # Historical direct entry point without calling main02, exactly as in NI-03.2.
    old=sp.check_output(['git','show',base+':oriole-safe-a2/lab/interactive/gpu.c'],cwd=here)
    (d/'historical.c').write_bytes(old)
    (d/'old.c').write_text('''#define main ignored
#include "historical.c"
#undef main
int main(void){
 static struct ipc02 ipc;box=&ipc;
 if(start())return 1;
 int rc=diagnostic();
 FILE*f=fopen("original.rgba","wb");if(!f)return 1;
 fwrite(rgba,1,sizeof rgba,f);fclose(f);
 return rc==3&&checker[0]==0?0:2;
}''')
    compile_gl(d/'old.c',d/'old')
    text=run(d/'old',d/'before')
    assert 'FAIL stale pixel' in text and 'llvmpipe' in text
    original=(d/'before/original.rgba').read_bytes()
    assert len(original)==262144
    oldstats=gp.compare(original,11)[2]
    assert oldstats['first']==dict(x=10,y=9,channel=0,delta=255,expected=(255,0,0,255),actual=(0,0,0,255))
    print('PASS historical bypass',oldstats)
    compile_gl(here/'gpu.c',d/'generic')
    for name in ('cpu','gles'):
        s=run(d/'generic',d/('main-'+name),args=[name])
        assert 'count=240' in s
        if name=='gles':assert 'readback=PASS frames=12 renderer=SOFTWARE' in s
    compile_gl(here/'mobile/probe.c',d/'probe')
    check(['clang','-std=c11','-O2','-Wall','-Wextra','-Werror','-DNI33_PTY','-DFILES33="."',
           '-fsanitize=undefined,address',here/'usb_pty.c','-o',d/'pty'])
    for name,rc in [('pass',24),('checker',57),('pixel',57),('background',57),('alpha',57),('egl',33),('gles',47),('unsafe',77)]:
        dest=d/name
        text=run(d/'probe',dest,name,want=rc)
        records=[dict(zip(gp.FIELDS,struct.unpack('<33q',p.read_bytes()))) for p in sorted(dest.glob('s??'))]
        last=records[-1]
        if name=='pass':
            assert len(records)==23 and all(r['code']==0 and not r['mismatches'] for r in records)
            assert [r['fbo_index'] for r in records[11:]]==[0,1]*6
            for t in range(1,23):
                rb=(dest/f'read-{t:02d}.rgba').read_bytes()
                assert gp.compare(rb,t)[2]['mismatches']==0,t
            print('PASS independent CPU reference vs 22 GLES frames')
            assert 'renderer=SOFTWARE' in text and 'G78 readback jobs GBM content PASS' not in text
            tex=bytes(86 if (i//4^i//64)&1 else 255 for i in range(256))
            assert all(r['checker_crc']==zlib.crc32(tex) for r in records)
        else:assert last['code']==rc
        if name=='checker':assert (dest/'f0').read_bytes()==original
        if name=='pixel':assert (last['x'],last['y'],last['mismatches'],last['inside'])==(10,9,1,1)
        if name=='background':assert last['background']==1
        if name=='alpha':assert last['channel']==3
        if name=='gles':assert last['gl']==0x500
        print('PASS',name,'rc',rc,'steps',len(records),'bad',last['mismatches'])
        if name not in ('pass','checker','pixel'):continue
        rows=replay(d/'pty',dest)
        trace=json.loads((dest/'report/startup.json').read_text())
        assert len(trace)==1 and trace[0]['mono_us']==123456 and trace[0]['mask']==128 and trace[0]['ram_kib']==600000
        out=dest/'report';stats=json.loads((out/'gpu-diagnostics.json').read_text())
        assert not stats['invalid_packets'] and not stats['conflicts']
        assert all(v['complete'] and v['agrees'] for v in stats['frames'].values())
        assert 'gpu-comparison.html' in (out/'session-report.html').read_text()
        if name=='pass':
            for i,label in enumerate(('red','green','blue'),1):
                assert (out/('gpu-'+label+'-actual.rgba')).read_bytes()==(dest/('f'+str(i))).read_bytes()
            assert stats['stages']['H']=='NOT OBSERVED' and stats['stages']['G']=='PASS'
        if name=='pixel':
            assert Image.open(out/'gpu-difference.png').getpixel((10,246))==(255,0,0)
            assert Image.open(out/'gpu-difference.png').getpixel((10,9))==(0,0,0)
            block=next(r for r in rows if r.startswith(b'G33 24 0 '))
            missing=[r for r in rows if not r.startswith(b'G33 24 0 ')]
            expect_bad(missing)
            corrupt=block[:-1]+(b'0' if block[-1:]!=b'0' else b'1')
            assert expect_bad(missing+[corrupt]).bad
            alternate=bytes(4096)
            conflict=b'G33 24 0 %08x '%(zlib.crc32(alternate)^(24<<16))+alternate.hex().encode()
            assert 24 in expect_bad(rows+[conflict]).conflicts
            c=gp.Capture()
            for r in reversed(rows+[block]):c.feed(r)
            results={};c.export(results.__setitem__)
            assert c.duplicates and results['gpu-actual.rgba']==(dest/'f0').read_bytes()
            print('PASS PTY loss, corruption, conflict, reordered, duplicates, raw RGBA + map')
    if save:
        save.mkdir()
        for src,name in [('pass','after'),('pixel','damaged-pixel'),('checker','damaged-texture')]:
            folder=save/name;folder.mkdir()
            for p in (d/src/'report').glob('gpu-*'):
                target=folder/p.name
                if p.suffix=='.html':
                    target.write_text(p.read_text().replace('GPU · offscreen','llvmpipe · программный контроль · без Mali и DMA-BUF'))
                elif p.suffix=='.json':
                    data=json.loads(p.read_text())
                    data.update(software_control=True,renderer='llvmpipe',hardware_confirmed=False)
                    target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
                else:shutil.copyfile(p,target)
        (save/'before.rgba').write_bytes(original)
        (save/'before.png').write_bytes(gp.png(original,'RGBA'))
        (save/'before-difference.png').write_bytes(gp.png(gp.compare(original,11)[1],'RGB'))
        (save/'before.json').write_text(json.dumps(oldstats,indent=2)+'\n')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:main(Path(d),Path(sys.argv[1]) if sys.argv[1:] else None)
