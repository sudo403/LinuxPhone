#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
R=$HOME/Apps/LinuxPhone/work/ni03/desktop/root
test -x "$R/usr/lib/systemd/systemd"
cp -a host03/overlay/. "$R/"
install -Dm755 diagnostics03 "$R/usr/local/bin/nura-diagnostics"
cd "$R"
mkdir -p opt/ni03-gbm etc/systemd/journald.conf.d
chmod 755 opt opt/ni03-gbm etc/systemd/journald.conf.d
umask 022
mkdir -p etc/systemd/{journald.conf.d,system-generators}
printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=48M\nForwardToKMsg=yes\nMaxLevelKMsg=warning\n' >etc/systemd/journald.conf.d/80-nura.conf
for unit in sshd-unix-local.socket sshd-vsock.socket swap.target postmarketos-zram-swap.service systemd-zram-setup@.service systemd-hibernate-resume.service systemd-pstore.service serial-getty@ttyGS{0,1}.service; do ln -sfn /dev/null "etc/systemd/system/$unit"; done
for gen in systemd-ssh-generator systemd-gpt-auto-generator systemd-zram-generator zram-generator systemd-hibernate-resume-generator; do ln -sfn /dev/null "etc/systemd/system-generators/$gen"; done
test ! -e usr/lib/modules/7.3.10-gs101-a2-development
test -x usr/bin/kgx
G=$HOME/Apps/LinuxPhone/outputs/oriole-interactive-02/runtime/usr/lib
mkdir -p opt/ni03-gbm
for so in libgallium-26.3.2.so libgbm.so.1 libEGL.so.1 libGLESv2.so.2; do
 install -m755 "$G/$so" "opt/ni03-gbm/$so"
done
bash "$HOME/Apps/LinuxPhone/work/ni03/src/oriole-safe-a2/lab/interactive/bench03.sh"
