#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "$1")
mkdir -p "$out"
tmp=$(mktemp -d "$out/.test.XXXXXX")
ndk=${NDK_BIN:-/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin}
flags=(-std=c11 -Wall -Wextra -Werror -O1 "$here/model.c")
clang "${flags[@]}" -g -fsanitize=address,undefined -fno-sanitize-recover=all -o "$tmp/native"
"$ndk/aarch64-linux-android35-clang" "${flags[@]}" -static -o "$tmp/arm64"
ASAN_OPTIONS="${ASAN_OPTIONS:-detect_leaks=1}" python3 -B "$here/tests.py" "$out" "$tmp/native" "$tmp/arm64" "$(realpath "$2")"
unlink "$tmp/native"
unlink "$tmp/arm64"
rmdir "$tmp"
