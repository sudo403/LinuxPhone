#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "${NI_MESA:-$HOME/Apps/LinuxPhone/work/ni02/mesa}"
"$here/../gpu-cc.sh" -std=c11 -Wall -Werror "$here/smoke.c" -o smoke
"$here/../gpu-cc.sh" -Imesa-26.3.2/src -Imesa-26.3.2/include "$here/model.c" \
    arm/src/panfrost/model/libpanfrost_model_lib.a.p/pan_model.c.o -o model
for app in smoke model; do
    # No host render nodes. Keep the guest's search path inside the staged root.
    bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/lib /lib \
        --symlink usr/lib /lib64 --ro-bind "$PWD/host/usr" /host \
        --ro-bind "$PWD/runtime" /guest --ro-bind "$PWD/$app" /test --dev /dev --proc /proc \
        --clearenv --setenv LD_LIBRARY_PATH /host/lib /host/bin/qemu-aarch64 \
        -L /guest -E LD_LIBRARY_PATH=/usr/lib:/lib /test
done
(cd runtime && sha256sum --check "$here/mesa-runtime.sha256")
