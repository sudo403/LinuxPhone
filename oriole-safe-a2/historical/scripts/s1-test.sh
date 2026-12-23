#!/bin/sh
# s1-test.sh – Pixel 6 (S.1): Suspend-Tests als root, Ergebnisse nach /var/tmp/s1-test.log
# Aufruf: s1-test.sh pmtest <stufe>      (freezer|devices|platform, state=freeze)
#         s1-test.sh zyklen <anzahl> <s> [wach-s] (rtcwake -m freeze, danach wach-s wach, Standard 8)
#         s1-test.sh systemd <anzahl> <s> [wach-s] (systemctl suspend mit RTC-Wecker, Hooks greifen)
#         s1-test.sh wecker <runden> <s> [wach-s] [wege] [anzeige] (je Runde die Wege, Standard "a b c";
#                    „anzeige“: nach jedem Aufwachen Display per virtueller Power-Taste an und wieder aus)
L=/var/tmp/s1-test.log
zustand() {
	# S.1b: Adresse und NM-Aktivierungen von wlan0 (steigt die Zahl, hat NM neu verbunden)
	echo "  WLAN: $(nmcli -t -f DEVICE,STATE dev 2>/dev/null | grep ^wlan0: | cut -d: -f2)" \
	     "$(ip -4 -o addr show wlan0 2>/dev/null | awk '{print $4}')" \
	     "NM-Akt $(journalctl -b -q --no-pager -u NetworkManager 2>/dev/null | grep -c 'device (wlan0): state change: .*-> activated')" \
	     "Display: $(cat /sys/class/drm/card*-DSI-1/dpms)" \
	     "Module: $(lsmod | grep -c -E '^(bcmdhd4389|pcie_gs101|hci_uart|bcm47765) ')" \
	     "decon-timeouts: $(grep timeouts /sys/kernel/debug/gs101-drm/decon 2>/dev/null | awk '{print $2}')" >> $L
}
case "$1" in
pmtest)
	echo "$(date +%T) pm_test=$2 START" >> $L; zustand; sync; sleep 1
	echo "$2" > /sys/power/pm_test
	echo freeze > /sys/power/state; rc=$?
	echo none > /sys/power/pm_test
	echo "$(date +%T) pm_test=$2 ENDE rc=$rc" >> $L; sleep 5; zustand; sync ;;
zyklen)
	i=1
	while [ $i -le "$2" ]; do
		echo "$(date +%T) Zyklus $i START" >> $L; zustand; sync
		rtcwake -m freeze -s "$3" >/dev/null 2>&1; rc=$?
		echo "$(date +%T) Zyklus $i ENDE rc=$rc Weckgrund: $(cat /sys/power/pm_wakeup_irq 2>/dev/null)" >> $L
		sleep "${4:-8}"; zustand; sync
		i=$((i + 1))
	done ;;
systemd)
	# Alltagsweg: logind → NetworkManager-Schlaf → systemd-sleep-Hook (oriole-s2idle).
	# Achtung: Offene SSH-Sitzungen halten einen Block-Inhibitor (rc≠0, „verweigert“).
	S=/sys/power/suspend_stats
	i=1
	while [ $i -le "$2" ]; do
		echo "$(date +%T) Zyklus $i START (systemd)" >> $L; zustand; sync
		n0=$(cat $S/success); f0=$(cat $S/fail)
		rtcwake -m no -s "$3" >/dev/null 2>&1
		systemctl suspend; rc=$?
		t=0
		while [ $rc -eq 0 ] && [ $t -lt 180 ] && [ "$(cat $S/success)" = "$n0" ] && [ "$(cat $S/fail)" = "$f0" ]; do
			sleep 1; t=$((t + 1))
		done
		echo "$(date +%T) Zyklus $i ENDE rc=$rc ok=$(($(cat $S/success) - n0)) fail=$(($(cat $S/fail) - f0)) Weckgrund: $(cat /sys/power/pm_wakeup_irq 2>/dev/null)" >> $L
		sleep "${4:-8}"; zustand; sync
		i=$((i + 1))
	done ;;
wecker)
	# Weckwege vergleichen (Tests K/L): a = rtcwake -m freeze (hält /dev/rtc0 offen),
	# sonst Wecker per rtcwake -m no und dann: b = echo freeze, c = systemctl suspend
	# (logind + systemd-sleep), d = user.slice einfrieren + echo freeze, e = systemd-sleep
	# direkt (ohne logind), f = echo mem, g = echo freeze und C2 sofort danach an (wie der
	# Hook), p = wie b, Nutzer drückt vor dem Wecker Power. C2 vor jedem Weg aus (Hook
	# schaltet es nach c/e an). ENDE zählt RTC- und Power-IRQs. Wachphase: alle 5 s
	# MCT-Wecktimer je CPU und C2-Eintritte ins Log (mit sync).
	S=/sys/power/suspend_stats
	alarme() { awk '/rtc-alarm0/ { s = 0; for (k = 2; k <= 9; k++) s += $k; print s }' /proc/interrupts; }
	power() { awk '/KEY_POWER/ { s = 0; for (k = 2; k <= 9; k++) s += $k; print s }' /proc/interrupts; }
	# IRQ-Summen ohne Zeitgeber/IPIs/PCIe-Datenverkehr (dhdpcie_host_wake bleibt sichtbar);
	# Vergleich vorher/nachher zeigt die weckende Leitung
	irqs() { awk '$1 ~ /^[0-9]+:$/ && !/arch_timer|mct_tick|ufs|dwc3|dhdpcie:|IPI/ { s = 0; for (k = 2; k <= 9; k++) s += $k; n = $NF; for (k = 11; k < NF; k++) n = $k " " n; print $1, s, $NF }' /proc/interrupts; }
	mct() { awk '/mct_tick/ { n = substr($NF, 9) + 2; printf "%s ", $n }' /proc/interrupts; }
	c2n() { cat /sys/devices/system/cpu/cpu*/cpuidle/state1/usage | awk '{ s += $1 } END { print s }'; }
	dpms() { cat /sys/class/drm/card*-DSI-1/dpms; }
	fc() { cat /sys/bus/platform/devices/1c300000.display-controller/frame_count; }
	taste() { python3 /var/tmp/power-taste.py; }	# Gerät anlegen + Druck ≈ 3 s
	i=1
	while [ $i -le "$2" ]; do
		for w in ${5:-a b c}; do
			[ "$6" = anzeige ] && [ "$(dpms)" = On ] && { taste; sleep 2; }	# Schlaf mit Display aus
			echo "$(date +%T) Runde $i Weg $w START" >> $L; zustand
			for d in /sys/devices/system/cpu/cpu*/cpuidle/state1/disable; do echo 1 > "$d"; done
			n0=$(cat $S/success); f0=$(cat $S/fail); a0=$(alarme); p0=$(power)
			irqs > /run/s1-irq-vorher
			if [ $w != a ]; then
				rtcwake -m no -s "$3" >/dev/null 2>&1
				echo "  wakealarm $(cat /sys/class/rtc/rtc0/wakealarm) jetzt $(date +%s)" >> $L
			fi
			sync
			case $w in
			a) rtcwake -m freeze -s "$3" >/dev/null 2>&1; rc=$? ;;
			b|p) echo freeze > /sys/power/state; rc=$? ;;
			d)	systemctl freeze user.slice
				echo freeze > /sys/power/state; rc=$?
				systemctl thaw user.slice ;;
			e) /usr/lib/systemd/systemd-sleep suspend; rc=$? ;;
			f) echo mem > /sys/power/state; rc=$? ;;
			g)	echo freeze > /sys/power/state; rc=$?
				for d in /sys/devices/system/cpu/cpu*/cpuidle/state1/disable; do echo 0 > "$d"; done ;;
			c)	systemctl suspend; rc=$?
				t=0
				while [ $rc -eq 0 ] && [ $t -lt 180 ] && [ "$(cat $S/success)" = "$n0" ] && [ "$(cat $S/fail)" = "$f0" ]; do
					sleep 1; t=$((t + 1))
				done ;;
			esac
			echo "$(date +%T) Runde $i Weg $w ENDE rc=$rc ok=$(($(cat $S/success) - n0)) fail=$(($(cat $S/fail) - f0)) Weckgrund: $(cat /sys/power/pm_wakeup_irq 2>/dev/null) rtc-alarm0 +$(($(alarme) - a0)) Power +$(($(power) - p0))" >> $L
			irqs | awk 'NR == FNR { v[$1] = $2; next } $2 != v[$1] { printf "  IRQ %s %s +%d\n", $1, $3, $2 - v[$1] }' /run/s1-irq-vorher - >> $L
			if [ "$6" = anzeige ]; then
				sync; sleep 4
				# Nach systemctl suspend schaltet Phosh das Display selbst ein
				if [ "$(dpms)" = On ]; then v="Phosh"; else v="Taste"; taste; sleep 4; fi
				echo "  Display an ($v): $(dpms) Bilder $(fc)" >> $L; sync
				taste; sleep 2
				echo "  Display aus: $(dpms)" >> $L; sync
			fi
			t=0
			while [ $t -lt "${4:-8}" ]; do
				echo "  +${t}s mct $(mct)C2 $(c2n)" >> $L; sync
				sleep 5; t=$((t + 5))
			done
			zustand; sync
		done
		i=$((i + 1))
	done ;;
esac
