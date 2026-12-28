#!/bin/bash
# One network/user namespace, no host services, physical PCM or installed keys.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
if [[ $here != /audio || ! -e /tmp/inside-nura-fixture ]]; then
    exec bwrap --unshare-all --new-session --die-with-parent --clearenv \
        --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
        --dev /dev --proc /proc --tmpfs /tmp --tmpfs /run --tmpfs /sys --tmpfs /etc \
        --file 4 /tmp/inside-nura-fixture --file 5 /etc/passwd --file 6 /etc/group \
        --file 7 /etc/machine-id --ro-bind "$here" /audio --setenv PATH /usr/bin \
        --setenv GIO_USE_VFS local dbus-run-session -- bash /audio/test-relay.sh \
        4</dev/null 5< <(printf 'root:x:0:0::/root:/bin/bash\nlab:x:%s:%s::/tmp/home:/bin/bash\n' "$(id -u)" "$(id -g)") \
        6< <(printf 'root:x:0:\nlab:x:%s:lab\n' "$(id -g)") 7< <(printf '11111111111111111111111111111111\n')
fi
mkdir -m700 -p /tmp/home /run/user/$(id -u)
export XDG_RUNTIME_DIR=/run/user/$(id -u) HOME=/tmp/home LC_ALL=C
cd "$HOME"
pipewire &>/tmp/pw.log &
sleep .4
wireplumber &>/tmp/wp.log &
pipewire-pulse &>/tmp/pulse.log &
sleep 1
# Fresh fixture keys live only in this process's tmpfs.
ssh-keygen -q -t ed25519 -N '' -C '' -f client
ssh-keygen -q -t ed25519 -N '' -C '' -f server
sed 's/^/[127.0.0.1]:2222 /' server.pub > hosts
cat >/tmp/sshd.conf <<'CONF'
ListenAddress 127.0.0.1
Port 2222
AllowUsers lab
HostKey /tmp/home/server
PidFile /tmp/pid
AuthorizedKeysFile /tmp/home/client.pub
KbdInteractiveAuthentication no
PasswordAuthentication no
AuthenticationMethods publickey
DisableForwarding yes
PermitTTY no
PermitRootLogin no
CONF
/usr/bin/sshd -D -e -f /tmp/sshd.conf &>/tmp/sshd.log &
sleep .4
python3 -IB /audio/test-relay.py || { sed -E 's/(SHA256|fingerprint).*//;s/.*[Kk]ey.*/key event/' /tmp/sshd.log |tail -6; exit 1; }
