#!/bin/sh
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
# deep-ohne-aoc.sh: ein deep-Schlaf (RTC 25 s) und davor/danach die Spuren, die einen Firmware-Absturz
# überleben könnten: PMU RST_STAT (0x3b44/48), HCU_R0–3/SP/PC des APM-Kerns (0x3b00–0x3b18), MIF/TOP_STATES,
# ACPM-Zähler. Gedacht für den Lauf OHNE AoC (vorher: systemctl mask oriole-audio; reboot), bei dem die
# Firmware in der MIF-Abschaltung absichtlich abstürzt (S.2.3).
#   sudo systemd-run --on-active=3 /home/user/kt/deep-ohne-aoc.sh        ein Schlafversuch
#   … deep-ohne-aoc.sh "usb wlan"   vor dem Schlaf USB-Controller abhängen (exynos-dwc3 unbind) und/oder WLAN samt
#                                    PCIe-Link und Chip abschalten, danach wieder herstellen (Ja/Nein-Versuch: ruhen die Busblöcke?)
#   sudo /home/user/kt/deep-ohne-aoc.sh nur                              nur die Spuren ins Protokoll (nach dem Neustart)
# Protokoll: /var/tmp/deep-ohne-aoc.log
L=/var/tmp/deep-ohne-aoc.log; R=/sys/kernel/debug/regmap/17460000.system-controller-pmu_regs/registers
K=/home/user/kt
spur() { echo "-- $1 $(date +%T) up $(cut -d. -f1 /proc/uptime)s aoc=$(systemctl is-active oriole-audio 2>/dev/null)" >> $L
  grep -E '^(3b0[0-9a-f]|3b1[48]|3b4[048]|380[48]|390[48]|382[04]): ' $R | tr '\n' ' ' >> $L; echo >> $L
  python3 $K/acpm-flexpmu.py kurz >> $L 2>&1; python3 $K/acpm-sram.py lies 25e30 12 | tr '\n' ' ' >> $L; echo >> $L; sync; }
echo "== $(date '+%F %T') $(uname -v | cut -d' ' -f1)" >> $L
[ "$1" = nur ] && { spur "nur"; exit 0; }
W=/sys/kernel/debug/pcie-gs101/wlan; U=/sys/bus/platform/drivers/exynos-dwc3; UD=soc@0:usb@11110000
echo "Abschalten: ${1:-nichts}" >> $L
case " $1 " in *" wlan "*) rmmod bcmdhd4389; echo aus > $W; echo chip-aus > $W; tr '\n' ' ' < $W >> $L; echo >> $L;; esac
case " $1 " in *" usb "*) echo $UD > $U/unbind; sleep 2; echo "udc: $(ls /sys/class/udc | tr '\n' ' ')" >> $L;; esac
spur "vor deep"
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
for w in $(seq 1 20); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "schlafe $(date +%T)" >> $L; sync
rtcwake -m no -s 25 >/dev/null 2>&1; systemctl suspend; sleep 12
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf; echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
dmesg | grep -iE "gs101-sleep|PM: suspend (entry|exit)" | tail -3 | sed 's/^/  /' >> $L
spur "nach deep (überlebt)"
case " $1 " in *" usb "*) echo $UD > $U/bind; sleep 3; echo "udc wieder: $(ls /sys/class/udc | tr '\n' ' ')" >> $L;; esac
case " $1 " in *" wlan "*) echo chip-an > $W; echo an > $W; sleep 1; modprobe bcmdhd4389; tr '\n' ' ' < $W >> $L; echo >> $L;; esac
echo fertig >> $L; sync
# Kommt USB nicht wieder (kein UDC), Neustart – sonst wäre das Handy ohne SSH
case " $1 " in *" usb "*) sleep 5; [ -n "$(ls /sys/class/udc)" ] || systemctl reboot;; esac
