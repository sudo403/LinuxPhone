#!/bin/bash
# Root overlay build and two identical RAM-only init packages; never a phone operation.
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
cd lab/interactive
export NI35_TREE="$X"
[[ -d $X/root/etc && -d $X/root/usr ]]
bash mobile/install-network36.sh "$X/root"
bash mobile/install-browser36.sh "$X/root"
bash ni036/install-packages-overlay.sh "$X/root"
# Preserve the reference ownership inventory; never accept a partial SquashFS.
cp "$P/work/ni0351/inventory" "$X/inventory"
stage=$(mktemp -d "$X/rootpack.XXXXXXXX")
bash desktop/pack.sh "$stage/nura.sqfs"
[[ $(stat -c %s "$stage/nura.sqfs") -gt 64000000 ]]
mv "$stage/nura.sqfs" "$X/nura.sqfs"
python3 -B - "$X/nura.sqfs" <<'PY2'
from pathlib import Path
import hashlib,sys
p=Path(sys.argv[1]);Path('root03.digest').write_text(f'{p.stat().st_size} {hashlib.file_digest(p.open("rb"),"sha256").hexdigest()}\n')
PY2
bash release31.sh --candidate
