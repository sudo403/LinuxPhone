#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
d=$HOME/Apps/LinuxPhone/work/ni03
in=$d/$1
cmp "$in/root03.digest" root03.digest
read -r n digest < root03.digest
test "$n" = "$(stat -c %s "$in/nura.sqfs")"
echo "$digest  $in/nura.sqfs" | sha256sum -c -
bash repack03.sh >"$in/build.log"
v=$(head -1 "$in/build.log")
cp "$in/nura.sqfs" "$v/"
cp -a host-check.sh 70-nura-pixel6.rules nura-run report.py "$v/"
cp "$d/../ni02/kbuild-reference/profile-pin" "$in/profile-ref"
cp "$d/kbuild/arch/arm64/boot/Image" "$v/"
cp "$HOME/Apps/LinuxPhone/outputs/oriole-interactive-02/checks/client.sha256" "$v/checks/"
chmod 755 "$v/host-log.sh" "$v/monitor.py" "$v/nura-run" "$v/host-check.sh"
sha256sum "$v/boot.img"
echo "$v"
