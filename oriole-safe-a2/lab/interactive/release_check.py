"""Check the bytes used at boot, without running the release or any clients."""
from pathlib import Path
import hashlib
import io
import json
import struct
import subprocess
import sys

from elftools.elf.elffile import ELFFile

here = Path(__file__).resolve().parent
kit = Path(sys.argv[1])


def check(ok, why):
    if not ok:
        raise ValueError(why)


def unpack_cpio(data):
    files = {}
    pos = 0
    while True:
        hdr = data[pos:pos + 110]
        check(len(hdr) == 110 and hdr[:6] == b'070701', 'newc header')
        (_, mode, uid, gid, nlink, _, size, _, _, major, minor, namesz,
         crc) = [int(hdr[i:i + 8], 16) for i in range(6, 110, 8)]
        pos += 110
        check(0 < namesz < 256 and pos + namesz <= len(data), 'newc path')
        name = data[pos:pos + namesz - 1].decode('ascii')
        check(data[pos + namesz - 1] == 0 and name not in files and
              not (uid or gid or crc) and nlink == 1, 'newc attributes')
        pos = (pos + namesz + 3) & ~3
        content = data[pos:pos + size]
        check(len(content) == size, 'truncation')
        pos = (pos + size + 3) & ~3
        if name == 'TRAILER!!!':
            check(not size and pos <= len(data) and not any(data[pos:]), 'trailer')
            return files
        files[name] = (mode, major, minor, content)


pin_dir=here/'connectivity' if kit.name=='connectivity' else here
pins = json.loads((pin_dir / 'images.json').read_bytes())
for name, (sha, size) in pins.items():
    blob = (kit / name).read_bytes()
    check(len(blob) == size and hashlib.sha256(blob).hexdigest() == sha, name)
boot = (kit / 'boot.img').read_bytes()
k, r, _, header = struct.unpack_from('<4I', boot, 8)
check(boot[:8] == b'ANDROID!' and header == 1584 and
      struct.unpack_from('<I', boot, 40) == (4,) and not any(boot[1580:1584]), 'v4')
kernel = boot[4096:4096 + k]
offset = 4096 + ((k + 4095) & ~4095)
rd = boot[offset:offset + r]
check(rd == (kit / 'generic.cpio.lz4').read_bytes() == (kit / 'initramfs').read_bytes(), 'ramdisk')
check(kernel == (kit / 'Image.lz4').read_bytes(), 'kernel')
plain = subprocess.check_output(['lz4', '-qdc'], input=kernel)
check(hashlib.sha256(plain).hexdigest() == (pin_dir / 'kernel/image.sha256').read_text().strip(), 'unpacked Image')
raw = subprocess.check_output(['lz4', '-qdc'], input=rd)
files = unpack_cpio(raw)
if kit.name=='connectivity':
    for d in ('lib/firmware','lib/firmware/brcm','lib/modules'):
        check(files.pop(d)==(0o40755,0,0,b''), d)
    radio=json.loads((pin_dir/'radio.json').read_bytes())
    check(radio==json.loads((kit/'checks/radio.json').read_bytes()) and len(radio)==9,'radio inventory')
    for name,h in radio.items():
        mode,major,minor,data=files.pop(name)
        check((mode,major,minor)==(0o100444,0,0) and hashlib.sha256(data).hexdigest()==h,name)
    check(hashlib.sha256((kit/'gs101-oriole.dtb').read_bytes()).hexdigest()==(pin_dir/'dtb.sha256').read_text().strip(),'radio dtb')
for d in 'dev bin sys proc run modules tmp lib usr usr/lib usr/lib/gbm'.split():
    check(files.pop(d) == (0o40755, 0, 0, b''), d)
check(files.pop('dev/console') == (0o20600, 5, 1, b''), 'console')
libs = {n: h for h, n in (line.split() for line in (here / 'mesa/mesa-runtime.sha256').read_text().splitlines())}
app = 'bin/nura-graphics'
loader = 'lib/ld-musl-aarch64.so.1'
check(len(libs) == 10 and set(files) == set(libs) | {app, 'init'}, 'unlisted payload')
check({p.relative_to(kit / 'runtime').as_posix() for p in (kit / 'runtime').rglob('*') if p.is_file()} ==
      set(files) - {'init'}, 'exported runtime')
for name, (mode, major, minor, content) in files.items():
    check(not (major or minor) and mode == (0o100755 if name in (app, loader, 'init') else 0o100444), name)
    check(content == (kit / ('' if name == 'init' else 'runtime') / name).read_bytes(), name)
    if name in libs:
        check(hashlib.sha256(content).hexdigest() == libs[name], 'library ' + name)
    elf = ELFFile(io.BytesIO(content))
    check(elf['e_machine'] == 'EM_AARCH64', name)
    interp = [s.get_interp_name() for s in elf.iter_segments('PT_INTERP')]
    check(interp == (['/' + loader] if name == app else []), 'interpreter')
    if name == 'init':
        check(elf['e_type'] == 'ET_EXEC' and not elf.get_section_by_name('.dynamic'), 'static init')
    else:
        dynamic = elf.get_section_by_name('.dynamic')
        check(elf['e_type'] == 'ET_DYN' and dynamic, 'dynamic')
        for tag in dynamic.iter_tags():
            check(tag.entry.d_tag not in ('DT_RPATH', 'DT_RUNPATH', 'DT_TEXTREL'), 'dynamic tag')
            if tag.entry.d_tag == 'DT_NEEDED':
                check('usr/lib/' + tag.needed in libs or tag.needed == 'libc.musl-aarch64.so.1', tag.needed)
    for seg in elf.iter_segments():
        check(seg['p_type'] not in ('PT_LOAD', 'PT_GNU_STACK') or seg['p_flags'] & 3 != 3, 'W+X')
    print(f'{name} {mode:o} {len(content)}')
print('PASS boot v4, pinned kernel, exact CPIO payload, static init, ELF closure, no W+X')
print('bytes: initramfs', len(raw), 'files', sum(len(f[-1]) for f in files.values()),
      'libraries+loader', sum(len(files[n][-1]) for n in libs))
