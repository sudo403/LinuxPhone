#!/usr/bin/env python3
# Erzeugt drivers/soc/samsung/gs101-sleep-cal.h aus Androids
# flexpmu_cal_system_gs101.h (pmucal): die Folgen für SYS_SLEEP (Suspend-to-RAM,
# „deep“): save_sleep (Register sichern/zurückschreiben), enter_sleep,
# exit_sleep, earlywkup_sleep. Reine Debug-Lesezugriffe (PMUCAL_READ,
# PMUCAL_COND_READ) entfallen.
# Aufruf: gen-gs101-sleep-cal.py <flexpmu_cal_system_gs101.h> > gs101-sleep-cal.h
import importlib.util
import os
import sys

_spec = importlib.util.spec_from_file_location(
    "pdcal", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen-gs101-pd-cal.py"))
pdcal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pdcal)

TYPEN = {
    "PMUCAL_SAVE_RESTORE": "GS101_SLP_SAVE",
    "PMUCAL_COND_SAVE_RESTORE": "GS101_SLP_COND_SAVE",
    "PMUCAL_WRITE": "GS101_SLP_WRITE",
    "PMUCAL_COND_WRITE": "GS101_SLP_COND_WRITE",
    "PMUCAL_CHECK_SKIP": "GS101_SLP_CHECK_SKIP",
    "PMUCAL_WAIT": "GS101_SLP_WAIT",
    "PMUCAL_CLEAR_PEND": "GS101_SLP_CLEAR_PEND",
    "PMUCAL_SET_BIT_ATOMIC": "GS101_SLP_SET_BIT_ATOMIC",
}
WEG = ("PMUCAL_READ", "PMUCAL_COND_READ")


def main():
    quelle = open(sys.argv[1]).read()
    print("/* SPDX-License-Identifier: GPL-2.0 */")
    print("/*")
    print(" * Erzeugt von scripts/gen-gs101-sleep-cal.py aus Androids")
    print(" * cal-if/gs101/flexpmu_cal_system_gs101.h (SYS_SLEEP) – nicht von Hand ändern.")
    print(" */")
    basen = set()
    for c_name, name in (("gs101_slp_save", "save_sleep"), ("gs101_slp_enter", "enter_sleep"),
                         ("gs101_slp_exit", "exit_sleep"), ("gs101_slp_early", "earlywkup_sleep")):
        print(f"\nstatic const struct gs101_slp_op {c_name}[] = {{")
        n = 0
        for typ, reg, base, off, mask, val, cbase, coff, cmask, cval in pdcal.folge(quelle, name):
            if typ in WEG:
                continue
            if typ not in TYPEN:
                raise SystemExit(f"{name}: unbekannte Art {typ}")
            basen.add(base)
            if cbase:
                basen.add(cbase)
            print(f"\t{{ {TYPEN[typ]}, 0x{base:08x}, 0x{off:04x}, 0x{mask:08x}, 0x{val:08x}, "
                  f"0x{cbase:08x}, 0x{coff:04x}, 0x{cmask:08x}, 0x{cval:08x} }}, /* {reg.strip()} */")
            n += 1
        print("};")
        print(f"/* {name}: {n} Einträge */", file=sys.stderr)
    print("\nstatic const u32 gs101_slp_basen[] = {")
    for b in sorted(basen):
        print(f"\t0x{b:08x},")
    print("};")


if __name__ == "__main__":
    main()
