# Runs only in dummy-net.sh's offline ARM64 guest. The dummy ACM/NCM pair
# exists entirely inside QEMU. Emulate the service manager's restart action.
set -euo pipefail
[[ -e /sys/class/udc/dummy_udc.0 && $(cat /sys/block/vda/serial) == nura050net ]] || exit 2
mkdir -p /run/dbus /run/nura /run/systemd/resolve /var/lib/NetworkManager
/usr/lib/systemd/systemd-udevd --daemon
udevadm trigger --action=add --subsystem-match=net
udevadm settle --timeout=20
dev=$(nic 2)
echo 'NET50 guest udev ready'
printf '[main]\nplugins=keyfile\ndns=none\nrc-manager=unmanaged\nno-auto-default=*\n' >/etc/NetworkManager/conf.d/98-test.conf
NetworkManager --print-config | grep -A2 "^\[device-nura\]"
nm_start(){
    NetworkManager --no-daemon >/run/nm.log 2>&1 &
    nm_pid=$!
    for i in {1..18}; do
        state=$(nmcli -g GENERAL.STATE device show "$dev" 2>/dev/null || :)
        printf 'NET50 NM state %s\n' "$state"
        if [[ "$state" =~ ^(10|20|30|100) ]]; then return 0; fi
        kill -0 "$nm_pid"
        sleep .3
    done
    nmcli -f GENERAL.STATE,GENERAL.REASON device show "$dev"
    return 1
}
nm_start
r dnsmasq --conf-file=/dev/null --no-hosts --no-resolv --no-poll --server=192.0.2.2 --user=root --group=root --pid-file=/run/gateway.pid
echo 'nameserver 10.77.0.1' >/run/systemd/resolve/stub-resolv.conf
echo gpu >/run/nura/mode
ssh-keygen -q -t ed25519 -C '' -N '' -f /run/fixture
cut -d' ' -f1,2 /run/fixture.pub >/run/nura/authorized_keys
start_usb(){
    echo 'NET50 starting nura-usb'
    /usr/local/sbin/nura-usb >/run/usb.log 2>&1 &
    service=$!
    for i in {1..80}; do
        if ! kill -0 "$service" 2>/dev/null; then
            echo 'NET50 nura-usb exited'
            grep -E 'Error:|failed|not found|invalid' /run/usb.log || :
            return 1
        fi
        if ss -lnt | grep -q '10[.]77[.]0[.]2:22 '; then
            ip -4 route show default | grep -q 'via 10[.]77[.]0[.]1'
            echo 'NET50 SSH available'
            [[ $(request) == 192.0.2.1 ]]
            return
        fi
        sleep .4
    done
    return 1
}
start_usb
echo 'NET50 nura-usb with real NM and sshd'
before=$(sha256sum /run/nura-ssh/server.pub)
kill -KILL "$nm_pid"
wait "$nm_pid" || :
for i in {1..80};do kill -0 "$service" 2>/dev/null || break; sleep .3; done
if kill -0 "$service" 2>/dev/null;then echo 'NET50 no service restart';exit 1;fi
if wait "$service";then exit 1;else [[ $? == 1 ]];fi
nm_start
start_usb
[[ "$before" == "$(sha256sum /run/nura-ssh/server.pub)" ]]
echo 'NET50 Nura NM restart with unchanged host key and HTTPS'
read -r begin _ </proc/uptime
kill "$service"
wait "$service"
read -r stopped _ </proc/uptime
for i in {1..100}; do
    if [[ -z $(ip -4 route show default) ]]; then break; fi
    sleep .15
done
read -r routed _ </proc/uptime
printf 'NET50 cleanup uptime start=%s stopped=%s route_check=%s\n' "$begin" "$stopped" "$routed"
if [[ -n $(ip -4 route show default) ]] || nmcli -t -f NAME connection show | grep -Fxq nura03; then
    nmcli -t -f NAME,TYPE,DEVICE connection show
    ip -4 route show default
    exit 1
fi
echo 'NET50 client cleanup'
