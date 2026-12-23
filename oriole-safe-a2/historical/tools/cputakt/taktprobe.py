#!/usr/bin/env python3
"""taktprobe.py [Runden]: Kommen Taktwünsche bei der ACPM-Firmware richtig an? (root, nur auf dem Handy)

Setzt auf allen drei CPU-Clustern gleichzeitig zufällige Taktstufen (scaling_min/max_freq), in Salven ohne Pause,
und vergleicht danach Linux, die Buchführung der Firmware (APM-SRAM, nur lesend) und die echten PLLs.
Geschrieben für clk_acpm.nowait=1 (Taktwechsel ohne Warten auf die Antwort)."""
import mmap, os, random, struct, sys, threading, time

C = "/sys/devices/system/cpu/cpufreq/policy%d/"
R = int(sys.argv[1]) if len(sys.argv) > 1 else 200
fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
sram = memoryview(mmap.mmap(fd, 0x40000, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x02039000)).cast("I")
fw = lambda i: (sram[(0x286DC + i * 0x24) // 4], sram[(0x286E0 + i * 0x24) // 4])
CL = {0: (2, 0x20c00000, 1), 4: (3, 0x20c10000, 1), 6: (4, 0x20c20000, 2)}     # Policy: Firmware-Nummer, CMU, PLL-Faktor
lies = lambda p, n: open(C % p + n).read().split()
stufen = {p: [int(x) for x in lies(p, "scaling_available_frequencies")] for p in CL}
grenzen = {p: (lies(p, "cpuinfo_min_freq")[0], lies(p, "cpuinfo_max_freq")[0]) for p in CL}
gesetzt = {}
wechsel = lambda p: int(lies(p, "stats/total_trans")[0])


def setze(p, f):
    alt = gesetzt.get(p, 0)
    for n in (("scaling_max_freq", "scaling_min_freq") if f >= alt else ("scaling_min_freq", "scaling_max_freq")):
        open(C % p + n, "w").write(str(f))
    gesetzt[p] = f


def pll(p):
    os.sched_setaffinity(0, {p})
    m = mmap.mmap(fd, 0x2000, mmap.MAP_SHARED, mmap.PROT_READ, offset=CL[p][1])
    v = struct.unpack_from("<I", m, 0x10c)[0]
    os.sched_setaffinity(0, range(8))
    return 24576 * CL[p][2] * ((v >> 16) & 0x3ff) / (((v >> 8) & 0x3f) << (v & 7))


def salve(p, n):
    for _ in range(n):
        setze(p, random.choice(stufen[p]))


falsch = falsch_pll = geprueft = unterwegs = 0
warten = []
a, t0 = {p: wechsel(p) for p in CL}, time.time()
try:
    for r in range(R):
        th = [threading.Thread(target=salve, args=(p, 8)) for p in CL]
        [t.start() for t in th]
        [t.join() for t in th]
        t = time.perf_counter()
        while time.perf_counter() - t < 0.02 and any(fw(CL[p][0])[0] != gesetzt[p] for p in CL):
            pass
        warten.append((time.perf_counter() - t) * 1e3)
        for p in CL:
            geprueft += 1
            soll, ist = gesetzt[p], fw(CL[p][0])
            # Stand vor dem vorletzten Wechsel zufällig schon der gewünschte: Die Firmware ist noch unterwegs (gemessen bis 0,5 ms)
            if ist[0] != soll:
                unterwegs += 1
                t = time.perf_counter()
                while ist[0] != soll and time.perf_counter() - t < 0.02:
                    ist = fw(CL[p][0])
            if ist[0] != soll or int(lies(p, "scaling_cur_freq")[0]) != soll:
                falsch += 1
                if falsch < 6:
                    print("falsch: policy%d Soll %d, Firmware %s, Linux %s" % (p, soll, ist, lies(p, "scaling_cur_freq")[0]))
            if r % 10 == 0 and abs(pll(p) - soll) > soll * 0.01:
                falsch_pll += 1
                if falsch_pll < 6:
                    print("PLL: policy%d Soll %d, gemessen %.0f" % (p, soll, pll(p)))
finally:
    for p in CL:
        open(C % p + "scaling_min_freq", "w").write(grenzen[p][0])
        open(C % p + "scaling_max_freq", "w").write(grenzen[p][1])
d = time.time() - t0
warten.sort()
print("%d Wechsel in %.1f s (%.0f/s), %d Stände geprüft: %d falsch, PLL falsch %d; %d noch unterwegs; Firmware fertig nach Median %.2f ms, längstens %.2f ms"
      % (sum(wechsel(p) - a[p] for p in CL), d, sum(wechsel(p) - a[p] for p in CL) / d, geprueft, falsch, falsch_pll, unterwegs,
         warten[len(warten) // 2], warten[-1]))
