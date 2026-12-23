"""Exercise installed host tools against a disposable TCP receiver in a private netns.
No USB mapping. No attempt to emulate AVB, board selection or the behavior of ABL.
"""
import hashlib
import socket
import subprocess
import struct
from pathlib import Path

def require(ok,msg):
    if not ok:
        raise RuntimeError(msg)

def chunk(c,n):
    buf=bytearray()
    while len(buf)<n:
        data=c.recv(n-len(buf))
        require(data,'truncated frame')
        buf.extend(data)
    return bytes(buf)

def frame(c):
    n=struct.unpack('>Q',chunk(c,8))[0]
    require(0<n<=64*1024**2,'bad frame')
    return chunk(c,n)

def send(c,b):
    c.sendall(struct.pack('>Q',len(b))+b)

def transfer(s,verb,name):
    expected=Path('/images',name).read_bytes()
    selector='tcp:127.0.0.1:'+str(s.getsockname()[1])
    tool=['/usr/bin/fastboot','-s',selector,verb,'/images/'+name]
    with subprocess.Popen(tool,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
        try:
            c,_=s.accept()
            with c:
                c.settimeout(5)
                c.sendall(b'FB01')
                require(chunk(c,4)==b'FB01','version')
                got=False
                end=False
                while True:
                    first=c.recv(1)
                    if not first:
                        break
                    n=struct.unpack('>Q',first+chunk(c,7))[0]
                    require(0<n<1024,'bad command length')
                    cmd=chunk(c,n)
                    print(name,cmd.decode(),flush=True)
                    if cmd.startswith(b'getvar:'):
                        val={b'getvar:max-download-size':b'0x0f900000',
                             b'getvar:is-userspace':b'no',b'getvar:product':b'oriole'}.get(cmd)
                        send(c,b'OKAY'+val if val else b'FAILmock: unsupported')
                    elif cmd.startswith(b'download:') and not got:
                        require(int(cmd[9:],16)==len(expected),'size changed')
                        send(c,b'DATA'+cmd[9:])
                        body=bytearray()
                        while len(body)<len(expected):
                            body.extend(frame(c))
                        require(body==expected,'download changed')
                        print('exact',len(body),hashlib.sha256(body).hexdigest(),flush=True)
                        got=True
                        send(c,b'OKAY')
                    elif cmd==b'boot' and verb=='boot' and got and not end:
                        end=True
                        send(c,b'OKAY')
                    else:
                        raise RuntimeError('unexpected command')
                require(got and end==(verb=='boot'),'missing download/boot')
            reply=proc.communicate(timeout=5)[0]
            require(proc.returncode==0,repr(reply))
        finally:
            if proc.poll() is None:
                proc.kill()
                print(proc.communicate()[0][-400:])

require(not Path('/dev/bus/usb').exists() and not Path('/sys/bus/usb').exists(),'use isolated runner')
require({n for _,n in socket.if_nameindex()}=={'lo'},'not isolated')
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    s.settimeout(6)
    s.listen()
    for v,f in [('stage','ram-overlays.img'),('stage','vendor_boot.img'),('boot','boot.img')]:
        transfer(s,v,f)
print('PASS: host transport only')
