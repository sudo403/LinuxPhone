#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source ../desktop/env.sh
old=$P/work/ni034/root
diff -qr "$old/opt/ni03-gbm" "$R/opt/ni03-gbm"
cmp "$old/usr/local/bin/nura-session" "$R/usr/local/bin/nura-session"
install -m644 startup/nura-{diagnostic.service,probe.target} "$R/etc/systemd/system/"
install -m755 startup/nura-diagnostic "$R/usr/local/bin/"
