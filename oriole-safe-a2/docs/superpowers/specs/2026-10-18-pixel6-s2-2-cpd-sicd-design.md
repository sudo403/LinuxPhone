# S.2.2 Tieferer Leerlauf im s2idle: CPD und SICD – Design

**Stand:** 2026-10-18, Nutzer: […]. Vorarbeit: `docs/suspend/2026-10-17-s2-android-analyse.md` (Abschnitt 3), Messungen `docs/suspend/2026-10-17-s2-messungen.md`.

## Ziel
Im s2idle (Schlaf 184–189 mA nach S.2.1) den SoC tiefer schlafen lassen, wie Android im normalen Leerlauf:
- **CPD** (Cluster Power Down) für Cluster 1 und 2.
- **SICD** (System Idle Clock Down; nach Androids Zählern auch MIF/DRAM).

Messbar gegen Schlaf mit C2 ohne CPD/SICD.

## Ausgangslage
- Mainline `exynos-pmu` (gs101) setzt bei jedem Leerlauf-Eintritt (`CPU_PM_ENTER`) den Hinweis `CPU_INFORM` = 1 (C2) und die Weck-Freigabe im PMU-Interrupt-Generator.
- Seit S.1 (Patch 0014) gilt das auch im s2idle.
- Der Sleep-Hook schaltet C2 im Schlaf ab (`C2_IM_SCHLAF=aus`): früher seltener Hänger, Test D 2026-10-17 ohne Hänger, C2 allein brachte nichts Messbares.

## Android (Quellen soc/gs)
`exynos-cpupm` stuft über `CPU_INFORM` des letzten ruhenden Kerns ab:
- **CPD** = 2 für Cluster 1 (CPU 4–5) und 2 (CPU 6–7). Cluster 0 nie. Keine Registerschreibzugriffe außer dem Hinweis.
- **SICD** = 3, nur wenn:
  - alle CPUs ruhen,
  - Cluster 1/2 in CPD sind,
  - keine „idle-ip“ beschäftigt ist.
- **Weckkonfiguration für SICD:**
  - `WAKEUP_STAT`=0, `WAKEUP_INT_EN` 0x3944 = 0x7f8f00ff
  - `WAKEUP2_STAT`=0, `WAKEUP2_INT_EN` 0x3964 = 0xc
  - EINT-Masken (schreibt Mainline-pinctrl im s2idle schon).
- **Ausstieg** durch den ersten aufwachenden Kern:
  - `exit_sicd`: Weck-Freigaben 0, GRP27/GRP31-Pending löschen.
  - Bei Abbruch `earlywkup_sicd`: zusätzlich `SYSTEM_CTRL` Bit 14 = 0, GRP4-Pending löschen.
  - Den Abbruch-Merker liest Android aus der EL3-Seite 0xBFFFF000 (bei uns in `sec_dram`, reserviert).

## Abweichung von Android (Risiko)
Android betritt SICD nur, wenn alle Domänen **ohne** `skip-idle-ip` aus sind. Bei uns bleiben AOC, BUS1, BUS2 und HSI2 (UFS, PCIe/WLAN) dauerhaft an, weil Linux sie nicht verwaltet. Ob die ACPM-Firmware SICD dann sauber ausführt, ist unbekannt. Deshalb ist SICD ein Experiment mit Schalter.

## Umsetzung (Kernel, Patch 0014 erweitert)
- **`exynos_pmu.gs101_tief`** (Laufzeit, 0644):
  - 0 = nur C2 (Standard, Verhalten wie bisher)
  - 1 = + CPD
  - 2 = + SICD
  - Wirkt nur zwischen `suspend_noirq` und `resume_noirq` eines s2idle und nur, wenn C2 im Schlaf erlaubt ist.
- **Buchführung unter `cpupm_lock`:**
  - ruhende CPUs (Bitmaske)
  - meldender Kern je Cluster
  - SICD-Merker
- **CPD:** Der letzte ruhende Online-Kern von Cluster 1/2 meldet CPD. Nur der meldende Kern nimmt die Meldung zurück, damit es kein doppeltes CPD gibt (vorsichtiger als Android, das den Stromzustand der Kerne prüft).
- **SICD:** Der letzte ruhende Online-Kern meldet SICD, wenn Cluster 1/2 gemeldet sind. Vorher schreibt er die Weckkonfiguration. Der erste aufwachende Kern räumt immer mit der Obermenge auf (`earlywkup_sicd`), deshalb bleibt die EL3-Seite ungelesen.
- **Zähler** `gs101_cpd_zahl`, `gs101_sicd_zahl` (nur lesbar).

## Tests
1. **Bau und Boot** mit `gs101_tief=0`: Verhalten unverändert.
2. **CPD:** `C2_IM_SCHLAF=an`, `gs101_tief=1`. Schlafzyklen per `s2-mess.sh` am Kabel mit abgeschaltetem Lader, CPD-Zähler muss steigen. Strom gegen C2 allein (Variante D).
3. **SICD:** `gs101_tief=2`, wie 2. Danach Alltagsprobe: WLAN-Wecken (ntfy), Power-Taste, RTC.
4. **Hänger:** Wächter per Ping. Bei Hänger erzwingt der Nutzer einen Neustart; das Handy kommt mit dem geflashten r76 hoch. Das Kernelpaket r76 wird danach per `apk add` zurückgespielt.

## Notschalter
- `echo 0 > /sys/module/exynos_pmu/parameters/gs101_tief`
- Hook `C2_IM_SCHLAF=aus` (Standard), dann keine `CPU_PM_ENTER` im Schlaf.

## Nicht Teil davon
- CPD/SICD im normalen Leerlauf (wach): später, falls der Schlaf-Gewinn trägt.
- „deep“ (SYS_SLEEP): eigene Phase.
