#!/bin/sh
# oriole-fde im Initramfs (hooks-extra, läuft nach mount_subpartitions und vor unlock_root_partition):
# öffnet die Wurzel selbst als /dev/mapper/root – mit PIN (Weaver im Titan M2) und FMP. Danach sieht postmarketOS
# „root“ schon aktiv und ruft weder fde-unlock noch `cryptsetup open` (das unser Format falsch lesen würde).
# Ohne oriole-Container (Subsystem oriole-inline) tut der Hook nichts.
log() { echo "oriole-fde: $*"; echo "oriole-fde: $*" > /dev/kmsg 2>/dev/null; }

[ -e /dev/mapper/root ] && exit 0
dev=
for d in $(blkid -t TYPE=crypto_LUKS -o device 2>/dev/null); do
	oriole-fde status "$d" >/dev/null 2>&1 && { dev=$d; break; }
done
[ -n "$dev" ] || exit 0
log "Container $dev"

# ACPM-Mailbox zuerst: ohne sie wartet ACPM, und mit ihm alle PMIC-Regler (Panel bucka, Touch ldo26m) – 2026-12-19.
# Dann Titan M2 (/dev/gsc0) und Anzeige; der Touch (fts, eingebaut) kommt, sobald das Panel da ist.
modprobe -a exynos_mailbox gsa_aoc gs101_drm 2>/dev/null
i=0
while [ $i -lt 150 ]; do
	[ -e /dev/gsc0 ] && ls /sys/class/drm/card*-DSI-1 >/dev/null 2>&1 &&
		grep -qs fts /sys/class/input/*/name && break
	sleep 0.1; i=$((i + 1))
done
log "nach $((i / 10)) s: gsc0 $([ -e /dev/gsc0 ] && echo ja || echo nein), Anzeige $(ls -d /sys/class/drm/card*-DSI-1 2>/dev/null | wc -l), Touch $(grep -ls fts /sys/class/input/*/name | wc -l)"
[ -e /dev/gsc0 ] || log "/dev/gsc0 fehlt – nur das Notfall-Passwort geht"
# udev erst fertig werden lassen: startet unl0kr, während udev den neuen Touch noch meldet, sieht libinput das Gerät
# zweimal (Aufzählung + Meldung) und jeder Tipp kommt doppelt an (2026-12-19).
udevadm settle -t 10 2>/dev/null

plymouth --ping 2>/dev/null && plymouth hide-splash
# Ausgeschaltet am Kabel (androidboot.mode=charger): Ladeanzeige wie Android, vor dem Entsperren. Endet sie mit
# „normal starten“ (Einschalttaste 2 s), merkt /run/oriole-charging-mode-end das für den Generator von oriole-system
# (sonst käme die Ladeanzeige nach dem Entsperren noch einmal); Kabel ab = sie schaltet selbst aus.
# /oriole-fde-test.lademodus erzwingt sie (nur RAM-Testabbilder).
if grep -qs '^androidboot\.mode = "charger"' /proc/bootconfig || [ -e /oriole-fde-test.lademodus ]; then
	log "Lademodus"
	# Plymouth (Startbild) hält sonst die Anzeige: das Bild im Bildspeicher erschiene erst nach Aus/An (2026-12-19)
	plymouth quit 2>/dev/null
	oriole-fde-charging start 2>>/run/oriole-fde-charging.log
	rc=$?
	echo "Ende $rc" >> /run/oriole-fde-charging.log
	[ "$rc" = 0 ] && touch /run/oriole-charging-mode-end
fi
# Testschlüssel nur in RAM-Abbildern, nie im geflashten Initramfs. Mit /oriole-fde-test.rueckfall erst nach 120 s
# ohne gültige Eingabe (PIN-Tests mit Rückweg), sonst sofort.
if [ -r /oriole-fde-test.key ] && [ -e /oriole-fde-test.rueckfall ]; then
	(sleep 120
	 [ -e /dev/mapper/root ] || { log "120 s ohne Eingabe: Testschlüssel"
		oriole-fde open "$dev" root --keyfile /oriole-fde-test.key </dev/null; killall unl0kr 2>/dev/null; }) &
fi
n=0
msg="Enter the PIN"
while [ ! -e /dev/mapper/root ]; do
	if [ -r /oriole-fde-test.key ] && [ ! -e /oriole-fde-test.rueckfall ] && [ $n -eq 0 ]; then
		oriole-fde open "$dev" root --keyfile /oriole-fde-test.key </dev/null && break
		log "Testschlüssel passt nicht"
	fi
	CRYPTTAB_SOURCE="$dev" CRYPTTAB_TRIED="$n" unl0kr -m "$msg" | oriole-fde open "$dev" root
	rc=$?
	[ -e /dev/mapper/root ] && break
	log "Versuch $n: Ergebnis $rc"
	n=$((n + 1))
	# Meldung für den nächsten Versuch; die Wartezeit des Titan M2 legt oriole-fde in /run/oriole-fde.wait ab
	w=$(cat /run/oriole-fde.wait 2>/dev/null); w=${w:-0}
	case "$rc:$w" in
	3:*) msg="Too many attempts. Wait ${w} s, then enter the PIN." ;;
	2:0) msg="Wrong PIN." ;;
	2:*) msg="Wrong PIN. Next attempt in ${w} s." ;;
	*) msg="Could not unlock (error $rc). Enter the PIN or the recovery password." ;;
	esac
done
log "Wurzel offen"
exit 0
