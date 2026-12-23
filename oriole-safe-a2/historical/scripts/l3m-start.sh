#!/bin/sh
# l3m-start.sh: Verlauf der IO-Schienen (L3M/L4M und ihre Speiser) ab dem frühesten Zeitpunkt nach dem Start.
# Wird als Einmal-Dienst vor dem Neustart eingerichtet (l3m-start.sh einrichten) und läuft dann beim nächsten
# Start (Type=exec, hält den Start nicht auf), sobald debugfs da ist: 150 s lang alle 2 s ein Messfenster, dazu
# Uhrzeit seit Start, Zahl geladener
# Module und neu geladene Module. So zeigt sich, ob die L3M-Last schon vom Bootloader kommt oder mit einem
# bestimmten Treiber erscheint. Als root. Protokoll /var/tmp/l3m-start.log, der Dienst entfernt sich danach selbst.
O=/home/user/kt/odpm.py; L=/var/tmp/l3m-start.log; U=/etc/systemd/system/l3m-start.service
if [ "$1" = einrichten ]; then
	cat > $U <<EOF
[Unit]
Description=L3M-Verlauf beim Start (einmalig)
DefaultDependencies=no
After=sys-kernel-debug.mount local-fs.target
Wants=sys-kernel-debug.mount
[Service]
Type=exec
ExecStart=/bin/sh /home/user/kt/l3m-start.sh
[Install]
WantedBy=sysinit.target
EOF
	systemctl daemon-reload && systemctl enable l3m-start.service && echo eingerichtet
	exit 0
fi
systemctl disable l3m-start.service >/dev/null 2>&1; rm -f $U /etc/systemd/system/sysinit.target.wants/l3m-start.service
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), seit Start $(cut -d' ' -f1 /proc/uptime) s" > $L
for w in $(seq 1 50); do [ -d /sys/kernel/debug/gs101-meter ] && break; sleep 0.2; done
python3 $O setze m:L3,L4,B9,L6,B1,B5 s:B7,B6,B3,B9,BA,BD >> $L 2>&1
cut -d' ' -f1 /proc/modules | sort > /run/l3m-mod-alt
for i in $(seq 1 75); do
	python3 $O start >/dev/null 2>&1; sleep 2
	t=$(cut -d' ' -f1 /proc/uptime)
	w=$(python3 $O lies 2>/dev/null | awk '/ mW/{printf "%s=%s ", $1, $3}')
	cut -d' ' -f1 /proc/modules | sort > /run/l3m-mod-neu
	neu=$(comm -13 /run/l3m-mod-alt /run/l3m-mod-neu | tr '\n' ' '); mv /run/l3m-mod-neu /run/l3m-mod-alt
	echo "$t $w mods=$(wc -l < /run/l3m-mod-alt) ${neu:+neu: $neu}" >> $L
done
rm -f /run/l3m-mod-alt; sync
