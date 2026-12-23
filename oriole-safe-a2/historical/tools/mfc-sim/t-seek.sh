. ./gst-env.sh
echo 'module gs101_mfc +p' > /sys/kernel/debug/dynamic_debug/control
./fw-sim 2>/tmp/fw.log & sleep 0.3
for v in $(sed -n 's/.*vids=\([^ ]*\).*/\1/p' /proc/cmdline | tr , ' '); do IFS=: read f d p c <<< "$v"
echo "== $f"; ln -sf /usr/lib/gstreamer-1.0/libgstapp.so /tmp/gp/; timeout -s KILL 40 python3 v4l2test.py ../vid/$f $d $p $c; done
sort /tmp/fw.log | uniq -c; dmesg | grep -E 'SIM-BUG|WARN|KASAN|UBSAN|circular|gs101-mfc.g' | uniq -c -f3 | tail -12
