#!/bin/sh
# K.2 Task 1: prüft auf dem Handy, dass gs101-csis gebunden ist, die Domäne
# aus ist und an/aus mit lesbarer CSIS-Version funktioniert. Gibt OK/FEHLER aus.
out=$(printf '%s\n' "${PIXEL6_SUDO_PW:?PIXEL6_SUDO_PW setzen (sudo-Passwort des Handys)}" | ssh -o BatchMode=yes user@172.16.42.1 'sudo -S sh -c "
D=/sys/kernel/debug/gs101-csis
[ -e /sys/bus/platform/drivers/gs101-csis/1a440000.csis ] || { echo FEHLER: nicht gebunden; exit 1; }
grep -q \"Domäne aus\" \$D/status || { echo FEHLER: Domäne nicht aus; exit 1; }
echo 1 > \$D/power; v=\$(grep -m1 ^link0 \$D/status | cut -d\" \" -f3); echo 0 > \$D/power
[ \"\$v\" = 0x05040000 ] || { echo FEHLER: Version \$v; exit 1; }
grep -q \"Domäne aus\" \$D/status || { echo FEHLER: Domäne bleibt an; exit 1; }
echo OK: gebunden, Version \$v, Domäne an/aus
" 2>&1' | grep -v "^\[sudo")
echo "$out"
case "$out" in OK:*) exit 0;; *) exit 1;; esac
