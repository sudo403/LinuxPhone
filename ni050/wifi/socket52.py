"""HWSIM guest only. Exercise the packaged AF_UNIX importer, without SSH or hardware."""
import json
import os
from pathlib import Path
import pwd
import runpy
import socket
import subprocess as sp
import sys

APP = '/usr/local/bin/nura-wlan52'
SOCK = '/run/nura-wlan52.sock'


def exercise():
    if ('ni050_hwsim' not in Path('/proc/cmdline').read_text().split()
            or not Path('/sys/module/mac80211_hwsim').is_dir()
            or Path(APP).read_bytes()!=Path('/run/guest52.py').read_bytes()):
        raise RuntimeError('requires matching HWSIM image')
    account=pwd.getpwnam('lab')
    profile=json.dumps([b'NI050-virtual'.hex(),'wpa-psk',0,sys.stdin.read()]).encode()
    # Warm Python GI before connecting. QEMU TCG under contention can take
    # longer than the real 10 s client timeout just to import the libraries.
    from gi.repository import Gio, GLib
    g=runpy.run_path(APP)
    g['require'](g['run']('nmcli','-g','GENERAL.TYPE','device','show','wlan0')=='wifi')

    def simulated(row):
        g['require'](Path('/sys/class/net/wlan0/phy80211').exists())
    g['accept'].__globals__['hardware']=simulated
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as server:
        server.settimeout(25)
        server.bind(SOCK)
        os.chown(SOCK,account.pw_uid,account.pw_gid)
        os.chmod(SOCK,0o600)
        server.listen(1)
        with sp.Popen([APP,'import'], stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,
                      user=account.pw_uid,group=account.pw_gid,extra_groups=[]) as client:
            client.stdin.write(profile)
            client.stdin.close()
            channel,_=server.accept()
            original=sys.stdin,sys.stdout,sys.argv
            with channel,channel.makefile('r') as reader,channel.makefile('w') as writer:
                sys.stdin,sys.stdout,sys.argv=reader,writer,[APP,'receive']
                try:
                    g['main']()
                finally:
                    sys.stdin,sys.stdout,sys.argv=original
            if client.wait(timeout=10) or client.stdout.read()!=b'ACCEPTED\n':
                raise RuntimeError('import unavailable')
    if not Path('/run/nura-wlan52.used').exists():
        raise RuntimeError('one-shot marker missing')
    print('NI052-RAM socket lab')


if __name__=='__main__':
    exercise()
