"""Exercise the early RAM HCD guard using the local, private SquashFS."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check
import firmware as gate


def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return 1
    raise RuntimeError('HCD guard unexpectedly accepted an incompatible input')


def test(image):
    data = check.sq(image, '-cat', gate.entry['path'])
    bad = [b'', data[:-1], data[:-7], data+b'\x00', bytes([0,0])+data[2:],
           data[:2]+b'\x01'+data[3:], data[:-7]+data[-7:]*2]
    structural = sum(reject(gate.check_hcd, value) for value in bad)
    changed = data.replace(b'[Baseline: 0395]', b'[Baseline: 0394]')
    if gate.check_hcd(changed) != 3038 or changed == data:
        raise RuntimeError('expected known baseline')
    with TemporaryDirectory() as where:
        temp = Path(where)
        root = temp/'initramfs'
        root.mkdir()
        gate.install(image, root)
        target = root/'lib/firmware'/gate.firmware
        if target.read_bytes() != data or target.stat().st_mode & 0o777 != 0o644:
            raise RuntimeError('different firmware')
        target.unlink()
        refused = 0
        for value in [*bad, changed]:
            with patch.object(gate.subprocess, 'check_output', return_value=value):
                refused += reject(gate.install, image, root)
        if target.exists():
            raise RuntimeError('wrote rejected HCD')
        target.write_bytes(b'occupied')
        with patch.object(gate.subprocess, 'check_output', return_value=data):
            refused += reject(gate.install, image, root)
            if target.read_bytes() != b'occupied':
                raise RuntimeError('overwrote a different HCD')
            other = temp/'other'
            other.mkdir()
            target.unlink()
            (other/'lib').symlink_to(root/'lib')
            refused += reject(gate.install, image, other)
            refused += reject(gate.install, image, temp/'missing')
            if target.exists():
                raise RuntimeError('wrote outside staging directory')
    return dict(ram_writes=3038, launch=1, malformed_streams_rejected=structural,
                install_refusals=refused, hardware_tested=False)


if __name__ == '__main__':
    print(json.dumps(test(Path(sys.argv[1]))))
