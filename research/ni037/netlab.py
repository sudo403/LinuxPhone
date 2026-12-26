"""Three ephemeral Linux network namespaces. No host NM profile, route or external uplink."""
import json, os, subprocess as sp, sys, tempfile, time
from pathlib import Path
from contextlib import ExitStack

def out(*cmd,**kw):
    return sp.run(cmd,check=True,text=True,stdout=sp.PIPE,timeout=5,**kw).stdout.strip()

def lab(stack,tmp):
    if os.stat('/proc/self/ns/net').st_ino==int(sys.argv[2]):raise ValueError('host namespace')
    if [r['ifname'] for r in json.loads(out('ip','-j','link'))]!=['lo']:raise ValueError('dirty namespace')
    def spawn(*args):
        p=stack.enter_context(sp.Popen(args,stdout=sp.DEVNULL))
        stack.callback(p.terminate)
        return p
    def peer(dev,prefix):
        proc=spawn('unshare','-n','sleep','40')
        for _ in range(100):
            if os.stat(f'/proc/{proc.pid}/ns/net').st_ino!=os.stat('/proc/self/ns/net').st_ino:break
            time.sleep(.01)
        else:raise TimeoutError('namespace')
        ns=['nsenter','-t',str(proc.pid),'-n','--']
        out('ip','link','add',dev,'type','veth','peer','name','eth0','netns',str(proc.pid))
        out('ip','addr','add',prefix+'.1/29','dev',dev)
        out('ip','link','set',dev,'up')
        out(*ns,'ip','addr','add',prefix+'.2/29','dev','eth0')
        out(*ns,'ip','link','set','eth0','up')
        out(*ns,'ip','link','set','lo','up')
        return ns
    client=peer('usb0','10.77.0')
    server=peer('wan0','192.0.2')
    out(*client,'ip','route','add','default','via','10.77.0.1')
    assert out(*server,'ip','route','show','default')==''
    Path('/proc/sys/net/ipv4/ip_forward').write_text('1')
    out('nft','-f','-',input="""table ip ni037 {
 chain forward {
  type filter hook forward priority 0; policy drop;
  ct state established,related accept
  iifname "usb0" oifname "wan0" ip daddr 192.0.2.2 udp dport 53 accept
  iifname "usb0" oifname "wan0" ip daddr 192.0.2.2 tcp dport 8443 accept
 }
 chain post {
  type nat hook postrouting priority 100;
  oifname "wan0" ip saddr 10.77.0.2 masquerade
 }
}
""")
    cert=tmp/'cert';key=tmp/'local'
    out('openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=nura.test','-addext','subjectAltName=DNS:nura.test','-keyout',key,'-out',cert,stderr=sp.DEVNULL)
    spawn(*server,'dnsmasq','-d','-C','/dev/null','--log-facility=-','--log-queries','--no-hosts','--no-resolv','--no-poll','--address=/nura.test/192.0.2.2','--user=root','--group=root','--pid-file=')
    spawn(*server,sys.executable,'-c',"""import http.server as h,ssl,sys
class Reply(h.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length',str(len(self.client_address[0])))
        self.end_headers()
        self.wfile.write(self.client_address[0].encode())
    def log_message(self,*args):pass
srv=h.HTTPServer(('192.0.2.2',8443),Reply)
c=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
c.load_cert_chain(*sys.argv[1:])
srv.socket=c.wrap_socket(srv.socket,server_side=True)
srv.serve_forever()""",str(cert),str(key))
    time.sleep(.8)
    def request():
        ip=out(*client,'dig','+tries=1','+time=1','+short','@192.0.2.2','nura.test')
        assert ip=='192.0.2.2',ip
        assert out(*client,'curl','-q','--noproxy','*','-fsS','--max-time','3','--cacert',cert,'--resolve','nura.test:8443:'+ip,'https://nura.test:8443/')=='192.0.2.1'
    request()
    out('ip','link','set','usb0','down')
    assert sp.run([*client,'dig','+tries=1','+time=1','+short','@192.0.2.2','nura.test'],stdout=sp.DEVNULL,timeout=4).returncode!=0
    out('ip','link','set','usb0','up')
    time.sleep(.3)
    request()
    out('nft','delete','table','ip','ni037')
    for name in ['usb0','wan0']:out('ip','link','del',name)
    assert out('nft','list','tables')==out('ip','route')==''
    print('PASS veth ×2, nftables NAT source, actual DNS, verified TLS, link loss/recovery, cleanup (host kernel only)')

if __name__=='__main__':
    if len(sys.argv)==1:
        routes=out('ip','-j','route','show','default')
        sp.run(['unshare','-Urn','--',sys.executable,__file__,'inside',str(os.stat('/proc/self/ns/net').st_ino)],check=True,timeout=35)
        assert routes==out('ip','-j','route','show','default')
    elif sys.argv[1]=='inside':
        with ExitStack() as stack, tempfile.TemporaryDirectory() as tmp:lab(stack,Path(tmp))
