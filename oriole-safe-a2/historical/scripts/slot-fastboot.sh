#!/bin/sh
# slot-fastboot.sh an|aus|zeig: Rettungsweg für unbeaufsichtigte Tests mit verschlüsselter Wurzel (2026-12-21).
# Normal landet das Handy nach einem Absturz im geflashten Kernel und wartet dort auf die PIN. "an" nimmt beiden
# Slots in devinfo "erfolgreich" und die Versuche: jeder Neustart (auch Watchdog, Panik) endet dann in Fastboot, und
# der Rechner startet per scripts/mfc-start.sh (fastboot stage/boot mit Testschlüssel, nur im RAM) weiter.
# "aus" schreibt den gesicherten Stand zurück. Sicherung: /var/lib/slot-fastboot/devinfo.img. Auf dem Handy als root.
# Der Dienst oriole-mark-boot-successful markiert den Slot bei jedem Start neu: "an" nach jedem Start wiederholen.
# Notweg am Rechner: fastboot set_active b (setzt 3 Versuche), dann fastboot reboot.
# PFLICHT: Der aktive Slot braucht fastboot_ok (0x08). Ohne startbaren Slot UND ohne fastboot_ok geht BL1 nicht in
# Fastboot, sondern in den USB-Rettungsmodus des Boot-ROMs (21.12., docs/2026-12-21-slot-merker-rettung.md).
D=${DEVINFO:-/dev/disk/by-partlabel/devinfo}; S=${SICHERUNG:-/var/lib/slot-fastboot}; B=$S/devinfo.img
zeig() { echo "devinfo 48-55: $(dd if="${1:-$D}" bs=1 skip=48 count=8 2>/dev/null | od -An -tx1)"; }
[ "$(dd if=$D bs=4 count=1 2>/dev/null)" = DEVI ] || { echo "kein devinfo"; exit 1; }
case "$1" in
an)
	# Gesperrt seit 2026-12-22: "an" hat das Handy zwei Stunden unstartbar gemacht. Auch die berichtigte Fassung
	# (0x0c) ist nie am Gerät geprüft. Nur mit ausdrücklichem Einverständnis des Nutzers und dem Nutzer am Handy.
	[ "$SLOT_FASTBOOT_ERLAUBT" = "nutzer-hat-zugestimmt" ] || { echo "gesperrt, siehe docs/2026-12-21-slot-merker-rettung.md"; exit 1; }
	mkdir -p $S
	[ -s $B ] || { dd if=$D of=$B bs=128 count=1 2>/dev/null; sync; }
	byte() { dd if=$D bs=1 skip=$1 count=1 2>/dev/null | od -An -tu1; }
	a=$(($(byte 49) & 4)); b=$(($(byte 53) & 4))
	# Genau ein aktiver Slot, sonst nichts schreiben. Aktiv = 0x0c (active + fastboot_ok, Befund 14.10.), anderer = 0.
	case "$a$b" in
	40) neu='\000\014\000\000\000\000\000\000' ;;
	04) neu='\000\000\000\000\000\014\000\000' ;;
	*) echo "kein eindeutig aktiver Slot, nichts geschrieben"; zeig; exit 1 ;;
	esac
	printf "$neu" | dd of=$D bs=1 seek=48 count=8 conv=notrunc,fsync 2>/dev/null ;;
aus)
	[ -s $B ] || { echo "keine Sicherung"; exit 1; }
	dd if=$B of=$D bs=1 skip=48 seek=48 count=8 conv=notrunc,fsync 2>/dev/null && rm $B ;;
esac
zeig
