#!/usr/bin/env python3
"""strom-mittel.py <Sekunden> [Blocklänge]: mittlerer Akkustrom (max170xx current_now, 4 Hz) im Wachzustand,
je Block Mittel und Streuung in mA, am Ende Gesamtmittel. Positiv = Entladung. Für A/B-Vergleiche von
Verbrauchern außerhalb des SoC (WLAN-Chip, BT, Verstärker …) bei Lader aus (lader.py aus) und Display aus.
"""
import sys, time, statistics
P = "/sys/class/power_supply/max170xx_battery/current_now"
dauer = float(sys.argv[1]); block = float(sys.argv[2]) if len(sys.argv) > 2 else 10
alle = []; b = []; t0 = time.monotonic(); tb = t0
while time.monotonic() - t0 < dauer:
    b.append(-int(open(P).read()) / 1000.0)
    time.sleep(0.25)
    if time.monotonic() - tb >= block:
        print(f"  {statistics.mean(b):7.1f} ±{statistics.pstdev(b):5.1f}", flush=True)
        alle += b; b = []; tb = time.monotonic()
alle += b
print(f"Mittel {statistics.mean(alle):.1f} mA, Median {statistics.median(alle):.1f} mA, n={len(alle)}")
