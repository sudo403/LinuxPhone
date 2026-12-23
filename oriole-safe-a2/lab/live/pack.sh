#!/bin/bash
set -euo pipefail
export PYTHONPATH=$F
python3 "$F/lab/live/package.py"
ln -f sq/nura.sqfs vm-stream
(printf 'vm-stream\n' | cpio --quiet -o -H newc --owner=0:0; cat vm.gz) >"$D/initrd"
../build2/bootconfig -a bootconfig "$D/initrd"
