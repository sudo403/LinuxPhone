#!/bin/bash
# A private user+network namespace, a new D-Bus and no host /etc /run /sys /dev.
set -euo pipefail
base=$(realpath "$(dirname "$0")/../..")
exec bwrap --unshare-all --uid 0 --gid 0 --cap-add CAP_NET_ADMIN --cap-add CAP_NET_RAW --cap-add CAP_NET_BIND_SERVICE \
    --cap-add CAP_SYS_ADMIN --cap-add CAP_SETUID --cap-add CAP_SETGID --cap-add CAP_CHOWN \
    --new-session --die-with-parent --clearenv --ro-bind /usr /usr \
    --ro-bind /usr/bin/dnsmasq /test-dnsmasq --ro-bind "$base"/ni050/network/dnsmasq-test /usr/bin/dnsmasq \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin --symlink usr/bin /sbin \
    --proc /proc --dev /dev --tmpfs /etc --tmpfs /run --tmpfs /tmp --tmpfs /var --ro-bind /sys /sys \
    --ro-bind "$base/oriole-safe-a2" /project --ro-bind "$base/ni050/network" /test \
    --setenv PATH /usr/bin --setenv PYTHONPATH /project --setenv LC_ALL C \
    --setenv PREVIOUS "$(readlink /proc/self/ns/net)" /bin/bash -eu -c '
[[ $(readlink /proc/self/ns/net) != "$PREVIOUS" && $(ip -o link show | wc -l) == 1 ]]
mount -t sysfs -o ro,nodev,nosuid sysfs /sys
mkdir -p /etc/NetworkManager /run/dbus /var/lib/NetworkManager
printf "root:x:0:0:root:/tmp:/bin/bash\nnobody:x:0:0:ns:/tmp:/bin/false\n" >/etc/passwd
printf "root:x:0:\nnobody:x:0:\n" >/etc/group
dbus-uuidgen >/etc/machine-id
echo "<busconfig><type>system</type><listen>unix:path=/run/dbus/system_bus_socket</listen>
<policy context=\"default\"><allow user=\"root\"/><allow own=\"*\"/><allow send_destination=\"*\"/><allow receive_sender=\"*\"/></policy></busconfig>" >/etc/test.conf
dbus-daemon --config-file=/etc/test.conf --fork
printf "[main]\nplugins=keyfile\ndns=none\nno-auto-default=*\nfirewall-backend=nftables\n" >/etc/NetworkManager/NetworkManager.conf
ip link set lo up
exec python3 -B /test/nm-lab.py'
