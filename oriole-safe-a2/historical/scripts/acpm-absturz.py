#!/usr/bin/env python3
"""acpm-absturz.py: Absturzbericht der ACPM-Firmware nach einem Reset lesen (ab Kernel r218,
der die Bereiche reserviert). Quellen (REA Bootloader 2026-11-21):
  0xd8103000  Register des APM-Kerns, vom Debug-Kern (DBGC) nach dem Reset abgelegt
              (+0x44 Magic 0x23dead23; +0 = 0x23deadec -> Fehlerbehandlung lief:
              +4 Code, +8 Absturz-PC, +0xc Rahmenzeiger im APM-SRAM)
  0x90014000  Kopie des alten APM-SRAM 0x5000-0x40000 (bl2), APM-Adresse a = 0x9000f000 + a
  sudo python3 acpm-absturz.py [ordner]   gibt aus und legt Rohabbilder im Ordner ab
"""
import mmap, os, struct, sys
fd = os.open("/dev/mem", os.O_RDONLY)
def lies(phys, n):
    b = phys & ~0xfff
    m = mmap.mmap(fd, (phys - b + n + 0xfff) & ~0xfff, mmap.MAP_SHARED, mmap.PROT_READ, offset=b)
    d = m[phys - b:phys - b + n]; m.close(); return d
dss = lies(0xd8103000, 0x100)
sram = lies(0x90014000, 0x3b000)          # APM 0x5000 ..
def apm(a, n): return sram[a - 0x5000:a - 0x5000 + n]
w = struct.unpack("<64I", dss)
print("DSS +0x3000:", " ".join(f"{x:08x}" for x in w[:20]))
print(f"Magic +0x44 = {w[17]:08x} ({'gültig' if w[17] == 0x23dead23 else 'ungültig'})")
if w[0] == 0x23deadec:
    print(f"Fehlerbehandlung lief: Code 0x{w[1]:x}, Absturz-PC 0x{w[2]:08x}, Rahmen APM 0x{w[3]:x}, "
          f"Zusatz +0x{w[4]:x} x{w[5]}")
    r = w[3]
else:
    print("keine Fehlerbehandlung: R0-R15 =", " ".join(f"{x:08x}" for x in w[:16])); r = 0x3fe00
if 0x5000 <= r < 0x40000 - 0x100:
    f = struct.unpack("<48I", apm(r, 0xc0))
    print(f"Rahmen APM 0x{r:x}:")
    for i in range(0, 48, 8):
        print(f"  +{i*4:03x}: " + " ".join(f"{x:08x}" for x in f[i:i+8]))
fp = struct.unpack("<188I", apm(0x26388, 0x2f0))
print("FLEXPMU_DBG (APM 0x26388):")
for i in range(0, 188, 8):
    print(f"  +{i*4:03x}: " + " ".join(f"{x:08x}" for x in fp[i:i+8]))
st = struct.unpack("<52I", apm(0x3f730, 0xd0))
print("Zustände APM 0x3f730:", " ".join(f"{x:x}" for x in st))
if len(sys.argv) > 1:
    os.makedirs(sys.argv[1], exist_ok=True)
    open(sys.argv[1] + "/dss-3000.bin", "wb").write(dss)
    open(sys.argv[1] + "/apm-sram-5000.bin", "wb").write(sram)
