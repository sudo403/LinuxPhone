# Guard both this fragment and the complete VM fixture, before any ERR trap.
if [ "$0" != /run/nura-persistent-fixture.sh ] ||
   [ ! -b /dev/vdb1 ] ||
   [ ! -f /run/nura/trial39 ] ||
   [ "$(cat /run/nura/trial39)" != virtual ] ||
   [ "$(cat /sys/class/block/vdb/size)" != 1050624 ]; then
    echo 'VM fixture only' >&2
    return 64 2>/dev/null || exit 64
fi
# END VM GUARD
if [[ "$stage" = 2 ]]; then
 echo FULLPERSIST_ORDERLY_POWEROFF
 systemctl --no-block poweroff
 exit 0
fi
systemctl is-active nura-desktop.service
lab systemctl --user is-active mobi.phosh.OSK.service
if lab wpctl status >/dev/null && lab pactl info >/dev/null && lab pw-cli ls Node >/dev/null; then echo AUDIO52_PASS; fi
lab /usr/local/bin/nura-audio-status || :
echo OSK52_WARNINGS "$(journalctl -b -o cat --no-pager | grep -c 'Unable to toggle OSK' || :)"
osk(){
 lab gdbus call --session --dest sm.puri.OSK0 --object-path /sm/puri/OSK0 --method sm.puri.OSK0.SetVisible "$1"
}
if (( await_attach )); then
 labapp python3 -u - >/run/entry.log 2>&1 <<'PY' &
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, GLib
w=Gtk.Window(title="Ввод")
entry=Gtk.Entry(placeholder_text="Проверка экранной клавиатуры")
w.set_child(entry)
w.present()
entry.grab_focus()
w.get_frame_clock().connect("after-paint",lambda *args: print("PAINT", flush=True))
GLib.MainLoop().run()
PY
 entry=$!
 for i in {1..36}; do grep -q PAINT /run/entry.log && break; sleep 1; done
fi
if osk true; then
 if (( await_attach )); then sleep 30; else sleep 4; fi
 echo CAPTURE_osk!
 sleep 3
 if osk false; then echo OSK_HIDDEN; fi
fi
if (( await_attach )); then
 sleep 6
 echo CAPTURE_hidden!
 sleep 3
 kill "$entry" || :
 wait "$entry" || :
fi
# A private EGL test with a real compositor and no Mali render node.
rc=0
lab timeout -k 2 20 env LD_LIBRARY_PATH=/opt/ni05-mesa/lib /opt/ni05-mesa/probe || rc=$?
if [[ "$rc" = 3 || "$rc" = 2 ]]; then echo WL_PROBE_FALLBACK; fi
app(){
 local label=$1 delay=$2 pid
 shift 2
 # In-memory VM trace only. Never forward application or protocol payloads.
 if (( await_attach )); then
  labapp env WAYLAND_DEBUG=client "$@" >"/run/$label.log" 2>&1 &
 else
  labapp "$@" >"/run/$label.log" 2>&1 &
 fi
 pid=$!
 echo "OPEN $label"
 if (( await_attach )); then
  limit=140
  [[ "$label" != mobile ]] || limit=205
  # Software GL under TCG may need more than a minute for its first buffer.
  [[ "$label" != softpipe ]] || limit=280
  [[ "$label" != firefox ]] || limit=375
  for (( i=0; i<limit; i+=2 )); do
   kill -0 "$pid" 2>/dev/null || break
   if grep -qE '[.]attach[(]wl_buffer' "/run/$label.log"; then
    echo "ATTACHED $label"
    break
   fi
   sleep 2
  done
  case "$label" in
   firefox) sleep 36 ;;
   loupe|settings) sleep 15 ;;
   *) sleep 9 ;;
  esac
 else
  sleep "$delay"
 fi
 if kill -0 "$pid" 2>/dev/null; then
  echo "APP_OK $label"
  echo "CAPTURE_${label}!"
  sleep 5
  if [[ "$label" = firefox ]]; then
   # Synthetic VM only. Never print raw about:support (profiles and identifiers).
   lab timeout 4 wl-paste | awk 'tolower($0) ~ /^(compositing|window protocol|webgl [12] driver renderer|webgl [12] driver wsi info|webrender|hw_compositing|протокол окна|композитинг)[[:space:]:]/ {print "FF50", substr($0,1,135)}' | head -24 || :
   grep -E 'lib(EGL|GL\.so|GLES|gallium|wayland-client)' "/proc/$pid/maps" | awk '{print "FFLIB", $NF}' | sort -u || :
  fi
  if [[ "$label" = softpipe && "$await_attach" = 1 ]]; then
   grep -Ei 'failed to realize|OpenGL.*disabled|egl.*(failed|error)|renderer.*(fail|error)|GSK_RENDERER|GDK_DISABLE|unsupported.*GL' "/run/$label.log" \
      | grep -vE 'wl_|xdg_|zwp_|gtk_' | cut -c1-140 | head -20 || :
  fi
  kill "$pid" || :
  wait "$pid" || :
 else echo "APP_FAILED $label"; fi
 if (( await_attach )); then rm -f "/run/$label.log"; fi
 sleep 2
}
base=/opt/ni05-mesa/run
labapp /opt/ni05-mesa/scroll.py >/run/scroll.log 2>&1 &
scroll=$!
if (( await_attach )); then
 for i in {1..42}; do grep -q 'NI050 scroll' /run/scroll.log && break; sleep 1; done
else sleep 11; fi
grep -E "^NI050 scroll" /run/scroll.log || tail -6 /run/scroll.log
kill "$scroll" 2>/dev/null || :
wait "$scroll" || :
app settings 27 "$base" /usr/bin/gnome-control-center background
app mobile 18 "$base" /usr/bin/phosh-mobile-settings
app nautilus 18 "$base" /usr/bin/nautilus --new-window
app monitor 18 "$base" /usr/bin/gnome-system-monitor --show-resources-tab
app loupe 20 "$base" /usr/bin/loupe /usr/share/backgrounds/nura/nura-1.png
# Exercise private ELF resolution in a real isolated Wayland session.
probe_flags=()
if ((await_attach)); then probe_flags=(GDK_DEBUG=opengl GSK_DEBUG=renderer EGL_LOG_LEVEL=debug); fi
app softpipe 32 env "${probe_flags[@]}" GDK_DISABLE=vulkan,gl-api GSK_RENDERER=gl LIBGL_ALWAYS_SOFTWARE=1 \
 LD_LIBRARY_PATH=/opt/ni05-mesa/lib LD_PRELOAD=/opt/ni05-mesa/app.so:/opt/ni05-mesa/lib/libGLESv2.so.2 \
 /usr/bin/gnome-system-monitor --show-resources-tab
app firefox 80 env MOZ_ENABLE_WAYLAND=1 /usr/lib/firefox/firefox about:support
journalctl -b -o cat --no-pager | grep -E '^NI(044|050) app' | head -60 || :
# NETWORK
curl -4fsS --connect-timeout 4 --noproxy '*' --max-time 7 https://nura.test:8443/ >/dev/null && exit 1 || rc=$?
test "$rc" = 60
echo TLS_BAD_CA_60
echo FULLPERSIST_ORDERLY_POWEROFF
systemctl --no-block poweroff
