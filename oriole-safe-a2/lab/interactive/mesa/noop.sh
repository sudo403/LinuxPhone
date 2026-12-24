#!/bin/bash
# Offline only. None of these test binaries may be staged into runtime.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "${NI_MESA:-$HOME/Apps/LinuxPhone/work/ni02/mesa}"
ulimit -c 0
python3 "$here/shim.py"
"$here/../gpu-cc.sh" "$here/shimtest.c" -o shimtest
timeout 20s bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/lib /lib \
    --symlink usr/lib /lib64 --ro-bind "$PWD/host/usr" /host \
    --ro-bind "$PWD/runtime" /guest --ro-bind "$PWD/shimtest" /test --ro-bind "$PWD/shim.so" /shim.so \
    --dev /dev --proc /proc --tmpfs /tmp --clearenv --setenv LD_LIBRARY_PATH /host/lib \
    /host/bin/qemu-aarch64 -L /guest -E LD_LIBRARY_PATH=/usr/lib:/lib \
    -E LD_PRELOAD=/shim.so -E PAN_GPU_ID=9202 /test
