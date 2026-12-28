#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
p=$HOME/Apps/LinuxPhone
x=$(mktemp -d "${TMPDIR:-/tmp}/ni052-reg.XXXXXXXX")
export ASAN_OPTIONS=detect_leaks=0:halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1
clang -O1 -Wall -Wextra -Werror -fsanitize=address,undefined test392.c -o "$x/test"
"$x/test"
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -O2 -Wall -Wextra -Werror test392.c -o "$x/test-arm"
LD_LIBRARY_PATH="$p/work/ni02/mesa/host/usr/lib" "$p/work/ni02/mesa/host/usr/bin/qemu-aarch64" "$x/test-arm"
clang -O1 -Wall -Wextra -Werror -fsanitize=address,undefined ni039/test_gles392.c -o "$x/gles" -lEGL -lGLESv2
"$x/gles"
PYTHONPATH="$PWD:$(realpath ../..)" python3 -B -m unittest ni04.test_policy ni039.test_suite ni039.test_display_host ni039.test_acm ni039.test_protocol392
clang -O1 -DFINISH_TEST392 -fsanitize=address,undefined test351_interaction.c -o "$x/shared"
for mode in 5 6 7 8 9; do
    mkdir "$x/$mode"
    (cd "$x/$mode" && timeout 6 "$x/shared" "$mode")
done
