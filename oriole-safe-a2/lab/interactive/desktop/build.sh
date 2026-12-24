#!/bin/bash
# Run from a clean work/ni03/desktop root. Existing build directories are refused.
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
mkdir -p "$W"
test ! -e "$R"
echo "ff80ea8bada002d5fb9f1babba432c1e67437f2a1e694533100ad8ae099ddd3c  $B/nura.sqfs" | sha256sum -c -
sq unsquashfs -lln "$B/nura.sqfs" >"$W/inventory"
sq unsquashfs -d "$R" -processors 4 -no-xattrs -no-progress "$B/nura.sqfs"
mkdir -p "$W/repo"
cp -a --reflink=auto "$D/repo/." "$W/repo/"
mapfile -t apps < <(tr ' ' '\n' < packages)
bash apk.sh add --simulate "${apps[@]}" > "$W/plan"
python3 fetch.py > "$W/downloads"
LC_ALL=C sort "$W/downloads" | diff -u packages.lock -
bash apk.sh add "${apps[@]}" > "$W/add.log" 2>&1
bash configure.sh
bash validate.sh
