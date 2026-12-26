# Injected by the VM harness only. No part of this service goes into SquashFS.
set -euo pipefail
exec >/dev/ttyAMA0 2>&1
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
trap 'echo "FAIL37 at $LINENO rc=$?"; systemctl --no-block poweroff' ERR
lab(){ (labapp "$@"); }
labapp(){
 exec setpriv --reuid=10000 --regid=10000 --init-groups env HOME=/home/lab XDG_RUNTIME_DIR=/run/user/10000 \
    XDG_CURRENT_DESKTOP=Phosh:GNOME XDG_SESSION_TYPE=wayland WAYLAND_DISPLAY=wayland-0 GDK_BACKEND=wayland \
    LIBGL_ALWAYS_SOFTWARE=1 GSK_RENDERER=cairo GDK_DISABLE=vulkan LANG=ru_RU.UTF-8 \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus "$@"
}
profile(){
 PHASE=$1 python3 - <<'PY'
# INCLUDE profile.py
PY
}
echo READY37 "$case_name" "$(cut -d' ' -f1 /proc/uptime)"
[[ -e /run/nura/ready && -S /run/user/10000/bus && $(cat /proc/sys/kernel/modules_disabled) == 1 ]]
[[ $(grep -c '^cpu[0-9]' /proc/stat) == 8 ]]
systemctl is-active dbus systemd-logind systemd-journald
lab gsettings get mobi.phosh.shell favorites
lab gsettings get sm.puri.phoc scale-to-fit
lab gsettings get org.gnome.desktop.background picture-uri-dark
ls /run/user/10000/wayland* || :
state=/var/lib/nura-persistent-fixture
uri=file:///usr/share/backgrounds/nura/nura-1.png
if [[ ! -e "$state/initialized" ]];then
 stage=1
 mkdir -p "$state" /etc/systemd/system/nura-persistent-fixture.service.d
 echo -e '[Service]\nEnvironment=LAB_MIGRATED=v1' >/etc/systemd/system/nura-persistent-fixture.service.d/80-test.conf
 lab sh -c 'mkdir -p "$HOME/Desktop"; echo native-doc >"$HOME/Desktop/proof.txt"'
 lab gsettings set org.gnome.desktop.background picture-uri "$uri"
 lab gsettings set org.gnome.desktop.background picture-uri-dark "$uri"
 lab gsettings set org.gnome.desktop.interface color-scheme default
 lab gsettings set org.gnome.nautilus.preferences click-policy single
 lab gsettings set mobi.phosh.shell quick-silent true
 lab gsettings set org.gnome.desktop.notifications show-banners true
 lab gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled true
 echo tree >"$state/initialized"
 touch /run/old-marker /tmp/old-marker /var/cache/old-marker /var/log/old-marker
 lab touch /home/lab/.cache/old-marker
else
 stage=2
 [[ $LAB_MIGRATED == v1 ]]
 for dir in /run /tmp /var/cache /var/log /home/lab/.cache;do [[ ! -e "$dir/old-marker" ]];done
 echo CONFIG_CACHE_OK
fi
[[ $(cat "$state/initialized") == tree ]]
if [[ $stage == 1 || $case_name == upgrade ]];then
 apk --no-network add /run/nura-fixture-tree.apk
fi
apk info -e tree
tree --version
[[ $(cat /home/lab/Desktop/proof.txt) == native-doc ]]
[[ $(lab gsettings get org.gnome.desktop.background picture-uri) == "'$uri'" ]]
[[ $(lab gsettings get org.gnome.desktop.background picture-uri-dark) == "'$uri'" ]]
[[ $(lab gsettings get org.gnome.desktop.interface color-scheme) == "'default'" ]]
[[ $(lab gsettings get org.gnome.nautilus.preferences click-policy) == "'single'" ]]
[[ $(lab gsettings get mobi.phosh.shell quick-silent) == true ]]
[[ $(lab gsettings get org.gnome.desktop.notifications show-banners) == true ]]
[[ $(lab gsettings get org.gnome.desktop.a11y.applications screen-keyboard-enabled) == true ]]
if [[ $case_name != base ]];then
 [[ $(lab gsettings get sm.puri.phoc scale-to-fit) == true ]]
 [[ ! -e /usr/local/bin/nura-monitor && ! -e /usr/local/bin/nura-tasks ]]
fi
sync
echo "FULLPERSIST_BOOT${stage}_READY GSettings+file+apk=ok"
sleep 22
lab busctl --user list | grep -E 'org.gnome.Shell |sm.puri|phosh' |sed -n "1,6p" || :
if [[ $stage == 1 && $case_name != network ]];then
 profile idle
 labapp gnome-system-monitor --show-resources-tab >/run/monitor.log 2>&1 &
 mon=$!
 sleep 28
 if kill -0 "$mon"; then
  echo CAPTURE_monitor!
  profile monitor
  echo CAPTURE_active!
  sleep 2
  tail -4 /run/monitor.log
  kill "$mon" || :
  wait "$mon" || :
 else
  tail /run/monitor.log
  echo MONITOR_FAILED
 fi
fi
if [[ $case_name == native || $case_name == preview || $case_name == network ]];then
 systemctl is-active upower NetworkManager power-profiles-daemon systemd-resolved || :
 upower -e || :
 powerprofilesctl list || :
 if powerprofilesctl set power-saver && [[ $(powerprofilesctl get) == power-saver ]] && powerprofilesctl set balanced;then echo PROFILE_SWITCH_OK;fi
 labapp gnome-control-center background >/run/settings.log 2>&1 &
 settings=$!
 sleep 18
 echo CAPTURE_settings!
 sleep 3
 tail -5 /run/settings.log
 kill "$settings" || :
 wait "$settings" || :
 labapp nura-diagnostics >/run/diag.log 2>&1 &
 diag=$!
 sleep 11
 echo CAPTURE_diagnostics!
 sleep 3
 if kill -KILL "$diag";then echo DIAG_KILL_OK;else tail /run/diag.log;fi
 wait "$diag" || :
 (
  set -ex
# INCLUDE network.sh
 ) &
 net=$!
 if wait "$net";then echo NET37_PASS;else echo NET37_FAIL;fi
 journalctl -b -u NetworkManager -u power-profiles-daemon -u upower --no-pager -n 12 -o cat
 echo EVENT37
 for service in upower NetworkManager;do
  if systemctl kill --signal=SIGKILL --kill-whom=main "$service"; then echo "KILL_OK $service";fi
 done
 if pkill -KILL -x phosh;then echo PHOSH_KILL_OK;fi
 sleep 3
 [[ $(cat /proc/sys/kernel/modules_disabled) == 1 ]]
 read -r a _ </run/nura/metrics
 sleep 2
 read -r b _ </run/nura/metrics
 [[ $b -gt $a ]]
 echo MOCK_ALIVE37
fi
journalctl -b --no-pager -o json --output-fields=PRIORITY,_SYSTEMD_UNIT | python3 -c '
import json,sys,collections
levels=collections.Counter()
for line in sys.stdin:
 row=json.loads(line)
 levels[str(row.get("PRIORITY","other"))]+=1
print("JOURNAL37",json.dumps(levels,sort_keys=True))'
echo FULLPERSIST_ORDERLY_POWEROFF
systemctl --no-block poweroff
