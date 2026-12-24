#!/bin/bash
# A separate virt-only archive prepended to the verified ramdisks.
set -euo pipefail
umask 077
d=$(mktemp -d "$X/metrics.XXXXXXXX")
cc=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang
"$cc" -Wall -Wextra -Werror -static -O2 lab/interactive/vm_memory.c -o "$d/metrics"
(cd "$d"; echo metrics | cpio -o -H newc --quiet) > "$X/vm/metrics"
cat "$X/vm/ni" >> "$X/vm/metrics"
python3 lab/interactive/qemu.py Image metrics "$V/checks/metrics"
