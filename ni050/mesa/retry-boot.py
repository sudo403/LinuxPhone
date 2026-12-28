"""Replay a failed second stage on a private copy. Do not upgrade the lower."""
import hashlib, json, os, pathlib, shutil, socket, subprocess, sys, tempfile, time
from types import SimpleNamespace

P = pathlib.Path
project = P(os.environ.get('P', P.home()/'Apps/LinuxPhone'))
root = project/'work/ni050'
old = P(sys.argv[1]).resolve(strict=True)
if old.name != 'vm' or old.parent.parent != (root/'mesa').resolve() or not old.parent.name.startswith('gui.'):
    raise ValueError(old)
def sha(p):
    p = P(p)
    if p.is_symlink() or not p.is_file():
        raise ValueError(p)
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

os.umask(0o077)
for f in ('disk.img','full-result.json','credential.private','initrd'):
    p = old/f
    if p.is_symlink() or not p.is_file() or p.stat().st_uid != os.getuid():
        raise ValueError(p)
if (old/'qmp.sock').exists() or (old/'disk.img').stat().st_size != (513<<20):
    raise ValueError('unexpected VM state')
reuse = json.loads((old/'full-result.json').read_text())
if reuse['physical_gs101'] is not False or [(b['stage'],b['passed']) for b in reuse['boots']] != [(1,True),(2,False)]:
    raise ValueError('expected 1 pass, 2 failed')
kernel = project/'work/ni039/virtual/arch/arm64/boot/Image'
here = P(__file__).resolve().parents[2]
image = P(sys.argv[2]).resolve(strict=True)
if sha(kernel)!=reuse['kernel_sha256'] or sha(kernel)!=(here/'oriole-safe-a2/lab/interactive/ni039/vm.sha256').read_text().strip() or sha(image)!=reuse['root_sha256']:
    raise ValueError('kernel/lower changed')
pin = (old/'credential.private').read_text().strip()
if len(pin)!=6 or not pin.isascii() or not pin.isdigit():
    raise ValueError('bad synthetic credential')
a = SimpleNamespace(expected_sha256=sha(image), kernel=str(kernel), capture_network=False,
                    hostdb=str(project/'work/build2/hostdb'), qemu_modules=str(project/'work/ni03/qmods/usr/lib/qemu'))
w = P(tempfile.mkdtemp(dir=root/'mesa',prefix='gui-retry.'))/'vm'
w.mkdir()
print(w,flush=True)
source_hash = sha(old/'disk.img')
shutil.copyfile(old/'initrd',w/'initrd')
subprocess.run(['cp','--reflink=auto','--sparse=always',old/'disk.img',w/'disk.img'],check=True)
if sha(w/'disk.img') != source_hash:
    raise ValueError('bad copy')
result = dict(reuse, retry=True, prior_boots=reuse['boots'],boots=[],passed=False)
def record():
    (w/'full-result.json').write_text(json.dumps(result,indent=2)+'\n')
record()
template = (here/'research/permanent-installation/scripts/run-full-persistent.py').read_text()
section = template[template.index('class QMP:'):template.index("if reuse is not None:\n if sha(old/")]
section = section.replace("'-m','3584'", "'-m','2880'").replace('time.monotonic()-start<480','time.monotonic()-start<840')
exec(compile(section,'virtual-boot2','exec'))
if sha(old/'disk.img')!=source_hash or sha(image)!=reuse['root_sha256'] or len(result['boots'])!=1 or not result['boots'][0]['passed']:
    raise RuntimeError('incomplete retry')
result.update(passed=True,source_disk_immutable=True)
record()
