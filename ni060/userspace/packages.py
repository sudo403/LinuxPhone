"""Package the donor's exact make install targets; no host installation."""
import hashlib
import os, fcntl
import json
import re
import stat
import sys
import subprocess as sp
import tarfile
import tempfile
from pathlib import Path

w = Path(__file__).resolve().parents[3]
p = w.parents[1]
fd=os.open(p,os.O_RDONLY)
fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
b = w/'user-build'
out = p/'outputs/oriole-interactive-06.0/userspace'
repo = out/'repo/aarch64'
sys.path.insert(0, str(p/'oriole-android-parts'))
from oriole_android_parts import apk

recipes = w/'donor/pmaports-oriole'
if sp.check_output(['git','-C',recipes,'rev-parse','HEAD']).strip() != b'5503e040a1a3ddf42f73195837679120f58cc2ce':
    raise SystemExit('unexpected recipe revision')
sp.run(['git','-C',recipes,'diff','--exit-code','HEAD','--','device'], check=True)
key = apk.Key(str(b/'local/ni060.rsa'))
record = {}
for component in 'system phosh camera audio sensors gnss fingerprint modem'.split():
    name = 'oriole-'+component
    recipe = recipes/'device'/name/'APKBUILD'
    text = recipe.read_text()
    meta = dict(re.findall(r'^(pkgver|pkgrel|pkgdesc|url|arch|license|depends|replaces)="?([^"\n]+)"?$', text, re.M))
    meta['name'] = name
    meta['pkgrel'] = int(meta['pkgrel'])
    for field in ('depends','replaces'):
        meta[field] = meta.get(field,'').split()
    digest, filename = re.search(r'^([a-f0-9]{128})  ([\w.-]+.tar.gz)$', text,re.M).groups()
    archive = next(f for f in [b/filename, p/'distfiles'/filename] if f.is_file())
    if hashlib.sha512(archive.read_bytes()).hexdigest()!=digest:
        raise SystemExit('SHA512: '+filename)
    with tempfile.TemporaryDirectory(dir=b) as tmp:
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter='data')
        src = Path(tmp)/filename.removesuffix('.tar.gz')
        target = Path(tmp)/'dest'
        target.mkdir()
        sp.run(['bwrap','--unshare-all','--clearenv','--new-session','--die-with-parent',
                '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
                '--symlink','usr/lib','/lib64','--tmpfs','/tmp','--dev','/dev','--proc','/proc',
                '--setenv','PATH','/usr/bin','--ro-bind',recipe,'/APKBUILD','--ro-bind',src,'/src',
                '--chdir','/src','--bind',target,'/dest','bash','-ec',
                'umask 022; source /APKBUILD; pkgdir=/dest; if declare -F check; then python3 -IB -W ignore tests/test_usf.py; fi; package'],check=True)
        entries = {}
        for f in target.rglob('*'):
            path = str(f.relative_to(target))
            if f.is_symlink():
                value = ('link',str(f.readlink()))
            elif f.is_dir():
                value = ('dir', 0o755)
            elif f.is_file():
                value = ('file',stat.S_IMODE(f.stat().st_mode), f.read_bytes())
            else:
                raise ValueError(f)
            entries[path] = value
        payload = apk.build_package(meta,entries,key,1792713600,'NI-06.0 donor package')
        file = f"{name}-{meta['pkgver']}-r{meta['pkgrel']}.apk"
        (repo/file).write_bytes(payload)
        record[name] = dict(apk=file, sha256=hashlib.sha256(payload).hexdigest(), source=filename,
                            sha512=digest, license=meta['license'], depends=meta['depends'],
                            files=sorted(k for k,v in entries.items() if v[0]!='dir'))
(out/'SERVICES.json').write_text(json.dumps(record,indent=2)+'\n')
packages = sorted(repo.glob('*.apk'))
if len(packages)!=19:
    raise ValueError('Expect 8 services + 11 A2 APK')
print(apk.write_index(repo/'APKINDEX.tar.gz', packages, 'NI-06.0 A2 PRIVATE', key, 1792713600))
