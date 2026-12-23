. ./gst-env.sh
./fw-sim 2>/tmp/fw.log & sleep 0.3
cd ../vid
lauf() { ffmpeg -nostdin -hide_banner -loglevel error -y -c:v $1_v4l2m2m -i $2 -fps_mode passthrough -pix_fmt nv12 -f framemd5 /tmp/$3.md5 2>/tmp/$3.err; diff <(grep -v '^#' $2.md5 | awk '{print $2,$NF}') <(grep -v '^#' /tmp/$3.md5 | awk '{print $2,$NF}') >/dev/null && echo "GLEICH $3 $2" || echo "ANDERS $3 $2 $(grep -vc '^#' /tmp/$3.md5)"; }
for r in 1 2 3; do lauf h264 h264.mp4 a$r & lauf hevc hevc.mp4 b$r & lauf vp9 vp9.webm c$r & lauf mpeg2 mpeg2.ts d$r &
 for k in 1 2 3; do timeout -s KILL 0.$((k*2+1)) ffmpeg -nostdin -loglevel quiet -y -c:v h264_v4l2m2m -i h264.mp4 -f null - & done
 wait %2 %3 %4 %5 2>/dev/null; sleep 0.8; done
sleep 1.5; for i in 1 2 3; do rmmod gs101-mfc && insmod ../sim/gs101-mfc.ko && echo neu geladen; done; lauf h264 h264.mp4 nach
sleep 1.3; rmmod gs101-mfc; echo scan > /sys/kernel/debug/kmemleak; sleep 5; echo scan > /sys/kernel/debug/kmemleak; head -40 /sys/kernel/debug/kmemleak
sort /tmp/fw.log | uniq -c; dmesg | grep -vE 'gs101-mfc: (load|header)' | grep -A25 -E 'SIM-BUG|WARN|KASAN|UBSAN|circular|possible|gs101-mfc.g' | tail -40
