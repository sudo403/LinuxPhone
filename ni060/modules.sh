#!/bin/bash
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../..")
export P=$(realpath "$w/../..")
exec 9<"$P"; flock -sn 9 || exit 1
"$P/nura-clean" --check --need-gib 2 --destination "$w"
python3 -IB "$n/modules.py"
o=$P/outputs/oriole-interactive-06.0/native
source "$n/../oriole-safe-a2/lab/interactive/desktop/env.sh"
sq mksquashfs "$(cat "$w/native.path")/stage/usr/lib/modules" "$o/modules.sqfs" -noappend -all-root -all-time 0 -mkfs-time 0 -no-progress -processors 3 -comp zstd
