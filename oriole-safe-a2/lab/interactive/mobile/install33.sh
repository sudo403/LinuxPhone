#!/bin/bash
# Reuse the verified NI-03.3 tree. No Mesa rebuild or changes to desktop apps.
set -euo pipefail
cd "$(dirname "$0")/.."
source desktop/env.sh
test -d "$R/opt/ni03-gbm"
mkdir -p "$W/symbols" "$R/opt/ni03-gbm/gbm"
m=$P/work/ni02/mesa
install -m755 "$m/install/usr/lib/gbm/dri_gbm.so" "$R/opt/ni03-gbm/gbm/"
sed 's/--build-id=none,-s/--build-id=sha1 -g -fdebug-prefix-map=\$PWD=./' gpu-cc.sh >"$W/debug-cc"
bash "$W/debug-cc" -Wall -Wextra -Werror mobile/probe.c -o "$W/symbols/nura-probe"
LD_LIBRARY_PATH="$m/host/usr/lib" "$m/host/usr/bin/llvm-strip" -o "$R/opt/ni03-gbm/nura-probe" "$W/symbols/nura-probe"
chmod 755 "$R/opt/ni03-gbm/nura-probe"
cp "$m/arm/src/gbm/backends/dri/dri_gbm.so" "$m/arm/src/gallium/targets/dri/libgallium-26.3.2.so" "$W/symbols/"
install -m755 mobile/bin/{nura-motion,nura-end} "$R/usr/local/bin/"
install -m644 mobile/apps/org.nura.Motion.desktop "$R/usr/share/applications/"
sed -i '/^unset LD_LIBRARY_PATH/s/$/ GBM_BACKENDS_PATH/;s/ GBM_BACKENDS_PATH GBM_BACKENDS_PATH/ GBM_BACKENDS_PATH/' "$R/usr/local/bin/nura-shell"
sed -i '/^ExecStopPost=.*nura-end/d; /^ExecStopPost=+.*rm/i ExecStopPost=/usr/local/bin/nura-end' "$R/etc/systemd/system/nura-desktop.service"

install -m755 mobile/bin/nura-session "$R/usr/local/bin/"
for lib in libEGL.so.1 libGLESv2.so.2 libgbm.so.1 libgallium-26.3.2.so;do
 cmp "$R/opt/ni03-gbm/$lib" "$P/work/ni033/root/opt/ni03-gbm/$lib"
done
