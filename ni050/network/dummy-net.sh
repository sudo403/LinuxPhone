#!/bin/bash
# Private VM only, no external NIC. Harness builds on research/native/network.sh.
set -eu -o pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PAGER=cat SYSTEMD_PAGER=cat
trap 'echo "NET50 line $LINENO"' ERR
[[ -e /sys/class/udc/dummy_udc.0 && $(cat /sys/block/vda/serial) == nura050net ]]
[[ $(cat /proc/sys/kernel/modules_disabled) == 1 && $(ip -o link show | wc -l) == 1 ]]
mount -t configfs none /sys/kernel/config
cd /sys/kernel/config/usb_gadget
mkdir vm
cd vm
echo 0x1d6b >idVendor
echo 0x0104 >idProduct
mkdir configs/c.1 functions/ncm.usb0 functions/acm.usb0
echo 02:77:03:00:00:02 >functions/ncm.usb0/dev_addr
echo 02:77:03:00:00:01 >functions/ncm.usb0/host_addr
ln -s functions/ncm.usb0 configs/c.1/
ln -s functions/acm.usb0 configs/c.1/
echo dummy_udc.0 >UDC
cd /run
nic(){
    for path in /sys/class/net/*; do
        if [[ $(cat "$path/address") == "02:77:03:00:00:0$1" ]]; then basename "$path";return;fi
    done
    return 1
}
for i in {1..60};do if nic 1 && nic 2;then break;fi;sleep .2;done
dev=$(nic 2)
peer=$(nic 1)
readlink -f "/sys/class/net/$peer/device/driver" | grep -q cdc_ncm
[[ -c /dev/ttyACM0 && -c /dev/ttyGS0 ]]
echo 'NET50 dummy_hcd ACM and cdc_ncm'
unshare -n sleep 900 & router=$!
unshare -n sleep 900 & server=$!
r(){ nsenter -t "$router" -n -- "$@"; }
s(){ nsenter -t "$server" -n -- "$@"; }
for i in {1..30};do
    [[ /proc/$router/ns/net -ef /proc/self/ns/net || /proc/$server/ns/net -ef /proc/self/ns/net ]] || break
    sleep .1
done
[[ ! /proc/$router/ns/net -ef /proc/self/ns/net && ! /proc/$server/ns/net -ef /proc/self/ns/net ]]
ip link set "$peer" netns "$router"
r ip link set "$peer" name down0
r ip link add wan0 type veth peer name eth0 netns "$server"
r ip addr add 10.77.0.1/29 dev down0
r ip addr add 192.0.2.1/29 dev wan0
s ip addr add 192.0.2.2/29 dev eth0
for link in lo down0 wan0;do r ip link set "$link" up;done
s ip link set lo up
s ip link set eth0 up
[[ -z $(s ip route show default) ]]
r sh -c 'echo 1 >/proc/sys/net/ipv4/ip_forward'
r nft -f - <<'NFT'
table ip ni050 {
 chain forward {
  type filter hook forward priority 0; policy drop;
  ct state established,related accept
  iifname "down0" oifname "wan0" ip daddr 192.0.2.2 udp dport 53 accept
  iifname "down0" oifname "wan0" ip daddr 192.0.2.2 tcp dport 8443 accept
 }
 chain post {
  type nat hook postrouting priority 100;
  oifname "wan0" ip saddr 10.77.0.2 masquerade
 }
}
NFT
nft -f /run/filter.nft
s dnsmasq --conf-file=/dev/null --no-hosts --no-resolv --no-poll --address=/nura.test/192.0.2.2 --user=root --group=root --pid-file=/run/dns.pid
s python3 /run/server.py &
https=$!
for i in {1..200};do
    [[ ! -e /run/tls.ready ]] || break
    kill -0 "$https"
    sleep .2
done
[[ -e /run/tls.ready ]]
ip link set lo up
request(){
    curl -q -4fsS --connect-timeout 6 --noproxy '*' --max-time 10 --cacert /run/tls.cert https://nura.test:8443/
}
mkdir -p /run/dbus
dbus-uuidgen >/etc/machine-id
dbus-daemon --system --fork --nopidfile
if grep -qw nura_service_only=1 /proc/cmdline;then
    . /run/service
    exit 0
fi
ip link set "$dev" up
ip addr add 10.77.0.2/29 dev "$dev"
ip route add default via 10.77.0.1
mkdir -p /run/systemd/resolve
echo 'nameserver 192.0.2.2' > /run/systemd/resolve/stub-resolv.conf
getent hosts nura.test >/dev/null
reply=$(request)
[[ $reply == 192.0.2.1 ]]
echo 'NET50 DNS NAT TLS'
if curl -q -4fs --noproxy '*' --max-time 8 https://nura.test:8443/ >/dev/null; then exit 1; else [[ $? == 60 ]]; fi
echo 'NET50 untrusted cert rejected'
r ip link set down0 down
if request >/dev/null 2>&1;then exit 1;fi
r ip link set down0 up
sleep 1
reply=$(request)
[[ $reply == 192.0.2.1 ]]
echo 'NET50 NCM restored'
mkdir -p /tmp/profile /tmp/home /tmp/runtime
cp /run/cert9.db /tmp/profile/
chown -R 10000:10000 /tmp/profile /tmp/home /tmp/runtime
chmod 700 /tmp/runtime
cat >/tmp/browser <<'APP'
#!/bin/sh
set -eu
echo 'NET50 Wayland session'
dbus-update-activation-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE GDK_BACKEND MOZ_ENABLE_WAYLAND
exec firefox --no-remote --profile /tmp/profile https://nura.test:8443/browser
APP
chmod 755 /tmp/browser
echo 'NET50 browser starting'
setpriv --reuid=10000 --regid=10000 --clear-groups env HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/runtime \
    XDG_SESSION_TYPE=wayland XDG_CURRENT_DESKTOP=Phosh MOZ_ENABLE_WAYLAND=1 GDK_BACKEND=wayland \
    GSK_RENDERER=cairo GDK_DISABLE=vulkan LIBGL_ALWAYS_SOFTWARE=1 WLR_BACKENDS=headless \
    WLR_HEADLESS_OUTPUTS=1 WLR_RENDERER=pixman dbus-run-session -- \
    phoc -C /etc/phosh/phoc.ini -E /tmp/browser > /run/firefox.log 2>&1 &
browser=$!
for i in {1..270}; do
    if [[ -e /run/js.ready ]]; then break; fi
    if ! kill -0 "$browser" 2>/dev/null; then break; fi
    if ((i % 20 == 0)); then
        echo "NET50 waiting browser $i"
        grep -E 'NET50|[Ee]rror|Sandbox|[Ff]ailed' /run/firefox.log | tail -3 || :
    fi
    sleep 2
done
if [[ ! -e /run/js.ready ]]; then tail -15 /run/firefox.log; exit 1; fi
echo 'NET50 Firefox TLS JS'
