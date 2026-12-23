# Schleife und Springen mit festgehaltenen Bildern (braucht lückenlose Puffernummern)
FW_DELAY=${FW_DELAY:-0} ./fw-sim 2>/tmp/fw.log & sleep 0.3
for h in 0 3 6; do for m in 0 7; do echo "HALTEN=$h MITTE=$m $(HALTEN=$h MITTE=$m SCHLEIFEN=8 timeout -s KILL 60 ./v4l2-client schleife /dev/video0 ../vid/a.h264 | tail -1)"; done; done
./v4l2-client reuse /dev/video0 ../vid/a.h264 ../vid/b.h264 | tail -1
grep -c 'buffer .* after' /tmp/fw.log
sleep 1.3; rmmod gs101-mfc; echo scan > /sys/kernel/debug/kmemleak; sleep 3; echo scan > /sys/kernel/debug/kmemleak; head -20 /sys/kernel/debug/kmemleak
dmesg | grep -A25 -E 'SIM-BUG|WARNING|KASAN|UBSAN|circular|INFO: possible|Unable to|BUG:' | tail -30
