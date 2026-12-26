#!/bin/bash
set -euo pipefail
umask 077
p=$HOME/Apps/LinuxPhone
x=$p/work/ni037n
cd "$x/src/oriole-safe-a2/lab/interactive"
scratch=$(mktemp -d "$x/test.XXXXXXXX")
for mode in before after; do
  mkdir "$scratch/$mode"
  flags=()
  if [[ "$mode" == before ]]; then
    flags+=(-DBEFORE)
    for file in power.c pm.h;do
      git show "b1f0beed33454dec9a4939c0141fa47724b3bbac:oriole-safe-a2/lab/interactive/$file" >"$scratch/$mode/$file"
    done
  fi
  cp native-sensors.c "$scratch/$mode/"
  clang -I"$PWD" -O1 -Wall -Werror -fsanitize=address,undefined -ffunction-sections -Wl,--gc-sections \
    -Wl,--wrap=fopen,--wrap=opendir "${flags[@]}" "$scratch/$mode/native-sensors.c" -o "$scratch/$mode/test"
  (cd "$scratch/$mode"; ./test)
done
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -Wall -Werror -O2 -c power.c -o "$scratch/power.o"
sed 's|work/ni0361/run|work/ni037n/run|' regression361.sh >"$scratch/regress"
# Keep the original cwd for the tests.
sed 's|^cd "$(dirname "$0")"|cd "$HOME/Apps/LinuxPhone/work/ni037n/src/oriole-safe-a2/lab/interactive"|' "$scratch/regress" | bash
