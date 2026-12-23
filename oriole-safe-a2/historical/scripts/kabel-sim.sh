#!/bin/sh
# "Kabel ab/an" ohne Hand am Kabel (HSI0 Schritt 6): Gadget vom UDC lösen (Software-Trennung) und die
# USB-Rolle auf none setzen -> dwc3-Kern, Glue, PHY, CMU_HSI0 ruhen, genpd schaltet HSI0 ab. Danach Rolle
# device und Gadget wieder binden. $1 = Runden (Vorgabe 1), $2 = Sekunden "ab" (Vorgabe 15).
# Kommt USB nicht zurück: Notschalter (power/control=on), dann harter Neustart. Protokoll /var/tmp/kabel-log.txt
L=/var/tmp/kabel-log.txt; U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role
P=/sys/bus/platform/devices; S=/sys/kernel/debug/pm_genpd/pm_genpd_summary
r() { cat "$P/$1/power/runtime_status" 2>/dev/null | cut -c1; }
# Nutzungszähler der USB-Schienen vdd_hsi/vdd085/vdd18/vdd33 (ab HSI0 Schritt 8: 1111 an, 0000 aus)
schienen() { awk '$1=="vdd_hsi"||$1=="vdd085_usb"||$1=="vdd18_usb"||$1=="vdd33_usb"{printf "%s", $2}' /sys/kernel/debug/regulator/regulator_summary; }
zust() { echo "schienen=$(schienen) udc=$(cat /sys/class/udc/*/state) rpm=$(r 11110000.usb)$(r soc@0:usb@11110000)$(r 11100000.phy)$(r 11000000.clock-controller) hsi0=$(grep -E '^hsi0 ' $S | tr -s ' ' | cut -d' ' -f2) $(head -2 /sys/kernel/debug/exynos-pd/hsi0 | tr '\n' ' ')"; }
sag() { echo "$(date +%T) SIM $1" >> $L; sync; }
# Registerbild von HSI0 (gesichert/jetzt) – nur wenn CMU_HSI0 aktiv ist (sonst kein Bustakt)
bild() { [ "$(r 11000000.clock-controller)" = a ] && { echo "--- Registerbild $1" >> $L; cat /sys/kernel/debug/exynos-pd/hsi0 >> $L; sync; }; }
N=$(cat $U); [ -n "$N" ] || { sag "kein Gadget gebunden"; exit 1; }
sleep 3
for i in $(seq 1 ${1:-1}); do
  sag "Runde $i vorher: $(zust)"; [ $i = 1 ] && bild vorher
  echo "" > $U; echo none > $R
  sleep ${2:-15}
  sag "Runde $i ab: $(zust)"
  echo device > $R; sleep 1; echo "$N" > $U
  ok=0; for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && { ok=1; break; }; sleep 1; done
  sag "Runde $i an (ok=$ok nach ${w}s): $(zust) fehler=$(dmesg | grep -ciE 'Power domain .* failed|external abort|Internal error|PLL lock')"
  if [ $ok = 0 ]; then
    echo on > $P/11110000.usb/power/control; echo on > "$P/soc@0:usb@11110000/power/control"; sleep 10
    sag "Notschalter: $(zust)"; bild "nach Fehlschlag"
    [ "$(cat /sys/class/udc/*/state)" = configured ] || { sag "kein USB -> Neustart"; echo b > /proc/sysrq-trigger; }
    exit 1
  fi
  sleep 5
done
sag fertig
