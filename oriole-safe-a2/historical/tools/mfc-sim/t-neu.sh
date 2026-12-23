# Abläufe, die ffmpeg und GStreamer nicht benutzen (v4l2-client.c)
FW_DELAY=${FW_DELAY:-0} ./fw-sim 2>/tmp/fw.log & sleep 0.3
C() { timeout -s KILL 60 ./v4l2-client "$@"; }
C reuse /dev/video0 ../vid/a.h264 ../vid/b.h264; C reuse /dev/video0 ../vid/b.h264 ../vid/c.h264
# Nur wenn ein anderer Strom läuft, wartet der Auftrag für den Kopf in der Schlange
(while :; do ffmpeg -nostdin -loglevel quiet -y -c:v h264_v4l2m2m -i ../vid/h264.mp4 -f null -; done) & L=$!
C capoff /dev/video0 ../vid/a.h264; kill $L; wait $L 2>/dev/null; pkill -x ffmpeg; sleep 1
C rennen /dev/video0 ../vid/a.h264 -
sleep 1.3; rmmod gs101-mfc; echo scan > /sys/kernel/debug/kmemleak; sleep 5; echo scan > /sys/kernel/debug/kmemleak; head -40 /sys/kernel/debug/kmemleak
dmesg | grep -A25 -E 'SIM-BUG|WARNING|KASAN|UBSAN|circular|INFO: possible|Unable to|BUG:' | tail -40
# „4 buffers, the stream needs …“: der Störer im Test „rennen“ schickt START, ohne die Puffer neu anzulegen
dmesg | grep -oE '(buffers, the stream|decoder stopped).*' | sort | uniq -c
