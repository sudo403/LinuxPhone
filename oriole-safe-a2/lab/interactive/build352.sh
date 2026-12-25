#!/bin/bash
# Narrow init/host fix. Reuse the exact physically tested NI-03.5.1 rootfs.
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
cd lab/interactive
base="$P/outputs/oriole-interactive-03.5.1"
mkdir -p "$X/checks"
if [[ ! -f $X/nura.sqfs ]];then cp --reflink=auto "$base/nura.sqfs" "$X/nura.sqfs";fi
cmp "$base/nura.sqfs" "$X/nura.sqfs"
cmp root03.digest "$base/root03.digest"
bash release31.sh --candidate
