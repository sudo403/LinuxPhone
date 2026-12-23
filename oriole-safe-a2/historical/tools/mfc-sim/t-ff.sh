# ffmpeg über den Treiber gegen Software: $VIDS
./fw-sim 2>/tmp/fw.log & sleep 0.3
cd /tmp/work/vid
for v in $(sed -n 's/.*vids=\([^ ]*\).*/\1/p' /proc/cmdline | tr , ' '); do
	n=${v#*:}; c=${v%%:*}; p=nv12; case $n in *10.*) p=p010le;; esac
	timeout -s KILL 15 ffmpeg -nostdin -hide_banner -loglevel warning -y -c:v ${c}_v4l2m2m -i $n -fps_mode passthrough -pix_fmt $p -f framemd5 /tmp/o.md5 2>/tmp/err; r=$?
	if diff <(grep -v '^#' $n.md5 | awk '{print $2,$NF}') <(grep -v '^#' /tmp/o.md5 | awk '{print $2,$NF}') > /tmp/d; then echo "GLEICH $n ($(grep -vc '^#' /tmp/o.md5) Bilder)"
	else echo "ANDERS $n rc=$r soll $(grep -vc '^#' $n.md5) ist $(grep -vc '^#' /tmp/o.md5)"; head -6 /tmp/d; grep -v deprecat /tmp/err | tail -8; fi
done
grep -E "BUG|closed" /tmp/fw.log | sort | uniq -c | head -20
dmesg | grep -E 'gs101-mfc|SIM-BUG|WARN|KASAN|UBSAN|circular|INFO' | head -20
