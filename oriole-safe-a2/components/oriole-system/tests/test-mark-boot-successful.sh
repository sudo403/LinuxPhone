#!/bin/sh
# Tests for src/oriole-mark-boot-successful on the host, with a synthetic devinfo
# (slot a flags 0x0c = active + fastboot_ok, not successful; slot b 0x03). No device access.
#   sh tests/test-mark-boot-successful.sh
set -u
R="$(cd "$(dirname "$0")/.." && pwd)"
S="$R/src/oriole-mark-boot-successful"
T=$(mktemp -d)
trap 'chmod -R u+w "$T"; rm -rf "$T"' EXIT
fail=0

byte() { dd if="$1" bs=1 skip="$2" count=1 2>/dev/null | od -An -tu1 | tr -d ' \n'; }
setbyte() { printf "\\$(printf %03o "$3")" | dd of="$1" bs=1 seek="$2" count=1 conv=notrunc 2>/dev/null; }
check() { # name condition...
	n=$1; shift
	if "$@"; then echo "ok   $n"; else echo "FAIL $n"; fail=1; fi
}

# synthetic devinfo: magic "DEVI", version 3.3, slot a at 48..51, slot b at 52..55 (byte 1 = flags)
B="$T/base"
dd if=/dev/zero of="$B" bs=128 count=1 2>/dev/null
printf 'DEVI' | dd of="$B" bs=1 seek=0 conv=notrunc 2>/dev/null
setbyte "$B" 4 3; setbyte "$B" 6 3
setbyte "$B" 49 12; setbyte "$B" 53 3

# 1. slot a active, not successful -> becomes 0x0e, slot b unchanged
cp "$B" "$T/d1"
out=$(sh "$S" "$T/d1"); rc=$?
check "1 exit status 0" [ $rc -eq 0 ]
check "1 slot a 0x0e" [ "$(byte "$T/d1" 49)" -eq 14 ]
check "1 slot b unchanged 0x03" [ "$(byte "$T/d1" 53)" -eq 3 ]
check "1 message marked" sh -c "echo \"$out\" | grep -q 'slot a marked as successful'"
check "1 only one byte changed" [ "$(cmp -l "$B" "$T/d1" | wc -l)" -eq 1 ]

# 2. second run does not write (file read-only: a write attempt would fail)
chmod 444 "$T/d1"
out=$(sh "$S" "$T/d1"); rc=$?
check "2 exit status 0 without writing" [ $rc -eq 0 ]
check "2 message already successful" sh -c "echo \"$out\" | grep -q 'slot a already successful'"

# 3. wrong magic -> nothing changed
cp "$B" "$T/d3"; setbyte "$T/d3" 0 0
out=$(sh "$S" "$T/d3"); rc=$?
check "3 exit status 0" [ $rc -eq 0 ]
check "3 unchanged" [ "$(byte "$T/d3" 49)" -eq 12 ]
check "3 message no devinfo" sh -c "echo \"$out\" | grep -q 'no devinfo'"

# 4. version 3.2 -> nothing changed
cp "$B" "$T/d4"; setbyte "$T/d4" 6 2
out=$(sh "$S" "$T/d4"); rc=$?
check "4 unchanged" [ "$(byte "$T/d4" 49)" -eq 12 ]
check "4 message version" sh -c "echo \"$out\" | grep -q 'version 3.2'"

# 5. no active slot -> nothing changed
cp "$B" "$T/d5"; setbyte "$T/d5" 49 8
out=$(sh "$S" "$T/d5"); rc=$?
check "5 unchanged" [ "$(byte "$T/d5" 49)" -eq 8 ]
check "5 message 0 active" sh -c "echo \"$out\" | grep -q '0 active slots'"

# 6. two active slots -> nothing changed
cp "$B" "$T/d6"; setbyte "$T/d6" 53 4
out=$(sh "$S" "$T/d6"); rc=$?
check "6 unchanged a" [ "$(byte "$T/d6" 49)" -eq 12 ]
check "6 unchanged b" [ "$(byte "$T/d6" 53)" -eq 4 ]
check "6 message 2 active" sh -c "echo \"$out\" | grep -q '2 active slots'"

# 7. slot b active (a inactive) -> b is marked, a stays
cp "$B" "$T/d7"; setbyte "$T/d7" 49 8; setbyte "$T/d7" 53 4
out=$(sh "$S" "$T/d7"); rc=$?
check "7 slot b 0x06" [ "$(byte "$T/d7" 53)" -eq 6 ]
check "7 slot a unchanged 0x08" [ "$(byte "$T/d7" 49)" -eq 8 ]
check "7 message slot b" sh -c "echo \"$out\" | grep -q 'slot b marked as successful'"

# 8. file missing -> exit status 0, message
out=$(sh "$S" "$T/does-not-exist"); rc=$?
check "8 exit status 0" [ $rc -eq 0 ]
check "8 message not readable" sh -c "echo \"$out\" | grep -q 'not readable'"

[ $fail -eq 0 ] && echo "ALL TESTS OK" || { echo "TESTS FAILED"; exit 1; }
