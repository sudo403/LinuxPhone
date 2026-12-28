#!/bin/bash
# ARM64 binaries from a fresh build or NI-04.4.1 in a minimal chroot. No host package installation.
set -euo pipefail
p=${1:?workspace}
w=$(mktemp -d)
trap 'rm -rf -- "$w"' EXIT
if [ "$#" = 2 ]; then
    src=$2
    mkdir -p "$w/root/usr/bin" "$w/root/usr/lib" "$w/root/etc/ssl/certs"
    cp "$src"/usr/bin/{apk,curl} "$w/root/usr/bin/"
    cp -a "$src"/usr/lib/*.so* "$w/root/usr/lib/"
    cp -r "$src"/etc/apk "$w/root/etc/"
    cp -L "$src"/etc/ssl/certs/ca-certificates.crt "$w/root/etc/ssl/certs/"
    ln -s certs/ca-certificates.crt "$w/root/etc/ssl/cert.pem"
else
h="$p/work/live/hostdb"
"$h"/lib/ld-musl-x86_64.so.1 --library-path "$h/lib:$h/usr/lib" "$h"/usr/bin/unsquashfs -p 2 -no-progress -d "$w/root" "$p/work/ni0441/nura.sqfs" usr/bin/apk usr/lib/ld-musl-aarch64.so.1 usr/lib/libc.musl-aarch64.so.1 'usr/lib/libapk.so*' 'usr/lib/libssl.so*' 'usr/lib/libcrypto.so*' 'usr/lib/libz.so*' etc/apk/keys etc/ssl/certs/ca-certificates.crt etc/ssl/cert.pem >/dev/null
fi
ln -s usr/lib "$w/root/lib"
mkdir -p "$w/root"/{dev,proc,tmp,run,opt}
touch "$w/root/etc/resolv.conf"
host="$p/work/ni02/mesa/host"
bwrap --unshare-all --share-net --uid 1000 --gid 1000 --new-session --die-with-parent --clearenv \
 --ro-bind "$w/root" / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /run --tmpfs /opt \
 --ro-bind /etc/resolv.conf /etc/resolv.conf --ro-bind /usr/lib /opt/hostlib --ro-bind /usr/bin/bash /opt/sh \
 --ro-bind "$host"/usr/lib /opt/extra --ro-bind "$host"/usr/bin/qemu-aarch64 /opt/qemu \
 --setenv PATH /usr/bin:/bin /opt/hostlib/ld-linux-x86-64.so.2 --library-path /opt/hostlib /opt/sh -eu -c '
arm(){ /opt/hostlib/ld-linux-x86-64.so.2 --library-path /opt/extra:/opt/hostlib /opt/qemu "$@"; }
if [[ -x /usr/bin/curl ]]; then
    for url in https://www.kernel.org/ https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/APKINDEX.tar.gz; do
        arm /usr/bin/curl -q -4 --noproxy "*" --silent --fail --range 0-0 --output /dev/null --max-time 8 \
            --write-out "%{http_code} %{ssl_verify_result} %{time_namelookup} %{time_connect} %{time_appconnect} %{exitcode}\n" "$url"
    done
fi
arm /usr/bin/apk --usermode --root /tmp --keys-dir /etc/apk/keys --initdb --arch aarch64 --no-cache --no-scripts --repositories-file /dev/null -X https://dl-cdn.alpinelinux.org/alpine/edge/main add tree
arm /tmp/usr/bin/tree --version'
