#!/bin/bash
set -eu
ndk=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin
"$ndk/aarch64-linux-android34-clang" -static -Os -s -Werror -Wall "$F/lab/live/link.c" -o link
gcc -Wall -Werror -O2 "$F/lab/live/link.c" -o native
file link
"$ndk/aarch64-linux-android34-clang" -static -Os -s -Werror -Wall "$F/lab/live/fixture.c" -o fixture
