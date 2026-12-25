#!/bin/bash
set -euo pipefail
root=${1:?absolute staging root}; [[ $root = /* && $root != / && -d $root/etc && -d $root/usr ]] || exit 2
root=$(realpath "$root")
case "$root" in /|/dev|/dev/*|*/ni0351/root) exit 2;; esac
base=$(cd "$(dirname "$0")" && pwd)
install -Dm644 "$base/browser-tests.html" "$root/usr/share/nura/browser-tests.html"
install -Dm644 "$base/home.html" "$root/usr/share/nura/index.html"
# Existing Firefox sandbox/TLS/graphics settings remain untouched.
