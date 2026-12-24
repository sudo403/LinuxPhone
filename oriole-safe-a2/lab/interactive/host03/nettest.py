"""Run only via nettest.sh. Uses the host OpenSSH binaries in a new network namespace."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import subprocess as sp
import tempfile
import time

from lab.interactive.host03 import session as net


def ip(*args):
    sp.run(['/usr/bin/ip', *args], check=True)


def key(path):
    sp.run(['ssh-keygen', '-q', '-t', 'ed25519', '-C', '', '-N', '', '-f', path], check=True)
    pub = path.with_suffix('.pub').read_text().strip()
    assert re.fullmatch(net.PUBLIC, pub)
    return pub


assert os.environ.pop('NETNS_PREV') != os.readlink('/proc/self/ns/net')
assert socket.if_nameindex() == [(1, 'lo')]
assert os.geteuid() != 0
ip('link', 'set', 'lo', 'up')
for addr in (net.GATE, net.ADDR):
    ip('addr', 'add', addr + '/32', 'dev', 'lo')
with tempfile.TemporaryDirectory(dir=os.environ['SCRATCH']) as td:
    net.ROOT = root = Path(td)
    who = pwd.getpwuid(os.geteuid()).pw_name
    assert re.fullmatch('[a-z][a-z0-9_-]*', who)
    config = Path(__file__).parent.joinpath('overlay/etc/nura-sshd.conf').read_text()
    config = config.replace('/run/nura-ssh', td).replace('lab@', who + '@')
    config += f'Port 2222\n'
    (root / 'sshd.conf').write_text(config)
    (root / 'client.pub').write_text(key(root / 'id') + '\n')
    public = key(root / 'server')
    raw = ('13,200,1000,-;NURA_HOSTKEY ' + public + '\n').encode()
    wire = b'ORIOLE KMSG offset=0 bytes=%d\n'%len(raw) + raw + b'\n'
    events = root / 'events.jsonl'
    events.write_text(''.join(json.dumps(dict(source='phone', text=chunk.decode())) + '\n'
                              for chunk in (wire[:52], wire[52:])))
    assert net.host_key(events) == public
    (root / 'hosts').write_text(f'[{net.ADDR}]:2222 {public}\n')
    target = who + '@' + net.ADDR
    ssh = ['/usr/bin/ssh', *net.options(), '-p', '2222', target, 'true']
    scp = ['/usr/bin/scp', *net.options(), '-P', '2222']
    with sp.Popen(['/usr/bin/sshd', '-D', '-e', '-f', root / 'sshd.conf']) as server:
        try:
            for _ in range(40):
                if server.poll() is not None:
                    raise RuntimeError('test sshd failed')
                try:
                    socket.create_connection((net.ADDR, 2222), .5).close()
                    break
                except OSError:
                    time.sleep(.05)
            sp.run(ssh, check=True, timeout=8)
            original = os.urandom(1024*1024)
            (root / 'original').write_bytes(original)
            remote = target + ':' + str(root / 'received')
            sp.run([*scp, '--', root/'original', remote], check=True, timeout=10)
            sp.run([*scp, '--', remote, root/'roundtrip'], check=True, timeout=10)
            assert (root / 'roundtrip').read_bytes() == original
            (root / 'hosts').write_text(f'[{net.ADDR}]:2222 {key(root/"foreign")}\n')
            wrong = sp.run(ssh, capture_output=True, timeout=6)
            assert wrong.returncode and b'Host key verification failed' in wrong.stderr
            print('PASS netns OpenSSH login, one MiB SFTP push/pull, changed host key refused')
        finally:
            server.terminate()
