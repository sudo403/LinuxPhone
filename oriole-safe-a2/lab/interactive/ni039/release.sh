#!/bin/bash
# Only publish verified local files. Never run boot/prepare here.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
p=$HOME/Apps/LinuxPhone
w=$p/work/ni044-adb
[[ $PWD == "$w/src/oriole-safe-a2/lab/interactive" ]]
[[ $(git branch --show-current) == codex/nura-ni04.4-adb && -z $(git status --porcelain) ]]
base=$p/outputs/oriole-interactive-04.4
out=$base-adb
(
  cd "$base"
  echo "5de29b9a101c67d3f938b3926b67d0090ba3e3a1f5b2b04afcbaa97f7db4125d  SHA256SUMS" | sha256sum -c -
  test -z "$(find . -type l -print -quit)"
  sha256sum --strict --quiet -c SHA256SUMS
)
[[ ! -e $out && ! -L $out ]]
v=$(mktemp -d "$p/outputs/.ni039.XXXXXXXX")
cp -a --reflink=auto "$base"/. "$v/"
cmp images.json "$v/images.json"
cmp root03.digest "$v/root03.digest"
cp nura-run host-log.sh host-check.sh monitor.py 70-nura-pixel6.rules report.py gpu_report.py stability351.py power352.py diagnosis35.py "$v/"
cp ni04/{PHYSICAL_TEST_PLAN,HANDOFF,RECOVERY,THERMAL_ARCHITECTURE,CHANGES}.md ni04/policy.json "$v/"
chmod 755 "$v"/{nura-run,host-log.sh,host-check.sh,monitor.py}
git rev-parse HEAD > "$v/REVISION"
test -z "$(find "$v" -type l -print -quit)"
grep -qx 'CONFIG_FUSE_FS=y' "$v/kernel.config"
if grep -E '^CONFIG_.*UFS.*=[ym]' "$v/kernel.config";then exit 1;fi
grep -qx CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y "$v/kernel.config"
grep -qx CONFIG_THERMAL_DEFAULT_GOV_STEP_WISE=y "$v/kernel.config"
cmp "$p/work/ni044/physical/arch/arm64/boot/Image" "$v/Image"
cmp "$p/work/ni044/nura.sqfs" "$v/nura.sqfs"
for f in Image Image.lz4 boot.img vendor_boot.img ram-overlays.img gs101-oriole.dtb kernel.config init initramfs bootconfig nura.sqfs; do
  cmp "$base/$f" "$v/$f"
done
# The updated Native root also contains fixed admission code. Verify both
# the compiled probe and the pre-Phoc shell window against this release.
bash gpu-cc.sh -Wall -Wextra -Werror mobile/probe.c mobile/render392.c -o "$w/probe-check"
(
  source desktop/env.sh
  sq unsquashfs -cat "$v/nura.sqfs" opt/ni03-gbm/nura-probe | cmp - "$w/probe-check"
  sq unsquashfs -cat "$v/nura.sqfs" usr/local/bin/nura-thermal | cmp - mobile/desktop342/nura-thermal
)
python3 -B ni04/policy.py --header | cmp - ni04/limits.h
if grep -aq 'N04 VM' "$v/Image";then exit 1;fi
if grep -Ei 'ufs|\.ko.*ufs' "$v/checks/modules."*;then exit 1;fi
"$p/work/ni044/physical/scripts/dtc/dtc" -qq -I dtb -O dts "$v/gs101-oriole.dtb" > "$w/039.dts"
python3 -B ni04/policy.py "$w/039.dts" "$v/kernel.config" > "$v/ACTIVE_POLICY.md"
cmp ni04/ACTIVE_POLICY.md "$v/ACTIVE_POLICY.md"
python3 -B ni04/policy.py --compare-a2 "$w/039.dts" "$p/work/ni042" > "$v/checks/a2.txt"
grep -q 'N04 critical+hot callbacks=12' "$p/work/ni044/virt.log"
grep -q 'N04 VM 0 0' "$p/work/ni044/virt.log"
rc=0
python3 -B "$w/src/research/ni038/topology.py" "$v/kernel.config" --dts "$w/039.dts" > "$v/checks/topology.json" || rc=$?
[[ $rc == 1 ]]
python3 -B - "$v" "$w" <<'PY'
import json,re,sys
from pathlib import Path
v,w=map(Path,sys.argv[1:])
assert json.loads((v/'checks/topology.json').read_text())['faults']==['no DT GPU power data']
dts=(w/'039.dts').read_text()
for name in ('ufs@14700000','phy@14704000'):
    nodes=re.findall(r'\s'+name+r' \{([^{}]*)\};',dts)
    assert len(nodes)==1 and 'status = "disabled";' in nodes[0]
assert not re.search(r'^CONFIG_.*UFS.*=[ym]',(v/'kernel.config').read_text(),re.M)
assert 'PASS_REGRESSION361' in (w.parent/'ni044/checks.log').read_text()
assert (w/'tests.log').read_text().strip().endswith('OK')
PY
cd "$v"
find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum --strict --quiet -c SHA256SUMS
sha256sum boot.img nura.sqfs Image SHA256SUMS
mv -T --no-clobber "$v" "$out"
test ! -e "$v"
sha256sum "$out/SHA256SUMS" | cut -d' ' -f1 > "$w/RELEASE_SHA256"
