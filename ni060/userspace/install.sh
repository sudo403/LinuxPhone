#!/bin/bash
source "$(dirname "$0")/env.sh"
exec 9<"$p"; flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 2 --destination "$R"
d=$p/work/build2
cd "$b"
mkdir -p repo
for repo in main community testing systemd nura; do
 mkdir -p "repo/$repo/aarch64"
 cp "$d/repo/$repo/aarch64/APKINDEX.tar.gz" "repo/$repo/aarch64/"
done
install -m644 "$o/repo/ni060.rsa.pub" "$R/etc/apk/keys/"
run(){
 bwrap --unshare-all --die-with-parent --new-session --clearenv --uid 0 --gid 0 --ro-bind "$d/host" /host --ro-bind "$R/etc/apk/keys" /etc/apk/keys --ro-bind "$b/repo" /repo --ro-bind "$o/repo" /local --bind "$R" /target --dev /dev --proc /proc --tmpfs /tmp --setenv PATH /host --setenv LC_ALL C /host/apk --root /target --keys-dir /etc/apk/keys --no-network --arch aarch64 --repositories-file /dev/null -X /local -X /repo/nura -X /repo/systemd -X /repo/main -X /repo/community -X /repo/testing "$@"
}
packages=(firmware-google-oriole-{audio,bt,haptics,sensors,video,wlan} oriole-{audio,system,gnss,modem,camera,phosh,sensors,fingerprint} oriole-{audio,gnss,modem,camera,fingerprint}-android)
case "$1" in
 plan) run add --no-scripts --no-chown --simulate "${packages[@]}" | tee solve.log;;
 install) run add --no-scripts --no-chown "${packages[@]}";;
 verify)
  files=("$o"/repo/aarch64/*.apk)
  args=(); for f in "${files[@]}"; do args+=("/local/aarch64/${f##*/}"); done; run verify "${args[@]}" ;;
 *) exit 2;;
esac
