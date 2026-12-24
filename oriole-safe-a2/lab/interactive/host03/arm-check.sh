#!/bin/bash
# No system bus, no NIC. Validate the ARM binaries and phone profile under qemu-user.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
P=$HOME/Apps/LinuxPhone
W=$P/work/ni03
Q=$P/work/ni02/mesa/host/usr
R=$W/desktop/root
tmp=$(mktemp -d "$W/host/arm.XXXXXXXX")
trap 'rm -f -- "$tmp/server" "$tmp/server.pub" "$tmp/sshd.conf"; rmdir "$tmp"' EXIT
run() { LD_LIBRARY_PATH="$Q/lib" "$Q/bin/qemu-aarch64" -L "$R" "$R/usr/bin/$1" "${@:2}"; }
run ssh-keygen -q -t ed25519 -N '' -C '' -f "$tmp/server"
sed "s:/run/nura-ssh:$tmp:" overlay/etc/nura-sshd.conf > "$tmp/sshd.conf"
run sshd -t -f "$tmp/sshd.conf"
profile=$(run nmcli --offline con add type ethernet con-name nura03 ifname usb0 \
    802-3-ethernet.mac-address 02:77:03:00:00:02 802-3-ethernet.cloned-mac-address preserve \
    ipv4.method manual ipv4.addresses 10.77.0.2/29 ipv4.gateway 10.77.0.1 \
    ipv4.dns 10.77.0.1 ipv6.method disabled connection.autoconnect yes)
grep -Fx 'address1=10.77.0.2/29' <<< "$profile"
grep -Fx 'gateway=10.77.0.1' <<< "$profile"
grep -Fx 'dns=10.77.0.1;' <<< "$profile"
echo 'PASS arm64 sshd -t, keygen, nmcli --offline'
