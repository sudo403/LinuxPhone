#!/bin/bash
# Read-only checks. Never open a tty or enumerate USB.
set -euo pipefail
test "$EUID" -ne 0
base=$(cd -- "$(dirname -- "$0")" && pwd)
name=70-nura-pixel6.rules
rule=/run/udev/rules.d/$name
session=$(loginctl show-session auto -p Id --value)
[[ -n "$session" ]]
expect() {
    local actual
    actual=$(loginctl show-session "$session" -p "$1" --value)
    [[ "$actual" == "$2" ]] || { printf 'STOP logind %s\n' "$1" >&2; exit 2; }
}
expect User "$(id -u)"
expect Seat seat0
expect Remote no
expect Class user
expect Active yes
expect State active
printf '%s\n' 'Local user session active on seat0'
(cd "$base" && printf '9fabf2475b8deb3164743ba112b27c7b8184fd26f53dc778ac165f64e3cec29a  %s\n' "$name" | sha256sum -c -)
udevadm verify "$base/$name"
[[ ! -e /etc/udev/rules.d/$name && ! -L /etc/udev/rules.d/$name ]]
sudo /usr/bin/test ! -L "$rule"
sudo /usr/bin/test -f "$rule"
sudo /usr/bin/cmp "$base/$name" "$rule"
expect Active yes
printf '%s\n' 'Rule matches. Actual ACL is observable only after enumeration.'
