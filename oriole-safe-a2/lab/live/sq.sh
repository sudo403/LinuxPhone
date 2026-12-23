#!/bin/bash
set -euo pipefail
umask 077
export PYTHONPATH=$F
python3 "$F/lab/live/ext_to_tar.py" "$D/usb.img" | bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind "$PWD/hostdb" / --dev /dev --proc /proc --tmpfs /tmp --bind "$PWD/sq" /output --setenv PATH /usr/bin /usr/bin/mksquashfs - /output/nura.sqfs -tar -comp xz -b 256K -processors 5 -mem 384M -noappend -no-progress -exit-on-error -mkfs-time 0
