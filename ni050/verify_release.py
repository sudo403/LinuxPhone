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
    for profile in ('physical', 'rescue', 'storage-probe', 'wifi-probe', 'media'):
        folder = root/('desktop' if profile == 'physical' else profile)
        data = read(f'checks/{profile}.json')
        require(data['tests'] == 'PASS' and data['profile'] == profile, profile)
        inputs.add(tuple(data['source']))
        for name, build_path in [('Image', 'arch/arm64/boot/Image'), ('kernel.config', '.config'),
                                 ('gs101-oriole.dtb', 'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb')]:
            require(digest(folder/name) == data['hashes'][build_path], profile+' '+name)
        if profile.endswith('-probe') or profile == 'media':
            require((folder/'BLOCKED.txt').read_text().startswith('BLOCKED'), profile+' status')
        if profile == 'media':
            media = read('media/modules.json')
            require(media['signature']=='PASS' and media['depmod']=='PASS' and
                    media['dtb_sha256']==digest(folder/'gs101-oriole.dtb'),'media checks')
            require({'imx355','imx386','s5kgn1','bcm47765','snd_usb_audio'} <= media['modules'].keys(), 'drivers')
            for v in media['modules'].values():
                require(digest(folder/'lib/modules'/media['kernel']/'kernel'/v['file'])==v['sha256'],v['file'])
            vm=read('checks/vm-media.json')
            require(vm['kernel']==digest(folder/'Image') and vm['loader_locked'] and
                    vm['modules'].keys()==media['modules'].keys() and not any(vm['modules'].values()),'Media VM')
            require(not (folder/'boot.img').exists(),'unexpected media boot bundle')
            continue
        if profile == 'wifi-probe':
            require(not (folder/'boot.img').exists(), 'unexpected boot bundle')
            driver = read('wifi-probe/driver.json')
            require(driver['signature'] == 'PASS' and driver['radio'] == 'NOT TESTED', 'DHD')
            require(driver['bt_only_dtb']==digest(folder/'gs101-oriole-bt.dtb'),'BT tree')
            import subprocess
            package=folder/'bcmdhd4389.ko.zst'
            require(hashlib.sha256(subprocess.check_output(['zstd','-dc',package])).hexdigest()==
                    driver['sha256'], 'DHD delivery')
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
    bt = read('vm-tests/bluetooth/h4.json')
    require(bt['kernel']==digest(root/'wifi-probe/Image') and bt['hardware']=='NOT TESTED' and
            {'H4 Adapter1 available','H4 powered on','H4 powered off','H4 removed'} <= set(bt['checks']), 'H4')
    full = read('vm-tests/persistent/full.json')
    require(full['passed'] and full['full'] and full['e2fsck']=='clean' and
            full['images']=={'A':digest(root.parent/'oriole-interactive-05.0/desktop/nura.sqfs'),'B':sq}
            and [b['scenario'] for b in full['boots']]==['first','reject','request','failed-smoke',
                'rollback','request','commit','confirmed','previous','confirmed-a'], 'full A/B')
    gen = read('vm-tests/persistent/generations.json')
    require(gen['passed'] and gen['input'] == sq and gen['e2fsck'] == 'clean' and
            len(gen['boots']) == 30 and sum(r['power_cut'] for r in gen['boots']) == 5, 'generations')
    results = read('vm-tests/storage/storage-tests.json')
    require(len(results) == 42 and all(r['before'] == r['after'] for r in results), 'virtual disks')
    encrypted=read('vm-tests/persistent/encrypted.json')
    require(encrypted['base']==sq and encrypted['e2fsck']=='clean' and
            'NI051 PASS encrypted' in encrypted['boot']['signals'], 'LUKS2')
    require('PASS real TLS 443 + NAT' in (root/'vm-tests/network/forwarding.txt').read_text(), 'NCM')
    gui=read('vm-tests/gui/gui-attached.json')
    require(gui['passed'] and gui['root_sha256']==sq and len(gui['boots'])==2 and
            all(b['passed'] and b['orderly_poweroff'] for b in gui['boots']),'GUI boots')
    for app in ('settings','mobile','nautilus','monitor','loupe','softpipe','firefox'):
        require(gui['markers']['APP_OK '+app] and gui['markers']['ATTACHED '+app] and
                (root/'vm-tests/gui'/('boot1-'+app+'.png')).is_file(),app)
    require(gui['await_attach'] and all(gui['markers'].values()),'GUI markers')
    for image in (root/'vm-tests/gui').glob('*.png'):
        require(gui['screenshots'].get(image.name)==digest(image),'screenshot '+image.name)
    report = (root/'reports/NI-05.1.html').read_text()
    require(report.count('data:image/png;base64,') == 1 + len(list((root/'vm-tests/gui').glob('*.png')))
            and '<figure>' in report and 'BLOCKED' in report, 'report')
    for path in root.rglob('*'):
        require(not path.is_symlink(), 'symlink')
        if path.is_file():
            require(path.suffix not in {'.key', '.zip', '.raw', '.jsonl', '.p12'} and
                    (path.suffix != '.pem' or path.name == 'test-public.pem') and
                    not path.name.startswith(('bcmdhd.cal', 'bcmdhd_clm', 'fw_bcmdhd')), path.name)
    print('PASS five kernels, three RAM bundles, portable archive, SquashFS, HWSIM, NCM, generations, storage, report')


if __name__ == '__main__':
    verify(Path(sys.argv[1]).resolve(strict=True))
