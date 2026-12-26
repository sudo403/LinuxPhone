#!/bin/bash
set -euo pipefail
umask 077
p=$HOME/Apps/LinuxPhone
x=$p/work/ni037n
v=$p/outputs/oriole-interactive-03.7-native
cd "$x/src/research/native"
test ! -e "$v"
test "$(git branch --show-current)" = codex/nura-interactive-03.7-native
test -z "$(git status --porcelain)"
python3 -B verify.py
tmp=$(mktemp -d "$x/kit.XXXXXXXX")
python3 -B report37.py "$tmp/out"
cmp PERFORMANCE_COMPARISON.md "$tmp/out/PERFORMANCE_COMPARISON.md"
cp ./*.md run-vm "$tmp/out/"
git rev-parse HEAD >"$tmp/out/REVISION"
cp --reflink=auto "$x/kernel/arch/arm64/boot/Image" "$tmp/out/Image"
cp "$x/kernel/.config" "$tmp/out/kernel.config"
cp --reflink=auto "$x/final/native.sqfs" "$tmp/out/nura.sqfs"
cd "$tmp/out"
sha256sum -- * > SHA256SUMS
sha256sum --quiet -c SHA256SUMS
sha256sum SHA256SUMS
mv -T --no-clobber "$tmp/out" "$v"
test ! -d "$tmp/out"
