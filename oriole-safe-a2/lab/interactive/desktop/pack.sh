#!/bin/bash
set -eo pipefail
source "$(dirname "$0")/env.sh"
N=$(realpath "$(dirname "$0")")
test ! -e "$1"
(cd "$R"; python3 "$N/tree.py") | sq mksquashfs - "$1" -tar -comp zstd -Xcompression-level 8 -b 256K -processors 4 -mem 256M -noappend -no-progress -exit-on-error -mkfs-time 0 -root-uid 0 -root-gid 0 -root-mode 0755 -root-time 1700000000
