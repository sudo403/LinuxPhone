"""Local artifact and guest gating. Do not probe a phone."""
from pathlib import Path
import sys,hashlib,json,stat,re,subprocess as sp
d=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parent
radio=d.name=='connectivity'
pins=here/'connectivity' if radio else here
def sha(p):
    with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
size,h=(pins/'root03.digest').read_text().split()
assert (d/'nura.sqfs').stat().st_size==int(size) and sha(d/'nura.sqfs')==h
assert h.encode() in (d/'init').read_bytes()
assert (d/'images.json').read_bytes()==(pins/'images.json').read_bytes()
for name,(digest,size) in json.loads((pins/'images.json').read_text()).items():
    assert sha(d/name)==digest and (d/name).stat().st_size==size
cfg=(d/'kernel.config').read_text()
assert re.findall('^CONFIG_PCIE_GS101=(.*)$',cfg,re.M)==(['y'] if radio else [])
assert not re.search('^CONFIG_(.*UFS.*|PSTORE|DEVMEM|NVMEM_SYSFS|USB_DUMMY_HCD|VIRTIO_BLK)=[ym]$',cfg,re.M)
for key in ('SQUASHFS','SQUASHFS_ZSTD','OVERLAY_FS','TMPFS','MODULE_SIG_FORCE','USB_CONFIGFS_ACM','USB_CONFIGFS_NCM'):
    assert 'CONFIG_'+key+'=y' in cfg.splitlines()
for name in ['modules.order','modules.builtin']:
    assert not re.search(r'(^|/)(ufs|phy-exynos-ufs|phy-samsung-ufs|phy-gs101-ufs)',(d/'checks'/name).read_text(),re.M|re.I)
assert all(s in (d/'Image').read_bytes() for s in (b'NI03-FG observe',b'NI03-ILIM'))
assert b'VM-only stop' not in (d/'init').read_bytes()
assert (d/'initramfs').read_bytes()==(d/'generic.cpio.lz4').read_bytes()
assert (d/'init').read_bytes().find(b'/dev/ttyGS1')>=0
for name in ('boot.img','vendor_boot.img','ram-overlays.img'):
    print(name,sha(d/name))
for f in ('host-check.sh','host-log.sh','nura-run','monitor.py','70-nura-pixel6.rules'):
    assert sha(d/f)==sha(here/f)
sp.run(['avbtool','verify_image','--image',d/'boot.img','--key',d/'test-public.pem'],check=True)
print('PASS config, module paths, hash embedded, release checks')
