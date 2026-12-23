from pathlib import Path
import os,gzip,subprocess
o=Path(os.environ['O'])
dest=Path('gs-virt/initrd')
s=gzip.decompress((o/'external/initramfs.cpio.gz').read_bytes())
subprocess.run(['cpio','-idum','--quiet','--no-absolute-filenames','dev','sys','run','bin','proc','tmp','modules','init','mode','release','load','external','bin/*','modules/*'],cwd=dest,input=s,check=True)
p=dest/'init'
init=p.read_text()
assert 'google,gs101-oriole' in init
# VM only. Require the actual emulated board instead of claiming to be a phone.
a=init.index('# Fail before')
b=init.index('for disk')
p.write_text(init[:a]+"""grep -aq 'linux,dummy-virt' /proc/device-tree/compatible || halt_lab wrong-vm
[ ! -d /sys/bus/platform/drivers/ufshcd-exynos/14700000.ufs ] || halt_lab storage
echo "TEST_ONLY virt board, no GS101 peripherals"
cat /proc/bootconfig
cat /proc/cmdline
"""+init[b:])
insert=Path('probe.fragment').read_text()
insert=insert.replace('tar -xf /virtmods.tar -C /newroot/usr','').replace('sleep 20','sleep 27')
insert=insert.replace('id lab','''id lab
uname -a
cat /proc/modules | head -25
cat /sys/module/module/parameters/sig_enforce
modinfo -F vermagic bcmdhd4389
cat /sys/block/sda/ro
find /usr/lib/modules -name "*.ko.zst" |wc -l''')
p=dest/'external'
p.chmod(0o755)
p.write_text(p.read_text().replace('mount -o move /lower',insert+'mount -o move /lower').replace('set -e\n','set -ex\n'))
