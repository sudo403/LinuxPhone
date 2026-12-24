#!/bin/bash
# Run in the foreground. Only journalctl needs elevated rights.
set -euo pipefail
umask 077
[[ $EUID != 0 && $# == 1 && -d $1 && -O $1 && -p $1/fb.pipe && ! -L $1/fb.pipe ]] || exit 2
here=$(cd -- "$(dirname -- "$0")" && pwd)
monitor="$here/monitor.py"
if [[ ! -f $monitor ]]; then monitor="$here/../live/monitor.py"; fi
/usr/bin/sudo -n -v
exec 3<>"$1/fb.pipe"
/usr/bin/sudo -n -- /usr/bin/journalctl --no-pager --all -k -b -n 1 -f -o json --output-fields=MESSAGE,_TRANSPORT 3>&- |
    /usr/bin/python3 -I "$monitor" --kernel-stdin --fastboot-fd 3 --logs "$1"
