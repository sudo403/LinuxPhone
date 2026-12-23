#!/bin/sh
# mfc-start.sh <vendor_boot.img> [boot.img]: wartet auf Fastboot und startet das Handy im RAM (Testschlüssel im
# vendor_boot, keine PIN), wartet auf SSH und hält es wach (mfc-wach). Die Slot-Merker fasst es NICHT an: Nach einem
# Absturz startet der geflashte Kernel und wartet auf die PIN.
# Mit NEUSTART=1 wird das laufende System vorher in den Bootloader geschickt. PIN in ~/.config/pixel6/geheim.env.
VB=$1; BT=${2:-$(dirname "$0")/../stock/mfc-nacht/boot.img}; H="ssh -o BatchMode=yes -o ConnectTimeout=4 -i $HOME/.ssh/pixel6 user@172.16.42.1"
[ -s "$VB" ] && [ -s "$BT" ] || { echo "Abbild fehlt"; exit 1; }
. "$HOME/.config/pixel6/geheim.env"
su_() { printf '%s\n' "$PIXEL6_PIN" | timeout 60 $H "sudo -S -p '' sh -c '$1' 2>&1"; }
[ -n "$NEUSTART" ] && { su_ "sync; systemctl reboot --reboot-argument=bootloader" || true; }
i=0; until timeout 5 fastboot devices 2>/dev/null | grep -q SERIENNUMMER; do
	i=$((i+1)); [ $i -gt ${WARTEN:-120} ] && { echo "kein Fastboot"; exit 2; }; sleep 2; done
echo "Fastboot da $(date +%T)"
timeout 60 fastboot stage "$VB" 2>&1 | tail -1; timeout 60 fastboot boot "$BT" 2>&1 | tail -1
i=0; until timeout 6 $H true 2>/dev/null; do i=$((i+1)); [ $i -gt 60 ] && { echo "kein SSH"; exit 3; }; sleep 3; done
echo "SSH da $(date +%T): $($H 'uname -r; cut -d" " -f1 /proc/uptime' | tr '\n' ' ')"
i=0; until su_ "systemctl is-active oriole-mark-boot-successful multi-user.target" | grep -q "^active"; do i=$((i+1)); [ $i -gt 30 ] && break; sleep 2; done
sleep 3
su_ "systemctl is-active mfc-wach >/dev/null || systemd-run --quiet --unit=mfc-wach systemd-inhibit --what=sleep:idle --who=mfc --why=Nachttest sleep infinity; systemctl is-active mfc-wach"
