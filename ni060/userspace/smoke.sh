#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
exec 9<"$p";flock -sn 9 || exit 1
cd "$R"
Q=$p/work/dependencies/mesa/host
run() {
  timeout 15 bwrap --unshare-all --new-session --die-with-parent --clearenv \
    --ro-bind "$R" / --tmpfs /tmp --tmpfs /run --dev /dev --proc /proc \
    --ro-bind "$Q" /tmp/host --ro-bind /usr/lib /tmp/lib \
    --setenv PATH /usr/bin:/bin --setenv HOME /tmp --setenv GSETTINGS_BACKEND memory \
    /tmp/lib/ld-linux-x86-64.so.2 --library-path /tmp/host/usr/lib:/tmp/lib /tmp/host/usr/bin/qemu-aarch64 "$@"
}
for command in "unl0kr --version" "phoc --version" "greetd --help" "nmcli --version" "ffmpeg -version" "cam --help" "pipewire --version" "wireplumber --version" "bluetoothctl --version" "gsettings get org.gnome.desktop.screensaver lock-enabled";do
    echo "$command"
    run /usr/bin/${command} |sed -n '1,2p'
done
run /usr/bin/python3 -IB -c 'import dbus, gi, evdev, cairo; print("python imports PASS")'
systemd-analyze --root="$R" verify --man=no --generators=no nura-first-login.service greetd.service NetworkManager.service oriole-wifi-recovery.service oriole-audio.service oriole-sensors.service oriole-sensors-prepare.service oriole-speaker-tuning.service tuned.service tuned-ppd.service gnss-oriole.service bluetooth.service
