"""Read four mock LUs with native sanitizers and the actual ARM64 utility."""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / 'ni050/storage'))
from tests import fixture, android, parse

build = Path(sys.argv[1]).resolve()
qemu = here.parents[4] / 'work/dependencies/mesa/host/usr/bin/qemu-aarch64'
cases = ('valid', 'primary_header', 'backup_header', 'primary_array', 'backup_array',
         'mismatch', 'signature', 'wrap', 'count', 'size', 'usable', 'overlap',
         'inverted', 'outside', 'max_lba', 'reserved', 'duplicate', 'truncated', 'alien')
with tempfile.TemporaryDirectory(dir=build) as tmp:
    paths = [Path(tmp)/name for name in android]
    for path, labels in zip(paths, android.values()):
        path.write_bytes(fixture(4096, 'valid', labels))
    for case in cases:
        paths[0].write_bytes(fixture(4096, case, ['private_label'] if case == 'alien' else android['sda']))
        results = []
        before = [hashlib.sha256(p.read_bytes()).digest() for p in paths]
        for command in ([build/'reader-test'], [qemu, build/'nura-gpt-arm64']):
            env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0')
            if command[0] == qemu:
                env['LD_LIBRARY_PATH'] = str(qemu.parents[1]/'lib')
            result = sp.run([*command, '--fixture', *paths], capture_output=True, env=env,
                            text=True, timeout=20)
            assert result.returncode == int(case != 'valid'), (case, result.stderr)
            assert 'private_label' not in result.stdout+result.stderr
            assert not result.stderr or result.stderr.startswith('NI060 STOP'), result.stderr
            assert [hashlib.sha256(p.read_bytes()).digest() for p in paths] == before
            results.append((result.stdout, result.stderr))
        assert results[0] == results[1]
        if case == 'valid':
            data = parse(result.stdout.splitlines(), virtual=True)
            assert [d['android_exact'] for d in data['disks']] == [[k] for k in android]
            (build/'fixture.txt').write_text(result.stdout)
        else:
            assert 'NI050 COMPLETE' not in result.stdout
    print(f'PASS native ASan/UBSan + QEMU-user ARM64: {len(cases)} cases × 2, no writes')
