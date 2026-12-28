#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
P=${P:-$HOME/Apps/LinuxPhone}
W=${W:-$P/work/ni050/mesa/gles1}
root=$(realpath "$1")
cd "$W"
extra_mounts=(--tmpfs /guest/opt --ro-bind "$W/overlay" /guest/opt/ni05-mesa)
if [[ -d $root/opt/ni05-mesa ]]; then
    (cd "$root/opt/ni05-mesa"; sha256sum --strict --quiet -c "$W/overlay.sha256")
    extra_mounts=()
fi
cc -O2 -Wall -Werror -DHOST "$here/wayland-shm.c" -lwayland-server -o shm-host
bash "$here/../../oriole-safe-a2/lab/interactive/gpu-cc.sh" -Wall -Werror "$here/wayland-shm.c" -o shm-client
bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/bin /bin \
    --symlink usr/lib /lib64 --ro-bind "$P/work/ni02/mesa/host/usr" /host \
    --ro-bind "$root" /guest "${extra_mounts[@]}" \
    --ro-bind "$W/shm-host" /server --ro-bind "$W/shm-client" /check --dev /dev --proc /proc \
    --tmpfs /tmp --clearenv --setenv PATH /usr/bin:/bin --setenv XDG_RUNTIME_DIR /tmp \
    --setenv WAYLAND_DISPLAY shm-0 /bin/bash -eu -c '
/server &
pid=$!
trap "kill $pid" EXIT
for _ in {1..25}; do [[ ! -S /tmp/shm-0 ]] || break; sleep .05; done
for extra in "" /opt/ni05-mesa/lib:; do
    echo "Mesa ${extra:-system}"
    LD_LIBRARY_PATH=/host/lib /host/bin/qemu-aarch64 -L /guest \
        -E LD_LIBRARY_PATH="${extra}/usr/lib:/lib" -E LIBGL_ALWAYS_SOFTWARE=1 /check --require-rgba8
done
rc=0
LD_LIBRARY_PATH=/host/lib /host/bin/qemu-aarch64 -L /guest \
    -E LD_LIBRARY_PATH=/opt/ni05-mesa/lib:/usr/lib:/lib -E LIBGL_ALWAYS_SOFTWARE=1 \
    /guest/opt/ni05-mesa/probe || rc=$?
test "$rc" -eq 3'
