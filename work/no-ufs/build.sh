#!/bin/bash
set -eu
umask 077
cd "$F"
exec python3 -u -m safe.build_kernel "$W/diagnostic/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64" "$K" > "$W/build.log" 2>&1
