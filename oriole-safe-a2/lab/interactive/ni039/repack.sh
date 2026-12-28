#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export P="$HOME/Apps/LinuxPhone"
d="$P/work/ni052"
export F="$d/src/oriole-safe-a2" K="${NI050_BUILD:?}/${2:-physical}" ORIOLE_INPUTS="$P" PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1
export W="$P/work/no-ufs" B="$P/work/no-ufs-avb" T="$P/outputs/oriole-pid1-timer7"
export H="$P/work/display-fix" Z="$P/outputs/oriole-display-fix" NI02=1
[[ $PWD == "$F/lab/interactive" ]]
python3 -B ni04/policy.py --header | cmp - ni04/limits.h
case "$K" in
 */physical)
  python3 -B ni04/layout.py "$K"
  profile=desktop; folder=oriole-interactive-05.2; sqfs=nura; pins=.; packages=stable;;
 */wifi-probe)
  profile=connectivity; folder=$profile; sqfs=$profile; pins=$profile; packages=$profile
  mkdir -p "$pins/kernel"
  if [[ ${1:-} == --candidate ]];then
   sha256sum < "$K/arch/arm64/boot/Image" | cut -d' ' -f1 > "$pins/kernel/image.sha256"
   sha256sum < "$K/arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb" | cut -d' ' -f1 > "$pins/dtb.sha256"
  fi;;
 *) exit 1;;
esac
cd "$F"
for side in a b; do
 X=$(mktemp -d "$d/repack.XXXXXXXX")
 export X V=$X/$folder O=$X/$folder
 mkdir -p "$V/checks"
 python3 -Bm lab.interactive.pack
 if [[ $side == a ]];then first=$V;fi
done
for f in boot.img init initramfs images.json kernel.config Image.lz4 vendor_boot.img ram-overlays.img;do cmp "$first/$f" "$V/$f"; done
base=$P/outputs/oriole-interactive-03.6.1
cmp "$V/gs101-oriole.dtb" "$K/arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb"
cmp lab/interactive/ni04/limits.h "$P/work/ni0441/linux/drivers/thermal/ni04-limits.h"
for f in vendor.cpio.lz4 ram-overlays.img bootconfig; do cmp "$V/$f" "$base/$f";done
cp "$K/arch/arm64/boot/Image" "$V/"
cp "$d/$sqfs.sqfs" "$V/nura.sqfs"
if [[ $profile == connectivity ]];then
 cmp "$first/checks/radio.json" "$V/checks/radio.json"
 cp "$K.dhd/modules.order" "$V/checks/"
else cp "$K/modules.order" "$V/checks/";fi
cp "$K/modules.builtin" "$base/checks/client.sha256" "$V/checks/"
cmp "$V/kernel.config" "$K/.config"
grep -qx CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y "$V/kernel.config"
cd lab/interactive
cp host-check.sh 70-nura-pixel6.rules nura-run report.py gpu_report.py "$pins/root03.digest" stability351.py power352.py diagnosis35.py "$V/"
cp ni04/RECOVERY.md ni04/policy.json "$V/"
chmod 755 "$V"/{nura-run,host-log.sh,host-check.sh,monitor.py}
if [[ ${1:-} == --candidate ]];then
 cp "$V/images.json" "$pins/images.json"
 if [[ $profile == connectivity ]];then cp "$V/checks/radio.json" "$pins/";fi
fi
cmp "$V/images.json" "$pins/images.json"
cd "$F"
python3 lab/interactive/audit03.py "$V" > "$V/checks/audit03.txt"
python3 lab/interactive/release_check.py "$V" > "$V/checks/release03.txt"
python3 lab/interactive/verify.py
if [[ $profile == desktop ]];then
cmp "$V/Image" "$P/outputs/oriole-interactive-04.4.1/Image"
cmp "$V/gs101-oriole.dtb" "$P/outputs/oriole-interactive-04.4.1/gs101-oriole.dtb"
python3 -B lab/interactive/ni04/layout.py "$K" > "$V/checks/layout.txt"
cp "$NI050_BUILD"/{inputs.sha256,physical.sha256} "$V/checks/"
else
 cp "$K.inputs" "$V/checks/inputs.sha256"
 cp "$K.patch-hashes" "$V/checks/bluetooth.sha256"
fi
cp "$d/$packages-packages.txt" "$V/checks/packages.txt"
"$K/scripts/dtc/dtc" -qq -I dtb -O dts "$V/gs101-oriole.dtb" > "$d/$profile.dts"
python3 -B lab/interactive/ni04/policy.py "$d/$profile.dts" "$V/kernel.config" > "$V/ACTIVE_POLICY.md"
python3 -B lab/interactive/ni04/policy.py --compare-a2 "$d/$profile.dts" "$P/work/ni042" > "$V/checks/a2.txt"
rc=0
python3 -B "$d/src/research/ni038/topology.py" "$V/kernel.config" --dts "$d/$profile.dts" > "$V/checks/topology.json" || rc=$?
[[ $rc == 1 ]]
python3 -B -c 'import json,sys;assert json.load(open(sys.argv[1]))["faults"]==["no DT GPU power data"]' "$V/checks/topology.json"
echo "$V" >"$d/passed-$profile"
