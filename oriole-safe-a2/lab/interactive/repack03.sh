#!/bin/bash
set -eu
umask 077
source "$(dirname "$0")/env.sh"
export X=$(mktemp -d "$X/repack.XXXXXXXX")
export V=$X/oriole-interactive-03.4.1 O=$X/oriole-interactive-03.4.1
mkdir -p "$V/checks"
echo "$V"
python3 -m lab.interactive.pack
