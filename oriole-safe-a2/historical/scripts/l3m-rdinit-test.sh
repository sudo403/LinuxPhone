#!/bin/sh
# l3m-rdinit-test.sh <boot.img> <vendor_boot.img>: (Rechner) Verbrauch je Schiene unter einem Kernel ohne Module und
# ohne Userspace. Ablauf: auf dem Handy odpm-fastboot.sh vorher (Vergleich, Zähler leeren), Neustart in den
# Fastboot-Modus, RAM-Start der Abbilder (vendor_boot mit /l3m-init aus vendorboot-zusatz.py, boot.img mit
# "rdinit=/l3m-init panic=10 …" aus bootimg-cmdline.py). /l3m-init schläft 300 s, danach Kernel-Panik und Neustart nach
# 10 s in den geflashten Stand; dann odpm-fastboot.sh nachher. Das Fenster enthält ≈ 10 s Linux davor, ≈ 5 s
# Fastboot, ≈ 325 s Testkernel (mit simpledrm-Bild, DSI ≈ +11/+7 mW auf L3M/L4M) und ≈ 25 s Start bis zum Ablesen.
# Kanäle wie bei odpm-fastboot.sh über die Umgebung KANAELE="m:… s:…".
B=$1; V=$2
warte_ssh() { for i in $(seq 1 $1); do ip -br link 2>/dev/null | grep -q usb0 && { ip -br addr show usb0 | grep -q 172.16.42.2 || { nmcli device set usb0 managed no 2>/dev/null; sudo ip addr add 172.16.42.2/24 dev usb0 2>/dev/null; }; timeout 5 ssh -o ConnectTimeout=3 -o BatchMode=yes user@172.16.42.1 true 2>/dev/null && return 0; }; sleep 2; done; return 1; }
[ -n "$PIN" ] || { echo "PIN fehlt (Umgebung)"; exit 1; }
timeout 120 ssh user@172.16.42.1 "echo $PIN | sudo -S -p '' env ${KANAELE:+KANAELE='$KANAELE'} sh /home/user/kt/odpm-fastboot.sh vorher | grep -E 'L3M|L4M|geleert'; echo $PIN | sudo -S -p '' systemd-run --quiet --on-active=2 systemctl reboot --reboot-argument=bootloader" || exit 1
for i in $(seq 1 60); do fastboot devices 2>/dev/null | grep -q SERIENNUMMER && break; sleep 2; done
fastboot devices | grep -q SERIENNUMMER || { echo "kein Fastboot"; exit 1; }
echo "Fastboot $(date +%T)"
timeout 60 fastboot stage "$V" || exit 1
timeout 60 fastboot boot "$B" || exit 1
echo "RAM-Start $(date +%T)"; sleep 60
warte_ssh 300 || { echo "kein SSH nach 10 min"; exit 1; }; echo "SSH $(date +%T)"
timeout 60 ssh user@172.16.42.1 "uptime; echo $PIN | sudo -S -p '' sh /home/user/kt/odpm-fastboot.sh nachher | tail -22"
