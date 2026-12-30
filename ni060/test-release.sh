#!/bin/bash
# Offline only. Never point a test at the owner’s writable installation.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
P=$(realpath "$n/../../../..")
W=$P/work/ni060
O=$P/outputs/oriole-interactive-06.0
exec 9<"$P"
flock -sn 9 || exit 1
"$P/nura-clean" --check --need-gib 5 --destination "$W"
cd "$O"
./nura-run check
for a in install update rollback backup restore live ufs rescue share diagnose connect logs deploy shell; do
    ./nura-run "$a" --dry-run >/dev/null
done
./nura-run install >/dev/null 2>&1 && exit 1 || test $? = 2
./nura-run stock-plan --archive "$P/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip" >/dev/null
v=$(mktemp -d "$W/cli.XXXXXXXX")/virtual
echo "Test copy $v"
cp -a --reflink=always virtual "$v"
ctl(){ ./nura-run "$@" --virtual "$v"; }
ctl update --rootfs userspace/rootfs.sqfs --modules native/modules.sqfs --boot installed-B/boot.img --vendor-boot installed-B/vendor_boot.img --manifest installed-B/manifest.json
ctl trial
ctl confirm
stable(){ ctl status | python3 -IB -c 'import json,sys
data=json.load(sys.stdin)
if (data["phase"],data["active"])!=("stable",sys.argv[1]): sys.exit(1)' "$1"; }
stable B
ctl rollback
stable A
