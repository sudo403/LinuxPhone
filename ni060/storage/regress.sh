#!/bin/bash
# Offline virtual tests. Needs build inputs in the LinuxPhone workshop.
set -euo pipefail
umask 077
s=$(dirname "$(realpath "$0")")
P=$(realpath "$s/../../../../..")
w=$P/work/ni060
g=$w/src/ni050/generations
exec 9<"$P"
flock -sn 9 || exit 1
"$P/nura-clean" --check --need-gib 1 --destination "$w/storage-build"
mkdir -p "$w/storage-build"
b=$(mktemp -d "$w/storage-build/suite.XXXXXXXX")
echo "$b"
bash "$s/build-reader.sh" "$b"
python3 -IB "$s/test-reader.py" "$b"
python3 -IB "$s/test-storage.py" "$b" >"$b/unit.json"
# The existing harness gets an isolated virt kernel. No physical USB, network or UFS.
NEED_GIB=1 bash "$s/../guard.sh" python3 -IB "$g/run.py" "$P" "$b" >"$b/run.log" 2>&1
python3 -IB "$g/encrypted.py" "$P" "$b" >"$b/luks.log" 2>&1
python3 -IB "$s/test-vm.py" "$b"/private-vm-* "$b"
python3 -IB "$s/evidence.py" "$b" "$b" "$b/unit.json" > "$b/results.json"
echo "PASS $b/results.json"
