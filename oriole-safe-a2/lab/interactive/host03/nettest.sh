#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
export SCRATCH="$HOME/Apps/LinuxPhone/work/ni03/host"
mkdir -p "$SCRATCH"
NETNS_PREV=$(readlink /proc/self/ns/net)
export NETNS_PREV
exec unshare --map-current-user --keep-caps --net python3 -B -m lab.interactive.host03.nettest
