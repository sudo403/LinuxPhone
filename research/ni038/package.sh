#!/bin/bash
# Build the VM bundle only on the research workstation. Never import boot images.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
root=$HOME/Apps/LinuxPhone
[[ $PWD == "$root/work/ni038/src/research/ni038" ]]
[[ $(git branch --show-current) == codex/nura-interactive-03.8-thermal ]]
git diff --quiet HEAD -- .. ../../oriole-safe-a2/lab/interactive
base="$root/outputs/oriole-interactive-03.7-native"
kit="$root/outputs/oriole-interactive-03.8-thermal"
mkdir -p "$kit/tools"
[[ ! -L $kit && ! -e $kit/boot.img && ! -e $kit/nura-run ]]
(cd "$base"; sha256sum --strict --quiet -c SHA256SUMS)
cp --reflink=auto "$base"/{Image,nura.sqfs,kernel.config} "$kit/"
cp ./*.md index.html run-vm "$kit/"
cp ./*.py observe gles38.c template.html guest.sh "$kit/tools/"
git rev-parse HEAD >"$kit/REVISION"
cd "$kit"
find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum >SHA256SUMS
sha256sum --strict --quiet -c SHA256SUMS
sha256sum SHA256SUMS Image nura.sqfs index.html
