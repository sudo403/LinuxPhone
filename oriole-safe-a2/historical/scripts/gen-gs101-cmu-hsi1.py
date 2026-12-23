#!/usr/bin/env python3
"""CMU_HSI1 für drivers/clk/samsung/clk-gs101.c erzeugen (Telefonie, Stufe M.1).

Quellen: Googles cal-if-Tabellen (cmucal-sfr.c: Register, cmucal-node.c:
Eltern der Gatter) und der vorhandene Block CMU_HSI2 in clk-gs101.c. HSI1 ist
bis auf UFS/MMC der Zwilling von HSI2 (PCIe GEN4_0 statt GEN4_1); von dort
kommen Namen, Bitlagen und Kennzeichen (kritisch/unbenutzt lassen) der Gatter.
Jede Abweichung (Register ohne Gegenstück, fremder Elternteil) bricht ab.

Aufruf: gen-gs101-cmu-hsi1.py <kernel-baum> <cal-if/gs101> → ändert
clk-gs101.c und include/dt-bindings/clock/google,gs101.h im Baum.
"""
import pathlib
import re
import sys

baum, cal = map(pathlib.Path, sys.argv[1:3])
clk = baum / "drivers/clk/samsung/clk-gs101.c"
dtb = baum / "include/dt-bindings/clock/google,gs101.h"
src = clk.read_text()
sfr = {m[1]: int(m[2], 16) for m in re.finditer(
    r"SFR\((\w+), (0x[0-9a-f]+), CMU_HSI1\)", (cal / "cmucal-sfr.c").read_text())}
eltern = {m[1]: m[2] for m in re.finditer(
    r"CLK_GATE\((\w+), (\w+),", (cal / "cmucal-node.c").read_text())}
assert len(sfr) > 80, len(sfr)
if "CMU_HSI1 ---" in src:
    sys.exit("CMU_HSI1 ist schon im Baum")


def zu2(name):
    """HSI1-Name → Name des Gegenstücks in HSI2"""
    n = name.replace("HSI1", "HSI2").replace("hsi1", "hsi2")
    n = re.sub(r"(PCIE_GEN4|IA_GEN4[AB]|GEN4[AB]_(?:DBI|SLV))_0", r"\1_1", n)
    return re.sub(r"(pcie_gen4|ia_gen4[ab]|gen4[ab]_(?:dbi|slv))_0", r"\1_1", n)


def zu1(name):
    n = name.replace("HSI2", "HSI1").replace("hsi2", "hsi1")
    n = re.sub(r"(PCIE_GEN4|IA_GEN4[AB]|GEN4[AB]_(?:DBI|SLV))_1", r"\1_0", n)
    return re.sub(r"(pcie_gen4|ia_gen4[ab]|gen4[ab]_(?:dbi|slv))_1", r"\1_0", n)


a = src.index("/* ---- CMU_HSI2 ---")
e = src.index("/* ---- CMU_MISC ---")
b2 = src[a:e]
def2 = {m[1]: int(m[2], 16) for m in re.finditer(r"#define (\w+)\s+(0x[0-9a-f]+)", b2)}

# HSI2 führt ein paar PHY_REFCLK_IN-Gatter als „CLK“, HSI1 als „GOUT“
gatter2 = {}
for m in re.finditer(r"((?:\t/\*[^\n]*\*/\n)?)\tGATE\((\w+),\s+\"(\w+)\",\s+\"(\w+)\",\s+(\w+),\s*21,\s*(\w+), 0\),", b2):
    gatter2[re.sub(r"_(CLK|GOUT)_BLK_", "_X_BLK_", m[5])] = m.groups()
anzahl2 = b2.count("\tGATE(")
assert len(gatter2) == anzahl2, (len(gatter2), anzahl2)

regs = sorted(sfr.items(), key=lambda x: x[1])
gates = []
for name, off in regs:
    if not name.startswith("CLK_CON_GAT_"):
        # zweiter Schein-Q-Kanal des PCIe-Blocks, nur bei HSI1 vorhanden
        assert zu2(name) in def2 or name == "DMYQCH_CON_PCIE_GEN4_0_QCH", name
        continue
    g = gatter2.get(re.sub(r"_(CLK|GOUT)_BLK_", "_X_BLK_", zu2(name)))
    assert g, "kein Gegenstück: " + name
    kom, idn, cname, elt, _, flags = g
    soll = eltern[name[len("CLK_CON_GAT_"):]]
    ist = {"mout_hsi2_bus_user": "MUX_CLKCMU_HSI1_BUS_USER",
           "mout_hsi2_pcie_user": "MUX_CLKCMU_HSI1_PCIE_USER",
           "oscclk": "OSCCLK_HSI1"}[elt]
    assert soll == ist, (name, soll, ist)
    gates.append((kom, zu1(idn), zu1(cname), zu1(elt), name, flags))

breite = max(len(n) for n, _ in regs)
tabs = (breite + len("#define ") + 8) // 8 * 8


def define(n, v):
    pos = len("#define ") + len(n)
    return "#define %s%s0x%04x" % (n, "\t" * ((tabs - pos + 7) // 8), v)


out = ["/* ---- CMU_HSI1 ------------------------------------------------------------ */", "",
       "/*",
       " * Lokal (Telefonie M.1): HSI1 trägt PCIe-Kanal 0 (Modem) und GPH0/GPH1.",
       " * Erzeugt von scripts/gen-gs101-cmu-hsi1.py aus Googles cal-if-Tabellen nach",
       " * dem Vorbild von CMU_HSI2.",
       " */", "",
       "/* Register Offset definitions for CMU_HSI1 (0x11800000) */"]
out += [define(n, v) for n, v in regs]
out += ["", "static const unsigned long hsi1_clk_regs[] __initconst = {"]
out += ["\t%s," % n for n, _ in regs]
out += ["};", "", "/* List of parent clocks for Muxes in CMU_HSI1 */",
        'PNAME(mout_hsi1_bus_user_p)\t= { "oscclk", "dout_cmu_hsi1_bus" };',
        'PNAME(mout_hsi1_pcie_user_p)\t= { "oscclk", "dout_cmu_hsi1_pcie" };', "",
        "static const struct samsung_mux_clock hsi1_mux_clks[] __initconst = {",
        '\tMUX(CLK_MOUT_HSI1_BUS_USER, "mout_hsi1_bus_user", mout_hsi1_bus_user_p,',
        "\t    PLL_CON0_MUX_CLKCMU_HSI1_BUS_USER, 4, 1),",
        '\tMUX(CLK_MOUT_HSI1_PCIE_USER, "mout_hsi1_pcie_user", mout_hsi1_pcie_user_p,',
        "\t    PLL_CON0_MUX_CLKCMU_HSI1_PCIE_USER, 4, 1),", "};", "",
        "static const struct samsung_gate_clock hsi1_gate_clks[] __initconst = {"]
for kom, idn, cname, elt, reg, flags in gates:
    out.append(kom + '\tGATE(%s,\n\t     "%s", "%s",\n\t     %s,\n\t     21, %s, 0),' %
               (idn, cname, elt, reg, flags))
out += ["};", ""]
info = b2[b2.index("static const struct samsung_cmu_info hsi2_cmu_info"):]
out.append(zu1(info).rstrip() + "\n\n")
neu = src[:a] + "\n".join(out) + src[a:]
eintrag = '\t}, {\n\t\t.compatible = "google,gs101-cmu-hsi2",'
assert neu.count(eintrag) == 1
neu = neu.replace(eintrag, '\t}, {\n\t\t.compatible = "google,gs101-cmu-hsi1",\n'
                  "\t\t.data = &hsi1_cmu_info,\n" + eintrag)
nr = "#define CLKS_NR_HSI2"
m = re.search(r"#define CLKS_NR_HSI2\s+\((\w+) \+ 1\)\n", neu)
neu = neu[:m.start()] + "#define CLKS_NR_HSI1\t(%s + 1)\n" % gates[-1][1] + neu[m.start():]
clk.write_text(neu)

ids = ["CLK_MOUT_HSI1_BUS_USER", "CLK_MOUT_HSI1_PCIE_USER"] + [g[1] for g in gates]
assert len(set(ids)) == len(ids)
h = dtb.read_text()
p = h.index("/* CMU_HSI2 */")
zeilen = ["/* CMU_HSI1 */"]
for i, n in enumerate(ids, 1):
    pos = 8 + len(n)
    zeilen.append("#define %s%s%d" % (n, "\t" * max(1, (72 - pos + 7) // 8), i))
dtb.write_text(h[:p] + "\n".join(zeilen) + "\n\n" + h[p:])
print("%d Register, %d Gatter, %d Kennungen" % (len(regs), len(gates), len(ids)))
