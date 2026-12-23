"""Build two strictly separate ramdisks. Only the Linux phone pair goes to OUT."""
import sys,os,json,subprocess,hashlib,gzip,shutil
from pathlib import Path
from safe.lab_images import cpio,check_boot,check_vendor,REL
from safe.ramdisk import verify
from safe.installer import require,digest
F,K,O,P=[Path(os.environ[x]) for x in ('F','KIT','O','P')]
src=F/'lab/live'
root=O/'nura.sqfs'
sha=digest(root.read_bytes())
require(sha=='ff80ea8bada002d5fb9f1babba432c1e67437f2a1e694533100ad8ae099ddd3c','root pin')
size=root.stat().st_size
ram=(F/'lab/ram-init').read_text()
base=ram[:ram.index('if [ "$(cat /mode)"')].replace('    echo "ORIOLE $*"', '    echo "<6>oriole-early $*" >/dev/kmsg 2>/dev/null || :\n    echo "ORIOLE $*"')
bind=ram[ram.index('    mount -t configfs'):ram.index('    mount -o remount,ro')]
bind=bind.replace('RAM status only','Oriole Live v1').replace('halt_lab','stop')
live=(src/'live').read_text().replace('@SIZE@',str(size)).replace('@SHA@',sha)
ms=dict((p,h) for h,p in [s.split() for s in (K/'checks/modules.sha256').read_text().splitlines()])
files={'bin/busybox':verify(P/'diagnostic-inputs'),'bin/oriole-xfer':Path('link').read_bytes(),
    'init':(base+'exec /bin/busybox sh /live\nhalt_lab exec\n').encode(),
    'release':(REL+'\n').encode(),'mode':b'live\n','live':live.replace('# USB_BIND',bind).encode()}
for n in ['metrics.service','journal.service','metrics']: files[n]=(src/n).read_bytes()
mods=[]
for mod in ('libcomposite','u_serial','usb_f_acm','squashfs','overlay'):
    ps=[p for p in ms if p.endswith('/'+mod+'.ko.zst')]
    require(len(ps)==1,'dependency')
    p=ps[0]
    data=(Path('lib/modules')/REL/p).read_bytes()
    require(digest(data)==ms[p],'mod')
    files['modules/'+mod+'.ko']=subprocess.check_output(['zstd','-dc'],input=data)
    mods.append(mod+'.ko')
files['load']=('\n'.join(mods)+'\n').encode()
bc=f'oriole.mode = "live"\noriole.release = "{REL}"\n'.encode()
cmd='cma=128M pcie_aspm=off samsung_iommu.durchlass=0 rdinit=/init panic=0 module.sig_enforce=1 bootconfig log_buf_len=4M systemd.gpt_auto=no systemd.swap=no'
dt=K/'gs101-oriole.dtb'
require(digest(dt.read_bytes())=='52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8','DTB')
require(digest((O/'boot.img').read_bytes())=='475c04860067bd16d459617a11b58ff6e5c497099693d134f8358bc756a0e56c','kernel pin')
check_boot((O/'boot.img').read_bytes(),(K/'Image.lz4').read_bytes())
for key in ('init','live','metrics'):
 subprocess.run(['sh','-n'],input=files[key],check=True)
r=cpio(files)
Path('live.cpio.gz').write_bytes(r)
Path('bootconfig').write_bytes(bc)
subprocess.run(['mkbootimg','--header_version','4','--pagesize','2048','--base','0x10000000','--kernel_offset','0x8000','--ramdisk_offset','0x1000000','--dtb_offset','0x1f00000','--tags_offset','0x100','--kernel',K/'Image.lz4','--dtb',dt,'--vendor_cmdline',cmd,'--vendor_ramdisk','live.cpio.gz','--vendor_bootconfig','bootconfig','--output','new-boot.img','--vendor_boot','vendor_boot.img'],check=True)
require(Path('new-boot.img').read_bytes()==(O/'boot.img').read_bytes(),'boot changed')
check_vendor(Path('vendor_boot.img').read_bytes(),r,dt.read_bytes(),bc,cmd)
print('Live',size,sha,'ramdisk',len(r),'vendor_boot',Path('vendor_boot.img').stat().st_size)
Path('cmd').write_text(cmd)
# Build VM fixture after closing phone output. No bypass flag in the phone init.
s=files['init'].decode()
s=s[:s.index('# Fail before')]+"""grep -aq linux,dummy-virt /proc/device-tree/compatible || halt_lab wrong-vm
mkdir -p /dev/pts
mount -t devpts devpts /dev/pts || halt_lab devpts
echo 'VM FIXTURE ONLY'
"""+s[s.index('for disk in'):]
files['init']=s.replace('while :; do sleep 60; done','poweroff -f').encode()
files['bin/fixture']=Path('fixture').read_bytes()
probe=(F/'lab/provision/probe.fragment').read_text().replace('sleep 20','sleep 40').replace('id lab','''id lab
echo VM_BEFORE_UI
cat /proc/swaps
grep -E 'MemTotal|MemAvailable|Shmem:|SwapTotal|CmaTotal' /proc/meminfo
cat /sys/block/loop0/ro
cat /sys/module/module/parameters/sig_enforce
systemctl is-active oriole-journal oriole-metrics
test -r /usr/lib/modules/$(uname -r)/modules.dep && echo MODULE_ABI_OK
''').replace('ls -al /run/headless','''echo VM_WITH_UI
grep -E 'MemTotal|MemAvailable|Shmem:|SwapTotal|CmaTotal' /proc/meminfo
cat /proc/swaps
ls -al /run/headless''')
live=live.replace('# VM_PROBE',probe).replace('/dev/ttyGS0','/dev/ttyAMA0').replace('/bin/link','/bin/oriole-xfer')
live=live.replace('/bin/oriole-xfer "$tty" receive','/bin/fixture').replace('while :; do note "STOP $*"; sleep 5; done','poweroff -f')
live=live.replace('set -eu','set -eux')
files['live']=live.encode()
for n in ('journal.service','metrics.service'):
 files[n]=files[n].replace(b'/dev/ttyGS0',b'/dev/ttyAMA0')
Path('vm.gz').write_bytes(cpio(files))
