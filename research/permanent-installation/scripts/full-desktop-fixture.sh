#!/bin/bash
# Runtime-only service inside the synthetic FULL ARM64 VM, never handset root.
set -euo pipefail
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
state=/var/lib/nura-persistent-fixture
uri=file:///usr/share/backgrounds/nura/nura-1.png
mkdir -p "$state"
lab(){ /usr/bin/setpriv --reuid=10000 --regid=10000 --init-groups /usr/bin/env HOME=/home/lab XDG_RUNTIME_DIR=/run/user/10000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus "$@"; }
[[ -e /run/nura/ready && -S /run/user/10000/bus ]]
[[ -r /usr/share/backgrounds/nura/nura-1.png ]]
if [[ ! -e "$state/initialized" ]];then
 ! apk info -e tree >/dev/null 2>&1
 lab /bin/sh -c 'mkdir -p "$HOME/Desktop"; printf "%s\n" "Nura full-root persistent document" > "$HOME/Desktop/persistent-proof.txt"'
 lab gsettings set org.gnome.desktop.background picture-uri "$uri"
 lab gsettings set org.gnome.desktop.background picture-uri-dark "$uri"
 apk --no-network add /run/nura-fixture-tree.apk
 apk info -e tree >/dev/null
 /usr/bin/tree --version
 [[ $(lab gsettings get org.gnome.desktop.background picture-uri) == "'$uri'" ]]
 printf '%s\n' 'initialized-with-current-ni036' > "$state/initialized.new"
 mv "$state/initialized.new" "$state/initialized"
 sync
 printf '%s\n' 'FULLPERSIST_BOOT1_READY file=PASS real-GSettings=PASS signed-apk=PASS current-root-systemd=PASS'
else
 [[ $(cat /home/lab/Desktop/persistent-proof.txt) == 'Nura full-root persistent document' ]]
 [[ $(lab gsettings get org.gnome.desktop.background picture-uri) == "'$uri'" ]]
 [[ $(lab gsettings get org.gnome.desktop.background picture-uri-dark) == "'$uri'" ]]
 apk info -e tree >/dev/null
 /usr/bin/tree --version
 printf '%s\n' 'FULLPERSIST_BOOT2_READY file=PASS persisted-GSettings=PASS persisted-apk=PASS current-root-systemd=PASS'
fi
# Give the host enough time to unlock with a VM-only credential and capture QMP.
# A real orderly shutdown, not QMP quit, is required for the next boot proof.
sleep 120
printf '%s\n' 'FULLPERSIST_ORDERLY_POWEROFF'
systemctl --no-block poweroff
