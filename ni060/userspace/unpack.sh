#!/bin/bash
source "$(dirname "$0")/env.sh"
echo "1c0b764dbff12acf43c5c3a239f09bcb81ad053d185026a9a3ab2c2d128aa9f4  $old" | sha256sum -c
exec 9<"$p"
flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 6 --destination "$R"
test ! -e "$R"
sq unsquashfs -lln "$old" > "$W/inventory"
(umask 000; sq unsquashfs -no-progress -processors 2 -d "$R" "$old")
