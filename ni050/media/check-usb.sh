#!/bin/bash
# Offline test with the actual target aplay, no access to sound hardware.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
P=$(realpath "$here/../../../../..")
source "$here/../../oriole-safe-a2/lab/interactive/desktop/env.sh"
x=$(mktemp -d)
root=$x/root
q=$P/work/ni02/mesa/host/usr/bin/qemu-aarch64
sq unsquashfs -processors 1 -no-progress -d "$root" "$P/work/ni051/nura.sqfs" \
   usr/bin/aplay usr/lib/libasound.so.2 usr/lib/libasound.so.2.0.0 \
   usr/lib/ld-musl-aarch64.so.1 usr/lib/libc.musl-aarch64.so.1 usr/share/alsa/alsa.conf
ln -s usr/lib "$root/lib"
cat > "$x/aplay" <<'WRAPPER'
#!/bin/sh
export LD_LIBRARY_PATH=$(dirname "$q")/../lib
exec "$q" -L "$root" -U LD_LIBRARY_PATH -E ALSA_CONFIG_PATH="$root/usr/share/alsa/alsa.conf" "$root/usr/bin/aplay" "$@"
WRAPPER
chmod +x "$x/aplay"
export root q
PATH="$x:$PATH" sh "$here/usb-audio.sh"
if PATH="$x:$PATH" sh "$here/usb-audio.sh" --usb 999; then exit 1; fi
echo 'PASS ARM64 aplay ALSA null and missing external card'
