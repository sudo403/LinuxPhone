#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
d=$HOME/Apps/LinuxPhone/work/ni03
out=$d/$1
mkdir "$out"
bash integrate.sh
bash desktop/validate.sh
python3 -B power03/audit.py "$d/kbuild" "$d/desktop/root" ../../evidence/A2-index.json
bash desktop/pack.sh "$out/nura.sqfs"
echo "$(stat -c %s "$out/nura.sqfs") $(sha256sum "$out/nura.sqfs"|cut -d' ' -f1)" > "$out/root03.digest"
cat "$out/root03.digest"
