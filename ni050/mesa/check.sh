#!/bin/bash
# Runtime inspection in QEMU userspace, only a read-only guest tree.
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
python3 -B "$here/check.py" "$root" "$W"
qemu() {
 bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/lib /lib \
    --symlink usr/lib /lib64 --ro-bind "$P/work/ni02/mesa/host/usr" /host \
    --ro-bind "$root" /guest "${extra_mounts[@]}" \
    --ro-bind "$PWD/model" /model --dev /dev --proc /proc --clearenv \
    --setenv LD_LIBRARY_PATH /host/lib /host/bin/qemu-aarch64 -L /guest \
    -E LD_LIBRARY_PATH=/opt/ni05-mesa/lib:/usr/lib:/lib "$@"
}
qemu /model
for exe in gnome-control-center phosh-mobile-settings nautilus loupe gnome-system-monitor; do
    qemu -E LD_PRELOAD=/opt/ni05-mesa/app.so:/opt/ni05-mesa/lib/libGLESv2.so.2 /guest/lib/ld-musl-aarch64.so.1 --list \
        "/guest/usr/bin/$exe" > "$W/abi-$exe.log" 2>&1 || { tail "$W/abi-$exe.log"; exit 1; }
    for library in app.so lib/libGLESv2.so.2 lib/libEGL.so.1 lib/libnura050-26.3.2.so; do
        grep -qF "/opt/ni05-mesa/$library" "$W/abi-$exe.log"
    done
    grep -qF '/usr/lib/libgallium-26.3.2.so' "$W/abi-$exe.log"
    echo "ABI: $exe"
done
qemu /guest/lib/ld-musl-aarch64.so.1 --list /guest/usr/lib/libGL.so.1 > "$W/abi-libGL.log" 2>&1
grep '/usr/lib/libgallium' "$W/abi-libGL.log"
qemu -E LIBGL_ALWAYS_SOFTWARE=1 /guest/opt/ni05-mesa/probe --cpu
qemu -E LD_PRELOAD=/opt/ni05-mesa/lib/libGLESv2.so.2:/usr/lib/libGL.so.1 -E LIBGL_ALWAYS_SOFTWARE=1 /guest/opt/ni05-mesa/probe --cpu
for check in '' '--gbm'; do
    code=0
    qemu /guest/opt/ni05-mesa/probe $check || code=$?
    test "$code" = 2
done
