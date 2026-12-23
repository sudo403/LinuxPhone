#!/bin/sh
# clk-spur.sh <takt> <treiber> <gerät>: Treiber ab- und wieder anbinden, dabei alle Ein-/Ausschaltungen des Takts
# mit Aufrufkette mitschreiben (wer hält den Zähler?). als root. Beispiel: clk-spur.sh gout_cmu_cis_clk1 imx355 1-001a
T=/sys/kernel/tracing; C=$1; D=/sys/bus/i2c/drivers/$2
z() { grep -E " $C " /sys/kernel/debug/clk/clk_summary | awk '{print "Zähler", $2}'; }
echo "vorher: $(z)"; echo 0 > $T/tracing_on; echo > $T/trace
for e in clk_enable clk_disable; do echo "name==\"$C\"" > $T/events/clk/$e/filter; echo stacktrace > $T/events/clk/$e/trigger 2>/dev/null; echo 1 > $T/events/clk/$e/enable; done
echo 1 > $T/tracing_on
echo $3 > $D/unbind; sleep 1; echo "abgebunden: $(z)"; echo abgebunden > $T/trace_marker
echo $3 > $D/bind; sleep 4; echo "angebunden: $(z)"
echo 0 > $T/tracing_on
for e in clk_enable clk_disable; do echo '!stacktrace' > $T/events/clk/$e/trigger 2>/dev/null; echo 0 > $T/events/clk/$e/enable; echo 0 > $T/events/clk/$e/filter; done
grep -vE "^#|^$" $T/trace | grep -E "clk_enable:|clk_disable:|tracing_mark|=> " | grep -vE "ret_from_fork|kthread|worker_thread|process_one_work|el0|invoke_syscall|do_el0|vfs_write|ksys_write|kernfs" | sed -E 's/^.{34}//' | head -${4:-70}
