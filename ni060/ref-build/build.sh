#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../../..")
p=$(realpath "$w/../..")
b=$w/ref-build
R=$b/root
d=$p/work/build2
o=$p/outputs/oriole-interactive-06.0
u=$o/userspace/repo
a=$p/work/dependencies/oriole-packages
g=$p/work/dependencies/guest
exec 9<"$p"; flock -sn 9 || exit 1
mkdir -p "$b" "$o/reference"
cd "$b"
run(){
 bwrap --unshare-all --die-with-parent --clearenv --new-session --uid 0 --gid 0 --ro-bind "$d/host" /host --ro-bind "$b/keys" "$b/keys" --ro-bind "$b/repo" "$b/repo" --ro-bind "$u" "$u" --bind "$R" "$R" --dev /dev --proc /proc --tmpfs /tmp --setenv LC_ALL C /host/apk --root "$R" --keys-dir "$b/keys" --no-network --arch aarch64 --repositories-file /dev/null \
   -X "$b/repo/donor" -X "@private $u" -X "$b/repo/nura" -X "$b/repo/systemd" -X "$b/repo/main" -X "$b/repo/community" -X "$b/repo/testing" -X "@fresh $b/repo/fresh" "$@"
}
packages=(tuned-ppd '!power-profiles-daemon' libxml2-utils@fresh=2.15.4-r1 device-google-oriole=6-r74 linux-postmarketos-gs101=7.3.11-r339
 firmware-google-oriole-{audio,bt,haptics,sensors,video,wlan}@private oriole-{audio,system,gnss,modem,camera,phosh,sensors,fingerprint,plasma,fde}
 oriole-{audio,gnss,modem,camera,fingerprint}-android@private plasma-mobile-back-gesture
 libcamera=99990.8.0-r56 libcamera-ipa libcamera-gstreamer libcamera-v4l2 pipewire-spa-libcamera=99990.8.0-r56
 ffmpeg-{libavcodec,libavformat,libavutil,libswresample}=9.1-r107
 networkmanager=99991.58.0-r104 networkmanager-wifi=99991.58.0-r104 networkmanager-wwan=99991.58.0-r104 ffmpeg=9.1-r107 mesa=26.3.3-r100 gst-plugins-base=1.28.9-r100)
case "$1" in
 prepare)
 "$p/nura-clean" --check --need-gib 4 --destination "$b"
 test ! -e "$R"
 mkdir -p keys repo/donor/aarch64
 cp "$g"/etc/apk/keys/*.pub "$a"/keys/*.pub "$u/ni060.rsa.pub" keys/
 cp "$a"/aarch64/APKINDEX.tar.gz repo/donor/aarch64/
 for repo in nura systemd main community testing; do
   mkdir -p "repo/$repo/aarch64"
   cp "$d/repo/$repo/aarch64/APKINDEX.tar.gz" "repo/$repo/aarch64/"
 done
 echo "f980c3c36f143b1a42ffa989dabd372dac4c2a8ac6d0ab8cdba266b2dab8fb45  $g/usr/lib/apk/db/installed" | sha256sum -c -
 cp -a --reflink=always "$g" "$R"
 ;;
 plan) run add --simulate --no-scripts --no-chown --no-commit-hooks "${packages[@]}" 2>&1 | tee solve.log;;
 install) run add --no-scripts --no-chown --no-commit-hooks "${packages[@]}" "$b"/repo/donor/aarch64/*.apk 2>&1 | tee install.log;;
 check) run fix --no-scripts --no-commit-hooks --simulate;;
 *) exit 2;;
esac
