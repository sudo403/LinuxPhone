#!/bin/bash
source "$(dirname "$0")/env.sh"
exec 9<"$p"; flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 1 --destination "$o"
parts=$p/oriole-android-parts
test "$(git -C "$parts" rev-parse HEAD)" = 7c49729c17dac70f00fdfa52b0e3499d0a30d4c8
test -z "$(git -C "$parts" status --porcelain)"
mkdir -p "$o/repo" "$b/local"
if [[ ! -f $b/local/ni060.rsa ]]; then openssl genrsa -out "$b/local/ni060.rsa" 4096; fi
q=$p/work/dependencies/mesa/host/usr
bwrap --unshare-all --clearenv --die-with-parent --new-session \
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
 --dev /dev --proc /proc --tmpfs /tmp --ro-bind /etc/ssl /etc/ssl \
 --ro-bind "$q" /qemu --setenv PATH /usr/bin:/qemu/bin --setenv LD_LIBRARY_PATH /qemu/lib \
 --ro-bind "$parts" /parts --ro-bind "$p/distfiles/prebuilt.tar.gz" /helpers.tar.gz \
 --ro-bind "$p/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip" /factory.zip \
 --ro-bind "$w/src/oriole-safe-a2/components/oriole-android-parts/manifest" /a2 \
 --ro-bind "$b/local" /local --bind "$o/repo" /repo --ro-bind "$n/private.py" /private.py \
 python3 -IB /private.py
mv "$o/repo/FIRMWARE_MANIFEST.json" "$o/"
