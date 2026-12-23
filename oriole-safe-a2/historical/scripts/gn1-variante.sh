#!/bin/sh
# K.6c: GN1 (2032x1536 + PD-Kanal 2016x384 auf VC 1) mit Diagnose-Parametern
# des Testkernels aufnehmen und die Zeilenlänge prüfen (2032 Byte = 8 Bit je
# Pixel, 2540 Byte = RAW10). Aufruf als root: gn1-variante.sh [param=wert]...
P=/sys/module/gs101_csis/parameters; D=/sys/kernel/debug/gs101-csis
media-ctl -l '"imx386 2-001a":0 -> "gs101-csis":0[0]' 2>/dev/null
media-ctl -l '"imx355 1-001a":0 -> "gs101-csis":0[0]' 2>/dev/null
media-ctl -l '"s5kgn1 0-003d":0 -> "gs101-csis":0[1]'
SD=$(media-ctl -e "s5kgn1 0-003d")
v4l2-ctl -d $SD --set-subdev-fmt pad=0,width=${GN1_W:-2032},height=${GN1_H:-1536} >/dev/null
echo 1000000 > $P/sturm; echo 2016 > $P/ch1_w; echo 384 > $P/ch1_h; echo 1 > $P/ch1_vc; echo 43 > $P/ch1_dt
for a in "$@"; do echo "${a#*=}" > "$P/${a%%=*}"; done
devmem2 0x1e08104c w 4 >/dev/null		# CSIS-Bus 465 MHz (CAM-Stufe L2)
echo 1 > $D/reset_counters
echo 1 > $D/capture; rc=$?
cat $D/frame > /tmp/gn1-var.raw
devmem2 0x1e08104c w 5 >/dev/null
python3 - "$rc" "$(sed -n '/^INT0/p' $D/counters | tr '\n' ' ')" "$(sed -n 's/.*, \([0-9]*\)x\([0-9]*\), Stride \([0-9]*\).*/\1 \2 \3/p' $D/dma_counters)" <<'E'
import sys
d = open("/tmp/gn1-var.raw", "rb").read()
w, h, S = map(int, sys.argv[3].split())
print(w, "x", h, "Stride", S, end=" | ")
row = d[(h // 2) * S:(h // 2) * S + S]
n = len(row.rstrip(b"\0"))
print("rc", sys.argv[1], "| Bytes/Zeile", n, "| Pos-Mittel",
      [round(sum(row[k:n:5]) / max(1, len(row[k:n:5])), 1) for k in range(5)], "|", sys.argv[2])
E
# Vorgaben zurück
echo 2 > $P/pixel_mode; echo 0 > $P/cmn_xor; echo 0 > $P/ch0_or; echo 0xffffffff > $P/sys488; echo 7 > $P/sc_con0; echo 7 > $P/wdma_fmt
