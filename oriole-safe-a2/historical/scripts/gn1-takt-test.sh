#!/bin/sh
# K.6c: GN1-Stream über debugfs bei verschiedenen CSIS-Bustakten (Diagnose).
# Stellt den CSIS-Bus in CMU_TOP auf eine Stufe der Android-DVFS-Domäne CAM
# (ECT im Bootloader, tools/ect/ect_dvfs.py) und zählt die CSIS-Interrupts.
# Aufruf als root: gn1-takt-test.sh <stufe> [sekunden]
#   stufe: 664 | 533 | 465 | 399 (Linux-Vorgabe, keine Android-Stufe) | 332
set -e
D=/sys/kernel/debug/gs101-csis
P=/sys/module/gs101_csis/parameters
case "$1" in
664) MUX=1 DIV=0 ;;	# fout_shared3_pll
533) MUX=3 DIV=0 ;;	# dout_cmu_shared0_div4
465) MUX=4 DIV=0 ;;	# dout_cmu_shared1_div4
399) MUX=5 DIV=0 ;;	# dout_cmu_shared2_div2
332) MUX=1 DIV=1 ;;	# fout_shared3_pll / 2
233) MUX=4 DIV=1 ;;	# dout_cmu_shared1_div4 / 2
134) MUX=5 DIV=2 ;;	# dout_cmu_shared2_div2 / 3
*) echo "Stufe?"; exit 1 ;;
esac
S=${2:-3}

SENSOR=${SENSOR:-s5kgn1 0-003d}
for s in "imx386 2-001a" "imx355 1-001a" "s5kgn1 0-003d"; do
	[ "$s" = "$SENSOR" ] || media-ctl -l "\"$s\":0 -> \"gs101-csis\":0[0]" 2>/dev/null || true
done
media-ctl -l "\"$SENSOR\":0 -> \"gs101-csis\":0[1]"
echo 1000000 > $P/sturm
devmem2 0x1e081844 w $DIV > /dev/null
devmem2 0x1e08104c w $MUX > /dev/null
echo "CMU_TOP CSIS_BUS mux $(devmem2 0x1e08104c w | tail -1 | sed 's/.*: //') div $(devmem2 0x1e081844 w | tail -1 | sed 's/.*: //')"
echo 1 > $D/reset_counters
echo 1 > $D/stream
sleep "$S"
cat $D/counters
echo 0 > $D/stream
# zurück auf die Linux-Vorgabe
devmem2 0x1e08104c w 5 > /dev/null
devmem2 0x1e081844 w 0 > /dev/null
