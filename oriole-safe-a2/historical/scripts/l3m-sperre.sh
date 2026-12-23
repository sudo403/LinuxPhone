#!/bin/sh
# l3m-sperre.sh einrichten "<module>" | messen [s] | weg: Welcher Treiber schaltet die L3M/L4M-Last ein?
# Im Fastboot-Modus (ohne Linux) zieht L3M ≈ 30 statt 123 mW und L4M ≈ 12 statt 65 mW (2026-12-02,
# odpm-fastboot.sh); s2idle und CPU-Hotplug ändern nichts. Alle Kandidaten-Module lädt udev aus dem Rootfs.
#   einrichten: sperrt die Module für den nächsten Start (install … /bin/false in /etc/modprobe.d) und legt
#               einen Einmal-Dienst an, der die Sperre 120 s nach dem Start wieder entfernt (übernächster Start
#               normal). Danach neu starten.
#   messen:     nach dem Start (Display aus) L3M/L4M und Speiser je s Sekunden, dazu die geladenen Module.
#   weg:        Sperre und Dienst sofort entfernen.
# USB-Gadget (libcomposite, u_ether, usb_f_ncm) und Mailbox (ACPM/PMIC, Messer) nie sperren. Ohne gs101_drm
# übernimmt simpledrm, das Display bleibt im Bootloader-Zustand an.
# Als root. Protokoll /var/tmp/l3m-sperre.log.
K=/etc/modprobe.d/zz-l3m-sperre.conf; U=/etc/systemd/system/l3m-sperre-weg.service
O=/home/user/kt/odpm.py; L=/var/tmp/l3m-sperre.log
weg() { rm -f $K $U /etc/systemd/system/multi-user.target.wants/l3m-sperre-weg.service; systemctl daemon-reload; }
case "$1" in
einrichten)
	for m in $2; do case $m in libcomposite|u_ether|usb_f_ncm|exynos_mailbox)
		echo "$m darf nicht gesperrt werden (USB-Netz bzw. ACPM/PMIC)"; exit 1;; esac; done
	echo "# l3m-sperre.sh $(date '+%F %T'), entfernt sich 120 s nach dem Start" > $K
	for m in $2; do echo "install $m /bin/false" >> $K; done
	cat > $U <<EOF
[Unit]
Description=L3M-Testsperre entfernen (einmalig)
[Service]
Type=exec
ExecStart=/bin/sh -c 'sleep 120; rm -f $K $U /etc/systemd/system/multi-user.target.wants/l3m-sperre-weg.service; systemctl daemon-reload'
[Install]
WantedBy=multi-user.target
EOF
	systemctl daemon-reload && systemctl enable l3m-sperre-weg.service 2>&1 | tail -1
	echo "=== $(date '+%F %T') gesperrt für den nächsten Start: $2" >> $L; cat $K ;;
messen)
	T=${2:-20}; D=$(ls /sys/class/drm/card*-DSI-1/dpms 2>/dev/null | head -1)
	echo "--- $(date +%T), seit Start $(cut -d' ' -f1 /proc/uptime) s, Display $(cat $D 2>/dev/null), Sperre $( [ -f $K ] && echo aktiv || echo weg)" >> $L
	echo "    Module ($(lsmod | tail -n +2 | wc -l)): $(lsmod | awk 'NR>1{print $1}' | sort | tr '\n' ' ')" >> $L
	python3 $O setze m:L3,L4,B9,L6,B1,B5,B4,B8 s:B7,B6,B3,B9,L2,BA,B4,B10 > /dev/null
	python3 $O start > /dev/null; sleep $T
	python3 $O lies 2>&1 | grep -E "L3M|L4M|S9M|S7S|S9S|L2S|INT|MIF" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
	tail -12 $L ;;
weg) weg; echo "=== $(date +%T) Sperre entfernt" >> $L ;;
*) echo "l3m-sperre.sh einrichten \"<module>\" | messen [s] | weg"; exit 1 ;;
esac
