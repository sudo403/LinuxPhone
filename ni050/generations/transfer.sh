#!/bin/bash
set -euo pipefail
tmp=${1:?fresh virtual test directory}
exec bwrap --unshare-all --new-session --die-with-parent --clearenv \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
  --dev /dev --proc /proc --tmpfs /run --tmpfs /tmp --ro-bind "$tmp/source" /source \
  --ro-bind "$tmp/definitions" /defs --bind "$tmp/installed" /installed --setenv PATH /usr/bin \
  /usr/lib/systemd/systemd-sysupdate --definitions=/defs --no-pager update 2
