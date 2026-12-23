# erster Start mit normalem ffmpeg: Kopf kommt erst nach STREAMON
echo 'module gs101_mfc +p' > /sys/kernel/debug/dynamic_debug/control
./fw-sim 2>/tmp/fw.log & sleep 0.3
cd /tmp/work/vid
for i in 1 2; do timeout -s KILL 15 ffmpeg -nostdin -hide_banner -loglevel debug -y -c:v h264_v4l2m2m -i h264.mp4 -fps_mode passthrough -pix_fmt nv12 -f framemd5 /tmp/o.md5 2>/tmp/err; echo "Lauf $i: $(grep -vc '^#' /tmp/o.md5) Bilder"; grep -E "v4l2m2m @|EOF|nvalid" /tmp/err | grep -vE "probing|driver|nal_" | cut -c1-150 | tail -14; done
dmesg | grep -E 'gs101-mfc|SIM-BUG|WARN|KASAN' | tail -8
