#!/bin/bash
# Install pinned signed aarch64 APKs into the new temporary root only.
set -euo pipefail
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../..")
p=$(realpath "$w/../..")
t=$(cat "$w/tree")
d=$p/work/build2
[[ $t == /dev/shm/ni052-user.???????? && -d $t/root/etc/apk ]]
mkdir -p "$w/repo"
for repo in main community testing systemd nura; do
 mkdir -p "$w/repo/$repo/aarch64"
 cp "$d/repo/$repo/aarch64/APKINDEX.tar.gz" "$w/repo/$repo/aarch64/"
done
run() {
 bwrap --unshare-all --die-with-parent --new-session --clearenv --uid 0 --gid 0 --ro-bind "$d/host" /host --ro-bind "$t/root/etc/apk/keys" /etc/apk/keys --ro-bind "$w/repo" /repo --bind "$t/root" /target --dev /dev --proc /proc --tmpfs /tmp --setenv PATH /host --setenv LC_ALL C /host/apk --root /target --keys-dir /etc/apk/keys --no-network --no-scripts --no-chown --arch aarch64 --repositories-file /dev/null -X /repo/nura -X /repo/systemd -X /repo/main -X /repo/community -X /repo/testing "$@"
}
packages=(pipewire-pulse pipewire-pulse-systemd pipewire-tools pipewire-spa-bluez pipewire-alsa wireplumber-logind)
if [[ $1 == plan ]]; then
 run add --simulate "${packages[@]}" "${@:2}"
else
 [[ $1 == install ]]
 run add "${packages[@]}" "${@:2}"
fi
