"""Install only the authenticated local HCD into the early RAM filesystem."""
from pathlib import Path
import hashlib, os, subprocess, sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
from prepare import entry, digest, project, firmware
sys.path.insert(0, str(root.parent / 'wifi'))
from profiles import check_hcd


def install(squash, initramfs):
    host = project / 'work/live/hostdb'
    data = subprocess.check_output([host/'lib/ld-musl-x86_64.so.1','--library-path',
                                    f'{host}/usr/lib:{host}/lib',host/'usr/bin/unsquashfs',
                                    '-cat',squash,entry['path']])
    if hashlib.sha256(data).digest() != digest or check_hcd(data) != 3038 or b'[Baseline: 0395]' not in data:
        raise ValueError('incompatible Bluetooth HCD')
    if initramfs.resolve() == Path('/') or not initramfs.is_dir():
        raise ValueError('private initramfs directory required')
    target = initramfs/'lib/firmware'/firmware
    if not target.resolve().is_relative_to(initramfs.resolve()):
        raise ValueError('initramfs traversal')
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() != data:
        raise ValueError('firmware collision')
    target.write_bytes(data)
    target.chmod(0o644)
    print('PASS BT HCD 0395', len(data), 'bytes', check_hcd(data), 'RAM writes, one launch')


if __name__=='__main__':
    os.umask(0o022)
    install(*map(Path,sys.argv[1:]))
