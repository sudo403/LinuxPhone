#!/bin/bash
# Offline only: preserve the NI-03.5 mobile stack, replace only two launch gates.
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
cd lab/interactive
if [[ ! -d $X/root ]];then
 cp -a --reflink=auto "$P/work/ni035/root" "$X/root"
 cp -a --reflink=auto "$P/work/ni035/inventory" "$X/inventory"
fi
install -m755 mobile/startup/nura-diagnostic "$X/root/usr/local/bin/nura-diagnostic"
install -m755 mobile/bin/nura-session "$X/root/usr/local/bin/nura-session"
# Kernels, graphics libraries and probe executable remain byte-identical.
python3 -B - <<'PY'
import os,hashlib
from pathlib import Path
r=Path(os.environ['X'])/'root';baseline=Path(os.environ['P'])/'work/ni0342/root'
paths=list((baseline/'opt/ni03-gbm').rglob('*'))+[baseline/'usr/bin/phoc',baseline/'usr/libexec/phosh',baseline/'usr/lib/nura-trace.so']
for p in paths:
 if p.is_file():assert p.read_bytes()==(r/p.relative_to(baseline)).read_bytes(),p.name
print('PASS immutable graphics binaries')
PY
if [[ ! -f $X/nura.sqfs ]];then bash desktop/pack.sh "$X/nura.sqfs";fi
(
 source desktop/env.sh
 for name in nura-diagnostic nura-session;do
  sq unsquashfs -cat "$X/nura.sqfs" "usr/local/bin/$name" | cmp - "$R/usr/local/bin/$name"
 done
)
# Fresh deterministic rootfs reconstruction, not a comparison of two copies.
repro=$(mktemp -u "$X/rootfs-repro.XXXXXXXX.sqfs")
bash desktop/pack.sh "$repro"
cmp "$X/nura.sqfs" "$repro"
echo "PASS reproducible rootfs $repro"
python3 -B - <<'PY'
import os,hashlib
from pathlib import Path
p=Path(os.environ['X'])/'nura.sqfs'
Path('root03.digest').write_text(f'{p.stat().st_size} {hashlib.file_digest(p.open("rb"),"sha256").hexdigest()}\n')
PY
bash release31.sh --candidate
