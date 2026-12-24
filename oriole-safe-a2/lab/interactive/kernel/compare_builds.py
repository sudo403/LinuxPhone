"""Verify an independent ARM64 rebuild. Never open a private signing key."""
from pathlib import Path
from elftools.elf.elffile import ELFFile
from contextlib import ExitStack
import argparse
import hashlib


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def compare(a, b, different_cert):
    roots = (a, b)
    for key in ('.config', 'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb', 'System.map'):
        require((a / key).read_bytes() == (b / key).read_bytes(), key)
        print('identical', key)
    images = [(r/'arch/arm64/boot/Image').read_bytes() for r in roots]
    require(digest(images[0]) == Path(__file__).with_name('image.sha256').read_text().strip(), 'reference pin')
    print('Image', *(digest(i) for i in images))
    certs = [(r/'certs/signing_key.x509').read_bytes() for r in roots]
    require((certs[0] != certs[1]) == different_cert, 'unexpected module certificate')
    with ExitStack() as stack:
        elves = [ELFFile(stack.enter_context((r/'vmlinux').open('rb'))) for r in roots]
        require([s.name for s in elves[0].iter_sections()] == [s.name for s in elves[1].iter_sections()], 'sections')
        changes = [a.name for a,b in zip(*(e.iter_sections() for e in elves)) if a.data() != b.data()]
        print('changed sections', changes)
        if different_cert:
            require(set(changes) == {'.notes','.init.data'}, 'unexpected section delta')
            for n, elf in enumerate(elves):
                ids = [bytes.fromhex(t['n_desc']) for t in elf.get_section_by_name('.notes').iter_notes()
                       if t['n_type'] == 'NT_GNU_BUILD_ID' and t['n_name'] == 'GNU']
                require(len(ids) == 1, 'GNU Build ID')
                for block in (certs[n], ids[0]):
                    require(images[n].count(block) == 1 and len(block) >= 16, 'unique input')
                    images[n] = images[n].replace(block, bytes(len(block)))
        else:
            require(not changes, 'ELF differs')
    require(images[0] == images[1], 'other Image deltas')
    print('identical Image after accounting for X.509 and GNU Build ID' if different_cert else 'identical Image')
    def manifest(root):
        return {f.relative_to(root): digest(f.read_bytes()) for f in root.rglob('*.ko.zst')}
    modules = [manifest(r / 'modules-root') for r in roots]
    require(modules[0].keys() == modules[1].keys() and len(modules[0]) == 755, 'module set')
    for name in modules[0]:
        require((modules[0][name] != modules[1][name]) == different_cert, str(name))
    print('755 modules signed independently' if different_cert else '755 identical signed modules')


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('reference',type=Path)
    p.add_argument('second',type=Path)
    p.add_argument('--different-cert',action='store_true')
    args=p.parse_args()
    compare(args.reference,args.second,args.different_cert)
