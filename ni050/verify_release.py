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
        folder = root/('desktop' if profile == 'physical' else 'connectivity' if profile=='wifi-probe' else profile)
        data = read(f'checks/{profile}.json')
        require(data['tests'] == 'PASS' and data['profile'] == profile, profile)
        inputs.add(tuple(data['source']))
        for name, build_path in [('Image', 'arch/arm64/boot/Image'), ('kernel.config', '.config'),
                                 ('gs101-oriole.dtb', 'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb')]:
            require(digest(folder/name) == data['hashes'][build_path], profile+' '+name)
        if profile=='storage-probe':
            require((folder/'BLOCKED.txt').read_text().startswith('BLOCKED'), profile+' status')
        if profile=='wifi-probe':
            driver=read('checks/driver.json')
            radio=read('connectivity/checks/radio.json')
            require(driver['signature']=='PASS' and driver['radio']=='NOT TESTED','DHD')
            require(driver['sha256']==radio['lib/modules/bcmdhd4389.ko'],'DHD initramfs')
            require(driver['dtb']==digest(folder/'gs101-oriole.dtb'),'radio dtb')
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

    for family in ('desktop','connectivity'):
        t=read('vm-tests/return.json')[family]
        require(0<t['request_ms']<30000 and t['restart'] is True and
                all(digest(root/family/f)==t[f] for f in ('Image','boot.img','init','generic.cpio.lz4')),
                'RAM restart '+family)
    sq = digest(root/'desktop/nura.sqfs')
    require((root/'desktop/root03.digest').read_text().split()[1] == sq, 'SquashFS')
    wlan = read('vm-tests/wlan/hwsim.json')
    require(wlan['checks'][-1] == 'PASS' and wlan['sha256']['squashfs'] == digest(root/'connectivity/nura.sqfs'), 'WLAN')
    for name in ('Image', 'kernel.config'):
        require(digest(root/'vm-tests/wlan'/name) == wlan['sha256'][name], 'HWSIM '+name)
    bt = read('vm-tests/bluetooth/h4.json')
    require(bt['kernel']==digest(root/'connectivity/Image') and bt['hardware']=='NOT TESTED' and
            {'H4 Adapter1 available','H4 powered on','H4 powered off','H4 removed'} <= set(bt['checks']), 'H4')
    full = read('vm-tests/persistent/full.json')
    require(full['passed'] and full['full'] and full['e2fsck']=='clean' and
            full['images']=={'A':digest(root.parent/'oriole-interactive-05.1/desktop/nura.sqfs'),'B':sq}
            and [b['scenario'] for b in full['boots']]==['first','reject','request','failed-smoke',
                'rollback','request','commit','confirmed','previous','confirmed-a'], 'full A/B')
    gen = read('vm-tests/persistent/generations.json')
    require(gen['passed'] and gen['input'] == sq and gen['e2fsck'] == 'clean' and
            len(gen['boots']) == 30 and sum(r['power_cut'] for r in gen['boots']) == 5, 'generations')
    results = read('vm-tests/storage/storage-tests.json')
    require(len(results) == 56 and all(r['before'] == r['after'] for r in results), 'virtual disks')
    pci=read('vm-tests/storage/vm-ufs.json')['tests']
    require([r['dma_blocks'] for r in pci]==[40,0,1,2,6,10] and
            [r['power_on_ua'] for r in pci]==[4,0,1,1,1,1] and
            all(r['changed_disks']==0 and r['result']=='QEMU PASS' for r in pci),'PCI UFS')
    plan=read('vm-tests/storage/plan.json')
    require(not plan['targets'] and not plan['apply'] and plan['approved_bytes']==0,'unsafe write plan')
    early=read('vm-tests/storage/early-tests.json')
    require(len(early['boots'])==15 and early['filesystem']=='clean' and len(early['early'])==7,'early boot')
    pm=read('vm-tests/sleep.json')
    require(pm['source']=='PL031' and pm['success']==1 and not pm['fail'],'sleep VM')
    access=read('vm-tests/access.json')
    require(access['sqfs']==sq and access['checks'][-1]=='PASS','auth')
    streams=read('vm-tests/media/decode.json')['streams']
    require(len(streams)==12 and all(x['frames']==4 and x['match'] for x in streams),'decode')
    require((root/'video/video52.html').stat().st_size>1000000,'playback')
    for profile in ('desktop','connectivity'):
        require((root/profile/'root03.digest').read_text().split()[1]==digest(root/profile/'nura.sqfs'),profile)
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
    swipe=read('vm-tests/ui/phoc.json')
    require(swipe['lower_sha256']==sq and swipe['credential_input'] is False and
            swipe['installed_in_release'] is False and swipe['guest']['require_unlock'],'swipe fixture')
    for name in ('locked','keypad'):
        require(swipe['frames'][name]['sha256']==digest(root/'vm-tests/ui'/(name+'.png')),name)
    require(len(read('vm-tests/storage/acm52.json')['checks'])==6,'ACM replay')
    require(read('vm-tests/storage/handoff.json')['per_target']['cases']==32781,'handoff')
    require(len((root/'checks/cpif-offline.sha256').read_text().splitlines())==4,'CPIF')
    for path in ('ui/locked.png','ui/keypad.png','recovery/menu.png'):
        require((root/'vm-tests'/path).read_bytes().startswith(b'\x89PNG'),'screenshot '+path)
    report = (root/'reports/NI-05.2.html').read_text()
    require(report.count('data:image/png;base64,') == 3 + len(list((root/'vm-tests/gui').glob('*.png')))
            and '<figure>' in report and 'BLOCKED' in report, 'report')
    for path in root.rglob('*'):
        require(not path.is_symlink(), 'symlink')
        if path.is_file():
            require(path.suffix not in {'.key', '.zip', '.raw', '.jsonl', '.p12'} and
                    (path.suffix != '.pem' or path.name == 'test-public.pem') and
                    not path.name.startswith(('bcmdhd.cal', 'bcmdhd_clm', 'fw_bcmdhd')), path.name)
    print('PASS four kernels, four RAM bundles (one blocked), portable archive, SquashFS, HWSIM, NCM, generations, storage, report')


if __name__ == '__main__':
    verify(Path(sys.argv[1]).resolve(strict=True))
