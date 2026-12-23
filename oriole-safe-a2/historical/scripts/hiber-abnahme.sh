#!/bin/sh
# hiber-abnahme.sh <Teil> [n]: Abnahme Hibernation-Plan Schritt 4 (Kernel ab r279), als root per systemd-run
# (für "deep" nach dem Abmelden: sshd hält sonst eine Schlafsperre). Protokoll /var/tmp/hiber-abnahme.log.
#   regress [n]  Schalter 0 (wie bis r278): n× Display aus/an per virtueller Power-Taste (Vorgabe 10); nach „aus“
#                Gate-Zähler der DPU-Takte und Domänen, nach „an“ Zustände und Bildzähler.
#   deep [n]     Schalter 0: n× deep (RTC 20 s, Display aus, Vorgabe 3), danach Gate-Zähler und Display aus/an.
#   hiber0 [n]   Schritt 5: wie hiber, aber pd_keep=0 (Domänen aus in der Hibernation), dazu Helligkeit ±1 in der
#                Hibernation und Zählung „failed: -110“ (exynos-pd). Keine /dev/mem-Skripte daneben!
#   hiber [n]    hibernation=1 und pd_keep=1 (Plan: erste Abnahme mit gehaltenen Domänen): Display an, n× ein Commit
#                per Lautstärke-Taste (Phosh zeigt das OSD, auf und wieder ab), danach Zähler; zweimal Display
#                aus/an aus der Hibernation; am Ende beide Schalter zurück.
# Sicher bei Display aus: nur gs101-drm-debugfs, frame_count (prüft die Domäne) und clk_enable_count, nie Register.
L=/var/tmp/hiber-abnahme.log; T=${1:-regress}; N=${2:-}
DD=/sys/kernel/debug/gs101-drm; CK=/sys/kernel/debug/clk; PM=/sys/module/gs101_drm/parameters
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1); F=/sys/bus/platform/devices/1c300000.display-controller/frame_count
GATES="gout_dpu_dpu_pclk gout_dpu_clk_dpu_busp_clk gout_dpu_clk_dpu_busd_clk gout_dpu_dpuf_aclk_dma gout_dpu_dpuf_aclk_dpp"
log() { echo "$*" >> $L; }
taste() { python3 /home/user/kt/power-taste.py > /dev/null 2>&1; }
gates() { s=""; for g in $GATES; do s="$s $(cat $CK/$g/clk_enable_count 2>/dev/null || echo ?)"; done; echo "$s"; }
domaenen() { awk '$1=="dpu"||$1=="disp"{printf "%s=%s ", $1, $2}' /sys/kernel/debug/pm_genpd/pm_genpd_summary; }
zustand() { log "  dpms $(cat $D), Bild $(cat $F), Gates$(gates), $(domaenen)"
	log "  $(grep -m1 -E '^Zustand' $DD/decon | tr -s ' ') | DSIM $(grep -m1 -E '^Zustand' $DD/dsim | tr -s ' ')"
	log "  $(grep -m1 'Runtime-PM' $DD/dsim | tr -s ' ')"; }
an() { grep -q On $D || { taste; sleep 4; }; }
aus() { grep -q Off $D || { taste; sleep 4; }; }
# Phosh-OSD als Commit-Quelle: Lautstärke auf und wieder ab (Pegel bleibt gleich)
lautstaerke() { python3 - <<'PY'
import fcntl, os, struct, time
fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
fcntl.ioctl(fd, 0x40045564, 1)
for k in (115, 114):
	fcntl.ioctl(fd, 0x40045565, k)
fcntl.ioctl(fd, 0x405C5503, struct.pack('<HHHH80sI', 0x06, 0x1d6b, 0x0001, 1, b'oriole-test-lautstaerke', 0))
fcntl.ioctl(fd, 0x5501)
time.sleep(0.5)
def ev(t, c, v):
	n = time.time(); os.write(fd, struct.pack('<qqHHi', int(n), int(n % 1 * 1e6), t, c, v))
for k in (115, 114):
	ev(1, k, 1); ev(0, 0, 0); time.sleep(0.05); ev(1, k, 0); ev(0, 0, 0); time.sleep(0.4)
time.sleep(0.3)
fcntl.ioctl(fd, 0x5502); os.close(fd)
PY
}
J0=$(date '+%F %T')
log "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Teil $T, hibernation $(cat $PM/hibernation 2>/dev/null) pd_keep $(cat $PM/pd_keep)"
case $T in
regress)
	for i in $(seq 1 ${N:-10}); do
		aus; sleep 2; log "- $i aus"; zustand
		an; sleep 2; log "- $i an"; zustand
	done ;;
deep)
	for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
	aus; sleep 3; log "- vor deep"; zustand
	for i in $(seq 1 ${N:-3}); do
		s0=$(cat /sys/power/suspend_stats/success); rtcwake -m no -s 20 > /dev/null 2>&1; systemctl suspend
		for w in $(seq 1 60); do [ $(cat /sys/power/suspend_stats/success) -gt $s0 ] && break; sleep 1; done
		sleep 3; log "- deep $i: Schlaf +$(( $(cat /sys/power/suspend_stats/success) - s0 )), $(dmesg | grep 'gs101-sleep: aufgewacht' | tail -1 | cut -c1-90)"
		zustand
	done
	an; sleep 3; log "- an nach deep"; zustand ;;
hiber)
	echo 1 > $PM/pd_keep; echo 1 > $PM/hibernation
	an; sleep 5; log "- an, 5 s Stillstand"; zustand; sed 's/^/    /' $DD/hibernation >> $L
	for i in $(seq 1 ${N:-20}); do
		lautstaerke; sleep 2
		# ab r280 bleibt DPMS in der Hibernation „On“ (Legacy-Wert, den der Einschlafdienst liest)
		grep -q "in Hibernation" $DD/hibernation && ! grep -q On $D && log "  FEHLER: DPMS $(cat $D) in der Hibernation"
		[ $((i % 5)) -eq 0 ] && { log "- OSD $i"; zustand; grep -E '^(Zustand|Eintritte|Austritte|Fehler|EBUSY)' $DD/hibernation | tr -s ' ' | sed 's/^/    /' >> $L; }
	done
	for i in 1 2; do
		aus; sleep 3; log "- aus aus der Hibernation ($i)"; zustand
		an; sleep 5; log "- wieder an ($i)"; zustand
	done
	sed 's/^/    /' $DD/hibernation >> $L
	echo 0 > $PM/hibernation; echo 0 > $PM/pd_keep; sleep 1
	log "- Schalter zurück"; zustand ;;
hiber0)
	# Schritt 5: Domänen aus in der Hibernation (pd_keep bleibt 0, Schalter nie in der Hibernation umlegen)
	[ "$(cat $PM/pd_keep)" = N ] || { log "pd_keep ist gesetzt – Abbruch"; exit 1; }
	B=/sys/class/backlight/s6e3fc3/brightness
	an; echo 1 > $PM/hibernation; sleep 5; log "- an, 5 s Stillstand"; zustand
	log "  $(grep -E '^(Domäne|CMU_DISP)' $DD/decon | tr -s ' ' | tr '\n' ' ')"
	for i in $(seq 1 ${N:-20}); do
		lautstaerke; sleep 2
		grep -q "in Hibernation" $DD/hibernation && ! grep -q On $D && log "  FEHLER: DPMS $(cat $D) in der Hibernation"
		if [ $((i % 5)) -eq 0 ]; then
			log "- OSD $i"; zustand; grep -E '^(Zustand|Eintritte|Austritte|Fehler)' $DD/hibernation | tr -s ' ' | sed 's/^/    /' >> $L
			# Helligkeit in der Hibernation: DSI-Befehl weckt DSIM, Domänen und DECON-Takte über den Gerätelink
			b=$(cat $B); echo $((b > 10 ? b - 1 : b + 1)) > $B; sleep 0.3; echo $b > $B; sleep 1
			log "  Helligkeit $b → ±1 → $(cat $B), $(domaenen)$(grep -E '^Rettungen' $DD/dsim | tr -s ' ')"
		fi
	done
	for i in 1 2; do
		aus; sleep 3; log "- aus aus der Hibernation ($i)"; zustand
		an; sleep 5; log "- wieder an ($i)"; zustand
	done
	sed 's/^/    /' $DD/hibernation >> $L
	log "  $(grep -E '^(Domäne|CMU_DISP)' $DD/decon | tr -s ' ' | tr '\n' ' ')"
	echo 0 > $PM/hibernation; sleep 1
	log "- Schalter zurück"; zustand
	log "  exynos-pd -110: $(journalctl -k --since "$J0" --no-pager | grep -c 'failed: -110')" ;;
*) log "unbekannter Teil $T"; exit 1 ;;
esac
log "--- Kernel-Meldungen der Anzeige seit $J0"
journalctl -k --since "$J0" --no-pager -o short-monotonic | grep -iE "gs101-(dsim|decon|dpp|drm)|hiber|dsi|panel|fehl|error|warn|timeout|Rettung" | \
	grep -vE "wake (en|dis)abled" | cut -c1-200 | tail -40 >> $L
log "=== fertig $(date +%T)"; sync
