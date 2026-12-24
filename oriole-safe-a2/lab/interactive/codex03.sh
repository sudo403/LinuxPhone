#!/bin/bash
# Optional host-only check in a sandbox without network, accounts or user files.
set -eu
umask 077
P=$HOME/Apps/LinuxPhone
cd "$P/work/ni03"
archive=codex-0.180.0-linux-arm64.tgz
test -e "$archive" || curl -fsSL --max-time 180 "https://registry.npmjs.org/@openai/codex/-/$archive" -o "$archive"
test "$(openssl dgst -sha512 -binary "$archive" | openssl base64 -A)" = '8biBqj5XLrjfB1PKB5/WlZjKUGhQ8koRBVi5CIRwg97ZXlcd039vizJ3gOfr/3z/0sUaI+9Rx8GVEtS+fsQ5sA=='
tar -tzf "$archive" |head -14
mkdir -p optional
tar -xzf "$archive" --no-same-owner -C optional
bin=$(find optional -name codex -type f |head -1)
file "$bin"
timeout 75 bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin --ro-bind "$P/work/ni02/mesa/host/usr" /q --ro-bind "$PWD/desktop/root" /target --ro-bind "$PWD/optional" /opt --dev /dev --proc /proc --tmpfs /tmp --setenv PATH /usr/bin --setenv LD_LIBRARY_PATH /q/lib --tmpfs /home --setenv HOME /home --chdir /home /q/bin/qemu-aarch64 -U LD_LIBRARY_PATH -L /target "/opt/${bin#optional/}" --version
