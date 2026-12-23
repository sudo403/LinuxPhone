#!/bin/sh
# Tests für pmaports/device/testing/device-google-oriole/oriole-mark-boot-successful
# auf dem Host, mit Kopien der gesicherten devinfo (stock/devinfo-backup-2026-10-14.bin,
# Slot a Flags 0x0c = active + fastboot_ok, nicht successful). Kein Gerätezugriff.
#   sh scripts/test-mark-boot-successful.sh
set -u
R="$(cd "$(dirname "$0")/.." && pwd)"
S="$R/pmaports/device/testing/device-google-oriole/oriole-mark-boot-successful"
B="$R/stock/devinfo-backup-2026-10-14.bin"
T=$(mktemp -d)
trap 'chmod -R u+w "$T"; rm -rf "$T"' EXIT
fail=0

byte() { dd if="$1" bs=1 skip="$2" count=1 2>/dev/null | od -An -tu1 | tr -d ' \n'; }
setbyte() { printf "\\$(printf %03o "$3")" | dd of="$1" bs=1 seek="$2" count=1 conv=notrunc 2>/dev/null; }
check() { # Name Bedingung…
	n=$1; shift
	if "$@"; then echo "ok   $n"; else echo "FEHL $n"; fail=1; fi
}

# 1. Slot a aktiv, nicht erfolgreich → wird 0x0e, Slot b unverändert
cp "$B" "$T/d1"
out=$(sh "$S" "$T/d1"); rc=$?
check "1 Rückgabe 0" [ $rc -eq 0 ]
check "1 Slot a 0x0e" [ "$(byte "$T/d1" 49)" -eq 14 ]
check "1 Slot b unverändert 0x03" [ "$(byte "$T/d1" 53)" -eq 3 ]
check "1 Meldung markiert" sh -c "echo \"$out\" | grep -q 'Slot a als erfolgreich markiert'"
check "1 nur ein Byte geändert" [ "$(cmp -l "$B" "$T/d1" | wc -l)" -eq 1 ]

# 2. zweiter Lauf schreibt nicht (Datei schreibgeschützt: Schreibversuch schlüge fehl)
chmod 444 "$T/d1"
out=$(sh "$S" "$T/d1"); rc=$?
check "2 Rückgabe 0 ohne Schreiben" [ $rc -eq 0 ]
check "2 Meldung schon erfolgreich" sh -c "echo \"$out\" | grep -q 'Slot a schon erfolgreich'"

# 3. falsche Magic → nichts geändert
cp "$B" "$T/d3"; setbyte "$T/d3" 0 0
out=$(sh "$S" "$T/d3"); rc=$?
check "3 Rückgabe 0" [ $rc -eq 0 ]
check "3 unverändert" [ "$(byte "$T/d3" 49)" -eq 12 ]
check "3 Meldung keine devinfo" sh -c "echo \"$out\" | grep -q 'keine devinfo'"

# 4. Version 3.2 → nichts geändert
cp "$B" "$T/d4"; setbyte "$T/d4" 6 2
out=$(sh "$S" "$T/d4"); rc=$?
check "4 unverändert" [ "$(byte "$T/d4" 49)" -eq 12 ]
check "4 Meldung Version" sh -c "echo \"$out\" | grep -q 'Version 3.2'"

# 5. kein aktiver Slot → nichts geändert
cp "$B" "$T/d5"; setbyte "$T/d5" 49 8
out=$(sh "$S" "$T/d5"); rc=$?
check "5 unverändert" [ "$(byte "$T/d5" 49)" -eq 8 ]
check "5 Meldung 0 aktive" sh -c "echo \"$out\" | grep -q '0 aktive Slots'"

# 6. zwei aktive Slots → nichts geändert
cp "$B" "$T/d6"; setbyte "$T/d6" 53 4
out=$(sh "$S" "$T/d6"); rc=$?
check "6 unverändert a" [ "$(byte "$T/d6" 49)" -eq 12 ]
check "6 unverändert b" [ "$(byte "$T/d6" 53)" -eq 4 ]
check "6 Meldung 2 aktive" sh -c "echo \"$out\" | grep -q '2 aktive Slots'"

# 7. Slot b aktiv (a inaktiv) → b wird markiert, a bleibt
cp "$B" "$T/d7"; setbyte "$T/d7" 49 8; setbyte "$T/d7" 53 4
out=$(sh "$S" "$T/d7"); rc=$?
check "7 Slot b 0x06" [ "$(byte "$T/d7" 53)" -eq 6 ]
check "7 Slot a unverändert 0x08" [ "$(byte "$T/d7" 49)" -eq 8 ]
check "7 Meldung Slot b" sh -c "echo \"$out\" | grep -q 'Slot b als erfolgreich markiert'"

# 8. Datei fehlt → Rückgabe 0, Meldung
out=$(sh "$S" "$T/gibtsnicht"); rc=$?
check "8 Rückgabe 0" [ $rc -eq 0 ]
check "8 Meldung nicht lesbar" sh -c "echo \"$out\" | grep -q 'nicht lesbar'"

[ $fail -eq 0 ] && echo "ALLE TESTS OK" || { echo "TESTS FEHLGESCHLAGEN"; exit 1; }
