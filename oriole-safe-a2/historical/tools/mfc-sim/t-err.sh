echo 'module gs101_mfc +p' > /sys/kernel/debug/dynamic_debug/control
for e in $(sed -n 's/.*faults=\([^ ]*\).*/\1/p' /proc/cmdline | tr , ' '); do
	export "$e"; ./fw-sim 2>/tmp/fw.log & P=$!; sleep 0.3
	for v in h264:h264.mp4 ; do n=${v#*:}; c=${v%%:*}
	timeout -s KILL 12 ffmpeg -nostdin -hide_banner -loglevel error -y -c:v ${c}_v4l2m2m -i ../vid/$n -fps_mode passthrough -pix_fmt nv12 -f framemd5 /tmp/o.md5 2>/tmp/err; r=$?
	echo "$e: $n rc=$r, $(grep -vc '^#' /tmp/o.md5) Bilder, davon richtig $(comm -12 <(grep -v '^#' ../vid/$n.md5 | awk '{print $2,$NF}' | sort) <(grep -v '^#' /tmp/o.md5 | awk '{print $2,$NF}' | sort) | wc -l)"
	sort /tmp/err | uniq -c | head -5
	done
	cat /tmp/fw.log | sort | uniq -c | head; kill $P; wait $P 2>/dev/null; unset ${e%%=*}; sleep 1.5
	echo "- danach:"; ./fw-sim 2>/tmp/fw.log & P=$!; sleep 0.2; timeout -s KILL 12 ffmpeg -nostdin -hide_banner -loglevel error -y -c:v h264_v4l2m2m -i ../vid/h264.mp4 -fps_mode passthrough -pix_fmt nv12 -f framemd5 /tmp/o.md5; grep -vc '^#' /tmp/o.md5; kill $P; sleep 1.3
done
dmesg | grep -E 'gs101-mfc|SIM-BUG|WARN|KASAN|UBSAN|circular|INFO|hung' | uniq -c -f3 | tail -40
