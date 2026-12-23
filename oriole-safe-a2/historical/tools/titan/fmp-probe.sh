#!/bin/sh
# Verschlüsselung V4: rechnet FMP (UFS-Controller) dasselbe wie dm-crypt?  Als root, Kernel ab r327.
#
# Testbereich ohne freie Partition: eine Datei in der Wurzel (echte Daten, keine „unwritten“-Bereiche); ihre Blöcke
# werden per dm-linear DIREKT auf /dev/sda27 abgebildet (FMP braucht den Weg ohne Loop-Gerät). Bevor irgendetwas
# geschrieben wird, muss die Abbildung byte-genau den Dateiinhalt liefern – sonst Abbruch (falsche Rechnung hätte
# sonst die Wurzel beschädigt).
#
#   fmp-probe.sh anlegen [MiB]   Datei schreiben, Abbildung prüfen (nur lesend auf sda27)
#   fmp-probe.sh pruefen         Software (crypt) gegen FMP (inlinecrypt), beide Richtungen
#   fmp-probe.sh runde N         Schreiben über FMP, Lesen über FMP und Software (für deep-Zyklen dazwischen)
#   fmp-probe.sh tempo           Durchsatz crypt gegen inlinecrypt (je 256 MiB lesen/schreiben, direkt)
#   fmp-probe.sh abbauen         Abbildungen entfernen (Datei bleibt; löschen erst danach mit rm)
set -eu
D=/var/tmp/fmp-probe
K=/run/fmp-probe.key
P=/dev/sda27
PSTART=$(cat /sys/block/loop0/loop0p2/start)   # Wurzel-Partition innerhalb von userdata, 512-Byte-Sektoren
log() { echo "fmp-probe: $*"; }
ms() { awk '{ printf "%d", $1 * 1000 }' /proc/uptime; }   # busybox-date kennt kein %N

tabelle() {   # dm-linear-Tabelle aus filefrag (512-Byte-Einheiten)
	filefrag -e -b512 "$D" | awk -v ps="$PSTART" -v dev="$P" '
		/^ *[0-9]+:/ {
			gsub(/\.\./, " "); gsub(/:/, " ");
			lo=$2; po=$4; n=$6;
			if ($0 ~ /unwritten/) { print "UNWRITTEN"; exit 1 }
			printf "%d %d linear %s %d\n", lo, n, dev, ps + po
		}'
}

sektoren() { echo $(( $(stat -c %s "$D") / 512 )); }

linear() {
	dmsetup info fmp-lin >/dev/null 2>&1 && return 0
	t=$(tabelle)
	case "$t" in *UNWRITTEN*) log "Datei hat unwritten-Bereiche"; exit 1;; esac
	echo "$t" | dmsetup create fmp-lin --readonly
	echo 3 > /proc/sys/vm/drop_caches
	if ! cmp -s /dev/mapper/fmp-lin "$D"; then
		dmsetup remove fmp-lin; log "ABBILDUNG FALSCH – nichts geschrieben"; exit 1
	fi
	dmsetup remove fmp-lin
	echo "$t" | dmsetup create fmp-lin
	log "Abbildung geprüft: $(echo "$t" | wc -l) Bereiche, $(sektoren) Sektoren"
}

schluessel() { [ -s $K ] || od -An -N64 -tx1 /dev/urandom | tr -d ' \n' > $K; chmod 600 $K; }

auf() {   # auf NAME crypt|inlinecrypt
	dmsetup remove "$1" 2>/dev/null || true
	echo "0 $(sektoren) $2 aes-xts-plain64 $(cat $K) 0 /dev/mapper/fmp-lin 0 2 sector_size:4096 iv_large_sectors" |
		dmsetup create "$1"
}

ab() { dmsetup remove "$1" 2>/dev/null || true; }

case "${1:-}" in
anlegen)
	[ -e "$D" ] && { log "$D gibt es schon"; exit 1; }
	dd if=/dev/urandom of="$D" bs=1M count="${2:-256}" conv=fsync status=none
	linear
	;;
pruefen)
	linear; schluessel
	cat /sys/block/sda/queue/crypto/modes/* >/dev/null 2>&1 && ls /sys/block/sda/queue/crypto/modes/ | sed 's/^/fmp-probe: sda kann /'
	dd if=/dev/urandom of=/run/fmp-a bs=1M count=64 status=none; dd if=/dev/urandom of=/run/fmp-b bs=1M count=64 status=none
	# 1. Software schreibt, FMP liest
	auf fmp-sw crypt
	dd if=/run/fmp-a of=/dev/mapper/fmp-sw bs=1M oflag=direct conv=fsync status=none
	ab fmp-sw; auf fmp-hw inlinecrypt
	echo 3 > /proc/sys/vm/drop_caches
	dd if=/dev/mapper/fmp-hw bs=1M count=64 iflag=direct status=none | cmp -s - /run/fmp-a &&
		log "1 crypt→inlinecrypt gleich" || { log "1 crypt→inlinecrypt UNGLEICH"; ab fmp-hw; exit 1; }
	# 2. FMP schreibt, Software liest; Rohdaten dürfen nicht der Klartext sein
	dd if=/run/fmp-b of=/dev/mapper/fmp-hw bs=1M oflag=direct conv=fsync status=none
	ab fmp-hw
	dd if=/dev/mapper/fmp-lin bs=1M count=1 iflag=direct status=none | cmp -s - /run/fmp-b &&
		{ log "2 ROHDATEN = KLARTEXT (FMP verschlüsselt nicht)"; exit 1; }
	auf fmp-sw crypt
	dd if=/dev/mapper/fmp-sw bs=1M count=64 iflag=direct status=none | cmp -s - /run/fmp-b &&
		log "2 inlinecrypt→crypt gleich" || { log "2 inlinecrypt→crypt UNGLEICH"; ab fmp-sw; exit 1; }
	ab fmp-sw; rm -f /run/fmp-a /run/fmp-b
	dmesg | grep -i -E 'fmp|crypto|blk-crypto|inlinecrypt' | tail -5 || true
	;;
runde)
	linear; schluessel
	n=${2:-1}
	dd if=/dev/urandom of=/run/fmp-r bs=1M count=32 status=none
	auf fmp-hw inlinecrypt
	dd if=/run/fmp-r of=/dev/mapper/fmp-hw bs=1M oflag=direct conv=fsync status=none
	dd if=/dev/mapper/fmp-hw bs=1M count=32 iflag=direct status=none | cmp -s - /run/fmp-r || { log "Runde $n: FMP liest falsch"; exit 1; }
	ab fmp-hw; auf fmp-sw crypt
	dd if=/dev/mapper/fmp-sw bs=1M count=32 iflag=direct status=none | cmp -s - /run/fmp-r || { log "Runde $n: crypt liest falsch"; exit 1; }
	ab fmp-sw; rm -f /run/fmp-r
	log "Runde $n gleich"
	;;
tempo)
	linear; schluessel
	for z in crypt inlinecrypt; do
		auf fmp-t $z
		s=$(ms); dd if=/dev/zero of=/dev/mapper/fmp-t bs=1M count=256 oflag=direct conv=fsync status=none; e=$(ms)
		w=$(( 256000 / (e - s + 1) ))
		echo 3 > /proc/sys/vm/drop_caches
		s=$(ms); dd if=/dev/mapper/fmp-t of=/dev/null bs=1M count=256 iflag=direct status=none; e=$(ms)
		r=$(( 256000 / (e - s + 1) ))
		log "$z: schreiben $w MB/s, lesen $r MB/s"
		ab fmp-t
	done
	;;
abbauen)
	for n in fmp-t fmp-sw fmp-hw fmp-lin; do ab $n; done
	rm -f $K /run/fmp-a /run/fmp-b /run/fmp-r
	log "Abbildungen entfernt; Datei $D bleibt (rm erst jetzt)"
	;;
*)
	sed -n '2,13p' "$0"; exit 1
	;;
esac
