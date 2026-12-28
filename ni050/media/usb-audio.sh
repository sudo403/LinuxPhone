#!/bin/sh
# Offline (no arguments): syntax and signal route test with ALSA null.
# With --usb: requires an explicit external USB card, never the AoC mixer.
set -eu
case "$#" in
0) target=null ;;
2)
    [ "$1" = --usb ] || exit 2
    case "$2" in ''|*[!0-9]*) exit 2 ;; esac
    path=/sys/class/sound/card$2/device/driver
    [ "$(basename "$(readlink -f "$path")")" = snd-usb-audio ] || exit 1
    [ -r "/proc/asound/card$2/usbid" ] || exit 1
    target="plughw:$2,0" ;;
*) exit 2 ;;
esac
# 250 ms of digital silence. Tests device setup, not audible sound.
dd if=/dev/zero bs=48000 count=1 2>/dev/null |
    timeout 4 aplay -q -D "$target" -t raw -f S16_LE -c 2 -r 48000
