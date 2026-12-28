#!/bin/bash
set -euo pipefail
root=$(realpath -e "$1")
here=$(dirname "$(realpath "$0")")
test "$root" != /
test "$(realpath "$root/usr/local/bin")" = "$root/usr/local/bin"
test -f "$root/opt/ni05-mesa/run"
for tool in gdbus wtype; do test -x "$root/usr/bin/$tool"; done
session=$root/usr/local/bin/nura-shell
test ! -L "$session"
test "$(grep -c '^        echo NURA_PHOSH_UP$' "$session")" -eq 1
tmp=$(mktemp -d)
trap 'find "$tmp" -depth -delete' EXIT
cp /usr/include/wayland-{client,client-core,client-protocol,util,version}.h "$tmp/"
sed 's/ -lEGL -lGLESv2 -lgbm -ldrm -lm//' "$here/../../oriole-safe-a2/lab/interactive/gpu-cc.sh" >"$tmp/link"
bash "$tmp/link" -Wall -Werror -I"$tmp" "$here/edge.c" "$root/usr/lib/libwayland-client.so.0" -o "$tmp/edge"
readelf -d "$tmp/edge" |grep -F 'Shared library: [libwayland-client.so.0]'
install -m755 "$tmp/edge" "$root/usr/local/bin/nura-edge"
install -m755 "$here/nura-navigate" "$root/usr/local/bin/"
install -Dm644 "$here/nura-edge.service" "$root/usr/lib/systemd/user/nura-edge.service"
if ! grep -q 'start nura-edge.service' "$session"; then
    sed -i '/^        echo NURA_PHOSH_UP$/a\        systemctl --user --no-block start nura-edge.service || :' "$session"
fi
bash -n "$session"
