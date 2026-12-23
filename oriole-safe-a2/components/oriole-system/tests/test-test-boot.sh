#!/bin/sh
# Tests for src/oriole-test-boot, paths overridden (the reboot path is not exercised).
#   sh tests/test-test-boot.sh
set -u
R="$(cd "$(dirname "$0")/.." && pwd)"
S="$R/src/oriole-test-boot"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
fail=0
check() { n=$1; shift; if "$@"; then echo "ok   $n"; else echo "FAIL $n"; fail=1; fi; }

export ORIOLE_TEST_BOOT_MARKER="$T/marker" ORIOLE_TEST_BOOT_UDC="$T/udc" ORIOLE_TEST_BOOT_UPTIME="$T/uptime"
mkdir -p "$T/udc/a"; echo "10.5 20.1" > "$T/uptime"

# 1. without a marker: exit 0 at once, silent
out=$(sh "$S"); rc=$?
check "1 exit status 0" [ $rc -eq 0 ]
check "1 silent" [ -z "$out" ]

# 2. marker and configured gadget: marker deleted once, "USB set up"
touch "$T/marker"; echo configured > "$T/udc/a/state"
out=$(sh "$S"); rc=$?
check "2 exit status 0" [ $rc -eq 0 ]
check "2 message" sh -c "echo \"$out\" | grep -q 'oriole-test-boot: USB set up'"
check "2 marker deleted" [ ! -e "$T/marker" ]

[ $fail -eq 0 ] && echo "ALL TESTS OK" || { echo "TESTS FAILED"; exit 1; }
