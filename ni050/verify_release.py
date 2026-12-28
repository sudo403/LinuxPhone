"""Cross-check the actual local release, without opening any device."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(root):
    def read(name):
        return json.loads((root/name).read_bytes())

    inputs = set()
    for profile in ('physical', 'rescue', 'storage-probe', 'wifi-probe'):
        folder = root/('desktop' if profile == 'physical' else profile)
        data = read(f'checks/{profile}.json')
        require(data['tests'] == 'PASS' and data['profile'] == profile, profile)
        inputs.add(tuple(data['source']))
        for name, build_path in [('Image', 'arch/arm64/boot/Image'), ('kernel.config', '.config'),
                                 ('gs101-oriole.dtb', 'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb')]:
            require(digest(folder/name) == data['hashes'][build_path], profile+' '+name)
        if profile.endswith('-probe'):
            require((folder/'BLOCKED.txt').read_text().startswith('BLOCKED'), profile+' status')
        if profile == 'wifi-probe':
            require(not (folder/'boot.img').exists(), 'unexpected boot bundle')
            driver = read('wifi-probe/driver.json')
            require(driver['signature'] == 'PASS' and driver['radio'] == 'NOT TESTED', 'DHD')
            continue
        images = read(folder/'images.json')
        require(set(images) == {'boot.img', 'vendor_boot.img', 'ram-overlays.img'}, 'bundle')
        for name, (sha, size) in images.items():
            f = folder/name
            require(f.stat().st_size == size and digest(f) == sha, profile+' '+name)
            if profile == 'rescue':
                require(digest(root/'recovery-kit'/name) == sha, name)
    require(len(inputs) == 1, 'different source trees')
    with tarfile.open(root/'recovery-kit.tar.gz', mode='r:gz') as archive:
        expected = {'recovery-kit/'+f.name for f in (root/'recovery-kit').iterdir()}
        for f in archive:
            if f.isdir() and f.name == 'recovery-kit':
                continue
            require(f.isfile() and f.name in expected, 'archive member')
            expected.remove(f.name)
            with archive.extractfile(f) as stream:
                require(hashlib.file_digest(stream, 'sha256').hexdigest() == digest(root/f.name), f.name)
        require(not expected, 'archive incomplete')

    sq = digest(root/'desktop/nura.sqfs')
    require((root/'desktop/root03.digest').read_text().split()[1] == sq, 'SquashFS')
    wlan = read('vm-tests/wlan/hwsim.json')
    require(wlan['checks'][-1] == 'PASS' and wlan['sha256']['squashfs'] == sq, 'WLAN')
    for name in ('Image', 'kernel.config'):
        require(digest(root/'vm-tests/wlan'/name) == wlan['sha256'][name], 'HWSIM '+name)
    gen = read('vm-tests/generations.json')
    require(gen['passed'] and gen['input'] == sq and gen['e2fsck'] == 'clean' and
            len(gen['boots']) == 27 and sum(r['power_cut'] for r in gen['boots']) == 5, 'generations')
    results = read('vm-tests/storage/storage-tests.json')
    require(len(results) == 33 and all(r['before'] == r['after'] for r in results), 'virtual disks')
    require('NET50 PASS' in (root/'vm-tests/network/service-final.txt').read_text(), 'NCM')
    report = (root/'reports/NI-05.0.html').read_text()
    require(report.count('data:image/png;base64,') == len(list((root/'vm-tests/gui').glob('*.png')))
            and '<figure>' in report and 'BLOCKED' in report, 'report')
    for path in root.rglob('*'):
        require(not path.is_symlink(), 'symlink')
        if path.is_file():
            require(path.suffix not in {'.key', '.zip', '.raw', '.jsonl', '.p12'} and
                    (path.suffix != '.pem' or path.name == 'test-public.pem') and
                    not path.name.startswith(('bcmdhd.cal', 'bcmdhd_clm', 'fw_bcmdhd')), path.name)
    print('PASS four kernels, three RAM bundles, portable archive, SquashFS, HWSIM, NCM, generations, storage, report')


if __name__ == '__main__':
    verify(Path(sys.argv[1]).resolve(strict=True))
