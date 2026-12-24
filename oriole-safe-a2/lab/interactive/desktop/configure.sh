#!/bin/bash
source "$(dirname "$0")/env.sh"
N=$(realpath "$(dirname "$0")")
test "$R" = "$HOME/Apps/LinuxPhone/work/ni03/desktop/root"
cd "$R"
test -f etc/oriole-lab-build || test -f etc/phosh/phoc.ini
chmod 755 .
rm -f etc/oriole-lab-build etc/shadow- etc/passwd- etc/group- etc/gshadow-
rm -rf usr/lib/modules/7.3.10-gs101-a2-development
sed -i -E 's/^(lab|root):[^:]*/\1:*/' etc/shadow
sed -i '/^lab:/s,/bin/ash$,/bin/bash,' etc/passwd
rm -f etc/sudoers.d/80-lab
printf '%s\n' 'lab ALL=(ALL) ALL' > etc/sudoers.d/80-lab
chmod 440 etc/sudoers.d/80-lab
sed -i '/^render:/s/:$/:lab/' etc/group
ln -sfn /usr/share/zoneinfo/Asia/Almaty etc/localtime
ln -sfn /run/systemd/resolve/stub-resolv.conf etc/resolv.conf
printf 'LANG=ru_RU.UTF-8\n' > etc/locale.conf
cat > etc/apk/repositories <<'CONF'
https://mirror.nura.eco/postmarketos/main
https://mirror.nura.eco/postmarketos/extra-repos/systemd/main
https://dl-cdn.alpinelinux.org/alpine/edge/main
https://dl-cdn.alpinelinux.org/alpine/edge/community
CONF
mkdir -p etc/systemd/system-generators
ln -sfn /dev/null etc/systemd/system-generators/systemd-ssh-generator
mkdir -p etc/systemd/system/user@.service.d etc/systemd/user
ln -sfn /dev/null etc/systemd/user/clampazzo.service
ln -sfn /dev/null etc/systemd/system/user@.service.d/clampazzo.conf
ln -sfn /dev/null etc/udev/rules.d/60-autosuspend.rules
for s in serial-getty@ttyAMA0.service systemd-coredumpd.service systemd-coredump-register.service systemd-coredump.socket systemd-coredump@.service power-profiles-daemon.service display-manager.service greetd.service getty@tty1.service avahi-daemon.{service,socket} sshd{,-keygen,genkeys}.service sshd.socket ssh-access.target routewrangler.service wpa_supplicant.service bluetooth.service apk-polkit-server.service; do
 ln -sfn /dev/null "etc/systemd/system/$s"
done
rm -f etc/systemd/system/getty.target.wants/getty@tty1.service
cp -a "$N/overlay/." .
ln -sfn ../nura-desktop.service etc/systemd/system/graphical.target.wants/nura-desktop.service
ln -sfn ../nura-vmlog.service etc/systemd/system/sysinit.target.wants/nura-vmlog.service
glib-compile-schemas --strict usr/share/glib-2.0/schemas
update-desktop-database usr/share/applications
gtk-update-icon-cache --force --ignore-theme-index usr/share/icons/hicolor
test -z "$(find etc/ssh -name 'ssh_host_*key*' -print)"
grep -q '^lab:\*:' etc/shadow
test -x usr/bin/sudo
