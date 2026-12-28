#!/bin/bash
# Offline only. Every invocation gets an independent scratch directory.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export P="$HOME/Apps/LinuxPhone" F="$(realpath ../..)"
export PYTHONPATH="$PWD:$F" PYTHONDONTWRITEBYTECODE=1
export X="$(mktemp -d "${TMPDIR:-/tmp}/ni051-run.XXXXXXXX")" NI036_LOG="$P/logs/ni.jrpod4jm"
echo "$X"
python3 -B test361.py
python3 -B test036_timing.py
python3 -B -m unittest test_network36 test_launcher03 transition_test ni036.test_packages
python3 -B test351_power.py
flags=(-O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -ffunction-sections -fdata-sections -Wl,--gc-sections)
for name in test391 test352 test351_child test35 thermal_test test351_combined; do
  clang "${flags[@]}" "$name.c" -o "$X/$name"
  mkdir "$X/$name.run"
  (cd "$X/$name.run"; if [[ "$name" == test351_combined ]]; then "$X/$name" 20; else "$X/$name"; fi)
done
python3 -B test036_wire.py "$X/test351_combined.run/wire"
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -O2 -Wall -Wextra -Werror test352.c -o "$X/arm"
LD_LIBRARY_PATH="$P/work/ni02/mesa/host/usr/lib" "$P/work/ni02/mesa/host/usr/bin/qemu-aarch64" "$X/arm"
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -O2 -Wall -Wextra -Werror test391.c -o "$X/arm391"
LD_LIBRARY_PATH="$P/work/ni02/mesa/host/usr/lib" "$P/work/ni02/mesa/host/usr/bin/qemu-aarch64" "$X/arm391"
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -O2 -Wall -Wextra -Werror ni04/tasks_test.c -o "$X/arm44"
LD_LIBRARY_PATH="$P/work/ni02/mesa/host/usr/lib" "$P/work/ni02/mesa/host/usr/bin/qemu-aarch64" "$X/arm44"
for t in test_delivery03 usb_pty test33 test34 test341 test342;do python3 -B "$t.py";done
echo PASS_REGRESSION361
