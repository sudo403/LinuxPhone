#!/bin/bash
set -euo pipefail
P=$HOME/Apps/LinuxPhone
W=$P/work/ni03
pkg=tree-2.3.2-r0.apk
test -s "$W/$pkg" || curl -fsSL --max-time 30 "https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/$pkg" -o "$W/$pkg"
"$P/work/build2/host/apk" --keys-dir "$W/desktop/root/etc/apk/keys" verify "$W/$pkg"
bwrap --unshare-all --new-session --die-with-parent --clearenv --uid 0 --gid 0 --ro-bind /usr /usr --symlink usr/lib /lib64 --symlink usr/lib /lib --symlink usr/bin /bin --proc /proc --dev /dev --tmpfs /tmp --ro-bind "$P/work/ni02/mesa/host/usr" /q --overlay-src "$W/desktop/root" --tmp-overlay /target --ro-bind "$W/$pkg" /tree.apk --setenv PATH /usr/bin --setenv LD_LIBRARY_PATH /q/lib /bin/bash -eu -c '
q() { /q/bin/qemu-aarch64 -U LD_LIBRARY_PATH -L /target "/target/usr/bin/$@"; }
test ! -e /target/usr/bin/tree
q apk --root /target --keys-dir /target/etc/apk/keys --no-network --no-chown --no-scripts --repositories-file /dev/null add /tree.apk
q tree --version
'
test ! -e "$W/desktop/root/usr/bin/tree"
