#!/bin/bash
# Only synthetic applications, isolated display and private buses.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
base=$(realpath "$here/../../../../..")
umask 077
timeout 220 bwrap --unshare-all --new-session --die-with-parent --clearenv \
 --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
 --ro-bind /etc/fonts /etc/fonts --tmpfs /tmp --dev /dev --proc /proc --tmpfs /run \
 --ro-bind "$base/work/ni037n/root" /guest --ro-bind "$base/work/ni02/mesa/host/usr" /host \
 --ro-bind "$here" /fixture --setenv PATH /usr/bin:/bin --setenv HOME /tmp/home \
 --setenv XDG_RUNTIME_DIR /tmp/run --setenv XDG_CURRENT_DESKTOP GNOME \
 --setenv LC_ALL C.UTF-8 --setenv DISPLAY :99 --setenv GDK_BACKEND x11 \
 --setenv GSK_RENDERER cairo --setenv GSETTINGS_BACKEND memory --setenv GTK_A11Y atspi \
 --setenv LIBGL_ALWAYS_SOFTWARE 1 --chdir /tmp /bin/bash -eu -c '
mkdir -m700 /tmp/home /tmp/run /tmp/firefox
echo "root:x:0:0:root:/tmp:/bin/bash" >/etc/passwd
echo "test:x:$(id -u):$(id -g):test:/tmp/home:/bin/bash" >>/etc/passwd
echo "test:x:$(id -g):" >/etc/group
dbus-uuidgen >/etc/machine-id
Xvfb :99 -screen 0 480x900x24 -nolisten tcp >/tmp/display.log 2>&1 &
for i in {1..30};do [[ ! -S /tmp/.X11-unix/X99 ]] || break; sleep .1;done
test -S /tmp/.X11-unix/X99
dbus-run-session -- /bin/bash /fixture/apps.sh | grep "^{"
'
