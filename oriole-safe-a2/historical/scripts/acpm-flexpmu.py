#!/usr/bin/env python3
# Liest (nur lesend) den ACPM-Puffer „FLEXPMU_DBG“ aus dem APM-SRAM, so wie
# Androids acpm_flexpmu_dbg.c (soc/gs drivers/soc/google/acpm): Zähler, ob SoC
# und MIF im SLEEP/SICD wirklich abgeschaltet wurden, und wer MIF anfordert.
# Ausführen auf dem Handy als root:
#   python3 acpm-flexpmu.py            alle Werte
#   python3 acpm-flexpmu.py kurz       eine Zeile (für Vorher/Nachher-Vergleich)
#   python3 acpm-flexpmu.py mif-immer-an 0|1   NICHT BENUTZEN: jeder Schreibzugriff ins APM-SRAM setzt das Handy
#                                      zurück (2026-11-13), unabhängig vom Wert. War gedacht als Androids mif_always_on
#                                      (schreibt ein Wort ins SRAM, gilt bis zum Neustart)
#   python3 acpm-flexpmu.py puffer     nur die Liste der benannten Puffer
#   Firmware-Protokoll: scripts/acpm-logroh.py + scripts/acpm-log-dekod.py (nie Textzeigern folgen)
#   python3 acpm-flexpmu.py stats      SOC_STATS/PMU_STATS (Schlafmodi, MIF-Anforderer AOC/GSA)
# Das APM-SRAM (0x02039000, 0x40000) ist gewöhnlicher Speicher, den auch der
# Mainline-Treiber exynos-acpm abbildet; gelesen werden nur die Verwaltungs-
# strukturen (initdata 0xA000) und der gefundene Puffer.
import mmap
import os
import sys

SRAM = 0x02039000
SRAM_LEN = 0x40000
INITDATA = 0xA000
DATA_LINE = 16
DATA_IDX = 8

# enum data_id aus acpm_flexpmu_dbg.c
DID = ["CPU_STATUS", "SEQ_STATUS", "CUR_SEQ0", "CUR_SEQ1",
       "PWR_MODE0", "PWR_MODE1", "PWR_MODE2", "PWR_MODE3", "PWR_MODE4", "PWR_MODE5",
       "SW_FLAG", "IRQ_STATUS", "IRQ_DATA", "IPC_AP_STATUS", "IPC_AP_RXDATA",
       "IPC_AP_TXDATA", "SOC_COUNT", "MIF_COUNT", "IPC_VTS0", "IPC_VTS1",
       "LOCAL_PWR", "MIF_ALWAYS_ON", "AP_COUNT_SLEEP", "MIF_COUNT_SLEEP",
       "AP_COUNT_SICD", "MIF_COUNT_SICD", "CUR_PMD", "CPU_INFORM01",
       "CPU_INFORM23", "CPU_INFORM45", "CPU_INFORM67",
       "INT_REG01", "INT_REG02", "INT_REG03", "INT_REG04", "INT_REG05",
       "INT_REG06", "INT_REG07", "INT_REG08", "INT_REG09", "INT_REG10",
       "INT_REG11", "LOG_STOP"]


MODI = ["SICD", "SLEEP", "SLEEP_SLCMON", "SLEEP_HSI1ON", "STOP"]


def soc_stats(u32, puffer):
    """struct soc_stats / pmu_stats aus acpm_power_stats.h (gs101). Zeiten in
    Ticks des ACPM-Zählers (FRC)."""
    basis, groesse = puffer["SOC_STATS"]
    if groesse != 656:
        raise SystemExit(f"SOC_STATS hat Größe {groesse}, erwartet 656")

    def u64(off):
        return u32(off) | (u32(off + 4) << 32)

    off = basis
    print("# LPM: Modus erfolgreich früh-geweckt Fehler Gesamtzeit letzter-Eintritt letzter-Austritt")
    for n in MODI:
        print(f"lpm {n:13}", *[u64(off + 8 * i) for i in range(6)])
        off += 48
    print("# MIF je Modus: aus-Zähler Gesamt-aus-Zeit zuletzt-aus zuletzt-an")
    for n in MODI:
        print(f"mif {n:13}", *[u64(off + 8 * i) for i in range(4)])
        off += 32
    print("# MIF-Anforderer: Anforderungen Gesamtzeit zuletzt-an zuletzt-ab")
    for n in ("AOC", "GSA"):
        print(f"mif_req {n:9}", *[u64(off + 8 * i) for i in range(4)])
        off += 32
    print("# SLC je Modus: aus-Zähler Gesamt-aus-Zeit zuletzt-aus zuletzt-an")
    for n in MODI:
        print(f"slc {n:13}", *[u64(off + 8 * i) for i in range(4)])
        off += 32
    print("slc_req AOC      ", *[u64(off + 8 * i) for i in range(4)])
    if "PMU_STATS" in puffer:
        b = puffer["PMU_STATS"][0]
        print("mif_pwr_req GSA  ", *[u64(b + 8 * i) for i in range(4)])


def main():
    modus = sys.argv[1] if len(sys.argv) > 1 else "alles"
    schreiben = modus == "mif-immer-an"
    fd = os.open("/dev/mem", (os.O_RDWR if schreiben else os.O_RDONLY) | os.O_SYNC)
    m = mmap.mmap(fd, SRAM_LEN, mmap.MAP_SHARED,
                  mmap.PROT_READ | (mmap.PROT_WRITE if schreiben else 0), offset=SRAM)

    # Nur ausgerichtete 32-Bit-Zugriffe: /dev/mem bildet das SRAM als
    # Gerätespeicher ab, unausgerichtete Zugriffe (memcpy) enden mit SIGBUS.
    woerter = memoryview(m).cast("I")

    def u32(off):
        if off < 0 or off + 4 > SRAM_LEN or off & 3:
            raise SystemExit(f"Offset 0x{off:x} außerhalb des SRAM/unausgerichtet")
        return woerter[off // 4]

    def u8(off):
        return (u32(off & ~3) >> (8 * (off & 3))) & 0xFF

    def text(off, n):
        roh = bytes(u8(off + i) for i in range(n))
        return roh.split(b"\0")[0].decode("ascii", "replace")

    plugins, anzahl = u32(INITDATA), u32(INITDATA + 4)
    if anzahl > 32:
        raise SystemExit(f"unplausible Plugin-Zahl {anzahl}")
    puffer = {}
    for i in range(anzahl):
        p = plugins + 48 * i
        ops = u32(p + 12)
        if not ops:
            continue
        version = text(ops + 16, 48)
        major = u8(ops + 64)
        name = text(u32(p + 44), 16) if u32(p + 44) else "?"
        if modus == "puffer" or modus == "alles":
            print(f"# Plugin {i}: id {u32(p)} „{name}“ angehängt {u8(p + 32)} "
                  f"Version „{version}“ major {major}")
        if u8(ops + 63) != 0 or major < 1:
            continue
        nxt = u32(ops + 68)
        runden = 0
        while nxt and runden < 64:
            groesse, adresse, weiter = u32(nxt), u32(nxt + 4), u32(nxt + 8)
            pname = text(nxt + 12, 12)
            puffer[pname] = (adresse, groesse)
            if modus == "puffer" or modus == "alles":
                print(f"#   Puffer „{pname}“ @0x{adresse:x} Größe {groesse}")
            nxt = weiter
            runden += 1
    if modus == "puffer":
        return
    if modus == "log":
        # Der frühere Modus folgte den Textzeigern der Einträge; manche zeigen in den
        # geschützten Anfang des SRAM (unter 0x5250) – das Handy blieb stehen (2×).
        raise SystemExit("Protokoll: scripts/acpm-logroh.py (Handy) + scripts/acpm-log-dekod.py (Rechner)")
    if modus == "stats":
        soc_stats(u32, puffer)
        return
    if "FLEXPMU_DBG" not in puffer:
        raise SystemExit("FLEXPMU_DBG nicht gefunden")
    basis, groesse = puffer["FLEXPMU_DBG"]
    if schreiben:
        # wie Androids debugfs flexpmu-dbg/mif_always_on: ein Wort, 0 oder 1
        wert = int(sys.argv[2])
        if wert not in (0, 1):
            raise SystemExit("nur 0 oder 1")
        off = basis + DATA_LINE * DID.index("MIF_ALWAYS_ON") + 0xC
        if text(off - 0xC, 8).strip() != "MIF_en":
            raise SystemExit("Zeile MIF_en nicht an der erwarteten Stelle")
        alt = u32(off)
        woerter[off // 4] = wert
        print(f"mif_immer_an {alt} -> {u32(off)}")
        return

    def w(did, i):
        return u32(basis + DATA_LINE * DID.index(did) + DATA_IDX + 4 * i)

    def b(did, i):
        return u8(basis + DATA_LINE * DID.index(did) + DATA_IDX + i)

    werte = {
        "sleep_frueh": w("AP_COUNT_SLEEP", 0), "sleep_soc": w("AP_COUNT_SLEEP", 1),
        "sleep_mif": w("MIF_COUNT_SLEEP", 1),
        "sicd_frueh": w("AP_COUNT_SICD", 0), "sicd_soc": w("AP_COUNT_SICD", 1),
        "sicd_mif": w("MIF_COUNT_SICD", 1),
        "seq_frueh": w("SOC_COUNT", 0), "seq_soc": w("SOC_COUNT", 1),
        "seq_mif": w("MIF_COUNT", 1),
        "mif_req_master": b("SW_FLAG", 6), "mif_req_zahl": b("SW_FLAG", 7),
        "mif_immer_an": w("MIF_ALWAYS_ON", 1),
    }
    if modus == "kurz":
        print(" ".join(f"{k}={v:#x}" if "master" in k else f"{k}={v}"
                       for k, v in werte.items()))
        return
    print(f"# FLEXPMU_DBG @0x{basis:x} Größe {groesse}")
    for k, v in werte.items():
        print(f"{k:16} {v} (0x{v:x})")
    print("# Rohzeilen (Name, 8 Byte Kopf, 2 Wörter)")
    for i, name in enumerate(DID):
        off = basis + DATA_LINE * i
        if off + 16 > basis + groesse:
            break
        kopf = text(off, 8)
        print(f"{i:2} {name:16} „{kopf:8}“ {u32(off + 8):08x} {u32(off + 12):08x}")


if __name__ == "__main__":
    main()
