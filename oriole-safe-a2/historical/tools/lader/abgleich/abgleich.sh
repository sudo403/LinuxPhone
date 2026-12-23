#!/bin/sh
# Vergleicht unseren Ladealgorithmus (max77759_msc.c) mit Googles msc_logic() auf dem Rechner, mit der Ladetabelle des
# Stock-Gerätebaums. Aufruf: abgleich.sh ORDNER-MIT-max77759_msc.c STOCK-OVERLAY.dts [Verläufe]
set -e
H=$(dirname "$(readlink -f "$0")"); K=$(readlink -f "$1"); D=$(readlink -f "$2"); W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
python3 "$H/ausschneiden.py" "$H/../../../quellen/gm-bms-6.1" > "$W/google.inc"
python3 - "$D" > "$W/eigenschaften.inc" <<'PY'
import re, sys
t = open(sys.argv[1]).read()
k = t[t.index("google,battery {"):]
lsn = k[k.index("google,batt-id-3-lsn {"):]
def w(b, n):
    m = re.search(re.escape(n) + r" = <([^>]*)>;", b)
    return [int(x, 0) for x in m.group(1).split()] if m else None
for n in ("chg-temp-limits", "chg-cv-limits", "chg-cc-limits", "chg-battery-capacity", "fv-uv-resolution", "fv-uv-margin-dpct",
          "cv-range-accuracy", "cv-otv-margin", "cv-debounce-cnt", "cv-tier-ov-cnt", "cv-tier-switch-cnt"):
    v = w(k, "google," + n); print('{ "google,%s", %d, { %s } },' % (n, len(v), ", ".join(map(str, v))))
for n in ("aafv-ref-cycles", "aafv-ref-offset"):
    v = w(lsn, "google," + n); print('{ "google,%s", %d, { %s } },' % (n, len(v), ", ".join(map(str, v))))
PY
mkdir -p "$W/linux"; for h in types kernel math minmax property string; do echo '#include "ersatz.h"' > "$W/linux/$h.h"; done
${CC:-gcc} -O1 -g -Wall -Wno-unused-function -Wno-unused-variable -Wno-unused-but-set-variable -fsanitize=address,undefined \
	-I"$W" -I"$H" -I"$K" -o "$W/vergleich" "$H/vergleich.c" "$H/eigenschaften.c" "$K/max77759_msc.c"
"$W/vergleich" ${3:-20000}
