#!/bin/bash
source "$(dirname "$0")/env.sh"
exec 9<"$p"; flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 2 --destination "$R"
cd "$b"
mkdir -p keys
cp "$R"/etc/apk/keys/*.pub "$p"/work/dependencies/oriole-packages/keys/*.pub keys/
cp "$o/repo/ni060.rsa.pub" keys/
run(){
 bwrap --unshare-all --die-with-parent --new-session --clearenv --uid 0 --gid 0 \
 --ro-bind "$p/work/build2/host" /host --ro-bind "$b/keys" /etc/apk/keys \
 --ro-bind "$b/repo" /repo --ro-bind "$o/repo" /local --ro-bind "$b/forks" /forks --bind "$R" /target \
 --dev /dev --proc /proc --tmpfs /tmp --setenv PATH /host --setenv LC_ALL C \
 /host/apk --root /target --keys-dir /etc/apk/keys --no-network --arch aarch64 --repositories-file /dev/null \
 -X /local -X /repo/nura -X /repo/systemd -X /repo/main -X /repo/community -X /repo/testing "$@"
}
args=()
for file in "$b"/forks/*.apk;do args+=("/forks/${file##*/}");done
for file in "$o"/repo/aarch64/*.apk;do args+=("/local/aarch64/${file##*/}");done
case "$1" in
 plan) run add --no-scripts --no-chown --simulate tuned-ppd '!power-profiles-daemon' "${args[@]}" |tee complete.plan;;
 install)
    run add --no-scripts --no-chown tuned-ppd '!power-profiles-daemon' "${args[@]}"
    run fix --no-scripts --simulate;;
repair) run fix --no-scripts --reinstall tuned; run fix --no-scripts --simulate;;
 check) run fix --no-scripts --simulate;;
esac
