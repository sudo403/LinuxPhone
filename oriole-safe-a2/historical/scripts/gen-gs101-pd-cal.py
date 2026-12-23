#!/usr/bin/env python3
# Erzeugt drivers/pmdomain/samsung/exynos-pd-gs101-cal.h aus Androids
# flexpmu_cal_local_gs101.h (pmucal): je Energiedomäne die Liste der Register,
# die Android vor dem Aus sichert und nach dem An zurückschreibt (*_save),
# plus bedingte Schreibzugriffe vor dem Aus (tnr_off).
# Aufruf: gen-gs101-pd-cal.py <flexpmu_cal_local_gs101.h> > exynos-pd-gs101-cal.h
import re
import sys

# Domänen, die Linux über google,gs101-pd schaltet. g3d/embedded_g3d (S.2.3):
# embedded_g3d hat Schritte vor dem An (PLL-Mux, EMBEDDED_G3D_OUT, Pause) und
# nach dem Aus (PLL auf Umgehung). eh (S.2.3): ohne Treiber, bleibt aus – an
# gelassen hält sie den Datenbus von CORE wach, die MIF-Abschaltung der
# ACPM-Firmware bricht dann ab.
DOMAENEN = ["eh", "hsi0", "dpu", "disp", "g2d", "mfc", "csis", "pdp", "dns", "g3aa", "ipp",
            "itp", "mcsc", "gdc", "tnr", "bo", "tpu", "g3d", "embedded_g3d"]
PMU = 0x17460000
ZAHL = re.compile(r'^[0-9a-fA-Fx<>()|&~ ]+$')


def zahl(s):
    s = s.strip()
    if not ZAHL.match(s):
        raise SystemExit(f"kein Zahlenausdruck: {s!r}")
    return eval(s) & 0xffffffff


def eintraege(text):
    """Liefert die Argumentlisten aller PMUCAL_SEQ_DESC(...) in text."""
    pos = 0
    while True:
        i = text.find("PMUCAL_SEQ_DESC(", pos)
        if i < 0:
            return
        j = i + len("PMUCAL_SEQ_DESC(")
        tiefe, start, args = 1, j, []
        while tiefe:
            c = text[j]
            if c == '(':
                tiefe += 1
            elif c == ')':
                tiefe -= 1
                if not tiefe:
                    args.append(text[start:j])
            elif c == ',' and tiefe == 1:
                args.append(text[start:j])
                start = j + 1
            j += 1
        pos = j
        if len(args) != 10:
            raise SystemExit(f"unerwartete Argumentzahl: {args}")
        typ, name = args[0].strip(), args[1].strip().strip('"')
        yield (typ, name) + tuple(zahl(a) for a in args[2:])


def folge(quelle, name):
    m = re.search(r'struct pmucal_seq %s\[\] = \{(.*?)\n\};' % name, quelle, re.S)
    if not m:
        raise SystemExit(f"Folge {name} fehlt")
    return list(eintraege(m.group(1)))


def main():
    quelle = open(sys.argv[1]).read()
    out = []
    w = out.append
    w("/* SPDX-License-Identifier: GPL-2.0 */")
    w("/*")
    w(" * Erzeugt von scripts/gen-gs101-pd-cal.py aus Androids")
    w(" * cal-if/gs101/flexpmu_cal_local_gs101.h – nicht von Hand ändern.")
    w(" */")
    w("")
    tabelle = []
    for d in DOMAENEN:
        an, aus, save = folge(quelle, d + "_on"), folge(quelle, d + "_off"), folge(quelle, d + "_save")
        # An: [Schritte davor,] CONFIGURATION = 1, auf STATUS warten
        if [e[0] for e in an[-2:]] != ["PMUCAL_WRITE", "PMUCAL_WAIT"] or an[-2][2] != PMU or an[-2][5] != 1:
            raise SystemExit(f"{d}_on weicht ab")
        cfg = an[-2][3]
        if an[-1][3] != cfg + 4:
            raise SystemExit(f"{d}_on: STATUS nicht bei CONFIGURATION + 4")
        # Aus: [bedingte Schreibzugriffe,] CONFIGURATION = 0, warten [, Schritte danach]
        k = [i for i, e in enumerate(aus) if e[0] == "PMUCAL_WRITE" and e[2] == PMU and e[3] == cfg]
        if len(k) != 1 or aus[k[0]][5] != 0 or aus[k[0] + 1][0] != "PMUCAL_WAIT" or aus[k[0] + 1][3] != cfg + 4:
            raise SystemExit(f"{d}_off weicht ab")
        vor, nach = aus[:k[0]], aus[k[0] + 2:]
        # hsi0_off: unbedingtes Schreiben vor dem Aus (PLL_USB auf Umgehung)
        for e in vor:
            if e[0] == "PMUCAL_WRITE" and e[2] != PMU and not e[6] and not e[7]:
                continue
            if e[0] != "PMUCAL_COND_WRITE":
                raise SystemExit(f"{d}_off: unbekannter Schritt vor dem Aus")

        def schritte(liste, wo):
            erg = []
            for typ, name, base, off, mask, value, cbase, coff, cmask, cvalue in liste:
                if cbase or coff:
                    raise SystemExit(f"{d}_{wo}: Bedingung nicht unterstützt")
                if typ == "PMUCAL_WRITE" and base != PMU:
                    erg.append(("GS101_CAL_WRITE", name, base + off, mask, value))
                elif typ == "PMUCAL_SET_BIT_ATOMIC" and base == PMU and off <= 0x3fff:
                    erg.append(("GS101_CAL_PMU_SET_BIT", name, off, 0, value))
                elif typ == "PMUCAL_DELAY":
                    erg.append(("GS101_CAL_DELAY", name, 0, 0, value))
                else:
                    raise SystemExit(f"{d}_{wo}: unbekannter Schritt {typ}")
            return erg
        vor_an, nach_aus = schritte(an[:-2], "on"), schritte(nach, "off")
        ops = []
        for typ, name, base, off, mask, value, cbase, coff, cmask, cvalue in save:
            if typ == "PMUCAL_READ":
                continue  # nur Debug-Auslesen (DBG_NFO_*)
            if typ == "PMUCAL_SAVE_RESTORE":
                ops.append(("GS101_CAL_SAVE_RESTORE", name, base + off, mask, 0, 0, 0, 0))
            elif typ in ("PMUCAL_CHECK_SKIP", "PMUCAL_WAIT"):
                # Bedingungsfelder wertet Android nur bei den COND_-Typen aus
                # (pmucal_rae_restore_seq) – hier wie dort ohne Wirkung
                ops.append(("GS101_CAL_" + typ[len("PMUCAL_"):], name, base + off, mask, value, 0, 0, 0))
            else:
                raise SystemExit(f"{d}_save: unbekannter Typ {typ}")
        if ops:
            w(f"static const struct gs101_pd_cal_op gs101_cal_{d}_save[] = {{")
            for typ, name, pa, mask, value, cpa, cmask, cvalue in ops:
                w(f"\t{{ {typ}, 0x{pa:08x}, 0x{mask:08x}, 0x{value:08x}, 0, 0, 0 }}, /* {name} */")
            w("};")
            w("")
        if vor:
            w(f"static const struct gs101_pd_cal_op gs101_cal_{d}_pre_off[] = {{")
            for typ, name, base, off, mask, value, cbase, coff, cmask, cvalue in vor:
                if typ == "PMUCAL_WRITE":
                    w(f"\t{{ GS101_CAL_WRITE, 0x{base + off:08x}, 0x{mask:08x}, 0x{value:08x}, 0, 0, 0 }}, /* {name} */")
                    continue
                w(f"\t{{ GS101_CAL_COND_WRITE, 0x{base + off:08x}, 0x{mask:08x}, 0x{value:08x}, 0x{cbase + coff:08x}, 0x{cmask:08x}, 0x{cvalue:08x} }}, /* {name} */")
            w("};")
            w("")
        for liste, wo in ((vor_an, "pre_on"), (nach_aus, "post_off")):
            if liste:
                w(f"static const struct gs101_pd_cal_op gs101_cal_{d}_{wo}[] = {{")
                for typ, name, pa, mask, value in liste:
                    w(f"\t{{ {typ}, 0x{pa:08x}, 0x{mask:08x}, 0x{value:08x}, 0, 0, 0 }}, /* {name} */")
                w("};")
                w("")
        tabelle.append((d, cfg, bool(ops), bool(vor), bool(vor_an), bool(nach_aus)))
    w("static const struct gs101_pd_cal gs101_pd_cals[] = {")
    for d, cfg, hat_save, hat_vor, hat_an, hat_aus in tabelle:
        s = f"gs101_cal_{d}_save, ARRAY_SIZE(gs101_cal_{d}_save)" if hat_save else "NULL, 0"
        v = f"gs101_cal_{d}_pre_off, ARRAY_SIZE(gs101_cal_{d}_pre_off)" if hat_vor else "NULL, 0"
        a = f"gs101_cal_{d}_pre_on, ARRAY_SIZE(gs101_cal_{d}_pre_on)" if hat_an else "NULL, 0"
        n = f"gs101_cal_{d}_post_off, ARRAY_SIZE(gs101_cal_{d}_post_off)" if hat_aus else "NULL, 0"
        w(f"\t{{ 0x{cfg:04x}, {s}, {v}, {a}, {n} }}, /* {d} */")
    w("};")
    print("\n".join(out))


if __name__ == "__main__":
    main()
