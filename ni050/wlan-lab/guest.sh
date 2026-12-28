#!/bin/sh
# Run only under the dedicated ARM64 guest. Never configure a host interface.
set -eu
export PATH=/usr/bin:/usr/sbin:/bin:/sbin LC_ALL=C
grep -qw ni050_hwsim /proc/cmdline && grep -q linux,dummy-virt /sys/firmware/devicetree/base/compatible || exit 2
test -d /sys/module/mac80211_hwsim
test -e /sys/class/ieee80211/phy0
test -e /sys/class/ieee80211/phy1
finish() {
 rc=$?
 trap - EXIT
 if test "$rc" != 0; then
  echo "NI050-WLAN ERROR $rc"
  for file in /run/*.log; do
   test -s "$file" && tail -15 "$file"
  done
  nmcli -f DEVICE,TYPE,STATE dev || true
 fi
 busybox poweroff -f
}
trap finish EXIT
umask 077
date -u -s "@$(cat /run/epoch)" >/dev/null
mkdir -p /run/dbus /run/udev /run/wpa_supplicant /var/lib/NetworkManager /dev/shm /dev/pts
mount -t tmpfs tmpfs /dev/shm
mount -t devpts devpts /dev/pts
dbus-uuidgen >/etc/machine-id
unlink /etc/resolv.conf
touch /etc/resolv.conf
cp /run/client.conf /etc/NetworkManager/conf.d/99-wifi.conf
cat >/etc/NetworkManager/conf.d/99-vm.conf <<'CONF'
[main]
plugins=keyfile
dns=default
rc-manager=file
dhcp=internal
[device-lab]
match-device=interface-name:wlan0
managed=1
[connectivity]
enabled=false
CONF
ip link set lo up
echo "NI050-WLAN two mac80211_hwsim devices"
test -x /usr/libexec/phosh
test -x /usr/bin/gnome-control-center
test -e /usr/share/applications/gnome-wifi-panel.desktop
test -f /usr/lib/NetworkManager/*/libnm-device-plugin-wifi.so
# The AP receives its own stack. No local route shortcut can reach its HTTPS service.
unshare -n sh -c 'touch /run/ap.ready; exec sleep 600' &
ap=$!
while ! test -f /run/ap.ready;do kill -0 "$ap";sleep .1;done
iw phy phy1 set netns "$ap"
in_ap() { nsenter -t "$ap" -n -- "$@"; }
in_ap ip link set lo up
in_ap ip link set wlan1 up
in_ap ip addr add 192.0.2.1/24 dev wlan1
# Test secret exists only inside this VM. No owner SSID, PSK or device MAC involved.
secret=$(tr -d '-' </proc/sys/kernel/random/uuid)
cat >/run/ap.conf <<CONF
ctrl_interface=/run/ap
network={
 ssid="NI050-virtual"
 mode=2
 frequency=2412
 key_mgmt=WPA-PSK
 proto=RSN
 pairwise=CCMP
 group=CCMP
 psk="$secret"
}
CONF
in_ap wpa_supplicant -Dnl80211 -i wlan1 -c /run/ap.conf -B >/run/ap.log 2>&1
in_ap dnsmasq --conf-file=/dev/null --interface=wlan1 --bind-interfaces \
 --no-resolv --no-hosts --address=/wlan.test/192.0.2.1 \
 --dhcp-range=192.0.2.10,192.0.2.30,255.255.255.0,5m --dhcp-leasefile=/run/leases \
 --log-facility=/run/dns.log --pid-file=/run/dns.pid
in_ap python3 -B /run/https.py >/run/https.log 2>&1 &
echo "NI050-WLAN simulated AP"
/usr/lib/systemd/systemd-udevd --daemon --resolve-names=never >/run/udev.log 2>&1
udevadm trigger --action=add --subsystem-match=net --subsystem-match=rfkill --subsystem-match=ieee80211
udevadm settle --timeout=12
dbus-daemon --system --fork
wpa_supplicant -Dnl80211 -u -B >/run/client.log 2>&1
NetworkManager --no-daemon --log-level=DEBUG --log-domains=CORE,DEVICE,WIFI --debug >/run/nm.log 2>&1 &
nm=$!
nm-online -s -q -t 20 || true
nmcli device set wlan0 managed yes
nmcli -g GENERAL.TYPE device show wlan0 | grep -qx wifi
nmcli connection add type wifi con-name lab ifname wlan0 ssid NI050-virtual \
 wifi.mode infrastructure wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$secret" \
 connection.autoconnect no ipv4.method auto ipv6.method disabled >/dev/null
unset secret
nmcli -w 35 connection up lab >/dev/null
test -s /etc/NetworkManager/system-connections/lab.nmconnection
test "$(stat -c %a /etc/NetworkManager/system-connections/lab.nmconnection)" = 600
check_path() {
 nmcli -g GENERAL.CONNECTION device show wlan0 | grep -qx lab
 iw dev wlan0 link | grep -q '^Connected to '
 test -s /run/leases
 nmcli -g IP4.ADDRESS device show wlan0 | grep -Eq '^192[.]0[.]2[.](1[0-9]|2[0-9]|30)/24$'
 nmcli -g IP4.DNS device show wlan0 | grep -qx '192.0.2.1'
 ip route get 192.0.2.1 | grep -q 'dev wlan0'
 test "$(curl --noproxy '*' --cacert /run/test.crt -fsS --max-time 12 https://wlan.test/)" = NI050
}
check_path
echo 'NI050-WLAN WPA2 profile DHCP DNS HTTPS'
# Exercise >700 packets and verify both the route and the TLS payload.
before=$(cat /sys/class/net/wlan0/statistics/rx_packets)
fetch() {
 curl --interface wlan0 --noproxy '*' --cacert /run/test.crt -fsS --max-time 60 -o "$2" "https://wlan.test/$1"
}
fetch bulk /run/bulk
test "$(wc -c </run/bulk)" -eq 2097152
test "$(sha256sum /run/bulk | cut -d' ' -f1)" = "5647f05ec18958947d32874eeb788fa396a05d0bab7c1b71f112ceb7e9b31eee"
test "$(cat /sys/class/net/wlan0/statistics/rx_packets)" -gt "$((before + 700))"
echo 'NI050-WLAN 2 MiB via wlan0 SHA256'
fetch test.apk /run/test.apk
cmp /run/test.apk /run/fixture.apk
apk --no-network verify /run/test.apk
mkdir -p /tmp/pkg/etc/apk
cp -R /etc/apk/keys /tmp/pkg/etc/apk/
apk --root /tmp/pkg --initdb --no-network --no-scripts add /run/test.apk </dev/null
apk --root /tmp/pkg --no-network info -e alpine-baselayout-data
echo 'NI050-WLAN signed APK installed in RAM'
test -x /usr/lib/bluetooth/bluetoothd
test -f /usr/share/applications/gnome-bluetooth-panel.desktop
/usr/lib/bluetooth/bluetoothd --version
bluetoothctl --version
# No compositor is present. Distinguish a clean connection failure from
# a missing ARM64 library, a crash or a hung optional client.
rc=0
XDG_RUNTIME_DIR=/run WAYLAND_DISPLAY=missing /usr/local/bin/nura-edge || rc=$?
test "$rc" -eq 1
echo "NI050-WLAN BlueZ tools and edge without display"
# The ephemeral CA is not part of the system trust store.
status=0
curl --noproxy '*' -fs --max-time 12 https://wlan.test/ >/dev/null 2>&1 || status=$?
test "$status" = 60
echo 'NI050-WLAN untrusted certificate rejected'
nmcli connection modify lab connection.autoconnect yes
nmcli -w 15 device disconnect wlan0 >/dev/null
iw dev wlan0 link | grep -q '^Not connected'
test -z "$(nmcli -g IP4.ADDRESS device show wlan0)"
echo 'NI050-WLAN disassociated without IP'
kill "$nm"
wait "$nm" || true
NetworkManager --no-daemon --log-level=DEBUG --log-domains=CORE,DEVICE,WIFI --debug >/run/nm-restart.log 2>&1 &
nm-online -q -t 45
nmcli -g connection.autoconnect connection show lab | grep -qx yes
check_path
echo 'NI050-WLAN profile reload and reconnect'
echo 'NI050-WLAN PASS'
