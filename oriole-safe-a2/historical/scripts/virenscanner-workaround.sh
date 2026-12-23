#!/bin/sh
# Virenscanner (Web-Zugriffsschutz) leitet per nftables jede
# ausgehende TCP-Verbindung – auch an localhost – auf seinen Proxy um.
# pmbootstrap hält dadurch die Ports 5038 (adb) und 4226 (sccache) für belegt
# und ruft beim Aufräumen `adb kill-server` bzw. `sccache --stop-server` auf,
# was scheitert. Dieses Skript legt im native-Chroot Wrapper an, die genau
# diese beiden Aufrufe ignorieren. Nach jedem `pmbootstrap zap` und vor
# `pmbootstrap install` erneut ausführen; Builds immer mit `--lax`.
set -e

pmbootstrap chroot -- sh -c '
mkdir -p /usr/local/bin
cat > /usr/local/bin/adb <<"EOF"
#!/bin/sh
# pmbootstrap-Virenscanner-Workaround (siehe ~/Projekte/Pixel6/scripts/virenscanner-workaround.sh)
for a in "$@"; do [ "$a" = kill-server ] && exit 0; done
[ -x /usr/bin/adb ] && exec /usr/bin/adb "$@"
echo "adb nicht installiert" >&2; exit 127
EOF
cat > /usr/local/bin/sccache <<"EOF"
#!/bin/sh
# pmbootstrap-Virenscanner-Workaround (siehe ~/Projekte/Pixel6/scripts/virenscanner-workaround.sh)
for a in "$@"; do [ "$a" = --stop-server ] && exit 0; done
[ -x /usr/bin/sccache ] && exec /usr/bin/sccache "$@"
echo "sccache nicht installiert" >&2; exit 127
EOF
chmod 755 /usr/local/bin/adb /usr/local/bin/sccache
'
pmbootstrap chroot -- sh -c 'adb -P 5038 kill-server && sccache --stop-server' >/dev/null
echo "Virenscanner-Workaround aktiv (adb/sccache-Wrapper im native-Chroot)."
