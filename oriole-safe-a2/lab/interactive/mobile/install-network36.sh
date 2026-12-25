#!/bin/bash
# Install source overlay into an EXPLICIT staging root, never the running host.
set -euo pipefail
base=$(cd "$(dirname "$0")" && pwd)
root=${1:?Usage: install-network36.sh /absolute/staging-root}
[[ $root = /* && $root != / && -d $root/etc && -d $root/usr ]] || {
 echo 'Expected an existing, separate absolute staging root' >&2; exit 2;
}
[[ $(realpath "$root") != / ]] || exit 2
install -Dm644 "$base/network36/network36.py" "$root/usr/local/lib/nura/network36.py"
install -Dm755 "$base/bin/nura-monitor" "$root/usr/local/bin/nura-monitor"
install -Dm755 "$base/../host03/overlay/usr/local/sbin/nura-usb" "$root/usr/local/sbin/nura-usb"
# No chroot, nmcli, radio, host sysctl/firewall, package download or service start.
