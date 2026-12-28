#!/bin/bash
# Rootless, isolated ARM64 user-mode apk. No persistent changes or WAN.
set -euo pipefail
p=$1
d=$2
host=$p/work/ni02/mesa/host
h=$p/work/live/hostdb
echo "7337012f8b8be8b188f8786082e1e328013c8f9240caaf07694caa384ebe2f63  $p/work/ni051/nura.sqfs" | sha256sum --quiet -c -
"$h"/lib/ld-musl-x86_64.so.1 --library-path "$h/lib:$h/usr/lib" "$h"/usr/bin/unsquashfs \
    -p 1 -no-progress -d "$d/root" "$p/work/ni051/nura.sqfs" usr/bin/apk usr/lib/ld-musl-aarch64.so.1 \
    usr/lib/libc.musl-aarch64.so.1 'usr/lib/libapk.so*' 'usr/lib/libssl.so*' 'usr/lib/libcrypto.so*' \
    'usr/lib/libz.so*' etc/apk/keys >/dev/null
ln -s usr/lib "$d/root/lib"
mkdir -p "$d/root"/{dev,proc,tmp,run,opt,incoming}
bwrap --unshare-all --uid 1000 --gid 1000 --new-session --die-with-parent --clearenv \
    --ro-bind "$d/root" / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /run --tmpfs /opt \
    --ro-bind "$d/incoming" /incoming --ro-bind /usr/lib /opt/hostlib --ro-bind /usr/bin/bash /opt/sh \
    --ro-bind "$host"/usr/lib /opt/extra --ro-bind "$host"/usr/bin/qemu-aarch64 /opt/qemu \
    --setenv PATH /usr/bin:/bin /opt/hostlib/ld-linux-x86-64.so.2 --library-path /opt/hostlib /opt/sh -eu -c '
arm(){ /opt/hostlib/ld-linux-x86-64.so.2 --library-path /opt/extra:/opt/hostlib /opt/qemu "$@"; }
urls=$(arm /usr/bin/apk --root /tmp --keys-dir /etc/apk/keys --arch aarch64 \
    --no-network --no-cache --repositories-file /dev/null -X /incoming --simulate fetch --recursive --url tree)
case "$urls" in *musl-*.apk*tree-*.apk*|*tree-*.apk*musl-*.apk*) :;; *) exit 2;; esac
arm /usr/bin/apk --usermode --root /tmp --keys-dir /etc/apk/keys --initdb --arch aarch64 \
    --no-network --no-cache --no-scripts --repositories-file /dev/null -X /incoming add tree
arm /tmp/usr/bin/tree --version
'
