"""Use an isolated loopback, a temporary trust store and an unprivileged sshd."""
import io
import os
from pathlib import Path
import pwd
import socket
import shutil
import subprocess as sp
import sys
import tempfile
import time
from unittest.mock import patch

import developer as access

HERE = Path(__file__).resolve().parent


def key(path):
    sp.run(['ssh-keygen','-t','ed25519','-C','','-N','','-q','-f',path], check=True)
    return access.key_info(path.with_suffix('.pub').read_text())[0]


def lab(root):
    if os.readlink('/proc/self/ns/net') == sys.argv[1] or os.geteuid() == 0:
        raise RuntimeError('need private unprivileged user+net namespace')
    if socket.if_nameindex() != [(1, 'lo')]:
        raise RuntimeError('dirty network')
    for args in (['link','set','lo','up'],['addr','add','10.77.0.1/32','dev','lo'],
                 ['addr','add','10.77.0.2/32','dev','lo']):
        sp.run(['ip',*args],check=True)

    (root/'incoming/aarch64').mkdir(parents=True)
    (root/'origin').mkdir()
    repo = HERE.parents[4]/'work/ni036/persistent/downloads'
    for filename in ('APKINDEX.tar.gz','musl-1.2.6-r7.apk','tree-2.3.2-r0.apk'):
        shutil.copy(repo/filename,root/'origin'/filename)
    access.STORE, access.RUNTIME, access.CONSENT = root, root, root/'consent/session'
    who = pwd.getpwuid(os.geteuid()).pw_name
    config = (HERE/'nura-sftp.conf').read_text().replace('nura-dev@',who+'@')
    config = config.replace('/var/lib/nura/developer/server',str(root/'server'))
    config = config.replace('/run/nura-developer',str(root))
    config = config.replace('UsePAM yes','UsePAM no').replace('ChrootDirectory /var/lib/nura/developer/drop','')
    config = config.replace('-d /incoming','-d '+str(root))
    (root/'sshd.conf').write_text(config)
    host = key(root/'server')
    client = key(root/'laptop')
    (root/'hosts').write_text('[10.77.0.2]:2222 '+host)
    with patch.object(access,'permitted',return_value=True), patch.object(access,'interface_index',return_value=4):
        # Use real ssh-keygen. Mock only the system service manager call.
        original = sp.run
        def run(argv,*args,**kwargs):
            if argv[0] == '/usr/bin/systemctl':
                assert argv == ['/usr/bin/systemctl','start',access.UNIT]
                return sp.CompletedProcess(argv,0)
            return original(argv,*args,**kwargs)
        with patch.object(access.sp,'run',side_effect=run):
            try:
                access.authorize('7',io.StringIO(),io.StringIO(client+'decline\n'))
            except PermissionError:
                assert not access.CONSENT.exists() and not (root/'trusted').exists()
            else:
                raise AssertionError('unapproved')
            access.authorize('7',io.StringIO(),io.StringIO(client+'USB\n'))
            assert access.CONSENT.read_text() == '7 4 1\n'
            assert (root/'trusted').read_text() == client
    access.write(root/'client.pub','restrict '+client,0o644)
    opts = ['-F','/dev/null','-i',root/'laptop','-o','IdentitiesOnly=yes','-o','IdentityAgent=none',
            '-o','BatchMode=yes','-o','UserKnownHostsFile='+str(root/'hosts'),
            '-o','GlobalKnownHostsFile=/dev/null','-o','StrictHostKeyChecking=yes',
            '-o','BindAddress=10.77.0.1','-o','ConnectTimeout=3']
    target = who+'@10.77.0.2'
    cmd = ['sftp','-q','-b','-','-P','2222',*opts,target]
    with sp.Popen(['/usr/bin/sshd','-D','-e','-f',root/'sshd.conf'],stderr=sp.DEVNULL) as proc:
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError('isolated sshd failed')
                try:
                    socket.create_connection(('10.77.0.2',2222),.5).close()
                    break
                except OSError:
                    time.sleep(.05)
            payload = os.urandom(1024**2)
            (root/'input').write_bytes(payload)
            sp.run(cmd,input=b'put input copy\nget copy result\nput origin/* incoming/aarch64/\n',cwd=root,check=True,
                   stdout=sp.DEVNULL,timeout=12)
            assert payload == (root/'result').read_bytes()
            denied = sp.run(['ssh','-p','2222',*opts,target,'true'],capture_output=True,timeout=6)
            assert denied.returncode != 0
            (root/'client.pub').unlink()
            assert sp.run(cmd,input=b'ls\n',cwd=root,capture_output=True,timeout=6).returncode != 0
            print('PASS netns SFTP 1 MiB both ways, refused shell, trust revocation')
        finally:
            proc.terminate()


if __name__ == '__main__':
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory(dir=HERE.parents[2]) as td:
            sp.run(['unshare','--map-current-user','--keep-caps','--net',sys.executable,'-B',
                    __file__,os.readlink('/proc/self/ns/net'),td],check=True,timeout=60)
            sp.run(['bash',HERE/'apk-lab.sh',HERE.parents[4],td],check=True,timeout=60)
    else:
        lab(Path(sys.argv[2]))
