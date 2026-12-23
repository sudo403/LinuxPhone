#!/usr/bin/python3
"""odpm.py – Pixel 6: Verbrauch je Versorgungsschiene über die Leistungsmesser der PMICs
S2MPG10 (Haupt-PMIC, "m") und S2MPG11 (Sub-PMIC, "s"), nach Androids ODPM
(quellen/soc/gs: drivers/iio/power/odpm.c, drivers/regulator/s2mpg1{0,1}-powermeter.c,
include/linux/mfd/samsung/s2mpg1x-meter.h; Schienen aus devices-gs101/dts/gs101-pmic.dtsi).

Braucht den Kernel ab r247 (debugfs /sys/kernel/debug/gs101-meter/<PMIC>), als root.
Je PMIC 8 Kanäle gleichzeitig; die Akkumulatoren laufen im PMIC auch im Schlaf weiter und
werden mit jedem Auslesen geleert. Mittlere Leistung = Summe * Auflösung / Anzahl Abtastungen.
Der Zähler hat 20 Bit: bei 125 Hz Überlauf nach ~2,3 h – Messfenster kürzer halten.

  odpm.py schienen                      alle bekannten Schienen
  odpm.py setze m:B1,B2,L7,... s:B4,... Kanäle belegen (max. 8 je PMIC), Messer ein
  odpm.py start                         Akkumulatoren leeren (Beginn des Messfensters)
  odpm.py lies                          auslesen (und leeren): mW je Kanal seit start/letztem lies
  odpm.py satz <n>                      vordefinierten Satz n belegen (siehe "saetze", ab 0)
Strommodus: Kanalname mit "~I" (z. B. s:B9,B9~I – Leistung und Strom derselben Schiene ⇒ U = P/I).
Externe Kanäle (Shunt an VSYS): m:VC1–VC3 (C2 Modem, C3 RFFE), s:VC4–VC6 (C4 Display, C5 auf O6 WLAN-BT, C6 mmWave).
  odpm.py saetze                        die vordefinierten Sätze zeigen
Abweichung von Android: der Offset-Abgleich (DSM_TRIM, "w/a powermeter offset rising") wird
nicht geschrieben – Absolutwerte kleiner Lasten können dadurch etwas abweichen.
"""
import glob, os, sys, time, json

D = "/sys/kernel/debug/gs101-meter"
ZUSTAND = "/run/odpm-belegung.json"

# Auflösung Leistung in mW/LSB (s2mpg1x-register.h)
CMS, CMD, CMT = 0.006105006, 0.012210012, 0.018315018
VM, BB = 0.012210012, 0.010989011
R = {"DVS_N150": 0.000228938, "N150": 0.000457875, "P150": 0.000915751, "N300": 0.000915751,
     "P300": 0.001831502, "DVS_N450": 0.000686813, "N450": 0.001373626, "DVS_N800": 0.001221001,
     "N800": 0.002442002, "P800": 0.004884005, "N1000": 0.001418251}

def ldo(n): return 0x20 + n

# Stromauflösung in mA/LSB (s2mpg1x-register.h, *_CURRENT) für den Strommodus (Kanalname mit "~I")
IK = {"DVS_N150": 0.036630037, "N150": 0.036630037, "P150": 0.036630037, "N300": 0.073260073,
      "P300": 0.073260073, "DVS_N450": 0.10989011, "N450": 0.10989011, "DVS_N800": 0.195360195,
      "N800": 0.195360195, "P800": 0.195360195, "N1000": 0.244200244}
IB = {CMS: 0.976800977, CMD: 1.953601954, CMT: 2.93040293}
IRES = {}

# name -> (muxsel, Auflösung, Bezeichnung laut Schaltplan, Buck-Freigabe (Byte, Bit) oder None)
M = {}
for n, res, nm in [(1, CMS, "S1M_VDD_MIF"), (2, CMT, "S2M_VDD_CPUCL2"), (3, CMD, "S3M_VDD_CPUCL1"),
                   (4, CMS, "S4M_VDD_CPUCL0"), (5, CMT, "S5M_VDD_INT"), (6, CMS, "S6M_VDD_CPUCL2_M"),
                   (7, CMS, "S7M_VDD_INT_M"), (8, CMS, "S8M_LLDO2"), (9, CMS, "S9M_LLDO3"),
                   (10, CMT, "S10M_VDD_TPU")]:
    M["B%d" % n] = (n, res, nm, ((n - 1) // 8, 1 << ((n - 1) % 8))); IRES[("m", "B%d" % n)] = IB[res]
for n, k, nm in [(1, "DVS_N150", "L1M_ALIVE"), (2, "P800", "L2M_ALIVE"), (3, "N800", "L3M"), (4, "P150", "L4M"),
                 (5, "N150", "L5M_TCXO"), (6, "N150", "L6M_PLL"), (7, "DVS_N450", "L7M_VDD_HSI"),
                 (8, "N300", "L8M_USB"), (9, "P150", "L9M_USB"), (10, "P150", "L10M_USB"),
                 (11, "DVS_N150", "L11M_VDD_CPUCL1_M"), (12, "DVS_N800", "L12M_VDD_CPUCL0_M"),
                 (13, "DVS_N450", "L13M_VDD_TPU_M"), (14, "P150", "L14M_AVDD_TCXO"),
                 (15, "DVS_N800", "L15M_VDD_SLC_M"), (16, "N800", "L16M_PCIE0"), (17, "N800", "L17M_PCIE1"),
                 (18, "P150", "L18M_PCIE0"), (19, "P150", "L19M_PCIE1"), (20, "P150", "L20M_DMICS"),
                 (21, "P300", "L21M_DTLS"), (22, "P150", "L22M_DISP_VCI"), (23, "P300", "L23M_DISP_VDDI"),
                 (24, "N150", "L24M_UNUSED"), (25, "P150", "L25M_TSP_DVDD"), (26, "P150", "L26M_TS_AVDD"),
                 (27, "P150", "L27M_UDFPS_AVDD"), (28, "N300", "L28M_DISP_VDDD"), (29, "P150", "L29M_UNUSED"),
                 (30, "P150", "L30M_UNUSED"), (31, "P300", "L31M_NFC")]:
    M["L%d" % n] = (ldo(n), R[k], nm, None); IRES[("m", "L%d" % n)] = IK[k]

S = {}
for n, res, nm in [(1, CMD, "S1S_VDD_CAM"), (2, CMT, "S2S_VDD_G3D"), (3, CMS, "S3S_LLDO1"),
                   (4, CMS, "S4S_VDD2H_MEM"), (5, CMS, "S5S_VDDQ_MEM"), (6, CMS, "S6S_LLDO4"),
                   (7, VM, "S7S_MLDO"), (8, CMS, "S8S_VDD_G3D_L2"), (9, CMS, "S9S_VDD_AOC"),
                   (10, CMS, "S10S_VDD2L")]:
    S["B%d" % n] = (n, res, nm, ((n - 1) // 8, 1 << ((n - 1) % 8)))
    IRES[("s", "B%d" % n)] = 0.976800977 if res == VM else IB[res]   # VM-Buck S7S: VM_CURRENT
S["BD"] = (0xB, VM, "SD (UFS)", (1, 0x4))
S["BA"] = (0xC, VM, "SA (IO)", (1, 0x8))
S["BB"] = (0xD, BB, "BB_HLDO", (1, 0x10))
IRES[("s", "BD")] = IRES[("s", "BA")] = 0.976800977; IRES[("s", "BB")] = 0.879120879
for n, k, nm in [(1, "DVS_N800", "L1S_VDD_G3D_M"), (2, "DVS_N150", "L2S_VDD_AOC_RET"), (3, "P150", "L3S_UNUSED"),
                 (4, "P150", "L4S_UWB"), (5, "N450", "L5S_UNUSED"), (6, "P300", "L6S_PROX"),
                 (7, "P150", "L7S_SENSORS"), (8, "N1000", "L8S_UFS_VCCQ"), (9, "N150", "L9S_GNSS_CORE"),
                 (10, "P300", "L10S_GNSS_RF"), (11, "P150", "L11S_GNSS_AUX"), (12, "P300", "L12S_UNUSED"),
                 (13, "P150", "L13S_DPAUX"), (14, "P300", "L14S_UWB"), (15, "P150", "L15S_UNUSED")]:
    S["L%d" % n] = (ldo(n), R[k], nm, None); IRES[("s", "L%d" % n)] = IK[k]

# Externe Kanäle (VSEN über Shunt, Androids gs101-pmic.dtsi `external_rail`): Auflösung nach odpm-whi.c
# (ODPM_RAIL_TYPE_SHUNT): VRAIL 1,3186813 × VSHUNT 0,7935698 × TRIM 8 × 10 / Shunt[µΩ] = 83,718/Shunt mW/LSB.
# Abtastung extern 30,5125 Hz (EXT_30P_5125HZ = 2), Freigabe aller drei Kanäle wie Android (b/181251561).
def ext(shunt): return 1.3186813 * 0.7935698 * 8 * 10 / shunt
EXT = {"VC1": (0x5C, ext(10000), "VSEN_C1_NC", "m"), "VC2": (0x5D, ext(5000), "VSYS_PWR_MODEM", "m"),
       "VC3": (0x5E, ext(5000), "VSYS_PWR_RFFE", "m"), "VC4": (0x5C, ext(10000), "VSYS_PWR_DISPLAY", "s"),
       "VC5": (0x5D, ext(10000), "VSEN_C5 (O6: WLAN-BT)", "s"), "VC6": (0x5E, ext(10000), "VSYS_PWR_MMWAVE", "s")}
for n, (mux, res, nm, p) in EXT.items():
    (M if p == "m" else S)[n] = (mux, res, nm, None)

PMIC = {"m": dict(schienen=M, ctrl1=0x0, ctrl2=0x1, accmode=0x2, bucken=0x4, mux=0x6, acc=0x40, cnt=0x70),
        "s": dict(schienen=S, ctrl1=0x0, ctrl2=0x1, accmode=0x3, bucken=0x5, mux=0x7, acc=0x40, cnt=0x70)}

# Vordefinierte Sätze für die Zerlegung des Schlafstroms (je 8 Kanäle je PMIC)
SAETZE = [
    ("Bucks 1", "m:B1,B2,B3,B4,B5,B6,B7,B8", "s:B1,B2,B3,B4,B5,B6,B7,B8"),
    ("Bucks 2 + Alive/PLL/USB", "m:B9,B10,L1,L2,L3,L4,L5,L6", "s:B9,B10,BD,BA,BB,L1,L2,L8"),
    ("LDOs M 7–14, S 3–11", "m:L7,L8,L9,L10,L11,L12,L13,L14", "s:L3,L4,L5,L6,L7,L9,L10,L11"),
    ("LDOs M 15–22, S 12–15", "m:L15,L16,L17,L18,L19,L20,L21,L22", "s:L12,L13,L14,L15,B4,B5,B9,B10"),
    ("LDOs M 23–31", "m:L23,L24,L25,L26,L27,L28,L29,L30", "s:B3,B6,B7,BA,BB,L2,L8,L15"),
    ("Rest M 31", "m:L31,B1,B5,B7,B8,B9,L1,L2", "s:B4,B5,B9,B10,BA,BB,L2,L15"),
    ("Extern (VSYS) + Schlafposten", "m:VC2,VC3,B1,B4,B8,B9,L2,L3", "s:VC4,VC5,VC6,B3,B6,B7,B9,BA"),
]

def knoten(p):
    k = sorted(glob.glob(D + "/*"))
    if len(k) != 2:
        sys.exit("erwarte zwei Einträge unter %s (Kernel ab r247?), gefunden: %s" % (D, k))
    # pmic-1 = S2MPG10 (Haupt), pmic-2 = S2MPG11 (Sub)
    return k[0] if p == "m" else k[1]

def lesen(p, adr, n=1):
    f = knoten(p)
    with open(f, "w") as h: h.write("r %x %x" % (adr, n))
    with open(f) as h: return [int(x, 16) for x in h.read().split()]

def schreiben(p, adr, wert):
    with open(knoten(p), "w") as h: h.write("w %x %x" % (adr, wert))

def asynchron(p):
    """ASYNC_RD: Akkumulatoren in die Leseregister übernehmen (und leeren)"""
    c = PMIC[p]
    basis = lesen(p, c["ctrl2"])[0] & 0x7f
    schreiben(p, c["ctrl2"], basis | 0x80)
    for _ in range(50):
        if not lesen(p, c["ctrl2"])[0] & 0x80:
            return
        time.sleep(0.001)
    sys.exit("ASYNC_RD bleibt gesetzt (%s)" % p)

def setze(args):
    bel = {}
    for a in args:
        p, liste = a.split(":"); namen = liste.split(",")
        c = PMIC[p]
        if len(namen) > 8: sys.exit("höchstens 8 Kanäle je PMIC")
        for n in namen:
            if n.split("~")[0] not in c["schienen"]: sys.exit("unbekannte Schiene %s:%s" % (p, n))
            if n.endswith("~I") and (p, n[:-2]) not in IRES: sys.exit("kein Strommodus für %s:%s" % (p, n))
        ctrl1 = lesen(p, c["ctrl1"])[0]
        schreiben(p, c["ctrl1"], (ctrl1 & ~0x1f) | (4 << 2))          # Messer aus, 125 Hz
        en = [0, 0]
        imodus = 0
        for ch, n in enumerate(namen):
            if n.endswith("~I"): imodus |= 1 << ch
            mux, _, _, b = c["schienen"][n.split("~")[0]]
            schreiben(p, c["mux"] + ch, mux)
            if b: en[b[0]] |= b[1]
        for ch in range(len(namen), 8):
            schreiben(p, c["mux"] + ch, 0)
        schreiben(p, c["bucken"], en[0]); schreiben(p, c["bucken"] + 1, en[1])
        schreiben(p, c["accmode"], imodus)                            # Akkumulator: Leistung, Bit = Strom
        extern = any(n.split("~")[0] in EXT for n in namen)
        if extern:                                                    # wie odpm-whi.c: Rate, Kanäle 0x7
            ctrl2 = lesen(p, c["ctrl2"])[0] & 0x40
            schreiben(p, c["ctrl2"], ctrl2 | (0x7 << 3) | 2)
        schreiben(p, c["ctrl1"], (ctrl1 & ~0x1f) | (4 << 2) | 0x01 | (0x02 if extern else 0))  # Messer ein
        bel[p] = namen
    alt = {}
    if os.path.exists(ZUSTAND): alt = json.load(open(ZUSTAND))
    alt.update(bel); alt["t0"] = time.time()
    json.dump(alt, open(ZUSTAND, "w"))
    time.sleep(0.05)
    for p in bel: asynchron(p)
    print("belegt:", " ".join("%s:%s" % (p, ",".join(v)) for p, v in bel.items()))

def start():
    z = json.load(open(ZUSTAND))
    for p in ("m", "s"):
        if p in z: asynchron(p)
    z["t0"] = time.time(); json.dump(z, open(ZUSTAND, "w"))

def lies():
    z = json.load(open(ZUSTAND)); jetzt = time.time(); summe = 0.0
    for p in ("m", "s"):
        if p not in z: continue
        c = PMIC[p]; asynchron(p)
        roh = []
        for ch in range(8): roh += lesen(p, c["acc"] + 6 * ch, 6)
        cn = lesen(p, c["cnt"], 3)
        anz = cn[0] | cn[1] << 8 | (cn[2] & 0x0f) << 16
        for ch, n in enumerate(z[p]):
            b = roh[6 * ch:6 * ch + 6]
            acc = b[0] | b[1] << 8 | b[2] << 16 | b[3] << 24 | b[4] << 32 | (b[5] & 1) << 40
            _, res, nm, _ = c["schienen"][n.split("~")[0]]
            if n.endswith("~I"):
                ma = acc * IRES[(p, n[:-2])] / anz if anz else 0.0
                print("%s:%-5s %-20s %9.3f mA  (Summe 0x%x)" % (p, n, nm, ma, acc))
                continue
            mw = acc * res / anz if anz else 0.0
            summe += mw
            print("%s:%-3s %-20s %9.3f mW  (Summe 0x%x)" % (p, n, nm, mw, acc))
        print("%s: %d Abtastungen = %.1f s bei 125 Hz" % (p, anz, anz / 125.0))
    print("Summe der Kanäle %.1f mW, Fenster %.1f s (Uhr)" % (summe, jetzt - z.get("t0", jetzt)))
    z["t0"] = jetzt; json.dump(z, open(ZUSTAND, "w"))

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    if a[0] == "schienen":
        for p in ("m", "s"):
            for n, v in PMIC[p]["schienen"].items(): print("%s:%-3s mux 0x%02x %s" % (p, n, v[0], v[2]))
    elif a[0] == "saetze":
        for i, s in enumerate(SAETZE): print(i, s[0], s[1], s[2])
    elif a[0] == "satz": setze(list(SAETZE[int(a[1])][1:]))
    elif a[0] == "setze": setze(a[1:])
    elif a[0] == "start": start()
    elif a[0] == "lies": lies()
    else: sys.exit(__doc__)
