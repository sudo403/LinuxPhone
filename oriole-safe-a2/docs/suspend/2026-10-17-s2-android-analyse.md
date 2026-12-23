# S.2 Vorarbeit: Wie Android auf gs101 schläft (Quellenanalyse, 2026-10-17)

Quellen: Android `soc/gs` (G = `quellen/soc-gs/drivers/soc/google`), Android-DT (DT = `quellen/devices-gs101/dts`), Mainline-Baum (ML = `linux/`). Analyse durch einen Hilfsagenten, Zeilen dort nachprüfbar. PMU = 0x17460000 (Android schreibt per SMC `set_priv_reg`), PMU_INTR_GEN = 0x17470000 (MMIO).

## Kurzfassung
Linux schaltet den SoC nie selbst ab. Für Suspend-to-RAM (`deep`) stellt der Kernel nur ein:
1. Weckquellen (`WAKEUP_INT_EN`, EINT-Masken).
2. Den Modus-Hinweis `CPU_INFORM[cpu0]` = 4 (SLEEP).
3. Gut 1000 CMU-Register zum Sichern.
4. Drei Interrupt-Generator-Schreibzugriffe.

Danach ruft er das generische **PSCI SYSTEM_SUSPEND** (0xC400000E) auf. Den eigentlichen Abschaltvorgang (SoC + MIF) erledigt die ACPM-Firmware als undurchsichtige „EXT_FUNC“-Routinen. Fast alles auf Kernelseite sind **Datentabellen**. Die Firmware bleibt eine Blackbox.

## 1. Android Suspend-to-RAM (Fakten)
- Es gibt keine eigenen `platform_suspend_ops`. Android nutzt die generischen `psci_suspend_ops`; ML `drivers/firmware/psci/psci.c:530-592` ist derselbe Code.
- PM-Notifier (G `exynos-pm.c:361-379`) protokolliert nur; `exynos-cpuhp` stoppt seinen Hotplug-Manager.
- Gerätesuspend:
  - Thermik sendet ACPM-TMU `TMU_IPC_AP_SUSPEND` (Typ 0x04, Kanal 9).
  - cpufreq stellt die `resume-freq` ein.
  - Beide PCIe-RCs haben `use-pcieon-sleep = "false"` → Link aus, WLAN weckt über `wl_host_wake` (wie S.1b).
- `exynos-cpupm` `suspend_noirq`: setzt `system_suspended=1`, danach wird `CPU_PM_ENTER` ignoriert.
- Sekundär-CPUs gehen über das normale `freeze_secondary_cpus` aus (PSCI CPU_OFF).
- `exynos_pm_syscore_suspend` (G `exynos-pm.c:191-232`) mit `suspend_mode_idx = 8` = **SYS_SLEEP**. Der PCIe-an-Modus 13 wird auf gs101 nie gewählt.
  - `exynos_set_wakeupmask`:
    - `EINT_WAKEUP_MASK` 0x3a80/84/88 ← EINT-Weckmaske.
    - `WAKEUP_STAT` 0x3950 ← 0, dann `WAKEUP_INT_EN` 0x3944 ← **0x100BF** (RTC_ALARM, RTC_TICK, TRTC_ALARM/TICK, EINT, EINT_FAR, MAILBOX_AOC2AP, USB_REWA).
    - `WAKEUP2_STAT` 0x3954 ← 0, `WAKEUP2_INT_EN` 0x3964 ← 0.
    - Normale GIC-Interrupts wecken aus SLEEP nicht.
  - `pmucal_system_enter(SYS_SLEEP)`:
    - (a) `CPU_INFORM[cpu0]` (PMU+0x860) ← **4**. Hinweiswerte: C1=0, C2=1, CPD=2, SICD=3, SLEEP=4, SLEEP_SLCMON=5, SLEEP_HSI1ON=6, STOP=7.
    - (b) Tabelle `save_sleep` (1770 Einträge, `cal-if/gs101/flexpmu_cal_system_gs101.h:258-2029`): ~248 CMU-Register immer (APM, PERIC0/1, HSI1/2, TOP, CPUCL0–2, MIF0–3), ~747 nur bei eingeschalteter Domäne, der Rest Debug-Lesezugriffe.
    - (c) `enter_sleep`: `GRP2_INTR_BID_ENABLE` (0x17470200) Bit 0 = 1, GRP1-Pending Bit 0 löschen (0x1747010c/0x108), `CLUSTER0_CPU0_INT_EN` (PMU+0x1044) Bit 3 = 1.
- Schluss: `cpu_suspend(0, psci_system_suspend)` → **PSCI SYSTEM_SUSPEND**, Einsprung `cpu_resume`.
- Aufwachen über BL1 → PBL → EL3 → **BL2 Warmstart** → EL3; der AP-SoC ist wirklich stromlos.
- Resume (G `exynos-pm.c:234-276`):
  - ACPM-Zähler aus dem APM-SRAM-Puffer „FLEXPMU_DBG“ lesen.
  - Ohne SoC-Abschaltung: `earlywkup_sleep`. Sonst: `exit_sleep` (Weck-Freigaben 0, GRP-Pending löschen, PLL-Lock TPU/USB, DRCG wieder an, `TOP_OUT` 0x3920 Bits 7/9/11–14 setzen, `*_MEMCLK` Bit 0 = 0).
  - CMU-Register zurückschreiben.
  - Weckgrund aus `WAKEUP_STAT` (EINT = Bits 4|5).

## 2. Energiemodi
- Kerneltabelle: SYS_SICD, SYS_SLEEP, SYS_SLEEP_SLCMON, SYS_SLEEP_HSI1ON, SYS_STOP.
- APM-Routinen (EXT_FUNC): SoC 0x0–0x6, MIF 0x10–0x16, SLC 0x17–0x1D.
- Standard für Suspend ist **SYS_SLEEP**.

## 3. SoC-Leerlauf ohne Suspend (exynos-cpupm)
- **cpuidle:** einziger PSCI-Zustand „c2“, `arm,psci-suspend-param = <0x0010000>`, wie Mainline.
- **Tiefere Stufen** laufen nicht über `power_state`, sondern über einen `CPU_PM_ENTER`-Notifier:
  - C2: `CPU_INFORM`=1, GRP2-Freigabe des Kerns setzen, GRP1-Pending löschen.
  - CPD (Cluster aus): `CPU_INFORM`=2, ohne weitere Register. Erlaubt für CL1 (CPU 4–5) und CL2 (CPU 6–7), CL0 nicht.
  - SICD (System Idle Clock Down): `CPU_INFORM`=3 und Weck-Konfiguration `WAKEUP_INT_EN`=**0x7f8f00ff** (TIMER + nIRQOUT aller CPUs), `WAKEUP2_INT_EN`=0xc, EINT-Masken.
  - Ausstieg: `exit_sicd` bzw. `earlywkup_sicd`. Das Abbruch-Flag liest Android aus der EL3-Seite `0xBFFFF000 + 0x2C + 4*cpu`, Bit 5.
- **Bedingungen für SICD:**
  - Alle CPUs idle mit ≥ 10 ms Schlaflänge.
  - CL1/CL2 schon in CPD.
  - Keine „idle-ip“ beschäftigt: alle Domänen außer EH/G3D/HSI0/DISP/DPU aus, UFS/USB/PCIe/I2C/SPI ruhig.
  - Kein letzter Kern mitten im Ablauf; ACPM-Kanal leer.
- **SICD im s2idle:** mechanisch möglich (Mainline-s2idle ruft im PC-Modus `cpu_pm_enter()`), Android tut es nie. Voraussetzungen:
  - **C2 im s2idle muss hängerfrei sein.**
  - CPD-Hinweise und SICD-Weckkonfiguration.
  - MCT als Weckzeitgeber.

## 4. CPU-Hotplug im Suspend
- Android hat keinen Sonderweg.
- Beim Offline des letzten Kerns eines Clusters setzt Android den **CPD-Hinweis (2)**. Mainline `exynos-pmu` setzt immer C2 (1).
- Vermutung zum Hänger bei `pm_test=processors` im Spike: In Test E waren CPUs 1–7 schon aus, zusätzlich zu `platform` liefen also nur `cpuidle_pause/resume`. Der Hänger liegt daher evtl. gar nicht im Hotplug-Pfad. Mit dem heutigen Stand (PMU-Fix r65, bcmdhd) neu testen.

## 5. Lücken in Mainline
**(a) `deep` über PSCI SYSTEM_SUSPEND:**
1. CPD-Hinweis beim Offline des letzten Kerns eines Clusters; Test D/E neu.
2. gs101-`syscore_ops` in `exynos-pmu`:
   - Weckquellen, `CPU_INFORM`=4, `enter_sleep`, `exit_sleep`/`earlywkup_sleep`, Weckgrund.
   - Die EINT-Masken schreibt `gs101_pinctrl_suspend` schon.
3. CMU-Sichern/Zurückschreiben SoC-weit nach der `save_sleep`-Tabelle, dazu `exit_sleep`-DRCG/MEMCLK/TOP_OUT und ggf. `pmucal_lpm_init`.
4. Zustandsverlust außerhalb von ALIVE: UFS, PCIe/bcmdhd, USI, Anzeige, Pinctrl-Retention. GIC/Timer stellt vermutlich EL3 wieder her.
5. Unbekannt:
   - Ob EL3/ACPM SLEEP mit dem Mainline-ACPM-Zustand annehmen.
   - Ob MIF trotz AOC/GSA-Anforderungen abschaltet.
   - Wie sich der BL2-Warmstart mit dem Mainline-Speicherbild verträgt (NSCODE-Seite 0xBFFFF000 reserviert?).
   - Messhilfe: ACPM `power_stats` / „FLEXPMU_DBG“ (SICD/SLEEP-Zähler).

**(b) Tiefer schlafen im s2idle:** C2 hängerfrei → CPD für CL1/CL2 → SICD.

**Vermutung zum Ertrag:**

| Weg | Wirkung |
|---|---|
| CPD/SICD | senkt die ~200 mA deutlich |
| SYS_SLEEP („deep“) | einstellige mA |
