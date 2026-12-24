#!/bin/bash
set -eu
cd "$(dirname "$0")"
source ./env.sh
cd "$R"
Q="$P/work/ni02/mesa/host/usr"
q() { LD_LIBRARY_PATH="$Q/lib" "$Q/bin/qemu-aarch64" -U LD_LIBRARY_PATH -L "$R" "$@"; }
for f in usr/bin/{phoc,squeekboard,kgx,nautilus,gnome-calculator,gnome-text-editor,loupe,gnome-system-monitor,phosh-mobile-settings,python3,fastfetch,htop,sshd,sudo} usr/libexec/phosh usr/lib/systemd/systemd usr/lib/firefox/libxul.so; do
 test -e "$f"
 q "$R/lib/ld-musl-aarch64.so.1" --list "$R/$f" >"$W/dynamic.log" 2>&1 || { tail -20 "$W/dynamic.log"; exit 1; }
 if grep -E 'Error|not found' "$W/dynamic.log"; then exit 1; fi
 echo "ABI passed $f"
done
if test -f opt/ni03-gbm/libEGL.so.1; then
 LD_LIBRARY_PATH="$Q/lib" "$Q/bin/qemu-aarch64" -E LD_LIBRARY_PATH=/opt/ni03-gbm -L "$R" "$R/lib/ld-musl-aarch64.so.1" --list "$R/usr/bin/phoc" > "$W/gpu-dynamic.log" 2>&1
 if grep -E 'Error|not found' "$W/gpu-dynamic.log"; then exit 1; fi
 for name in libgbm libEGL libGLESv2 libgallium; do grep -q "/opt/ni03-gbm/$name" "$W/gpu-dynamic.log"; done
 echo 'ABI passed /opt/ni03-gbm + Phoc'
fi
q usr/bin/fastfetch --version
q usr/bin/htop --version
q usr/bin/python3 --version
q usr/bin/bash --version
for p in usr/local/bin/nura-{session,shell,watch,pin}; do bash -n "$p"; done
test ! -d usr/lib/modules/7.3.10-gs101-a2-development
test ! -s etc/machine-id
test -z "$(find etc/ssh -name 'ssh_host_*key*' -print)"
test -z "$(awk -F: '$2 !~ /^[!*]+$/ {print $1}' etc/shadow)"
for srv in systemd-coredumpd.service power-profiles-daemon.service avahi-daemon.service fwupd.service sshd.service; do test "$(readlink "etc/systemd/system/$srv")" = /dev/null; done
gresource extract usr/lib/libgmobile.so.0 /mobi/phosh/gmobile/devices/display-panels/google,gs101-oriole.json | grep -q '"x-res":1080,"y-res":2400'
python3 - <<'PY'
from pathlib import Path
s=Path('usr/bin/squeekboard').read_bytes().split(b'terminal/us#',1)[1][:4800]
assert all(x in s for x in (b'Tab',b'Ctrl',b'Alt',b'Esc',b'Return',b'BackSpace',b'Home',b'End',b'PageUp',b'PageDown',b'~',b'=',b'+',b'|',b'/',b'\\',b'_',b'"',b"'",'↑ ↓ ← →'.encode()))
PY
