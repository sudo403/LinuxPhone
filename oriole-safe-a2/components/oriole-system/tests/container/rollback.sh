#!/bin/sh
# Upgrade and rollback with the real apk, in a throwaway container: tests/container/rollback.sh [docker|podman]
# A small repository plays postmarketOS edge: it only ever holds the newest version of a package.
if [ "$1" != inside ]; then
	here=$(cd "$(dirname "$0")/../.." && pwd)
	exec "${1:-docker}" run --rm -v "$here:/src:ro" "${IMAGE:-alpine:3.24}" sh /src/tests/container/rollback.sh inside
fi
set -u
fails=0
ok() { if eval "$2"; then echo "ok      $1"; else echo "FAILED  $1"; fails=$((fails + 1)); fi; }
ver() { apk info -v 2>/dev/null | sed -n "s/^$1-\([0-9].*\)/\1/p"; }
apk add -q python3 openssl >/dev/null 2>&1 || { echo "no network for python3"; exit 2; }
mkdir -p /k /repo && cd /k && openssl genrsa -out t.rsa 2048 2>/dev/null && openssl rsa -in t.rsa -pubout -out /etc/apk/keys/t.rsa.pub 2>/dev/null
pkg() {	# pkg NAME VERSION [DEPENDS]
	rm -rf /tmp/f; mkdir -p "/tmp/f/usr/share/t"; echo "$1 $2" > "/tmp/f/usr/share/t/$1"
	apk mkpkg --sign-key /k/t.rsa --files /tmp/f --output "/repo/$1-$2.apk" --info "name:$1" --info "version:$2" --info arch:noarch \
		--info "description:test" --info license:MIT --info url:x ${3:+--info "depends:$3"} >/dev/null || exit 2
}
index() { (cd /repo && apk mkndx --sign-key /k/t.rsa --output index.adb ./*.apk >/dev/null) || exit 2; }
# what the tool expects to find on the phone
mkdir -p /usr/lib/systemd /boot /var/log /etc/apk && for f in /usr/bin/udevadm /usr/lib/systemd/systemd /usr/bin/mkinitfs /boot/boot.img /boot/vendor_boot.img; do : > $f; done
printf '#!/bin/sh\necho "slots written" | tee -a /tmp/slots\n' > /usr/bin/oriole-kernel-update; chmod +x /usr/bin/oriole-kernel-update
cp /etc/apk/repositories /tmp/orig; { cat /tmp/orig; echo "ndx /repo/index.adb"; echo "ndx @oriole /own/index.adb"; } > /etc/apk/repositories

own() { rm -rf /own; mkdir -p /own; mv /repo /tmp/r; mkdir /repo; pkg t-own "$1"; mv /repo/* /own/; rmdir /repo; mv /tmp/r /repo
	(cd /own && apk mkndx --sign-key /k/t.rsa --output index.adb ./*.apk >/dev/null) || exit 2; }
base() { pkg t-same 1.0-r0; pkg t-later 1.0-r0; pkg t-pinned 1.0-r0; }	# the same in both states of the repository
pkg t-gone 1.0-r0; pkg t-lib 1.0-r0; pkg t-app 1.0-r0 "t-lib=1.0-r0 t-gone"; pkg linux-t 1.0-r0; base
# one with everything that has to survive packing: owner, mode, link, script, trigger, a changed configuration file
mkdir -p /tmp/f/etc /tmp/f/usr/bin /tmp/f/usr/share/t; rm -f /tmp/f/usr/share/t/*; echo default > /tmp/f/etc/t.conf; echo x > /tmp/f/usr/bin/t-suid
chown 0:12 /tmp/f/usr/bin/t-suid; chmod 4750 /tmp/f/usr/bin/t-suid; ln -s t-suid /tmp/f/usr/bin/t-link; mkdir /tmp/f/usr/share/t/empty; chmod 700 /tmp/f/usr/share/t/empty
for k in post-upgrade trigger; do printf '#!/bin/sh\necho "%s $*" >> /tmp/scripts\n' $k > /tmp/$k.sh; chmod +x /tmp/$k.sh; done
for v in 1.0-r0 2.0-r0; do [ $v = 1.0-r0 ] && o=/repo || o=/tmp; echo "$v" > /tmp/f/usr/share/t/t-full; echo "default $v" > /tmp/f/etc/t.conf; echo "default $v" > /tmp/f/etc/t2.conf
	apk mkpkg --sign-key /k/t.rsa --files /tmp/f --output $o/t-full-$v.apk --info name:t-full --info version:$v --info arch:noarch --info "description:full: with a colon" \
		--info license:MIT --info url:x --info "provides:cmd:t-full=$v" --script post-upgrade:/tmp/post-upgrade.sh --script trigger:/tmp/trigger.sh --trigger /usr/share/t >/dev/null || exit 2; done
index; own 1.0-r0
apk update >/dev/null; apk add -q t-app t-same linux-t t-full t-pinned=1.0-r0 t-own@oriole || exit 2
echo changed > /etc/t.conf
state() { stat -c "%n %a %u:%g %F" /usr/bin/t-suid /usr/bin/t-link /usr/share/t/empty; readlink /usr/bin/t-link; cat /etc/t.conf /usr/share/t/t-full; sed -n "/^P:t-full$/,/^$/p" /lib/apk/db/installed | grep -vE "^[CIS]:"; }	# without the checksum and sizes of the package
state > /tmp/state1
cp /etc/apk/world /tmp/world1; echo "before: t-app $(ver t-app), t-lib $(ver t-lib), linux-t $(ver linux-t)"
rm /repo/*; pkg t-new 1.0-r0; pkg t-lib 2.0-r0; pkg t-app 2.0-r0 "t-lib=2.0-r0 t-new"; base; pkg linux-t 2.0-r0; mv /tmp/t-full-2.0-r0.apk /repo/; index; own 2.0-r0	# the old ones are gone

python3 /src/src/oriole-upgrade --yes > /tmp/up 2>&1; echo "upgrade rc=$?"
ok "upgraded" '[ "$(ver t-app) $(ver t-lib) $(ver linux-t) $(ver t-full) $(ver t-own) $(ver t-gone)" = "2.0-r0 2.0-r0 2.0-r0 2.0-r0 2.0-r0 " ]'
[ $fails = 0 ] || tail -20 /tmp/up
apk add -q t-later; cp /etc/apk/world /tmp/world1		# installed by the user after the upgrade
rm -f /tmp/slots /tmp/scripts
python3 /src/src/oriole-upgrade --rollback --yes > /tmp/rb 2>&1; echo "rollback rc=$?"; sed 's/^/        /' /tmp/rb | tail -12
ok "old versions are back" '[ "$(ver t-app) $(ver t-lib) $(ver linux-t)" = "1.0-r0 1.0-r0 1.0-r0" ]'
ok "also the one from a tagged repository" '[ "$(ver t-own)" = 1.0-r0 ]'
ok "what the upgrade removed is back" '[ "$(ver t-gone)" = 1.0-r0 ]'
state > /tmp/state2
ok "owner, mode, links, changed settings and package data" 'diff /tmp/state1 /tmp/state2'
ok "scripts and triggers ran" 'grep -q post-upgrade /tmp/scripts && grep -q "trigger /usr/share/t" /tmp/scripts'
ok "installed later: stays" '[ "$(ver t-later)" = 1.0-r0 ]'
ok "files are the old ones" '[ "$(cat /usr/share/t/t-app)" = "t-app 1.0-r0" ]'
ok "what the upgrade added is gone" '[ -z "$(ver t-new)" ]'
ok "world untouched, nothing pinned" 'cmp -s /tmp/world1 /etc/apk/world'
ok "kernel back in a slot" '[ -s /tmp/slots ]'
python3 /src/src/oriole-upgrade --yes > /tmp/up2 2>&1; echo "second upgrade rc=$?"
ok "can be upgraded again" '[ "$(ver t-app) $(ver t-lib) $(ver t-full)" = "2.0-r0 2.0-r0 2.0-r0" ]'
ok "changed settings survive the next upgrade, too" '[ "$(cat /etc/t.conf)" = changed ] && [ "$(cat /etc/t.conf.apk-new)" = "default 2.0-r0" ]'
ok "unchanged settings follow the package" '[ "$(cat /etc/t2.conf)" = "default 2.0-r0" ]'
ok "only root may enter the folder" '[ "$(stat -c %a /var/lib/oriole-upgrade)" = 700 ]'
echo; [ $fails = 0 ] && echo "all good" || { echo "$fails failed"; diff /tmp/world1 /etc/apk/world; exit 1; }
