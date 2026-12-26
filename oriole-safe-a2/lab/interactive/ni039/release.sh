#!/bin/bash
# Only publish verified local files. Never run boot/prepare here.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
p=$HOME/Apps/LinuxPhone
w=$p/work/ni0392
[[ $PWD == "$w/src/oriole-safe-a2/lab/interactive" ]]
[[ $(git branch --show-current) == codex/nura-interactive-03.9.2 && -z $(git status --porcelain) ]]
base=$(cat "$w/passed")
[[ $base == "$w"/repack.*/oriole-interactive-03.9.2 ]]
out=$p/outputs/oriole-interactive-03.9.2
[[ ! -e $out && ! -L $out ]]
v=$(mktemp -d "$p/outputs/.ni039.XXXXXXXX")
cp -a --reflink=auto "$base"/. "$v/"
cmp images.json "$v/images.json"
cmp root03.digest "$v/root03.digest"
cp nura-run host-log.sh host-check.sh monitor.py 70-nura-pixel6.rules report.py gpu_report.py stability351.py power352.py diagnosis35.py "$v/"
cp ni039/{PHYSICAL_TEST_PLAN,HANDOFF,RECOVERY,REGRESSION_REPORT}.md "$v/"
chmod 755 "$v"/{nura-run,host-log.sh,host-check.sh,monitor.py}
git rev-parse HEAD > "$v/REVISION"
test -z "$(find "$v" -type l -print -quit)"
grep -qx 'CONFIG_FUSE_FS=y' "$v/kernel.config"
! grep -E '^CONFIG_.*UFS.*=[ym]' "$v/kernel.config"
if grep -Ei 'ufs|\.ko.*ufs' "$v/checks/modules."*;then exit 1;fi
"$p/work/ni039/physical/scripts/dtc/dtc" -qq -I dtb -O dts "$v/gs101-oriole.dtb" > "$w/039.dts"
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
assert 'PASS_REGRESSION361' in (w/'checks.log').read_text()
PY
cd "$v"
find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum --strict --quiet -c SHA256SUMS
sha256sum boot.img nura.sqfs Image SHA256SUMS
mv -T --no-clobber "$v" "$out"
test ! -e "$v"
sha256sum "$out/SHA256SUMS" | cut -d' ' -f1 > "$w/RELEASE_SHA256"
