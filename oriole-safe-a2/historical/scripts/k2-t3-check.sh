#!/bin/sh
# K.2 Task 3/4: Stream auf dem DT-Link (4) 1 s, Bildzähler >= 25 und Domäne danach aus. OK/FEHLER.
out=$(printf '%s\n' "${PIXEL6_SUDO_PW:?PIXEL6_SUDO_PW setzen (sudo-Passwort des Handys)}" | ssh -o BatchMode=yes user@172.16.42.1 'sudo -S sh -c "
D=/sys/kernel/debug/gs101-csis
echo 1 > \$D/stream || { echo FEHLER: Start; exit 1; }
sleep 1; n=\$(grep -o \"FRM_CNT_CH0 [0-9]*\" \$D/counters | cut -d\" \" -f2); l=\$(grep -o \"Link [0-9]\" \$D/counters | head -1)
echo 0 > \$D/stream
p=\$(grep -E \"^csis \" /sys/kernel/debug/pm_genpd/pm_genpd_summary | tr -s \" \" | cut -d\" \" -f2)
[ \"\${n:-0}\" -ge 25 ] && [ \"\$p\" = off-0 ] && echo OK: \$l, \$n Bilder/s, Domäne \$p || echo FEHLER: \$l, \$n Bilder, Domäne \$p
" 2>&1' | grep -v "^\[sudo")
echo "$out"
case "$out" in OK:*) exit 0;; *) exit 1;; esac
