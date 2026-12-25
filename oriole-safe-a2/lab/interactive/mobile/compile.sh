#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
x=$HOME/Apps/LinuxPhone/work/ni0341
mkdir -p "$x/inc"
cp /usr/include/wayland-{server-core,util,version}.h "$x/inc/"
bash mobile/install33.sh
sed 's/-fPIE -pie/-fPIC -shared/;s/ -lEGL -lGLESv2 -lgbm -ldrm -lm/ -ldl/' gpu-cc.sh >"$x/link"
bash "$x/link" -I"$x/inc" mobile/trace.c -o "$x/root/usr/lib/nura-trace.so"
