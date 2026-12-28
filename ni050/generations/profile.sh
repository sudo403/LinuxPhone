#!/bin/bash
# Generate a synthetic dconf profile without contacting the desktop bus.
set -euo pipefail
mkdir -m700 "$1"/{home,runtime}
env -i HOME="$1/home" PATH=/usr/bin XDG_RUNTIME_DIR="$1/runtime" GSETTINGS_BACKEND=dconf \
    dbus-run-session -- sh -ec '
    uri=file:///usr/share/backgrounds/nura/nura-1.png
    gsettings set org.gnome.desktop.background picture-uri "$uri"
    gsettings get org.gnome.desktop.background picture-uri | grep -F "$uri"
    test -s "$HOME/.config/dconf/user"
'
