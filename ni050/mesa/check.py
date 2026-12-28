"""ARM64 ELF model table and entrypoint assertions for NI-04.4.1 and NI-05.0."""
from pathlib import Path
import os
import shutil
import struct
import sys
import tempfile
from install import install

root, work = map(Path, sys.argv[1:])


def models(folder, patched):
    # Check adjacent records and ensure there is only one candidate for the run.
    # sizeof(struct pan_model) is 72 on the two pinned AArch64 Mesa builds.
    name = 'libnura050-26.3.2.so' if folder == work/'overlay/lib' else 'libgallium-26.3.2.so'
    data = (folder/name).read_bytes()
    assert data[:6] == b'\x7fELF\x02\x01' and data[18:20] == b'\xb7\x00'
    seq = [0x90003, 0x90204] + ([0x90202] if patched else []) + [0xa0807]
    signature = struct.pack('<IIII', seq[1], 0, 0, 0)
    pos = data.index(signature) - 72
    assert data.count(signature) == 1
    for i, prod in enumerate(seq):
        assert struct.unpack_from('<IIII', data, pos+72*i) == (prod, 0, 0, 0)
    assert (b'Mali-G78\0' in data) == patched
    print(folder.name, hex(pos), ' '.join(hex(i) for i in seq))


models(root/'usr/lib', False)
models(root/'opt/ni03-gbm', True)
models(work/'overlay/lib', True)
entries = Path(os.environ.get('NI050_ENTRY_ROOT', root))
if not (entries/'opt/ni05-mesa').exists():
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        for name in ['applications','dbus-1/services']:
            shutil.copytree(entries/'usr/share'/name,Path(tmp)/'usr/share'/name,symlinks=True)
        install(tmp, work)
        nm = Path(tmp)/'usr/share/dbus-1/services/org.freedesktop.FileManager1.service'
        assert 'Exec=/opt/ni05-mesa/run /usr/bin/nautilus --gapplication-service' in nm.read_text()
        try:
            install(tmp, work)
        except ValueError:
            pass
        else:
            raise RuntimeError('restaging accepted')
