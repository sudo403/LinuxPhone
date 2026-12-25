#!/bin/sh
# Offline overlay installer; the caller supplies its own disposable root clone.
set -eu
[ $# = 1 ] || { echo 'usage: install-packages-overlay.sh ROOT-CLONE' >&2;exit 2; }
root=$(realpath "$1")
case "$root" in /|/dev|/dev/*|*/ni0351/root) echo 'refuse live/reference root' >&2;exit 2;; esac
[ -f "$root/etc/os-release" ] && grep -qx 'ID="nura"' "$root/etc/os-release"
install -Dm755 "$(dirname "$0")/nura-packages" "$root/usr/local/sbin/nura-packages"
