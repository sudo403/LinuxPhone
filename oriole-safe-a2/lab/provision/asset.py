import os,sys,json,hashlib,shutil,subprocess
from pathlib import Path
sys.path.insert(0,'../fork')
from safe.compare import PARTS,Factory
from oriole_android_parts.cli import packages
P=Path(os.environ['P'])
profile=Path('../fork')
dest=Path('overlay')
dest.mkdir(exist_ok=True)
def write(name,content,mode=0o644):
 path=dest/name
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_bytes(content)
 path.chmod(mode)
def copy(src,dst,mode=0o644):
 write(dst,src.read_bytes(),mode)
ph=P/'oriole-phosh'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=ph,text=True).strip()==json.loads((profile/'sources.lock').read_text())['oriole-phosh']
assert not subprocess.check_output(['git','status','--porcelain'],cwd=ph)
copy(ph/'config/phoc.ini','etc/phosh/phoc.ini')
copy(ph/'config/90_google-oriole.gschema.override','usr/share/glib-2.0/schemas/90_google-oriole.gschema.override')
system=profile/'components/oriole-system'
for filename in ['oriole-time','oriole-wifi-recovery']:
 copy(system/'src'/filename,'usr/lib/oriole-system/'+filename,0o755)
 copy(system/'systemd'/(filename+'.service'),'usr/lib/systemd/system/'+filename+'.service')
copy(system/'systemd/oriole-time.timer','usr/lib/systemd/system/oriole-time.timer')
copy(system/'config/10-oriole-keep-names.link','usr/lib/systemd/network/10-oriole-keep-names.link')
copy(system/'config/oriole-video.js','usr/lib/firefox/defaults/pref/oriole-video.js')
copy(profile/'components/pmaports-oriole/device/device-google-oriole/deviceinfo','usr/share/deviceinfo/deviceinfo')
spec=json.loads((PARTS/'manifest/factory.json').read_text())
f=Factory(P/'recovery'/spec['factory_zip']['name'],spec)
for package in ('wlan','bt','video'):
 m=packages()['firmware-google-oriole-'+package]
 for e in m['entries']:
    assert 'copy' in e and e['path'].startswith('usr/lib/firmware/') and '..' not in e['path']
    data=f.read(e['copy'])
    assert hashlib.sha256(data).hexdigest()==e['sha256']
    write(e['path'],data)
    print(e['path'],len(data),e['sha256'])
f.close()
