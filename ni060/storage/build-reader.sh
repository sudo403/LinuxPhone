#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
p=$(realpath ../../../../..)
exec 9<"$p"
flock -sn 9 || exit 1
out=${1:?output}
mkdir -p "$out"
ndk=${NDK_BIN:-/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin}
flags=(-std=c11 -Wall -Wextra -Werror -O2 -I../../ni050/storage inventory.c)
clang "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all -o "$out/reader-test"
"$ndk/aarch64-linux-android35-clang" "${flags[@]}" -static -s -o "$out/nura-gpt-arm64"
