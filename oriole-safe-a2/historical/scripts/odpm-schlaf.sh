#!/bin/sh
# odpm-schlaf.sh "<Sätze>" "<Sekunden …>": Verbrauch je PMIC-Schiene im Tiefschlaf (deep, USB-Domäne HSI0 aus), als root.
# Je Satz (odpm.py saetze) und je Schlafdauer ein Lauf: Messer belegen, HSI0 aus, Akkumulatoren leeren, schlafen, auslesen.
# Die Wachzeit vor und nach dem Schlaf steckt in jedem Fenster; mit zwei Dauern (z. B. 60 und 360) ergibt die Differenz
# der Energien die reine Schlafleistung (Auswertung scripts/odpm-schlaf-auswertung.py). Braucht Kernel ab r247.
# Am Ende USB wieder an, Schalter zurück. Protokoll /var/tmp/odpm-schlaf.log
L=/var/tmp/odpm-schlaf.log; O=/home/user/kt/odpm.py; SAETZE=${1:-0 1 2 3 4 5}; DAUERN=${2:-60 360}
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
G=/sys/kernel/debug/pm_genpd/pm_genpd_summary; T=/sys/module/exynos_pmu/parameters; D=/run/systemd/sleep.conf.d
B=/sys/class/power_supply/max170xx_battery
mif() { python3 /home/user/kt/acpm-flexpmu.py kurz 2>/dev/null | grep -o 'sleep_mif=[0-9]*' | cut -d= -f2; }
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] || { echo device > $R; sleep 1; echo "$N" > $U; sleep 8; }; }
P0=$(cat $T/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe)
ende() { python3 /var/tmp/lader.py an >> $L 2>&1; echo $P0 > $T/gs101_deep; rm -f $D/99-deep-test.conf; usb_an
  echo "=== fertig $(date +%T), Akku $(cat $B/capacity) %" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Sätze $SAETZE, Dauern $DAUERN, Akku $(cat $B/capacity) %" >> $L
python3 /var/tmp/lader.py aus >> $L 2>&1
mkdir -p $D; printf '[Sleep]\nMemorySleepMode=deep\n' > $D/99-deep-test.conf; echo 1 > $T/gs101_deep
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 15
for satz in $SAETZE; do
  python3 $O satz $satz >> $L 2>&1
  for s in $DAUERN; do
    h=$(grep -E '^hsi0 ' $G | tr -s ' ' | cut -d' ' -f2); m0=$(mif); c0=$(cat $B/charge_counter)
    echo "odpm-schlaf: Satz $satz Dauer $s" > /dev/kmsg
    python3 $O start >> $L 2>&1; t0=$(date +%s)
    rtcwake -m no -s $s >/dev/null 2>&1; systemctl suspend; sleep 12
    # Scheitert der Schlaf (z. B. weckt das Modem sofort) oder endet er vor dem Wecker, erneut schlafen bis zum Wecker
    n=1; while [ $(( $(date +%s) - t0 )) -lt $((s - 5)) ] && [ $n -lt 8 ]; do systemctl suspend; sleep 12; n=$((n + 1)); done
    t1=$(date +%s); m1=$(mif); c1=$(cat $B/charge_counter)
    k=$(dmesg | sed -n "/odpm-schlaf: Satz $satz Dauer $s\$/,\$p")
    war=$(echo "$k" | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1 | grep -o '([a-z0-9]*)')
    wlan=ok; echo "$k" | grep -q "kein Link nach" && wlan=LINK-AUS
    echo "--- Satz $satz Dauer $s: $(date +%T) Fenster $((t1 - t0)) s, geschlafen als $war, MIF-Aus +$((m1 - m0)), hsi0 $h, Akku $(( (c0 - c1) / 1000 )) mAh, WLAN $wlan, Schlafversuche $n" >> $L
    python3 $O lies >> $L 2>&1; sync
    if [ $wlan != ok ]; then rmmod bcmdhd4389; sleep 2; modprobe bcmdhd4389; sleep 15; fi
  done
done
