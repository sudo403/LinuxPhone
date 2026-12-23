#!/bin/sh
# hsi0-strom.sh [Sekunden je Lauf] ["Läufe"]: Schlafstrom mit Energiedomäne HSI0 (USB) an gegen aus, am Kabel (als root).
# Läufe = Liste aus deep-an deep-aus s2idle-an s2idle-aus (Vorgabe: alle vier, deep zuerst).
# Lader aus (lader.py), Verbrauch aus dem Ladungszähler (1 mAh). "aus" = Gadget gelöst + Rolle none wie kabel-sim.sh.
# Gültig ist ein Lauf nur, wenn er in der gewünschten Schlafart lief (Kernelmeldung) und die volle Zeit schlief;
# sonst wird er einmal wiederholt (der WLAN-Treiber lehnt das Einschlafen gelegentlich ab, systemd weicht dann
# von deep auf s2idle aus – 2026-11-23). Ergebnis /var/tmp/hsi0-strom.log
L=/var/tmp/hsi0-strom.log; B=/sys/class/power_supply/max170xx_battery; S=${1:-600}
LAEUFE=${2:-deep-an deep-aus s2idle-an s2idle-aus}
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
G=/sys/kernel/debug/pm_genpd/pm_genpd_summary; T=/sys/module/exynos_pmu/parameters; D=/run/systemd/sleep.conf.d
hsi0() { grep -E '^hsi0 ' $G | tr -s ' ' | cut -d' ' -f2; }
mif() { python3 /home/user/kt/acpm-flexpmu.py kurz 2>/dev/null | grep -o 'sleep_mif=[0-9]*' | cut -d= -f2; }
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] || { echo device > $R; sleep 1; echo "$N" > $U; sleep 8; }; }
# Schalter am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
P0=$(cat $T/gs101_deep)
ende() { python3 /var/tmp/lader.py an >> $L 2>&1; echo $P0 > $T/gs101_deep; rm -f $D/99-deep-test.conf; usb_an
  echo "=== fertig $(date +%T), Akku $(cat $B/capacity) %" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s: $LAEUFE, Akku $(cat $B/capacity) %" >> $L
python3 /var/tmp/lader.py aus >> $L 2>&1
sleep 20
for lauf in $LAEUFE; do
  art=${lauf%-*}; v=${lauf#*-}
  if [ $art = deep ]; then mkdir -p $D; printf '[Sleep]\nMemorySleepMode=deep\n' > $D/99-deep-test.conf; echo 1 > $T/gs101_deep
  else mkdir -p $D; printf '[Sleep]\nMemorySleepMode=s2idle\n' > $D/99-deep-test.conf; fi
  for versuch in 1 2; do
    usb_an
    if [ $v = aus ]; then echo "" > $U; echo none > $R; sleep 15; fi
    for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
    h=$(hsi0); m0=$(mif); c0=$(cat $B/charge_counter); t0=$(date +%s)
    echo "hsi0-strom: Lauf $lauf Versuch $versuch" > /dev/kmsg
    rtcwake -m no -s $S >/dev/null 2>&1; systemctl suspend; sleep 15
    c1=$(cat $B/charge_counter); t1=$(date +%s); d=$((t1 - t0)); m1=$(mif)
    war=$(dmesg | sed -n "/hsi0-strom: Lauf $lauf Versuch $versuch/,\$p" | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1 | grep -o '([a-z0-9]*)')
    gut=ja; [ "$war" = "($art)" ] || gut=NEIN; [ $d -ge $((S * 9 / 10)) ] || gut=NEIN
    [ $art = deep ] && [ $((m1 - m0)) -lt 1 ] && gut=NEIN
    echo "$(date +%T) $lauf (genpd vorher: $h, geschlafen als $war, MIF-Aus +$((m1 - m0))): $d s, $(( (c0 - c1) / 1000 )) mAh, $(( (c0 - c1) * 36 / d / 10 )) mA, gültig: $gut" >> $L; sync
    [ $gut = ja ] && break
  done
  usb_an; sleep 10
done
