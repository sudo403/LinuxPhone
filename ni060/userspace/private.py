"""Use the full 1.3.0 builder and retain the NI A2 hash pins for both deltas."""
import hashlib
import json
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, '/parts')
from oriole_android_parts import apk, cli
from oriole_android_parts.build import Builder
from oriole_android_parts.factory import Factory

a2 = Path('/a2')
ident = json.loads((a2/'factory.json').read_text())
manifest = {'factory': ident['factory_zip'], 'build': ident['build'], 'packages': {}}
sha = lambda x: hashlib.sha256(x).hexdigest()
archive = Path('/helpers.tar.gz')
if sha(archive.read_bytes()) != '64fa1d23e32de6428937239640e2e6191e05c211d9a04be61aa3c22a23acc404':
    raise SystemExit('prebuilt SHA256')
with tarfile.open(archive) as t:
    t.extractall('/tmp/helpers', filter='data')
pre = cli.Prebuilt('/tmp/helpers', cli.load('prebuilt.json'), '/tmp')
f = Factory('/factory.zip', ident)
warnings = []
builder = Builder(f, pre, warn=warnings.append)
key = apk.Key('/local/ni060.rsa')
out = Path('/repo/aarch64')
out.mkdir(exist_ok=True)
(out.parent/key.name).write_bytes(key.public_pem())
for name, m in cli.packages().items():
    if name in ('firmware-google-oriole-haptics', 'oriole-modem-android'):
        m = json.loads((a2/'packages'/(name+'.json')).read_text())
    print(name, flush=True)
    inputs = builder.package(m)
    if warnings:
        raise ValueError(warnings)
    payload = apk.build_package(m, inputs, key, 1792713600, 'NI-06.0 A2 via oriole-android-parts')
    file = f"{name}-{m['pkgver']}-r{m['pkgrel']}.apk"
    (out/file).write_bytes(payload)
    manifest['packages'][name] = dict(apk=file, sha256=sha(payload), files={
        p: sha(v[2]) for p, v in inputs.items() if v[0]=='file'})
Path('/repo/FIRMWARE_MANIFEST.json').write_text(json.dumps(manifest, indent=2)+'\n')
