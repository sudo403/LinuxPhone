#!/bin/bash
source "$(dirname "$0")/env.sh"
exec bwrap --unshare-all --die-with-parent --new-session --clearenv --uid 0 --gid 0 --ro-bind "$D/host" /host --ro-bind "$P/pmbootstrap/pmb/data/keys" /etc/apk/keys --ro-bind "$W/repo" /repo --bind "$R" /target --dev /dev --proc /proc --tmpfs /tmp --setenv PATH /host --setenv LC_ALL C /host/apk --root /target --keys-dir /etc/apk/keys --no-network --arch aarch64 --repositories-file /dev/null -X /repo/nura -X /repo/systemd -X /repo/main -X /repo/community -X /repo/testing --no-scripts --no-chown "$@"
