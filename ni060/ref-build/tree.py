"""Build an offline hardware reference without the NI lab overlay, private state or live masks."""
import sys
import tarfile
from pathlib import Path

root=Path.cwd()
if root != Path(__file__).resolve().parents[3]/'ref-build/root':
    sys.exit('unexpected source')
attrs={}
folder=path=''
for line in (root/'usr/lib/apk/db/installed').read_text().splitlines():
    tag,_,value=line.partition(':')
    if tag=='F':
        folder=path=value
    elif tag=='R':
        path=(folder+'/'+value).lstrip('/')
    elif tag in ('a','M'):
        uid,gid,mode,*_=value.split(':')
        attrs[path]=(int(uid),int(gid),int(mode,8))
if any(not line.split(':')[1].startswith(('!', '*')) for line in Path('etc/shadow').read_text().splitlines()):
    sys.exit('unlocked account')
if Path('etc/machine-id').stat().st_size or any(Path('etc/ssh').glob('ssh_host*key*')):
    sys.exit('identity persisted')
for name in ('root','home/lab','var/lib/bluetooth','var/lib/NetworkManager','etc/NetworkManager/system-connections'):
    if any(Path(name).iterdir()):
        sys.exit('unexpected state: '+name)

omit={'usr/share/applications/nura-diagnostics.desktop','usr/share/applications/nura-return.desktop',
      'usr/share/applications/org.nura.Motion.desktop','usr/lib/nura-trace.so',
      'usr/lib/firefox/defaults/pref/nura.js','usr/share/nura',
      'opt/ni03-gbm','usr/local/lib/nura','etc/modprobe.d/60-oriole.conf',
      'etc/systemd/logind.conf.d/60-oriole.conf','etc/systemd/system.conf.d/60-oriole.conf',
      'etc/udev/rules.d/61-oriole-lab.rules','etc/sudoers.d/80-lab',
      'etc/NetworkManager/conf.d/80-oriole-lab.conf','var/log/apk.log',
      'etc/systemd/system/power-profiles-daemon.service.d'}
def scrub(t):
    name=t.name.removeprefix('./')
    if name in omit or (name.startswith(('etc/','usr/local/')) and 'nura' in Path(name).name):
        return None
    if name.startswith('etc/systemd/') and t.issym() and t.linkname=='/dev/null' and Path(name).name in (
            'bluetooth.service','systemd-rfkill.service','systemd-rfkill.socket',
            'sleep.target','suspend.target','greetd.service','display-manager.service'):
        return None
    if t.isdev():
        sys.exit('unexpected device '+name)
    t.uid,t.gid=0,0
    t.uname=t.gname=''
    t.mtime=1700000000
    if name in attrs:
        t.uid,t.gid,mode=attrs[name]
        if not t.issym():
            t.mode=mode
    if name=='home/lab':
        t.uid=t.gid=10000
        t.mode=0o700
    return t

with tarfile.open(mode='w|', fileobj=sys.stdout.buffer, bufsize=1048576) as f:
    f.add('.',arcname='.',filter=scrub)
