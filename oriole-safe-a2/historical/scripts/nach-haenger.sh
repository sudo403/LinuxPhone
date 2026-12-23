#!/bin/sh
# nach-haenger.sh: nach einem erzwungenen Neustart (Hänger, Power ~30 s) die Spuren des vorigen Starts sammeln.
# Nur lesend – außer dem Aufräumen eines unterbrochenen alltag-kabel.sh-Laufs (dessen Sicherungen lagen in /run
# und sind nach dem Neustart weg): SUSPEND_ON_CABLE zurück auf die Vorgabe „nein“, Lader wieder an.
# Aufruf als root (auf dem Handy unter ~/kt/): echo "$PIN" | sudo -S -p "" sh ~/kt/nach-haenger.sh
j() { journalctl -b -1 --no-pager "$@"; }
echo "== $(date '+%F %T') $(uname -v | cut -d' ' -f1), seit dem Start $(cut -d' ' -f1 /proc/uptime) s, Akku $(cat /sys/class/power_supply/max170xx_battery/capacity) %"
journalctl --list-boots --no-pager | tail -3
echo "== alltag-kabel.log (Ende)"; tail -40 /var/tmp/alltag-kabel.log
echo "== vorheriger Start: Schlafphasen"
j -k -o short-unix | awk '/PM: suspend entry/{n++; e=$1} /PM: suspend exit/{x++} END{print n+0 " Eintritte, " x+0 " Austritte, letzter Eintritt " e}'
j -k -o short-precise | grep -E 'PM: suspend (entry|exit)|WAKEUP_STAT|suspend of devices aborted|Some devices failed|Abort|abort' | tail -24
echo "== vorheriger Start: Auffälliges (Kernel)"
j -k -o short-precise | grep -iE 'ufs|ufshcd|scsi|I/O error|blk_update|EXT4|Oops|BUG|panic|watchdog|hung_task|blocked for|rcu.*stall|Call trace|-110|timed? ?out' | tail -80
echo "== vorheriger Start: letzte 120 Kernelzeilen"; j -k -o short-precise | tail -120
echo "== vorheriger Start: letzte 40 Zeilen (alle Einheiten)"; j -o short-precise | tail -40
echo "== Einschlafdienst (vorheriger Start)"; j -u oriole-suspend -o short-precise | tail -15
echo "== weckpakete.log"; ls -l /var/tmp/weckpakete.log 2>&1; tail -5 /var/tmp/weckpakete.log 2>/dev/null
echo "== Absturzbericht des Bootloaders (bldr-log.py)"
[ -f /home/user/kt/bldr-log.py ] && python3 /home/user/kt/bldr-log.py 2>&1 | head -80
echo "== Aufräumen"
grep -q '^SUSPEND_ON_CABLE=yes' /etc/oriole-suspend.conf && sed -i 's/^SUSPEND_ON_CABLE=.*/SUSPEND_ON_CABLE=no/' /etc/oriole-suspend.conf && echo "SUSPEND_ON_CABLE zurück auf nein"
grep '^SUSPEND_ON_CABLE' /etc/oriole-suspend.conf
python3 /var/tmp/lader.py an
