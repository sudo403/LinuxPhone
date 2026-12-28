"""Three isolated namespaces, real DROP policy, TLS, NAT, DNS and EOF rollback."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'oriole-safe-a2/lab/interactive/host03'))
import forward51 as lease


def out(*args, **kwargs):
    return sp.check_output(args, timeout=6, text=True, **kwargs).strip()


def lab(tmp, stack):
    if str(os.stat('/proc/self/ns/net').st_ino) == sys.argv[2]:
        raise ValueError('host namespace')
    if [r['ifname'] for r in json.loads(out('ip','-j','link'))] != ['lo']:
        raise ValueError('dirty namespace')

    def spawn(*args, **kw):
        proc = stack.enter_context(sp.Popen(args, **kw))
        stack.callback(proc.terminate)
        return proc

    def peer(dev, prefix):
        peer = spawn('unshare', '-n', 'sleep', '90')
        for _ in range(100):
            if os.stat(f'/proc/{peer.pid}/ns/net').st_ino != os.stat('/proc/self/ns/net').st_ino:
                break
            time.sleep(.01)
        else:
            raise TimeoutError('peer namespace')
        ns = ['nsenter','-t',str(peer.pid),'-n','--']
        out('ip','link','add',dev,'type','veth','peer','name','eth0','netns',str(peer.pid))
        for space, name, ip in (([],dev,prefix+'.1/29'),(ns,'eth0',prefix+'.2/29')):
            out(*space,'ip','addr','add',ip,'dev',name)
            out(*space,'ip','link','set',name,'up')
        out(*ns,'ip','link','set','lo','up')
        return ns

    client = peer('usb0','10.77.0')
    server = peer('wan0','192.0.2')
    out(*client,'ip','route','add','default','via','10.77.0.1')
    out('ip','route','add','default','via','192.0.2.2')
    assert lease.uplink(lease.ip('route','show','table','all'), lease.ip('rule','show')) == 'wan0'
    Path('/proc/sys/net/ipv4/ip_forward').write_text('1')
    out('nft','-f','-',input="""table ip nm-shared-usb0 {
 chain post {
  type nat hook postrouting priority 100;
  ip saddr 10.77.0.0/29 ip daddr != 10.77.0.0/29 masquerade
 }
}
""")
    out('iptables','-P','FORWARD','DROP')
    out('iptables','-A','FORWARD','-p','udp','--dport','53','-j','ACCEPT')
    out('iptables','-A','FORWARD','-p','udp','--sport','53','-j','ACCEPT')
    out('iptables','-A','FORWARD','-p','tcp','--dport','8443','-j','REJECT')
    prior = out('iptables','-S')
    cert, key = tmp/'cert', tmp/'key'
    out('openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=nura.test',
        '-addext','subjectAltName=DNS:nura.test','-keyout',key,'-out',cert,stderr=sp.DEVNULL)
    spawn(*server,'dnsmasq','-d','-C','/dev/null','--no-hosts','--no-resolv','--no-poll',
          '--address=/nura.test/192.0.2.2','--user=root','--group=root','--pid-file=',stderr=sp.DEVNULL)
    spawn(*server,sys.executable,'-B','-c',"""
import http.server as h,ssl,sys
from server import Reply
srv=h.HTTPServer(('192.0.2.2',443),Reply)
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(*sys.argv[1:])
srv.socket=ctx.wrap_socket(srv.socket,server_side=True)
srv.serve_forever()""",cert,key,cwd=HERE)
    time.sleep(.9)
    assert out(*client,'dig','+tries=1','+time=2','+short','@192.0.2.2','nura.test') == '192.0.2.2'
    cmd = [*client,'curl','-q','--noproxy','*','-fs','--max-time','2','--cacert',cert,
           '--resolve','nura.test:443:192.0.2.2','https://nura.test/']
    assert sp.run(cmd,timeout=4).returncode == 28
    print('PASS pre-fix DNS works and TLS times out under FORWARD DROP', flush=True)
    src = Path(lease.__file__).read_text().split("if __name__ ==")[0]
    src += r"""
status = Path('/proc/self/status').read_text()
assert int(re.search(r'^CapEff:\s*(\w+)',status,re.M)[1],16)==1<<12
assert re.search(r'^NoNewPrivs:\s*1$',status,re.M)
assert '10.77.0.0/29 ip daddr != 10.77.0.0/29 masquerade' in output(
    '/usr/bin/nft','-n','list','table','ip','nm-shared-usb0')
assert 'policy drop;' in output('/usr/bin/nft','list','chain','ip','filter','FORWARD')
supervise('vm',0,lambda port,usb,idx:'wan0' if (usb,idx)==('usb0',7) else None)
"""
    helper = spawn('/usr/bin/setpriv','--no-new-privs','--bounding-set=-all,+net_admin',
                   '/usr/bin/python3','-IB','-c',src,env=lease.ENV,stdin=sp.PIPE,stdout=sp.PIPE)

    def exchange(data, state):
        helper.stdin.write(data)
        helper.stdin.flush()
        assert helper.stdout.readline().strip() == state

    exchange(b'usb0 7\n',b'web')
    assert out(*cmd) == '192.0.2.1'
    assert out('iptables','-S').startswith(prior)
    exchange(b'usb0 8\n',b'unchanged')
    assert out('iptables','-S') == prior
    exchange(b'usb0 7\n',b'web')
    assert out(*cmd) == '192.0.2.1'
    exchange(b'-\n',b'closed')
    assert out('iptables','-S') == prior
    exchange(b'usb0 7\n',b'web')
    helper.stdin.close()
    assert helper.wait(timeout=10) == 0
    assert out('iptables','-S') == prior
    print('PASS real TLS 443 + NAT, unchanged DROP and explicit rules, wrong ifindex, reconnect, close, EOF')
    # The sole writer of another lease pipe dies without any signal to the helper.
    reader,writer = os.pipe()
    owner = spawn(sys.executable,'-c',
                  'import os,time; os.write(1,b"usb0 7\\n"); time.sleep(60)',stdout=writer)
    os.close(writer)
    orphan = spawn('/usr/bin/setpriv','--no-new-privs','--bounding-set=-all,+net_admin',
                   '/usr/bin/python3','-IB','-c',src,env=lease.ENV,stdin=reader,stdout=sp.PIPE)
    os.close(reader)
    assert orphan.stdout.readline().strip() == b'web'
    assert out(*cmd) == '192.0.2.1'
    owner.kill()
    assert owner.wait(timeout=5) < 0
    assert orphan.wait(timeout=10) == 0 and out('iptables','-S') == prior
    print('PASS SIGKILL of launcher fixture, rules removed by surviving helper')


if __name__ == '__main__':
    if len(sys.argv) == 1:
        sp.run(['unshare','-Urn','--',sys.executable,'-B',__file__,'inside',
                str(os.stat('/proc/self/ns/net').st_ino)], timeout=90, check=True)
    elif len(sys.argv) == 3 and sys.argv[1] == 'inside':
        with ExitStack() as stack, tempfile.TemporaryDirectory() as directory:
            lab(Path(directory), stack)
