#!/bin/bash
set -euo pipefail
d=$(mktemp -d "$X/loop.XXXXXXXX")
python3 - "$d" <<'PY'
from lab.interactive.userspace import *
build(Path(sys.argv[1]),Path(os.environ['T'])/'vendor.cpio.lz4',[src/k for k in ('ui.c','power.c','input.c','dummy-host.c')])
PY
bash lab/display/vm.sh combine "$V" "$d" "$X/vm/loop"
cp "$H/vm/Image-dummy" "$X/vm/"
python3 lab/interactive/qemu.py Image-dummy loop "$V/checks/loop"
