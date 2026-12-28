#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export P="$HOME/Apps/LinuxPhone"
d="$P/work/ni050"
export F="$d/src/oriole-safe-a2" K="${NI050_BUILD:?}/physical" ORIOLE_INPUTS="$P" PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1
export W="$P/work/no-ufs" B="$P/work/no-ufs-avb" T="$P/outputs/oriole-pid1-timer7"
export H="$P/work/display-fix" Z="$P/outputs/oriole-display-fix" NI02=1
[[ $PWD == "$F/lab/interactive" ]]
python3 -B ni04/policy.py --header | cmp - ni04/limits.h
python3 -B ni04/layout.py "$K"
cd "$F"
for side in a b; do
 X=$(mktemp -d "$d/repack.XXXXXXXX")
 export X V=$X/oriole-interactive-05.0 O=$X/oriole-interactive-05.0
 mkdir -p "$V/checks"
 python3 -Bm lab.interactive.pack
 if [[ $side == a ]];then first=$V;fi
done
for f in boot.img init initramfs images.json kernel.config Image.lz4 vendor_boot.img ram-overlays.img;do cmp "$first/$f" "$V/$f"; done
base=$P/outputs/oriole-interactive-03.6.1
cmp "$V/gs101-oriole.dtb" "$K/arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb"
cmp lab/interactive/ni04/limits.h "$P/work/ni0441/linux/drivers/thermal/ni04-limits.h"
for f in vendor.cpio.lz4 ram-overlays.img bootconfig; do cmp "$V/$f" "$base/$f";done
cp "$K/arch/arm64/boot/Image" "$d/nura.sqfs" "$V/"
cp "$K"/{modules.order,modules.builtin} "$base/checks/client.sha256" "$V/checks/"
cmp "$V/kernel.config" "$K/.config"
grep -qx CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y "$V/kernel.config"
cd lab/interactive
cp host-check.sh 70-nura-pixel6.rules nura-run report.py gpu_report.py root03.digest stability351.py power352.py diagnosis35.py "$V/"
cp ni04/RECOVERY.md ni04/policy.json "$V/"
chmod 755 "$V"/{nura-run,host-log.sh,host-check.sh,monitor.py}
if [[ ${1:-} == --candidate ]];then cp "$V/images.json" images.json; fi
cmp "$V/images.json" images.json
cd "$F"
python3 lab/interactive/audit03.py "$V" > "$V/checks/audit03.txt"
python3 lab/interactive/release_check.py "$V" > "$V/checks/release03.txt"
python3 lab/interactive/verify.py
cmp "$V/Image" "$P/outputs/oriole-interactive-04.4.1/Image"
cmp "$V/gs101-oriole.dtb" "$P/outputs/oriole-interactive-04.4.1/gs101-oriole.dtb"
python3 -B lab/interactive/ni04/layout.py "$K" > "$V/checks/layout.txt"
cp "$NI050_BUILD"/{inputs.sha256,physical.sha256} "$V/checks/"
cp "$d/packages.txt" "$V/checks/"
"$K/scripts/dtc/dtc" -qq -I dtb -O dts "$V/gs101-oriole.dtb" > "$d/desktop.dts"
python3 -B lab/interactive/ni04/policy.py "$d/desktop.dts" "$V/kernel.config" > "$V/ACTIVE_POLICY.md"
python3 -B lab/interactive/ni04/policy.py --compare-a2 "$d/desktop.dts" "$P/work/ni042" > "$V/checks/a2.txt"
rc=0
python3 -B "$d/src/research/ni038/topology.py" "$V/kernel.config" --dts "$d/desktop.dts" > "$V/checks/topology.json" || rc=$?
[[ $rc == 1 ]]
python3 -B -c 'import json,sys;assert json.load(open(sys.argv[1]))["faults"]==["no DT GPU power data"]' "$V/checks/topology.json"
echo "$V" >"$d/passed"
