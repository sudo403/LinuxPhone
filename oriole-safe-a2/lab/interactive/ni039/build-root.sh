#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
p=$HOME/Apps/LinuxPhone
w=$p/work/ni039
[[ $PWD == "$w/src/oriole-safe-a2/lab/interactive" ]]
old=$p/work/ni037n/final
echo "f9cb9d26655456a9b9dc09fe07daa919031e8360bcedd5762a33ca02173e3863  $old/native.sqfs" | sha256sum -c -
mkdir "$w/final"
cp -a --reflink=auto "$old"/{root,inventory} "$w/final/"
r=$w/final/root
python3 -B ni039/install.py "$r"
bash gpu-cc.sh -Wall -Wextra -Werror mobile/probe.c "$w/src/research/ni038/gles38.c" -o "$w/scene"
install -m755 "$w/scene" "$r/opt/ni03-gbm/nura-probe"
for file in nura-session nura-diagnostic;do bash -n "$r/usr/local/bin/$file";done
systemd-analyze --root="$r" --generators=no --man=no verify nura-desktop.target nura-probe.target ni039-filter.service ni039-collect.service
NI35_TREE="$w/final" bash desktop/pack.sh "$w/nura.sqfs"
echo "$(stat -c %s "$w/nura.sqfs") $(sha256sum "$w/nura.sqfs"|cut -d' ' -f1)" >root03.digest
cat root03.digest
