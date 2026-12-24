#!/bin/bash
set -eu
P=$HOME/Apps/LinuxPhone
cd "$P/work/ni03"
mkdir -p qmods
for name in virtio-gpu virtio-gpu-pci; do
 f=qemu-hw-display-$name-11.0.5-r0.apk
 test -f "$f" || curl -fsSL --max-time 30 "https://dl-cdn.alpinelinux.org/alpine/v3.24/community/x86_64/$f" -o "$f"
 "$P/work/build2/host/apk" --keys-dir "$P/pmbootstrap/pmb/data/keys" verify "$f"
 bsdtar -xf "$f" -C qmods usr
done
