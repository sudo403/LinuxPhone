#!/bin/bash
# One isolated 64 MiB crash-only experiment on fresh regular files.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
P="$HOME/Apps/LinuxPhone"
w=$(mktemp -d "$P/work/ni037/crash.XXXXXXXX")
cp -r "$P/work/ni036/persistent/downloads" "$w/"
python3 -B ../permanent-installation/scripts/run-file-prototype.py \
  --workspace "$w" --root-reference "$P/work/ni036/root" \
  --kernel "$P/work/ni03/virtual/arch/arm64/boot/Image" \
  --hostdb "$P/work/build2/hostdb" --qemu-modules "$P/work/ni03/qmods/usr/lib/qemu" \
  --cc /opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang
