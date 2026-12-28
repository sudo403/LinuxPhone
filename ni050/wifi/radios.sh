#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
lib=$(realpath "$here/../../../../../work/ni0441/linux/scripts/dtc/libfdt")
tmp=$(mktemp -d)
trap 'unlink "$tmp/radios" 2>/dev/null || true; rmdir "$tmp"' EXIT
gcc -O2 -Wall -Werror -I"$lib" "$here/radios.c" "$lib"/{fdt,fdt_ro,fdt_rw,fdt_wip}.c -o "$tmp/radios"
"$tmp/radios" "$1" "$2"
