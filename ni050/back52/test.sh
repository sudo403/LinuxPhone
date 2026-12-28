#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
temp=$(mktemp -d)
trap 'unlink "$temp/test" 2>/dev/null || true; rmdir "$temp"' EXIT
gcc -O2 -Wall -Werror -Wno-deprecated-declarations $(pkg-config --cflags libadwaita-1 x11) \
  "$here/fixture.c" -o "$temp/test" $(pkg-config --libs libadwaita-1 x11)
timeout 100 bwrap --unshare-all --new-session --die-with-parent --clearenv \
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
 --ro-bind /etc/fonts /etc/fonts --tmpfs /tmp --dev /dev --proc /proc --tmpfs /run \
 --ro-bind "$temp/test" /test --ro-bind "$here" /fixture --setenv PATH /usr/bin:/bin \
 --setenv HOME /tmp/home --setenv XDG_RUNTIME_DIR /tmp/run --setenv LC_ALL C.UTF-8 \
 --setenv DISPLAY :99 --setenv GDK_BACKEND x11 --setenv GSK_RENDERER cairo \
 --setenv GSETTINGS_BACKEND memory --setenv GTK_A11Y none --chdir /tmp /bin/bash -eu -c '
mkdir -m700 /tmp/home /tmp/run
echo "test:x:$(id -u):$(id -g):test:/tmp/home:/bin/bash" >/etc/passwd
echo "test:x:$(id -g):" >/etc/group
dbus-uuidgen >/etc/machine-id
Xvfb :99 -screen 0 480x900x24 -nolisten tcp >/tmp/display.log 2>&1 &
for i in {1..50}; do [[ ! -S /tmp/.X11-unix/X99 ]] || break; sleep .1; done
test -S /tmp/.X11-unix/X99
dbus-run-session -- /test
exec dbus-run-session -- python3 -IB /fixture/bus-test.py
'
