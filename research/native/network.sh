# Private no-NIC VM. Both USB endpoints exist in this guest only.
[[ -e /sys/class/udc/dummy_udc.0 && $(cat /proc/sys/kernel/modules_disabled) == 1 ]]
mountpoint -q /sys/kernel/config || mount -t configfs none /sys/kernel/config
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
udevadm settle --timeout=10
nic(){
 for path in /sys/class/net/*;do
  if [[ $(cat "$path/address") == "02:77:03:00:00:0$1" ]];then basename "$path";return;fi
 done
 return 1
}
for i in {1..60};do if nic 1 && nic 2;then break;fi;sleep .2;done
dev=$(nic 2)
peer=$(nic 1)
readlink -f "/sys/class/net/$peer/device/driver" | grep cdc_ncm
ls /dev/ttyACM* /dev/ttyGS*
nmcli device status
nmcli device set "$peer" managed no
unshare -n sleep 160 & router=$!
unshare -n sleep 160 & server=$!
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
table ip ni037 {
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
s dnsmasq --conf-file=/dev/null --no-hosts --no-resolv --no-poll --address=/nura.test/192.0.2.2 --user=root --group=root --pid-file=/run/dns.pid
cat >/run/server.py <<'PY'
import http.server as h,ssl
class Reply(h.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Length',str(len(self.client_address[0].encode())))
        self.end_headers()
        self.wfile.write(self.client_address[0].encode())
srv=h.HTTPServer(('192.0.2.2',8443),Reply)
c=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
c.load_cert_chain('/run/tls.cert','/run/tls.local')
srv.socket=c.wrap_socket(srv.socket,server_side=True)
open('/run/tls.ready','x').close()
srv.serve_forever()
PY
s python3 /run/server.py &
https=$!
for i in {1..100};do
 [[ ! -e /run/tls.ready ]] || break
 kill -0 "$https"
 sleep .2
done
[[ -e /run/tls.ready ]]
s ss -lnt |grep 8443
nmcli --wait 10 con add save no type ethernet con-name lab37 ifname "$dev" \
  802-3-ethernet.mac-address 02:77:03:00:00:02 802-3-ethernet.cloned-mac-address preserve \
  ipv4.method manual ipv4.addresses 10.77.0.2/29 ipv4.gateway 10.77.0.1 ipv4.dns 192.0.2.2 \
  ipv6.method disabled connection.autoconnect no
nmcli --wait 15 con up lab37
nmcli device status
resolvectl status "$dev" || :
cat /etc/resolv.conf
request(){
 curl -4fsS --connect-timeout 4 --noproxy '*' --max-time 7 --cacert /run/tls.cert https://nura.test:8443/
}
reply=$(request)
[[ $reply == 192.0.2.1 ]]
echo TLS_NAT_OK
labapp gnome-control-center network >/run/network.log 2>&1 &
panel=$!
sleep 18
echo CAPTURE_network!
sleep 3
tail /run/network.log
kill "$panel" || :
echo CAPTURE_panel!
sleep 5
nmcli --wait 10 con down lab37
if request;then exit 1;fi
nmcli --wait 15 con up lab37
reply=$(request)
[[ $reply == 192.0.2.1 ]]
echo NCM_RESTORED
r ip link set down0 down
if request;then exit 1;fi
r ip link set down0 up
if ! request; then nmcli --wait 15 con up lab37;fi
reply=$(request)
[[ $reply == 192.0.2.1 ]]
echo LINK_RESTORED
