#!/bin/bash
# ARM64 GTK running against a disposable headless compositor, no real seat or DRM.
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
bash "$here/../../oriole-safe-a2/lab/interactive/gpu-cc.sh" -Wall -Werror "$here/wayland-gtk.c" -o gtk-client
timeout 80 bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/bin /bin \
    --symlink usr/lib /lib64 --ro-bind "$P/work/ni02/mesa/host/usr" /host \
    --ro-bind /etc/fonts /etc/fonts \
    --ro-bind "$root" /guest "${extra_mounts[@]}" \
    --ro-bind "$W/gtk-client" /check --dev /dev --proc /proc --tmpfs /tmp \
    --clearenv --setenv HOME /tmp --setenv PATH /usr/bin:/bin --setenv XDG_RUNTIME_DIR /tmp/runtime \
    --setenv LIBGL_ALWAYS_SOFTWARE 1 --setenv GSETTINGS_BACKEND memory --setenv GTK_A11Y none \
    /bin/bash -eu -c '
mkdir -m700 /tmp/runtime
echo "root:x:0:0:root:/tmp:/bin/bash" >/etc/passwd
echo "test:x:$(id -u):$(id -g):test:/tmp:/bin/bash" >>/etc/passwd
echo "test:x:$(id -g):" >/etc/group
dbus-uuidgen > /etc/machine-id
exec dbus-run-session -- /bin/bash -eu -c "$1"
' bash '
mutter --headless --wayland --no-x11 --virtual-monitor 480x900 --wayland-display gtk-0 >/tmp/compositor.log 2>&1 &
pid=$!
trap "kill $pid 2>/dev/null || true" EXIT
for i in {1..100}; do [[ ! -S /tmp/runtime/gtk-0 ]] || break; sleep .1; done
if [[ ! -S /tmp/runtime/gtk-0 ]]; then tail -15 /tmp/compositor.log; exit 1; fi
export WAYLAND_DISPLAY=gtk-0 GDK_BACKEND=wayland GDK_DISABLE=vulkan,gl-api GSK_RENDERER=gl
LD_LIBRARY_PATH=/host/lib /host/bin/qemu-aarch64 -L /guest \
    -E LD_LIBRARY_PATH=/opt/ni05-mesa/lib:/usr/lib:/lib -E LD_PRELOAD=/opt/ni05-mesa/lib/libGLESv2.so.2 /check'
