#!/bin/bash
set -euo pipefail
exec timeout 40 bwrap --unshare-all --die-with-parent --new-session --clearenv \
    --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
    --dev /dev --proc /proc --tmpfs /tmp --setenv HOME /tmp --setenv PATH /usr/bin \
    --ro-bind "$1" /images --ro-bind "$F/lab/first/client_check.py" /check.py \
    /usr/bin/python3 -I /check.py
