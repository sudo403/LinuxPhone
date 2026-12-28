"""Exercise NI037's three isolated namespaces with extra pre-TCP fault injection."""
from contextlib import ExitStack
import os
import subprocess as sp
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'research/ni037'))
import netlab

if __name__=='__main__' and len(sys.argv)==1:
    default=netlab.out('ip','-j','route','show','default')
    sp.run(['unshare','-Urn','--',sys.executable,'-B',__file__,'inside',
            str(os.stat('/proc/self/ns/net').st_ino)],check=True,timeout=40)
    assert default==netlab.out('ip','-j','route','show','default')
elif __name__=='__main__' and sys.argv[1]=='inside':
    out=netlab.out
    def observe(*cmd,**kwargs):
        answer=out(*cmd,**kwargs)
        if 'curl' not in cmd or observe.tested:return answer
        observe.tested=True
        assert os.stat('/proc/self/ns/net').st_ino!=int(sys.argv[2])
        client=cmd[:cmd.index('curl')]
        try:
            out('nft','-f','-',input="""table ip loss50 {
 chain forward {
  type filter hook forward priority -5; policy accept;
  iifname "usb0" oifname "wan0" tcp dport 8443 counter drop
 }
}
""")
            assert out(*client,'dig','+tries=1','+time=1','+short','@192.0.2.2','nura.test')=='192.0.2.2'
            test=sp.run([*cmd[:-1],'-w','%{http_code} %{time_connect} %{time_appconnect}',cmd[-1]],
                        stderr=sp.DEVNULL,stdout=sp.PIPE,timeout=5)
            assert test.returncode==28 and all(float(x)==0 for x in test.stdout.split()) and len(test.stdout.split())==3
            print('PASS DNS with TCP timeout before TLS and HTTP, curl=28')
        finally:
            out('nft','delete','table','ip','loss50')
        assert out(*cmd,**kwargs)==answer
        out('ip','link','set','wan0','down')
        assert sp.run(cmd,stderr=sp.DEVNULL,stdout=sp.DEVNULL,timeout=5).returncode!=0
        out('ip','link','set','wan0','up')
        assert out(*cmd,**kwargs)==answer
        print('PASS uplink loss and recovery')
        return answer
    observe.tested=False
    netlab.out=observe
    with ExitStack() as stack,tempfile.TemporaryDirectory() as tmp:
        netlab.lab(stack,Path(tmp))
        assert observe.tested
