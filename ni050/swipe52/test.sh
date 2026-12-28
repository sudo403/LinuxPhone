#!/bin/bash
set -euo pipefail
ulimit -c 0
here=$(dirname "$(realpath "$0")")
work=$(mktemp -d "${TMPDIR:-/tmp}/nura-gtk.XXXXXXXXX")
trap 'python3 -IB -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
python3 -IB "$here/check_source.py" "${1:?verified phosh-0.59.0.tar.xz}" "$work/source"
cc -I"$work/source" -std=c11 -Wall -Wextra -Werror -O2 "$here/test-touch.c" -o "$work/test" $(pkg-config --cflags --libs gtk+-3.0 libhandy-1)
bwrap --unshare-all --new-session --die-with-parent --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --ro-bind /etc/fonts /etc/fonts --tmpfs /tmp --tmpfs /run --proc /proc --dev /dev \
    --ro-bind "$work/test" /test --file 4 /tmp/nura-swipe-test --chdir /tmp \
    --setenv PATH /usr/bin --setenv HOME /tmp --setenv GSETTINGS_BACKEND memory \
    --setenv GDK_BACKEND x11 --setenv NO_AT_BRIDGE 1 --setenv LC_ALL C.UTF-8 \
    xvfb-run -a -s '-screen 0 1024x1200x24 -nolisten tcp' /test 4</dev/null
