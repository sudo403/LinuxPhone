# GStreamer: "vids=datei:demuxer:parser:decoder,..."; Prüfsumme über alle Bilder gegen ffmpeg-Software
. ./gst-env.sh
echo 'module gs101_mfc +p' > /sys/kernel/debug/dynamic_debug/control
./fw-sim 2>/tmp/fw.log & sleep 0.3
for v in $(sed -n 's/.*vids=\([^ ]*\).*/\1/p' /proc/cmdline | tr , ' '); do IFS=: read f d p c <<< "$v"
	x10=""; case $f in *10.*) x10="videoconvert ! video/x-raw,format=I420_10LE ! ";; esac
	x=""; [ $d = - ] || x="! $d"
	timeout -s KILL 15 gst-launch-1.0 -m filesrc location=../vid/$f $x ! $p ! $c ! ${x10}videocodectestsink > /tmp/g 2>/tmp/ge
	i=$(grep -i checksum /tmp/g | grep -o '[0-9a-f]\{32,\}' | head -1); s=$(cat ../vid/$f.sum)
	[ "$i" = "$s" ] && echo "GLEICH gst $f" || { echo "ANDERS gst $f ist=$i soll=$s"; grep -v "^Details\|^streaming" /tmp/ge | tail -6; grep -i "checksum\|codectest" /tmp/g | cut -c1-300 | tail -2; }
done
sort /tmp/fw.log | uniq -c | head; dmesg | grep -E 'gs101-mfc |SIM-BUG|WARN|KASAN|UBSAN|circular' | tail -15 | cut -c1-170
