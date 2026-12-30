#!/bin/bash
# Obtain the additional signed index only if the working cache does not have it.
set -euo pipefail
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../../..")
p=$(realpath "$w/../..")
exec 9<"$p"; flock -sn 9 || exit 1
cd "$w/ref-build"
file=repo/fresh/aarch64/APKINDEX.tar.gz
mkdir -p "$(dirname "$file")"
if [[ ! -e $file ]]; then
 curl --proto '=https' -fsSL --connect-timeout 10 --max-time 90 --retry 2 https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/APKINDEX.tar.gz -o "$file.tmp"
 "$p/work/build2/host/apk" --keys-dir "$PWD/keys" verify "$file.tmp"
 mv "$file.tmp" "$file"
fi
sha256sum --check "$n/indices.sha256"
