#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
cd "${NI_MESA:-$HOME/Apps/LinuxPhone/work/ni02/mesa}"
ulimit -c 0
python3 "$here/shim.py"
cc="$here/../gpu-cc.sh"
"$cc" -Qunused-arguments -Dmain=helper_entry -c "$here/../gpu.c" -o helper.o
"$cc" "$here/helper.c" helper.o -Wl,--wrap=eglInitialize -o helper
echo "0 0" > jobs.fixture
for test in absent wrong egl missing stale cancel cpu;do
    args=()
    opts=()
    if [[ $test != absent && $test != cpu && $test != cancel ]]; then
        gpu=9202
        if [[ $test == wrong ]];then gpu=7212;fi
        args=(-E LD_PRELOAD=/shim.so -E PAN_GPU_ID="$gpu")
        opts=(--ro-bind "$PWD/shim.so" /shim.so)
    fi
    if [[ $test == stale ]];then
        opts+=(--ro-bind "$PWD/jobs.fixture" /sys/class/drm/renderD128/device/nura_jobs)
    fi
    timeout 25s bwrap --unshare-all --uid 65534 --gid 65534 --die-with-parent \
        --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 \
        --ro-bind "$PWD/host/usr" /host --ro-bind "$PWD/runtime" /guest \
        --ro-bind "$PWD/helper" /test --dev /dev --proc /proc --tmpfs /tmp "${opts[@]}" \
        --clearenv --setenv LD_LIBRARY_PATH /host/lib /host/bin/qemu-aarch64 \
        -L /guest -E LD_LIBRARY_PATH=/usr/lib:/lib "${args[@]}" /test "$test"
done
