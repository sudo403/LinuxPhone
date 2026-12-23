#!/bin/bash
set -euo pipefail
D=${ORIOLE_VM_DIR:?}
data="$D/root.ext4"
test -f "$data" && test ! -L "$data" && test -d "$O" && test ! -e "$O/nura-phosh-usb.img.zst"
test "$(stat -c%s "$data")" = 2684354560
test ! -e "$D/tree"
touch "$D/tree"
veritysetup format --no-superblock --data-block-size=4096 --hash-block-size=4096 --hash=sha256 "$data" "$D/tree" | tee verity.log
salt=$(awk '/^Salt:/ {print $2}' verity.log)
hash=$(awk '/^Root hash:/ {print $3}' verity.log)
opts=(--no-superblock --hash=sha256 --salt="$salt" --data-block-size=4096 --hash-block-size=4096)
veritysetup verify "${opts[@]}" "$data" "$D/tree" "$hash"
sha256sum "$data" "$D/tree" | sed 's|  .*/|  |' > raw.sha256
cat "$D/tree" >>"$data"
veritysetup verify "${opts[@]}" --data-blocks=655360 --hash-offset=2684354560 "$data" "$data" "$hash"
stat -c%s "$data" >raw.bytes
sha256sum "$data" | sed 's|  .*|  nura-phosh-usb.img|' >>raw.sha256
zstd -T4 -5 "$data" -o "$O/nura-phosh-usb.img.zst"
test "$(zstd -dc "$O/nura-phosh-usb.img.zst" | sha256sum | cut -c1-64)" = "$(tail -1 raw.sha256 | cut -c1-64)"
echo SEALED_OK
