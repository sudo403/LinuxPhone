#!/usr/bin/env python3
# Erzeugt drivers/pci/controller/dwc/pcie-gs101-cal.c aus Googles
# pcie-exynos-gs101-rc-cal.c (kernel/google-modules/soc/gs, Zweig
# android-gs-raviole-6.1-android16, lokal quellen/soc/gs/…/dwc-whi/).
# Phase C.1, Spec docs/superpowers/specs/2026-10-14-pixel6-c1-pcie-link-design.md.
#
#   python3 -I scripts/gen-pcie-gs101-cal.py \
#       quellen/soc/gs/drivers/pci/controller/dwc-whi/pcie-exynos-gs101-rc-cal.c \
#       quellen/soc/gs/drivers/pci/controller/dwc-whi/pcie-exynos-rc.c \
#       > linux-k4/drivers/pci/controller/dwc/pcie-gs101-cal.c
#
# Übersetzt die Funktionen phy_all_pwrdn, phy_all_pwrdn_clear und
# pcie_phy_config Anweisung für Anweisung in Ablauf-Schritte, mit
# num_lanes = 1 (Kanal 1, WLAN; Android-Board-DT gs101-common.dtsi) und
# pcie_phy_config zusätzlich mit num_lanes = 2 (Kanal 0, Modem). Dazu aus
# pcie-exynos-rc.c den I/A-Sequenzer exynos_pcie_rc_use_ia (L1.2-Ausstieg,
# Plan docs/wlan/2026-11-24-pcie-l1ss-portierungsplan.md 1.5). Streng: Jede
# Zeile, die nicht erkannt wird, bricht mit Fehler ab – nichts wird geraten.
import ast
import re
import sys

FUNCS = [  # CAL-Funktion, Name, Lanes
    ("exynos_pcie_rc_phy_all_pwrdn", "gs101_pcie_phy_pwrdn", 1),
    ("exynos_pcie_rc_phy_all_pwrdn_clear", "gs101_pcie_phy_pwrdn_clear", 1),
    ("exynos_pcie_rc_pcie_phy_config", "gs101_pcie_phy_config", 1),
    ("exynos_pcie_rc_pcie_phy_config", "gs101_pcie_phy_config_2l", 2),
]

BASES = {  # Variablenname in der CAL → Bereich
    "phy_base_regs": "GS101_PCIE_RG_PHY",
    "exynos_pcie->phy_base": "GS101_PCIE_RG_PHY",
    "elbi_base_regs": "GS101_PCIE_RG_ELBI",
    "phy_pcs_base_regs": "GS101_PCIE_RG_PCS",
    "exynos_pcie->phy_pcs_base": "GS101_PCIE_RG_PCS",
}

NUM = r"(0x[0-9A-Fa-f]+|\d+)"
RE_W = re.compile(rf"^writel\({NUM},\s*([\w>-]+)\s*\+\s*{NUM}\);")
RE_R = re.compile(rf"^val = readl\(([\w>-]+)\s*\+\s*{NUM}\);")
RE_OR = re.compile(r"^val \|= (.+);")
RE_AND = re.compile(r"^val &= ~(.+);")
RE_WV = re.compile(rf"^writel\(val,\s*([\w>-]+)\s*\+\s*{NUM}\);")
RE_DELAY = re.compile(r"^(udelay|mdelay)\((\d+)\);")
IGNORE = re.compile(
    r"^(void __iomem \*|int num_lanes|u32 val;|u32 i;|"
    r"pr_debug\(|dev_info\(|\{|\})"
)


def ev(expr):
    """Wertet Bitausdrücke wie (1 << 4) | (1 << 5) aus – ohne eval():
    erlaubt sind nur Zahlen, << und |."""
    def walk(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, int):
            return n.value
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.LShift):
            return walk(n.left) << walk(n.right)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr):
            return walk(n.left) | walk(n.right)
        sys.exit(f"Ausdruck nicht erlaubt: {expr}")
    return walk(ast.parse(expr, mode="eval").body) & 0xFFFFFFFF


# exynos_pcie_rc_use_ia: nur exynos_elbi_write/exynos_ia_write(exynos_pcie, Wert, Offset)
RE_IA = re.compile(rf"^exynos_(elbi|ia)_write\(exynos_pcie,\s*([\w>-]+),\s*{NUM}\);")
IA_BASES = {"elbi": "GS101_PCIE_RG_ELBI", "ia": "GS101_PCIE_RG_IA"}
IA_PHYS = {  # Android nimmt die Ressourcen-Anfänge; je Kanal fest (pcie-gs101-seq.h)
    "exynos_pcie->elbi_base_physical_addr": "GS101_PCIE_ELBI_PHYS",
    "exynos_pcie->phy_base_physical_addr": "GS101_PCIE_PHY_PHYS",
    "exynos_pcie->ia_base_physical_addr": "GS101_PCIE_IA_PHYS",
}
# der Abzweig „use_ia = false“ am Anfang: der Treiber ruft den Ablauf nur mit L1ss
IA_IGNORE = re.compile(r"^(if \(!exynos_pcie->use_ia\) \{|pr_info\(|return;|\})")


def translate_ia(text, kanal=1):
    ops = []
    lines = [l.strip() for l in strip_comments(text).splitlines()]
    for l in (l for l in lines if l):
        if m := RE_IA.match(l):
            val = IA_PHYS.get(m.group(2))
            if val is None:
                if not re.fullmatch(NUM, m.group(2)):
                    sys.exit(f"I/A: unbekannter Wert: {l}")
                val = int(m.group(2), 0)
            elif kanal == 0:
                val = val.replace("_PCIE_", "_PCIE0_")
            ops.append(("W", IA_BASES[m.group(1)], int(m.group(3), 0), 0xFFFFFFFF, val))
            continue
        if IA_IGNORE.match(l):
            continue
        sys.exit(f"I/A: unbekannte Zeile: {l}")
    return ops


def body(src, name):
    m = re.search(rf"^(?:static )?void {name}\(.*?\)\n\{{\n(.*?)^\}}", src, re.S | re.M)
    if not m:
        sys.exit(f"Funktion {name} nicht gefunden")
    return m.group(1)


def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//.*", "", text)


def block(lines, i):
    """Zeilen ab i bis zur schließenden Klammer des schon offenen Blocks"""
    depth, a = 1, i
    while depth:
        depth += lines[i].count("{") - lines[i].count("}")
        i += 1
    return lines[a:i - 1], i


def entfalten(lines, lanes):
    """if (num_lanes == 2) und die Schleife über die Lanes auflösen"""
    out, i = [], 0
    while i < len(lines):
        l = lines[i]
        i += 1
        if l.startswith("if (num_lanes == 2)"):
            if l.endswith("{"):
                b, i = block(lines, i)
            else:
                b, i = [lines[i]], i + 1
            if lanes == 2:
                out += b
        elif l == "for (i = 0; i < num_lanes; i++) {":
            b, i = block(lines, i)
            for lane in range(lanes):
                out += [x.replace("(i * 0x800)", f"({lane} * 0x800)") for x in b]
        else:
            out.append(l)
    return out


RE_LANE = re.compile(r"^phy_base_regs \+= \((\d+) \* 0x800\);")


def translate(text, lanes):
    ops, rmw, versatz = [], None, 0
    lines = [l.strip() for l in strip_comments(text).splitlines()]
    lines = entfalten([l for l in lines if l], lanes)
    i = 0

    def lage(basis, off):
        return BASES[basis], int(off, 0) + (versatz if basis == "phy_base_regs" else 0)

    while i < len(lines):
        l = lines[i]
        i += 1
        if m := RE_LANE.match(l):
            versatz += int(m.group(1)) * 0x800
            continue
        if l == "phy_base_regs = exynos_pcie->phy_base;":
            versatz = 0
            continue
        if l.startswith("dev_info(") or l.startswith("pr_debug("):
            while not lines[i - 1].endswith(";"):
                i += 1
            continue
        if m := RE_W.match(l):
            ops.append(("W", *lage(m.group(2), m.group(3)), 0xFFFFFFFF, int(m.group(1), 0)))
            continue
        if m := RE_R.match(l):
            rmw = [*lage(m.group(1), m.group(2)), 0, 0]  # Bereich, off, setzen, löschen
            continue
        if rmw and (m := RE_OR.match(l)):
            v = ev(m.group(1))
            rmw[2] |= v
            rmw[3] &= ~v
            continue
        if rmw and (m := RE_AND.match(l)):
            v = ev(m.group(1))
            rmw[3] |= v
            rmw[2] &= ~v
            continue
        if rmw and (m := RE_WV.match(l)):
            if lage(m.group(1), m.group(2)) != (rmw[0], rmw[1]):
                sys.exit(f"RMW liest und schreibt verschiedene Register: {l}")
            ops.append(("RMW", rmw[0], rmw[1], rmw[2] | rmw[3], rmw[2]))
            rmw = None
            continue
        if m := RE_DELAY.match(l):
            us = int(m.group(2)) * (1000 if m.group(1) == "mdelay" else 1)
            ops.append(("D", None, 0, 0, us))
            continue
        if IGNORE.match(l):
            continue
        sys.exit(f"unbekannte Zeile: {l}")
    if rmw:
        sys.exit("RMW ohne Schreiben am Ende")
    return ops


def emit(cname, ops, out):
    out.append(f"static const struct gs101_pcie_op {cname}_ops[] = {{")
    for kind, rg, off, mask, val in ops:
        if kind == "W" and isinstance(val, str):
            out.append(f"\tGS101_PCIE_W({rg}, 0x{off:03X}, {val}),")
        elif kind == "W":
            out.append(f"\tGS101_PCIE_W({rg}, 0x{off:03X}, 0x{val:02X}),")
        elif kind == "RMW":
            out.append(f"\tGS101_PCIE_RMW({rg}, 0x{off:03X}, 0x{mask:X}, 0x{val:X}),")
        else:
            out.append(f"\tGS101_PCIE_DELAY({val}),")
    out.append("};")
    out.append(f"const struct gs101_pcie_seq {cname} = {{ {cname}_ops, ARRAY_SIZE({cname}_ops) }};")
    out.append("")


def main():
    src = open(sys.argv[1], encoding="utf-8").read()
    out = [
        "// SPDX-License-Identifier: GPL-2.0-only",
        "/*",
        " * PHY-Abläufe der gs101-PCIe-Kanäle 0 (Modem, zwei Lanes: „_2l“, „_ch0“)",
        " * und 1 (WLAN, eine Lane) als Daten. ERZEUGT von",
        " * scripts/gen-pcie-gs101-cal.py aus Googles pcie-exynos-gs101-rc-cal.c",
        " * (soc/gs, android-gs-raviole-6.1-android16) – nicht von",
        " * Hand ändern, sondern neu erzeugen. Phase C.1. Dazu der I/A-Sequenzer",
        " * (exynos_pcie_rc_use_ia aus pcie-exynos-rc.c) für den L1.2-Ausstieg.",
        " *",
        " * Lokal für das Pixel 6, nicht für upstream.",
        " */",
        "#include <linux/kernel.h>",
        "",
        '#include "pcie-gs101-seq.h"',
        "",
    ]
    for fn, cname, lanes in FUNCS:
        emit(cname, translate(body(src, fn), lanes), out)
    rc = open(sys.argv[2], encoding="utf-8").read()
    emit("gs101_pcie_ia", translate_ia(body(rc, "exynos_pcie_rc_use_ia")), out)
    emit("gs101_pcie_ia_ch0", translate_ia(body(rc, "exynos_pcie_rc_use_ia"), 0), out)
    sys.stdout.write("\n".join(out))


main()
