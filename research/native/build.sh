#!/bin/bash
# Only inputs from the local, pinned desktop workspace.
set -euo pipefail
p=$HOME/Apps/LinuxPhone
x=$p/work/ni037n
dir=$x/src/research/native
mkdir "$x/final"
cp -a --reflink=auto "$p/work/ni036"/{root,inventory} "$x/final/"
python3 -B "$dir/integrate.py"
r=$x/final/root
bash -n "$r/usr/local/bin/nura-shell"
bash -n "$r/usr/local/bin/nura-session"
systemd-analyze --root="$r" --generators=no --man=no verify nura-desktop.target power-profiles-daemon.service NetworkManager.service upower.service
cd "$x/src/oriole-safe-a2/lab/interactive"
NI35_TREE="$x/final" bash desktop/pack.sh "$x/final/native.sqfs"
sha256sum "$x/final/native.sqfs"
