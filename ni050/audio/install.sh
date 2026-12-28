#!/bin/bash
# Offline rootfs only. Idempotent, no host systemctl or D-Bus.
set -euo pipefail
umask 022
here=$(dirname "$(realpath "$0")")
root=$(realpath "${1:?rootfs}")
[[ $root != / && -f $root/usr/local/bin/nura-session && -f $root/etc/phosh/phoc.ini ]]
case "${2:?profile}" in stable|connectivity) ;; *) exit 2;; esac
cd "$root"
for bin in pipewire pipewire-pulse wireplumber pactl pacat wpctl pw-cli pw-dump python3 bluetoothctl busctl aplay; do
    test -x "usr/bin/$bin"
done
test -x usr/lib/bluetooth/bluetoothd
test -f usr/lib/pipewire-0.3/libpipewire-module-pipe-tunnel.so
test -f usr/lib/spa-0.2/bluez5/libspa-codec-bluez5-sbc.so
test ! -e usr/bin/pulseaudio
test ! -e usr/share/wireplumber/wireplumber.conf.d/51-pulseaudio.conf
test -L etc/alsa/conf.d/99-pipewire-default.conf
# apk preserves previous system-wide defaults on package replacement.
rm -f etc/alsa/conf.d/99-pulseaudio-default.conf
mkdir -p etc/pulse/client.conf.d etc/systemd/user/{default.target.wants,sockets.target.wants,pipewire.service.wants} \
    etc/wireplumber/wireplumber.conf.d etc/xdg/autostart
printf 'autospawn = no\n' >etc/pulse/client.conf.d/90-nura.conf
for unit in pulseaudio.service pulseaudio.socket; do
    ln -sfn /dev/null "etc/systemd/user/$unit"
done
printf '[Desktop Entry]\nType=Application\nName=PulseAudio\nHidden=true\n' >etc/xdg/autostart/pulseaudio.desktop
for name in pipewire pipewire-pulse;do
    for u in socket service; do test -f "usr/lib/systemd/user/$name.$u"; done
    ln -sfn "/usr/lib/systemd/user/$name.socket" "etc/systemd/user/sockets.target.wants/$name.socket"
    ln -sfn "/usr/lib/systemd/user/$name.service" "etc/systemd/user/default.target.wants/$name.service"
done
ln -sfn /usr/lib/systemd/user/wireplumber.service etc/systemd/user/pipewire.service.wants/wireplumber.service
ln -sfn /usr/lib/systemd/user/wireplumber.service etc/systemd/user/pipewire-session-manager.service
install -m755 "$here/nura-audio-status" "$here/nura-audio-send" usr/local/bin/
wp=etc/wireplumber/wireplumber.conf.d/92-nura.conf
if [[ $2 == stable ]]; then
    ln -sfn /dev/null etc/systemd/system/bluetooth.service
    printf 'wireplumber.profiles = { main = { hardware.bluetooth = disabled } }\n' >"$wp"
    exit 0
fi
# Native Bluetooth activates from the existing UART HCI device, no hciattach.
sha256sum -c --quiet <<'SHA'
450f8c66f76b96da65c83f5d380922f55e1e4a4e661cd61b0109c53249e0d8d1  usr/lib/firmware/brcm/BCM4389C1.google,gs101-oriole.hcd
SHA
mkdir -p etc/systemd/system/{multi-user.target.wants,bluetooth.service.d}
for link in bluetooth.service dbus-org.bluez.service multi-user.target.wants/bluetooth.service; do
    ln -sfn /usr/lib/systemd/system/bluetooth.service "etc/systemd/system/$link"
done
cat >etc/systemd/system/bluetooth.service.d/92-nura.conf <<'UNIT'
[Unit]
ConditionPathExistsGlob=/sys/class/bluetooth/hci[0-9]*
[Service]
Restart=no
UMask=0077
StandardOutput=null
StandardError=null
UNIT
# Coldplug input devices and rfkill, even with the restricted Nura trigger.
trigger=etc/systemd/system/systemd-udev-trigger.service.d/80-nura.conf
if ! grep -q -- '--subsystem-match=bluetooth' "$trigger"; then
    printf '%s\n' 'ExecStart=/usr/bin/udevadm trigger --action=add --subsystem-match=bluetooth --subsystem-match=rfkill --subsystem-match=hidraw' >>"$trigger"
fi
cat >etc/bluetooth/main.conf <<'BLUE'
[General]
Name=Nura
ControllerMode=dual
AlwaysPairable=false
JustWorksRepairing=never
DiscoverableTimeout=120
SecureConnections=on

[Policy]
AutoEnable=false
BLUE
# A2DP output only. Voice requires the separate AoC PCM path.
cat >"$wp" <<'WP'
monitor.bluez.properties = {
  bluez5.roles = [ a2dp_source ]
  bluez5.codecs = [ sbc sbc_xq aac aptx aptx_hd ldac ]
  bluez5.enable-hw-volume = false
  bluez5.hfphsp-backend = "none"
}
wireplumber.settings = {
  bluetooth.autoswitch-to-headset-profile = false
}
WP
