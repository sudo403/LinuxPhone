#!/bin/sh
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
# deep-ntfy.sh <thema> <s>: echter deep-Schlaf mit RTC-Sicherung nach <s> s; weckt eine ntfy-Nachricht (WLAN-Daten) früher? als root
L=/var/tmp/deep-ntfy.log; T=$1; S=${2:-90}
rm -f /var/tmp/ntfy-abo.log
su user -c "python3 /var/tmp/ntfy-abo.py $T" & A=$!
for w in $(seq 1 20); do grep -q "open" /var/tmp/ntfy-abo.log 2>/dev/null && break; sleep 1; done
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
for w in $(seq 1 20); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
n0=$(dmesg | grep -c 'gs101-sleep: aufgewacht'); f0=$(cat /sys/power/suspend_stats/fail)
t0=$(date +%s); echo "== $(date +%T) $(uname -v | cut -d' ' -f1) Einschlafen, RTC-Sicherung ${S} s, Abo: $(tail -1 /var/tmp/ntfy-abo.log)" >> $L; sync
rtcwake -m no -s $S >/dev/null 2>&1; systemctl suspend; sleep 6
t1=$(date +%s)
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf; echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
sleep 6
{ echo "  wach nach $((t1 - t0 - 6)) s (Wanduhr), deep-Eintritte +$(( $(dmesg | grep -c 'gs101-sleep: aufgewacht') - n0 )), Fehlversuche +$(( $(cat /sys/power/suspend_stats/fail) - f0 ))"
  dmesg | grep -E "gs101-sleep: aufgewacht" | tail -1 | sed 's/^/  /'
  grep -E "wlan_oob_irq_wake|s2mpg10-rtc" /sys/kernel/debug/wakeup_sources | awk '{print "  " $1, "aktiv", $2, "geweckt", $4}'
  sed 's/^/  abo: /' /var/tmp/ntfy-abo.log | tail -4; echo ende; } >> $L; sync
kill $A 2>/dev/null; pkill -u user -f "[n]tfy-abo.py"
