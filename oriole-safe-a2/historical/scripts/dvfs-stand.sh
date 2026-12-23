#!/bin/sh
# dvfs-stand.sh: DVFS-Stand nur lesend, als root (2026-11-25). (A) Buchführung der ACPM-Firmware je
# Domäne im APM-SRAM (0x02039000 + 0x286DC + id·0x24, weit oberhalb der Lesegrenze 0x5250; nie
# schreiben), (B) echte CPU-PLL je Cluster aus CMU_CPUCL0–2 (je auf einem Kern des Clusters gelesen,
# damit er sicher versorgt ist), (C) Linux: scaling_cur_freq (NICHT cpuinfo_cur_freq lesen – das
# setzt policy->cur per cpufreq_out_of_sync um) und gs101_mif „stand“.
python3 - <<'PY'
import mmap, os
w = memoryview(mmap.mmap(os.open("/dev/mem", os.O_RDONLY | os.O_SYNC), 0x40000, mmap.MAP_SHARED,
                         mmap.PROT_READ, offset=0x02039000)).cast("I")
print("A Firmware:", " ".join("%s=%d/%d" % (n, w[(0x286DC + i * 0x24) // 4], w[(0x286E0 + i * 0x24) // 4])
      for i, n in enumerate("mif int cpucl0 cpucl1 cpucl2 g3d g3dl2 tpu intcam tnr cam mfc disp bo".split())))
PY
# Python direkt per Heredoc (keine Datei in /tmp, die ein anderer Nutzer vorher anlegen könnte)
cpupll() {
	taskset -c "$1" python3 - "$2" "$3" "$4" "$5" <<'PY'
import mmap, os, struct, sys
b, dv, k = int(sys.argv[1], 16), int(sys.argv[2], 16), int(sys.argv[3])
m = mmap.mmap(os.open("/dev/mem", os.O_RDONLY | os.O_SYNC), 0x2000, mmap.MAP_SHARED, mmap.PROT_READ, offset=b)
r = lambda o: struct.unpack_from("<I", m, o)[0]
p = r(0x10c); M, P, S = (p >> 16) & 0x3ff, (p >> 8) & 0x3f, p & 7
print("B PLL %s: CON3 %08x -> %.0f MHz, MUX %08x, DIV %08x" % (sys.argv[4], p, 24.576 * k * M / (P << S), r(0x1000), r(dv)))
PY
}
cpupll 0 0x20c00000 0x1814 1 cl0
cpupll 4 0x20c10000 0x1804 1 cl1
cpupll 6 0x20c20000 0x1804 2 cl2
printf "C Linux: "; for p in 0 4 6; do printf "policy%s %s  " $p $(cat /sys/devices/system/cpu/cpufreq/policy$p/scaling_cur_freq); done
echo; echo "C MIF: $(cat /sys/module/gs101_mif/parameters/stand)"
