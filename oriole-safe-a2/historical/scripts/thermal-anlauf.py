#!/usr/bin/env python3
# thermal-anlauf.py [s]: 8 Lastprozesse starten und BIG-Temperatur, Takt (cpu6) und Drosselstufe
# so schnell wie möglich mitschreiben (Zeit in ms seit Lastbeginn). Zeigt, wie schnell die Drosselung greift.
import os, sys, time, subprocess
S = float(sys.argv[1]) if len(sys.argv) > 1 else 3
def r(p):
    with open(p) as f: return f.read().strip()
cd = [d for d in os.listdir('/sys/class/thermal') if d.startswith('cooling_device') and
      r(f'/sys/class/thermal/{d}/type') == 'cpufreq-cpu6']
cs = f'/sys/class/thermal/{cd[0]}/cur_state' if cd else None
ps = [subprocess.Popen(['sh', '-c', 'while :; do :; done']) for _ in range(8)]
t0 = time.monotonic(); out = []; last = None
while time.monotonic() - t0 < S:
    a = time.monotonic()
    row = (int(r('/sys/class/thermal/thermal_zone1/temp')) // 1000,
           int(r('/sys/devices/system/cpu/cpufreq/policy6/scaling_cur_freq')) // 1000,
           r(cs) if cs else '-')
    b = time.monotonic()
    if row != last: out.append((int((a - t0) * 1000), int((b - a) * 1000)) + row); last = row
for p in ps: p.kill()
print('ms lesedauer °C MHz stufe')
for o in out: print(*o)
