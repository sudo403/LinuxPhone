#!/bin/bash
# Reuse the verified NI-03.2 tree. No Mesa rebuild or changes to desktop apps.
set -euo pipefail
cd "$(dirname "$0")/.."
source desktop/env.sh
test -d "$R/opt/ni03-gbm"
bash gpu-cc.sh -Wall -Wextra -Werror mobile/probe.c -o "$R/opt/ni03-gbm/nura-probe"
install -m755 mobile/bin/nura-session "$R/usr/local/bin/"
for lib in libEGL.so.1 libGLESv2.so.2 libgbm.so.1 libgallium-26.3.2.so;do
 cmp "$R/opt/ni03-gbm/$lib" "$P/work/ni032/root/opt/ni03-gbm/$lib"
done
