#!/bin/sh
# Auf dem Handy als root: startlog-einrichten.sh an   (startlog und startlog.service liegen neben dem Skript)
#                         startlog-einrichten.sh weg  alles entfernen, Protokolle in /var/lib/startlog bleiben
# Alle drei Dateien in einen Ordner legen, in den nur der eigene Benutzer schreiben kann (nicht /tmp), z. B. ~/kt/startlog mit Rechten 700.
D=$(dirname "$(readlink -f "$0")")
case $1 in
an)	[ -z "$(find "$D" -maxdepth 0 -perm /022)" ] || { echo "$D ist für andere beschreibbar"; exit 1; }
	for f in startlog startlog.service; do [ -f "$D/$f" ] && [ ! -L "$D/$f" ] || { echo "$D/$f fehlt oder ist ein Verweis"; exit 1; }; done
	install -Dm755 "$D/startlog" /usr/local/libexec/startlog && install -m 644 "$D/startlog.service" /etc/systemd/system/startlog.service || exit 1
	# Absturz 20 s stehen lassen (sonst setzt 90-oriole-panic.conf den Wert beim Start zurück): lange Pause = Kernel, kurze = Firmware
	echo 'kernel.panic = 20' > /etc/sysctl.d/90-oriole-panic.conf
	systemctl daemon-reload && systemctl enable startlog.service ;;
weg)	systemctl disable --now startlog.service; rm -f /etc/systemd/system/startlog.service /usr/local/libexec/startlog /etc/sysctl.d/90-oriole-panic.conf
	systemctl daemon-reload; sysctl -q -w kernel.panic=-1 ;;
*)	sed -n 2,3p "$0"; exit 2 ;;
esac
