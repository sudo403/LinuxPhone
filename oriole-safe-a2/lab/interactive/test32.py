"""NI-03.2 isolated wire and launcher tests. No device clients."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, sys, os, json
from lab.interactive import delivery,monitor,report
from lab.interactive.host03.session import Session
here=Path(__file__).resolve().parent
with TemporaryDirectory() as tmp:
    base=Path(tmp)
    for mode in ('power','goff','probe','display','safe','offline'):
        client=Session(base,'VM',mode,None)
        client.prepare()
        assert not client.public and not client.owns
        try:delivery.send(None,None,mode,'unexpected',None,client.pin)
        except ValueError as e:assert str(e)=='offline key'
        else:raise AssertionError
    for option in ('--power-probe','--gpu-probe','--gpu-display-probe','--desktop-gpu-offline','--desktop-safe'):
        r=subprocess.run([sys.executable,'-IB',here/'launcher.py','check',option,'--desktop-offline'],capture_output=True)
        assert r.returncode==2 and b'not allowed' in r.stderr
    # Exercise the real supervisor decision block with synthetic clocks and files.
    src=(here/'supervisor.c').read_text()
    block=src[src.index('      if(s->gpu32==2&&now>entered+'):src.index('      if(!ready&&now>=next)')]
    hdr=(here/'perf32.h').read_text().replace('/newroot/run/nura/ux/','./')
    (base/'perf32.h').write_text(hdr)
    (base/'policy.c').write_text(r'''#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
struct live {uint64_t sensors;struct {int fault;}g;struct {long long jobs,busy_ns,delta_ns;int busy;}p;int gfreq,peak,avail,limited,reason;};
struct shared {long long heat35[20],top35[20],budget35[20];unsigned mask341;int phoc342,phosh342,stop342,gpu32,power351,return351_source,handoff,logger_dead,kmsg_error;struct live l;};
#include "perf32.h"
#define SEC 1000000000ULL
#define FAIL31(...) ((void)0)
enum {GUI=1,SENSOR,CONFIRM};
void request(struct live*l,int v){if(!l->reason)l->reason=v;}
int main(int argc,char**argv){
 struct shared sh={.handoff=2,.gpu32=1},*s=&sh;
 struct live*l=&sh.l;
 uint64_t entered=0,next=0,now=SEC;
 int test=atoi(argv[1]),want=atoi(argv[2]);
 if(test==1)l->g.fault=1;
 if(test==2)s->gpu32=2;
 if(test==3)l->limited=1;
 if(test==4)s->logger_dead=1;
 for(;now<=atoi(argv[3])*SEC;now+=SEC){
'''+block+r'''
   if(l->reason)break;
 }
 assert(l->reason==want);
 char raw[4096]={0};assert(data32(raw,sizeof raw,s)>0);
 assert(strstr(raw,"N32 state ")&&strstr(raw,"N32 limits "));
 assert(!strstr(raw,"private"));
 return 0;
}
''')
    subprocess.run(['cc','-std=gnu11','-fsanitize=undefined','policy.c','-o','policy'],cwd=base,check=True)
    (base/'private').write_text('private')
    (base/'layer').symlink_to('private')
    for status,case,reason,seconds in [(-1,2,0,40),(-1,2,1,41),(57,0,3,7),(58,0,3,7),(64,0,3,7),(0,3,2,1),(0,0,0,50),(21,0,0,100),(0,1,1,1),(21,2,3,7),
            (0,2,3,7),(10,3,2,1),(10,0,1,16),(0,0,1,67),(77,0,1,1),(124,0,1,1),(0,4,1,1)]:
        (base/'status').write_text(str(status)+chr(10))
        subprocess.run(['./policy',str(case),str(reason),str(seconds)],cwd=base,check=True)
    (base/'frame').write_text('1000000 '+'0 '*18+'0'+chr(10))
    subprocess.run(['./policy','0','1','22'],cwd=base,check=True)
    print('PASS NI-03.2 simulated GPU fault, sensor, hang, probe completion, missing journal, stale compositor')
    log=monitor.Log(base)
    wire=monitor.Wire(log,None)
    out=[]
    j=delivery.Journal(base,out.append)
    for v in ['state 1 21 5 151 0 36000 6000000 0',
              'frame 20 1 1 0 0 0 0 0 0 0 0 3 2 1 0 0 0 0 0 1000000',
              'frame 40 1 5 4 400 20000 30000 35000 1 100 92000 3 3 2 0 0 0 1 200 1000000',
              'lat 1 10 20 30 40 50 60 8010','proof 2 14 12','layer 20 30 12 100 200 300','frame bad','state 1 2 3']:
        b=('N32 '+v+'\n').encode()
        wire.ingest(b[:6],False);wire.ingest(b[6:],False)
    j.poll()
    assert any('Pixman' in x for x in out) and j.gpu_status==21
    os.close(log.fd)
    f=log.run/'events.jsonl'
    text=report.performance32(f,lambda n,v:(base/n).write_text(v))
    assert len(json.loads((base/'performance.json').read_text()))==6
    assert '8…8' in text and '40…40' in text and '1 из 2' in text
    report.one(f,base/'html')
    assert any('DRM flip' in p.read_text() for p in (base/'html').glob('*.html'))
print('PASS NI-03.2 modes, offline key guard, split ACM frames, idle, latency, renderer, HTML')
