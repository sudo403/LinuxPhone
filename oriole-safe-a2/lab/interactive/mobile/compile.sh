#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
x=$HOME/Apps/LinuxPhone/work/ni033
mkdir -p "$x/inc"
cp /usr/include/wayland-{server-core,util,version}.h "$x/inc/"
bash gpu-cc.sh mobile/probe.c -o "$x/root/opt/ni03-gbm/nura-probe"
sed 's/-fPIE -pie/-fPIC -shared/;s/ -lEGL -lGLESv2 -lgbm -ldrm -lm/ -ldl/' gpu-cc.sh >"$x/link"
bash "$x/link" -I"$x/inc" mobile/trace.c -o "$x/root/usr/lib/nura-trace.so"
