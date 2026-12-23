FW_DELAY=1000 ./fw-sim 2>/tmp/fw.log & sleep 0.3
cp ../vid/a.hdr /tmp/a.hdr
v4l2-compliance -d0 -s 20 --stream-from-hdr /tmp/a.hdr 2>&1 | sed -n '/^Test input/,$p'
sort /tmp/fw.log | uniq -c | head -20; dmesg | grep -A20 -E 'SIM-BUG|WARN|KASAN|UBSAN|circular|gs101-mfc gs' | tail -30
