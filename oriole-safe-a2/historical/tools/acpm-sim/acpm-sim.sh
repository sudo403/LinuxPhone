#!/bin/sh
# acpm-sim.sh <Linux-Baum> [Git-Stand]: die Sendefunktionen aus exynos-acpm.c unverändert im Userspace gegen eine nachgebildete
# ACPM-Firmware laufen lassen (sie bleibt bei voller Antwortschlange stehen, wie im Dekompilat FUN_00007c84).
# Fünf Threads (Takte) setzen Raten ohne Pause und fragen ab und zu zurück. Mit SAN=thread|address|undefined unter dem Prüfer von GCC.
K=${1:?Linux-Baum fehlt}; G=${2:-HEAD}; H=$(cd "$(dirname "$0")" && pwd); D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
git -C "$K" show "$G:drivers/firmware/samsung/exynos-acpm.c" > "$D/a.c" && git -C "$K" show "$G:drivers/firmware/samsung/exynos-acpm.h" > "$D/a.h" || exit 2
{ echo '#include "stubs.h"'; sed -n '/^struct acpm_xfer {/,/^};/p' "$D/a.h"
  grep -E '^#define ACPM_(PROTOCOL_SEQNUM|POLL_TIMEOUT_US|TX_TIMEOUT_US)' "$D/a.c"
  sed -n '/^struct acpm_queue {/,/^#define handle_to_acpm_info/p' "$D/a.c"
  sed -n '/^static void acpm_get_saved_rx/,/^int acpm_do_xfer/p' "$D/a.c" | sed '$d'
  sed -n '/^int acpm_do_xfer/,/^}/p' "$D/a.c"
  grep -q nowait "$D/a.h" && echo '#define MIT_NOWAIT'
  grep -q nowait_id "$D/a.h" && echo '#define MIT_ID'
  cat "$H/sim.c"; } > "$D/alles.c"
gcc -O2 -g -w ${SAN:+-fsanitize=$SAN} -I"$H" -o "$D/sim" "$D/alles.c" -lpthread || exit 2
for l in ${LAENGEN:-3 4 8 16 32}; do for n in ${ARTEN:-0 1 2}; do timeout 60 "$D/sim" $l $n ${S:-1} $LANGSAM 2>&1 | grep -E "^Länge|SUMMARY|dev_err|WARN " | sort | uniq -c | sed "s,^ *1 ,,"; done; done
