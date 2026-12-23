. ./gst-env.sh
echo 'module gs101_mfc +p' > /sys/kernel/debug/dynamic_debug/control
./fw-sim 2>/tmp/fw.log & sleep 0.3
cd ../vid
# Größenwechsel: 320x240, 640x368, 176x144, 320x240, je 30 Bilder
timeout -s KILL 15 gst-launch-1.0 -q filesrc location=wechsel.h264 ! h264parse ! v4l2h264dec ! videoconvert ! video/x-raw,format=I420 ! filesink location=/tmp/w.raw
for t in a b c a; do ffmpeg -nostdin -loglevel error -i $t.h264 -fps_mode passthrough -pix_fmt yuv420p -f rawvideo -; done > /tmp/s.raw
cmp /tmp/w.raw /tmp/s.raw && echo "GLEICH gst Größenwechsel ($(stat -c %s /tmp/w.raw) Bytes)" || ls -l /tmp/*.raw
timeout -s KILL 15 ffmpeg -nostdin -loglevel error -y -c:v h264_v4l2m2m -i wechsel.h264 -noautoscale -fps_mode passthrough -pix_fmt yuv420p -f rawvideo /tmp/wf.raw; echo "ffmpeg Größenwechsel: $(stat -c %s /tmp/wf.raw) von $(stat -c %s /tmp/s.raw) Bytes"; cmp /tmp/wf.raw /tmp/s.raw
sort /tmp/fw.log | uniq -c; dmesg | grep -E 'SIM-BUG|WARN|KASAN|UBSAN|circular|gs101-mfc.g' | tail -20
