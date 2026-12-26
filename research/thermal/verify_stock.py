"""Inspect only the pinned local oriole A2 archive, without mounting images."""
import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

SHA = '3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8'
FILES = {
    'thermal_info_config.json': 'e61199d92a5f9d466bb64a7fd1d4731258f42b056d07236f264ddb7de0150614',
    'powerhint.json': '8584099596b0c5b82f413cff151cddee31a58e3e91959d7395129dc17e972212'
}


def read32(blob, offset):
    return struct.unpack_from('<I', blob, offset)[0]


def platforms(boot):
    if boot[:8] != b'VNDRBOOT' or read32(boot, 8) != 4:
        raise ValueError('Unexpected vendor_boot format')
    page = read32(boot, 12)
    start = sum((read32(boot, i) + page - 1) // page * page for i in (2096, 24))
    end = start + read32(boot, 2100)
    while start < end:
        magic, size = struct.unpack_from('>II', boot, start)
        if magic != 0xd00dfeed or not 40 <= size <= end-start:
            raise ValueError('Invalid DTB')
        yield boot[start:start+size]
        start += size


def inspect(archive, tmp, dtc, overlay):
    with zipfile.ZipFile(archive) as outer:
        image = next(n for n in outer.namelist() if '/image-oriole-' in n)
        with outer.open(image) as src, (tmp/'factory.zip').open('wb') as dst:
            shutil.copyfileobj(src, dst, 1024*1024)
    with zipfile.ZipFile(tmp/'factory.zip') as inner:
        for f in ('vendor.img', 'vendor_dlkm.img'):
            inner.extract(f, tmp)
        dtbo = inner.read('dtbo.img')
        boot = inner.read('vendor_boot.img')
    for name, digest in FILES.items():
        raw = subprocess.check_output(['debugfs', '-R', 'cat etc/'+name, tmp/'vendor.img'])
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(name)
        config = json.loads(raw)
        print(name, digest)
        for sensor in config.get('Sensors', []):
            if 'HotThreshold' in sensor:
                print(sensor['Name'], sensor['HotThreshold'], sensor.get('HotHysteresis'),
                      sensor.get('PollingDelay'), sensor.get('PassiveDelay'))
        for action in config.get('Actions', []):
            if 'SKIN-HINT' in action['PowerHint']:
                print(action)
    modules = subprocess.check_output(['debugfs', '-R', 'cat lib/modules/modules.load',
                                       tmp/'vendor_dlkm.img'], text=True)
    print([m for m in modules.splitlines() if re.search('thermal|cooling|bcl|acpm', m)])
    entries = struct.unpack_from('>I', dtbo, 20)[0]
    size, offset = struct.unpack_from('>II', dtbo, entries)  # index 0, Oriole DVT
    (tmp/'board.dtbo').write_bytes(dtbo[offset:offset+size])
    for i, blob in enumerate(platforms(boot)):
        (tmp/'base.dtb').write_bytes(blob)
        subprocess.run([overlay, '-i', 'base.dtb', '-o', 'out.dtb', 'board.dtbo'],
                       cwd=tmp, check=True)
        s = subprocess.check_output([dtc, '-q', '-q', '-I', 'dtb', '-O', 'dts',
                                     tmp/'out.dtb'], text=True)
        if 'Oriole DVT' not in s:
            raise ValueError('Unexpected overlay')
        print('DTB', i)
        for line in s.splitlines():
            if re.match(r'\s*(soc_id|(?:min|max)-freq|tmu_name|.*_threshold|sustainable_power|'
                        r'polling_delay_\w+|google,(?:chg-|bd-|.*thermal-mitigation)).*=', line):
                print(re.sub(r'0x[0-9a-f]+', lambda m: str(int(m[0], 16)), line.strip()))
        zones = s.split('thermal-zones {')[1].split('\n\t};')[0]
        for zone, body in re.findall(r'\n\t\t([^\n]+) \{\n(.*?)\n\t\t\};', zones, re.S):
            for trip, props in re.findall(r'([\w-]+) \{\s*([^{}]+?)\};', body):
                t = re.search(r'temperature = <(0x\w+)>', props)
                h = re.search(r'hysteresis = <(0x\w+)>', props)
                kind = re.search(r'type = "(\w+)"', props)
                if t and h and kind:
                    print(zone, trip, kind[1], int(t[1],16), int(h[1],16), 'raw')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('--dtc', default='dtc')
    parser.add_argument('--overlay', default='fdtoverlay')
    args = parser.parse_args()
    sha = hashlib.sha256()
    with args.archive.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            sha.update(chunk)
    if sha.hexdigest() != SHA:
        parser.error('Not the pinned A2 archive')
    with tempfile.TemporaryDirectory() as work:
        inspect(args.archive, Path(work), args.dtc, args.overlay)
