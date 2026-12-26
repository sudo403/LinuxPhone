"""Offline release invariants, no hardware transport."""
from pathlib import Path
import hashlib
import ast
import re
import subprocess

base = Path.home()/'Apps/LinuxPhone/work/ni037n'
here = base/'src/research/native'
root = base/'final/root'
for path in here.glob('*.py'):
    ast.parse(path.read_text(),str(path))
for path in [*here.glob('*.sh'),here/'run-vm']:
    subprocess.run(['bash','-n',str(path)],check=True)
for name, expected in [('kernel/arch/arm64/boot/Image','cb603c0306e777cdbb9926c1f32e8d6e9b7217fb85ac91910151dd279120871d'),
                       ('final/native.sqfs','f9cb9d26655456a9b9dc09fe07daa919031e8360bcedd5762a33ca02173e3863')]:
    with (base/name).open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==expected
config=(base/'kernel/.config').read_text()
assert not re.search(r'^CONFIG_.*UFS.*=[ym]$',config,re.M)
for name in ('NF_TABLES','NF_TABLES_INET','NFT_REJECT_INET','NFT_CT','NFT_NAT','NFT_MASQ',
             'USB_DUMMY_HCD','USB_NET_CDC_NCM','USB_CONFIGFS_NCM','USB_CONFIGFS_ACM','VETH'):
    assert 'CONFIG_'+name+'=y' in config.splitlines()
assert not list(root.rglob('*ufs*.ko*'))
symbols=subprocess.check_output(['nm',base/'kernel/vmlinux'],text=True)
assert not re.search(r' (ufshcd|ufs_exynos|exynos_ufs|samsung_ufs)',symbols)
for name in ('tasks','monitor','hud'):
    assert not (root/'usr/local/bin'/('nura-'+name)).exists()
for name in ('diagnostics','notify'):
    data=(root/'usr/local/bin'/('nura-'+name)).read_bytes()
    assert data==(here/(name+'.py')).read_bytes()
    assert not any(v in data for v in [b'timeout_add',b'/proc/',b'power_supply',b'scaling_max_freq'])
assert 'ReadOnlyPaths=/sys' in (root/'etc/systemd/system/power-profiles-daemon.service.d/90-native.conf').read_text()
for name in ('checks','apk','netlab'):
    assert 'PASS' in (base/(name+'.log')).read_text()
assert 'PASS_REGRESSION361' in (base/'checks.log').read_text()
print('PASS native kit checks')
