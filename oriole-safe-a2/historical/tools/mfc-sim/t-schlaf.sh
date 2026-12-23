. ./gst-env.sh
echo 'module gs101_mfc +p' > /sys/kernel/debug/dynamic_debug/control
./fw-sim 2>/tmp/fw.log & sleep 0.3
cat > /tmp/p.py <<'P'
import sys, gi, time, hashlib, subprocess
gi.require_version("Gst", "1.0"); from gi.repository import Gst
Gst.init(None)
p = Gst.parse_launch("filesrc location=../vid/h264.mp4 ! qtdemux ! h264parse ! v4l2h264dec ! appsink name=s sync=false max-buffers=2")
s = p.get_by_name("s"); p.set_state(Gst.State.PLAYING); h = []; ts = []
sysfs = "/sys/devices/platform/gs101-mfc/power/runtime_status"
while True:
    b = s.emit("try-pull-sample", 5 * Gst.SECOND)
    if b is None: break
    ts.append(b.get_buffer().pts); 
    if len(ts) in (20, 45, 70): time.sleep(2.2); print("Pause:", open(sysfs).read().strip())
    if len(ts) in (30, 60) and len(sys.argv) > 1:
        print("Schlaf:", subprocess.run("echo 1 > /sys/module/mfc_sim/parameters/syssleep", shell=True).returncode)
print(len(ts), "Bilder, sortiert", ts == sorted(ts), "eos", s.get_property("eos")); p.set_state(Gst.State.NULL)
P
timeout -s KILL 50 python3 /tmp/p.py schlaf
# Schlaf mitten im laufenden Dekodieren
lauf() { ffmpeg -nostdin -hide_banner -loglevel error -y -c:v $1_v4l2m2m -i ../vid/$2 -fps_mode passthrough -pix_fmt nv12 -f framemd5 /tmp/$3.md5 2>/tmp/$3.err; diff <(grep -v '^#' ../vid/$2.md5 | awk '{print $2,$NF}') <(grep -v '^#' /tmp/$3.md5 | awk '{print $2,$NF}') >/dev/null && echo "GLEICH $3 $2" || echo "ANDERS $3 $2 $(grep -vc '^#' /tmp/$3.md5)"; }
for r in 1 2 3 4; do lauf h264 h264.mp4 x$r & A=$!; lauf hevc hevc.mp4 y$r & B=$!; for k in 1 2 3; do sleep 0.12; echo 1 > /sys/module/mfc_sim/parameters/syssleep || echo Schlaf-Fehler; done; wait $A $B; done
cat /sys/module/mfc_sim/parameters/power_cycles; sort /tmp/fw.log | uniq -c; dmesg | grep -E 'SIM-BUG|WARN|KASAN|UBSAN|circular|gs101-mfc.g|PM: ' | grep -v "PCI\|PM: h\|e820" | tail -20
