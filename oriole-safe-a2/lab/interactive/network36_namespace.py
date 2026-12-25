#!/usr/bin/python3
"""Explicit isolated fixture; NOT a real host sharing or physical phone test."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

def main():
    if len(sys.argv) == 1:
        parent = os.stat('/proc/self/ns/net').st_ino
        return subprocess.call(['unshare','--user','--map-root-user','--net','--',sys.executable,
                                str(Path(__file__).resolve()),'--inside',str(parent)], timeout=15)
    if len(sys.argv) != 3 or sys.argv[1] != '--inside':
        raise SystemExit('Usage: network36_namespace.py')
    if os.stat('/proc/self/ns/net').st_ino == int(sys.argv[2]):
        raise SystemExit('Refuse the parent network namespace')
    begin=time.monotonic()
    def ip(*args):return subprocess.check_output(['ip',*args],text=True,timeout=2)
    # An existing interface would indicate a non-isolated or unexpected context.
    if {r['ifname'] for r in json.loads(ip('-j','link','show'))} != {'lo'}:
        raise SystemExit('Expected only loopback in fresh namespace')
    assert not json.loads(ip('-j','route','show','default'))
    try:
        ip('link','set','lo','up')
        ip('link','add','nura-h','type','veth','peer','name','nura-p')
        for dev,addr in [('nura-h','10.77.0.1/29'),('nura-p','10.77.0.2/29')]:
            ip('link','set',dev,'mtu','1500');ip('addr','add',addr,'dev',dev);ip('link','set',dev,'up')
        assert not json.loads(ip('-j','route','show','default'))
        links={r['ifname']:r for r in json.loads(ip('-j','link','show'))}
        assert links['nura-h']['mtu']==links['nura-p']['mtu']==1500
        with socket.socket() as listener:
            listener.bind(('10.77.0.2',0));listener.listen(1);listener.settimeout(2)
            with socket.socket() as client:
                client.settimeout(2);client.bind(('10.77.0.1',0));client.connect(listener.getsockname())
                with listener.accept()[0] as server:
                    client.sendall(b'nura');assert server.recv(4)==b'nura'
        ip('link','delete','nura-h')
        assert not any(r.get('dev') in ('nura-h','nura-p') for r in json.loads(ip('-j','route','show','table','all')))
        assert not json.loads(ip('-j','route','show','default'))
        print(json.dumps(dict(test='isolated-user-net-veth',mtu=1500,addresses=True,tcp=True,
                              default_unchanged=True,cleanup=True,seconds=round(time.monotonic()-begin,3))))
    finally:
        subprocess.run(['ip','link','delete','nura-h'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=2)
    return 0
if __name__=='__main__':raise SystemExit(main())
