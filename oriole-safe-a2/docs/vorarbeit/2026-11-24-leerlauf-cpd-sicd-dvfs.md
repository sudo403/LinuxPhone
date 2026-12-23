# Wacher Leerlauf: CPD/SICD und DVFS wie Android – Vorarbeit (2026-11-24)

Reine Quellenarbeit am Rechner: kein Gerätezugriff, nichts gebaut, nichts geändert. Ausgangslage: wach mit Display aus
~200 mA am Akku, s2idle ~133 mA, deep 43 mA.

Kennzeichnung: **[B]** = im Quelltext oder in einem vorhandenen Messprotokoll belegt (Datei:Zeile), **[V]** = Vermutung
oder Schluss, am Gerät zu prüfen. **[P]** = Zeilenangabe aus dem Plan `docs/suspend/2026-11-24-cpd-sicd-leerlauf-plan.md`
übernommen und hier nicht neu gelesen.

Pfade: `A/` = `quellen/soc/gs/`, `D/` = `quellen/devices-gs101/dts/`, `K/` = `linux-k4/` (Zweig `haupt-r193`, Spitze
`763fc8de5` = Stand r258), `cpupm.c` = `A/drivers/soc/google/exynos-cpupm.c`, `pmu.c` = `K/drivers/soc/samsung/exynos-pmu.c`,
`KD/` = `K/arch/arm64/boot/dts/exynos/google/`.

Dieses Dokument baut auf dem Plan vom selben Tag auf (dort stehen die Schritte 0–9 im Einzelnen). Neu sind hier: die
Gegenprobe der Kernaussagen, vier Berichtigungen des Plans (Abschnitt 0), die Schutzkette gegen SICD während laufender
Transfers (Abschnitt 3), die DVFS-Tabelle (Abschnitt 4) und die Rangliste (Abschnitt 5).

## 0. Kurzfassung und Berichtigungen zum Plan

- **Androids Schutz gegen „SICD während eines Transfers“ ist eine reine Software-Liste im Kernel** (idle-ip in
  `exynos-cpupm`), kein Hardware-Register. Jeder Bustreiber meldet sich **vor** dem Einschalten seines Takts als beschäftigt
  und **nach** dem Abschalten als ruhend. Dazu kommen vier weitere Sicherungen (Abschnitt 3.1). **Der Port hat davon keine
  einzige Prüfung** – er ist nur deshalb sicher, weil CPD/SICD seit r257 allein in der s2idle-Schleife laufen, in der alle
  Geräte schon schlafen.
- **CPD im Betrieb braucht idle-ip nicht** und ist der kleinste, in sich geschlossene Schritt. SICD im Betrieb braucht die
  vollständige idle-ip-Liste, die ACPM-Flush-Prüfung, die UART-RTS-Behandlung und einen geprüften Timer-Weckweg.
- **DVFS: Der Verdacht „INTCAM/TNR/CAM/MFC/BO/TPU stehen zu hoch“ trifft nach der einzigen vorhandenen Messung nicht zu.**
  Sie stehen auf Androids Mindeststufe. Höher als bei Android stehen nur **INT** (200 statt 100 MHz, und das auch bei
  Android nur ohne WLAN-Link und ohne USB) und **DISP** (400 MHz fest, betrifft nur Display an).

Berichtigungen des Plans `2026-11-24-cpd-sicd-leerlauf-plan.md`:

| Aussage im Plan | Befund |
|---|---|
| 1.4: PCIe-idle-ip aus `A/drivers/pci/controller/dwc/pcie-exynos-rc.c:3855–3860, 4099–4104, 5755–5762` | [B] Für gs101 wird `dwc-whi/` gebaut (`A/Kbuild:14`). Richtig: `A/drivers/pci/controller/dwc-whi/pcie-exynos-rc.c:3399–3405` (beschäftigt), `:3660–3666` (ruhend), `:5372–5378` (Anlegen, Anfang ruhend), `use-sicd` lesen `:1833–1845`. Inhalt gleich. |
| 1.4: Domänen mit idle-ip = g2d, mfc, csis, pdp, itp, dns, g3aa, ipp, mcsc, gdc, tnr, bo, tpu | [B] Es fehlt **`pd_embedded_g3d`** (`D/gs101-pm-domains.dtsi:69–76`, kein `skip-idle-ip`; nur `pd_g3d` hat es, `:65`). Eine arbeitende GPU sperrt SICD also über die Domäne. Das beantwortet auch die offene Frage „Mali und idle-ip“ (Plan 5.8). |
| 2.4: „PCIe-WLAN dauernd beschäftigt, kein `DHD_PCIE_RUNTIMEPM`“; „dwc3 ohne Runtime-PM“ | überholt. [B] bcmdhd-Runtime-PM ist seit r253 an (`bcmdhd/Kbuild:575`, wie Android `quellen/bcmdhd4389/Kbuild:550`), der dwc3-Glue hat Runtime-PM (`K/drivers/usb/dwc3/dwc3-exynos.c:298–309, 377–378`). Der Fall „Display aus, WLAN im Leerlauf, Kabel ab“ erfüllt damit Androids idle-ip-Bedingungen – genau der Fall, um den es hier geht. |
| 2.3: SPI-Einhängepunkt `K/drivers/spi/spi-s3c64xx.c:1466–1478` | [B] seit r256 verschoben: Runtime-Suspend `:1484–1494`, Runtime-Resume `:1496 ff.` (dort auch `exynos_usi_reconfigure`, `:1523`). |

## 1. Androids exynos-cpupm auf gs101

### 1.1 Zustände und Gerätebaum

[B] cpuidle kennt je Kern **einen** Zustand „c2“ (`D/gs101-cpu.dtsi:125–155`): `arm,psci-suspend-param = <0x0010000>`,
Eintritt/Austritt/Mindestverweilzeit 70/160/2000 µs (Ananke, CPU 0–3), 150/190/2500 µs (Enyo, CPU 4–5), 235/220/3500 µs
(Hera, CPU 6–7). Kein `local-timer-stop`. PSCI 1.0 per SMC (`:158–161`). **CPD und SICD sind keine cpuidle-Zustände** und
haben keinen eigenen PSCI-Parameter: Der Kern geht immer mit demselben Parameter in C2; was die Firmware daraus macht,
bestimmt der Hinweis in `CPU_INFORM` (1 = C2, 2 = CPD, 3 = SICD), den `exynos-cpupm` im `CPU_PM_ENTER`-Notifier schreibt.

[B] Knoten `cpupm` (`D/gs101-cpu.dtsi:171–243`):

| Modus | Art | `target-residency` | `siblings` | `entry-allowed` | Bedeutung auf Oriole |
|---|---|---|---|---|---|
| `cpd_cl0` | Cluster | 10000 µs | CPU 0–3 | fehlt | nie betreten (Cluster mit Boot-Kern) |
| `cpd_cl1` | Cluster | 10000 µs | CPU 4–5 | CPU 4–5 | mittlerer Cluster stromlos |
| `cpd_cl2` | Cluster | 10000 µs | CPU 6–7 | CPU 6–7 | großer Cluster stromlos |
| `sicd` | System | 10000 µs | CPU 0–7 | CPU 0–7 | System Idle Clock Down |

- Weckmasken (`:212–236`): `WAKEUP_INT_EN` 0x3944 = 0x7f8f00ff (Status 0x3950), `WAKEUP2_INT_EN` 0x3964 = 0xc (Status 0x3954),
  EINT-Masken 0x3a80/0x3a84/0x3a88.
- `idle-ip { extern-idle-ip = "dbg_core"; }` (`:239–242`): einziges idle-ip aus einem Register (PMU `IDLE_IP` 0x3E0);
  beschäftigt, wenn der Wert 0 ist (`cpupm.c:251–268`). Ein „fix-idle-ip“ älterer Exynos-Kernel gibt es hier nicht
  (`grep -n -i fix.idle cpupm.c` leer) – alle übrigen idle-ip sind Kernel-Buchführung.
- Kein `disable-on-boot` → alle Modi ab Start erlaubt (Auswertung `cpupm.c:1318`).
- Governor: in `quellen/` liegt keine Kernel-Konfiguration; [V] GKI-Vorgabe „menu“. Laut Bestandsaufnahme (j) hält der
  Power-HAL `/dev/cpu_dma_latency` auf 1000 µs – C2 (Austritt ≤ 220 µs) bleibt erlaubt.

### 1.2 Eintrittsbedingungen

[B] `CPU_PM_ENTER` (`cpupm.c:979–1005`): Neustart → `NOTIFY_BAD`; **`system_suspended` → `NOTIFY_OK` ohne Wirkung**
(gesetzt in `suspend_noirq`, `:1444–1448`); ITMON und laufendes Hotplug → `NOTIFY_BAD`. Sonst `exynos_cpupm_enter`
(`:921–948`): unter `cpupm_lock` erst C2-Hinweis (`cal_cpu_disable`), Kern = IDLE, dann für Cluster- und System-Modus
`entry_allow` → `enter_power_mode`.

[B] `entry_allow` (`cpupm.c:812–830`):

| Bedingung | Stelle | gilt für |
|---|---|---|
| Modus nicht gesperrt (`mode->disable`, sysfs-Schalter oder `disable_power_mode()`) | `:814` | CPD, SICD |
| eintretender Kern in `entry_allowed` | `:817` | CPD, SICD |
| **jeder** Online-Kern der `siblings` ist IDLE **und** sein nächster Timer liegt ≥ `target_residency` entfernt | `cpus_busy` `:728–749`, `get_sleep_length` `:721` | CPD (Cluster), SICD (alle acht) |
| kein anderer Kern der `siblings` ist gerade „letzter Kern“ (`CPU_INFORM` 2/3 und Kern noch versorgt) | `:751–764` | CPD, SICD |
| alle Cluster-Modi außer dem des Boot-Kerns sind betreten | `cluster_busy` `:767–788` | nur SICD |
| **kein idle-ip beschäftigt** | `ip_busy` `:275–295`, Aufruf `system_busy` `:790–802` | nur SICD |

**Rolle des Ticks:** Die Verweilzeit kommt aus `dev->next_hrtimer`, das der Vendor-Hook beim Leerlaufeintritt kopiert
(`cpupm.c:387–395`). cpuidle setzt es auf `tick_nohz_get_next_hrtimer()` (im Port dieselbe Stelle:
`K/drivers/cpuidle/cpuidle.c:386`, zurück auf 0 `:393`). Hält der Governor den Tick an, ist das der nächste echte Timer;
lässt er ihn laufen, ist es der nächste Tick (≤ 4 ms bei HZ 250) – dann scheitert die 10-ms-Bedingung. **CPD/SICD setzen
also voraus, dass der Governor auf jedem beteiligten Kern den Tick gestoppt hat und kein Timer in den nächsten 10 ms
fällig ist.** Für SICD gilt das für alle acht Kerne gleichzeitig.

[B] `enter_power_mode` (`cpupm.c:853–885`):
- CPD: nur `cal_cluster_disable` = `CPU_INFORM` des eintretenden Kerns = 2 [P: `cal-if/pmucal_cpu.c:171–198`; die
  Cluster-Folgen der Kernel-Tabelle sind leer]. Alles Weitere macht die ACPM-Firmware.
- SICD, in dieser Reihenfolge: schon betreten → nichts (`:865`); `is_acpm_ipc_flushed()` falsch → nichts (`:868`);
  SICD-Notifier meldet Fehler → nichts (`:871`); `cal_pm_enter(SYS_SICD)` (Hinweis 3, `:874`); danach Weckmasken
  (`set_wakeup_mask`, `:832–850`: je Maske Status = 0, dann Maske, dann die drei EINT-Masken).

[B] `is_acpm_ipc_flushed` (`A/drivers/soc/google/acpm/acpm_ipc.c:94–120`): Kanal 0 (DVFS), wartet bis zu 501 × 10 µs,
bis jede gesendete Anfrage abgeholt ist (`tx_front == rx_front`).

[B] SICD-Notifier-Kette (`exynos_cpupm_notifier`/`exynos_sicd_notify`, `cpupm.c:194–216` [P]): Teilnehmer ist der
UART-Treiber (`A/drivers/tty/serial/exynos_tty.c:2560–2614`, Anmeldung `:3347`): bei `SICD_ENTER` für jede offene, nicht
schlafende Schnittstelle RTS als GPIO hochhalten (`rts_control`, im gs101-DT nur am Bluetooth-UART:
`D/gs101-usi.dtsi:962`), dann warten, bis die Sende-FIFOs leer sind; bei `SICD_EXIT` zurück. Zweiter Teilnehmer EHLD
(Fehlersuche, ohne Belang).

### 1.3 Austritt

[B] `CPU_PM_EXIT` (`cpupm.c:1006–1009`): Abbruch-Merker aus `nscode_base + Versatz(cpu)` Bit `CANCEL_FLAG`, dann
`exynos_cpupm_exit`: der erste aufwachende Kern räumt den Modus auf (CPD: Hinweis 0; SICD: je nach Merker
`earlywkup_sicd` oder `exit_sicd`, dann `SICD_EXIT`-Notifier). Registerfolgen: Plan 1.3 [P].

### 1.4 idle-ip: wer sperrt SICD

[B] Verzeichnis `cpupm.c:221–361`. `exynos_get_idle_ip_index(name)` legt einen Eintrag an, **Anfangszustand beschäftigt**
(`:357`); `exynos_update_ip_idle_status(index, 0|1)` = beschäftigt | ruhend. Vollständige Liste der Aufrufer in
`quellen/` (grep über `soc/gs`, `display`, `gm-aoc`, `gm-lwis`, `gm-bms`, `gm-trusty`, `samsung-d2s`, `bcmdhd4389`):

| Teilnehmer | beschäftigt | ruhend | Beleg |
|---|---|---|---|
| HS-I2C (je Controller) | Runtime-Resume, **vor** `clk_enable` (`:1421`, Takt `:1432`); ohne Runtime-PM um den Transfer (`:1058`, `:1066`) | Runtime-Suspend, **nach** `clk_disable` (`:1408–1409`); Transferende (`:1133`, `:1140`) | `A/drivers/i2c/busses/i2c-exynos5.c`; Anlegen `:1273`; Autosuspend 100 ms (`:214`, `:1301–1303`) |
| SPI (je Controller, auch Touch `spi_11`) | Runtime-Resume, **vor** den Takten (`:1964`, Takte `:1966–1967`), danach USI neu einrichten und `hwinit` (`:1969–1977`) | Runtime-Suspend, **nach** den Takten (`:1914–1918`) | `A/drivers/spi/spi-s3c64xx.c`; Anlegen `:1632`; Autosuspend 100 ms mit Energiedomäne, sonst `spi-clkoff-time` (fehlt im gs101-DT → 0 ms; `:1763–1769`, `:1824–1829`) |
| UFS | `setup_clocks(on, PRE_CHANGE)` – vor dem Einschalten der Takte | dieselbe Stelle mit `on = false` – vor dem Abschalten | `A/drivers/ufs/ufs-exynos.c:177–185, 650–660`; Anlegen `:1699–1701` |
| PCIe (nur `use-sicd = "true"`: `pcie_0` Modem und **`pcie_1` WLAN**, `D/gs101-common.dtsi:352–369`; SoC-Vorgabe „false“ `D/gs101-pcie.dtsi:43, 86`) | `exynos_pcie_rc_poweron`, nach dem Takt-Einschalten | `exynos_pcie_rc_poweroff` | `A/drivers/pci/controller/dwc-whi/pcie-exynos-rc.c:3395–3405, 3660–3666, 5372–5378` |
| USB dwc3 | Probe, Runtime-Resume | Runtime-Suspend | `A/drivers/usb/dwc3/dwc3-exynos.c:1230–1231, 1353, 1429, 1454`; USB-PHY: nur angelegt, Aufrufe auskommentiert (`A/drivers/phy/samsung/phy-exynos-usbdrd.c:1687–1722, 1977`) |
| DSIM (Anzeige) | Einschalten, ULPS-Austritt | Ausschalten, ULPS-Eintritt | `quellen/display/samsung/exynos_drm_dsim.c:246, 297, 434, 483, 2731–2735` |
| Energiedomänen ohne `skip-idle-ip`: `embedded_g3d`, g2d, mfc, csis, pdp, itp, dns, g3aa, ipp, mcsc, gdc, tnr, bo, tpu | vor dem Einschalten | nach dem Ausschalten | `A/drivers/soc/google/exynos-pd.c:96, 119–122, 460–463`; `D/gs101-pm-domains.dtsi` (`skip-idle-ip` nur eh `:54`, g3d `:65`, hsi0 `:87`, disp `:108`, dpu `:120`; aoc, bus1, bus2, hsi2 `disabled`) |
| PWM, EH | Takt an | Takt aus | `A/drivers/pwm/pwm-exynos.c:141–145, 758`; `A/drivers/soc/google/eh/eh_main.c:468, 732, 744, 780, 1354` |
| extern `dbg_core` | PMU 0x3E0 == 0 | ≠ 0 | `cpupm.c:262–268` |
| AoC (kein idle-ip, Sperre des Modus) | `disable_power_mode(0, SYSTEM)` beim Firmware-Start | `enable_power_mode` danach | `quellen/gm-aoc/aoc.c:638, 661` |

Nicht über idle-ip geschützt: UART (nur über den Notifier, 1.2).

`exynos-acme` sperrt CPD nur mit DT-Eigenschaft `need-awake` (`A/drivers/cpufreq/exynos-acme.c:109–144, 1360–1371`); die
gibt es auf gs101 nicht [P].

## 2. Was der Port heute hat

[B]

| Baustein | Stand | Stelle |
|---|---|---|
| cpuidle-Zustände | wie Android (ein C2 je Kerntyp, gleicher PSCI-Parameter, gleiche Zeiten), zusätzlich `local-timer-stop` | `KD/gs101.dtsi:182–212` (`:188–192`, `:198–202`, `:208–212`) |
| C2-Hinweis und Weck-Freigabe je Kern | wie Android, auch im s2idle | `pmu.c:383–404` (an), `:448–472` (aus), Notifier `:540 ff.` |
| CPD/SICD-Mechanik | vorhanden, **nur** in der s2idle-Schleife: `in_s2idle && gs101_tief && idle_should_enter_s2idle()` | `pmu.c:296–334` (Eintritt), `:342–362` (Austritt), Bedingung `:506–507`, `in_s2idle` `:733–764` |
| Schalter/Zähler | `gs101_tief` 0/1/2, `gs101_cpd_zahl`, `gs101_sicd_zahl` | `pmu.c:261–274` |
| Weckmasken SICD | Androids Werte | `pmu.c:248–253, 323–326` |
| Verweilzeit-Quelle | vorhanden, ungenutzt | `K/drivers/cpuidle/cpuidle.c:386`, Feld `K/include/linux/cpuidle.h:98` |
| Runtime-PM der Busse | SPI ja (Autosuspend **2000 ms**, `K/drivers/spi/spi-s3c64xx.c:26, 1385–1386`); I2C ohne Runtime-PM, Takt nur im Transfer (`K/drivers/i2c/busses/i2c-exynos5.c:847–863`); dwc3-Glue ja; WLAN-Bus ja (bcmdhd) | – |
| idle-ip | **fehlt ganz**: nur die Registerdefinition `GS101_IDLE_IP` (`K/include/linux/soc/samsung/exynos-regs-pmu.h:680–681`, `K/drivers/soc/samsung/gs101-pmu.c:26`) und ein Kommentar (`pmu.c:504`) | – |

Lücken gegenüber Android:

| Android | Port | Folge |
|---|---|---|
| CPD im normalen Leerlauf | nur s2idle | Cluster 1/2 bleiben im wachen Leerlauf versorgt |
| SICD im normalen Leerlauf | nur s2idle | kein Takt-/Spannungsabbau des Systems im Wachzustand |
| Verweilzeit ≥ 10 ms je Kern | keine Prüfung | im s2idle belanglos, im Betrieb Pflicht |
| Last-Core-Prüfung über `CPU_INFORM` + `CPU_STATUS` | eigene Buchführung `tief_cpd[]` | für den Betrieb auf Androids Verfahren umstellen |
| idle-ip-Liste (1.4) | fehlt | SICD im Betrieb wäre ungeschützt |
| ACPM-Flush vor SICD | fehlt | im Betrieb real (cpufreq, `gs101_mif`, GPU senden ohne Antwort) |
| SICD-Notifier, UART-RTS | fehlt | Zeichenverlust am Bluetooth-UART möglich |
| Reihenfolge Hinweis → Weckmasken, EINT-Masken bei jedem Eintritt | Masken → Hinweis, EINT-Masken nie | angleichen |
| `CANCEL_FLAG` lesen | immer `earlywkup_sicd` | bewusst, für den Betrieb angleichen |
| Sperre im Systemschlaf (`system_suspended`) | umgekehrt: nur dort aktiv | bewusste Abweichung (Port nutzt s2idle) |
| Sperre beim AoC-Start | fehlt | nötig, sobald SICD im Betrieb läuft |
| Modus abschalten weckt Kerne | fehlt | nötig für einen Laufzeitschalter |
| Timer-Weckweg: lokaler MCT-Tick, kein `local-timer-stop` | Arch-Timer mit `local-timer-stop`, Broadcast | **ungeprüft, ob ein Timer aus SICD weckt** [V] |
| sysfs `cpupm` (`idle_ip`, `time_in_state`) | zwei Zähler | Diagnose fehlt |

## 3. CPD/SICD in den normalen Leerlauf bringen

### 3.1 Wie Android verhindert, dass SICD während eines Transfers eintritt

Fünf Sicherungen, alle belegt:

1. **idle-ip um den Takt herum, in fester Reihenfolge.** Beschäftigt wird gemeldet, **bevor** der Takt angeht; ruhend,
   **nachdem** er aus ist (SPI `A/…/spi-s3c64xx.c:1964→1966` und `1914→1918`; I2C `i2c-exynos5.c:1421→1432` und
   `1408→1409`; PCIe `dwc-whi/pcie-exynos-rc.c:3395–3405`; UFS `ufs-exynos.c:655–660`). Da SICD nur eintritt, wenn
   **alle** Einträge ruhen (`cpupm.c:275–295`), und die Prüfung unter `cpupm_lock` mit gesperrten Interrupts läuft, kann
   zwischen „Prüfung bestanden“ und „Hinweis geschrieben“ auf diesem Kern kein Transfer beginnen. Ein Transfer, der auf
   einem anderen Kern beginnt, setzt voraus, dass dieser Kern wach ist – dann scheitert schon `cpus_busy`.
2. **Nachlaufzeit.** I2C bleibt nach jedem Transfer 100 ms beschäftigt (Autosuspend), SPI mit Energiedomäne ebenso;
   `spi_11` (Touch, ohne Domäne, ohne `spi-clkoff-time`) gibt sofort frei.
3. **USI-Neueinrichtung bei jedem Runtime-Resume** (SPI `:1969–1977`, I2C `:1423–1430`): Selbst wenn SICD den
   USI-Block zurückgesetzt hat, ist er vor dem nächsten Transfer wieder eingerichtet. (Port: seit r256 für SPI.)
4. **Kein CPD/SICD im Systemschlaf** (`cpupm.c:992–993`): In den noirq-Phasen, in denen Treiber ihre Blöcke schon wieder
   einrichten, geht nichts in SICD. (Port: seit r257 gleichwertig durch `idle_should_enter_s2idle()`.)
5. **ACPM-Flush und UART-RTS** (1.2): keine offene DVFS-Anfrage, kein laufendes UART-Zeichen beim Eintritt.

Antwort auf die Frage nach den „idle-ip-Bits“: Es gibt keine Bits in einem Register. Der Schutz für SPI/USI, I2C, PCIe
und UFS ist je ein Listeneintrag mit dem Gerätenamen, gesetzt vom jeweiligen Treiber an den oben genannten Stellen. Das
einzige Register ist PMU 0x3E0 (`dbg_core`). **Der Port hat keine dieser Prüfungen.** Was ihn heute schützt, ist allein,
dass SICD nur in der s2idle-Schleife möglich ist; dort sind alle Geräte durch `suspend_noirq` gegangen. Die Vermutung zur
Touch-Störung vom 23.11. (SICD im Fenster nach dem USI-Resume) passt zu Sicherung 1 und 4; belegt ist sie nicht
(`docs/suspend/2026-11-24-touch-spi-quellenanalyse.md`).

Folgerung: SICD im Betrieb darf erst eingeschaltet werden, wenn **jeder** Teilnehmer aus 1.4, den der Port betreibt,
gemeldet ist – in Androids Reihenfolge (beschäftigt vor Takt an, ruhend nach Takt aus). Ein fehlender Eintrag ist
genau die Fehlerklasse „Transfer bei stehendem Bustakt“.

### 3.2 Einhängepunkte im Port

| Teilnehmer | Stelle im Port [B] | Anmerkung |
|---|---|---|
| I2C | `K/drivers/i2c/busses/i2c-exynos5.c:847–863` (Takt an/aus um den Transfer) | entspricht Androids Zweig ohne Runtime-PM (`:1058`, `:1133`); Android hält zusätzlich 100 ms nach – als Abweichung festhalten oder Autosuspend nachziehen |
| SPI | `K/drivers/spi/spi-s3c64xx.c:1484–1494` (Suspend), `:1496 ff.` (Resume) | Autosuspend 2000 ms statt 0/100 ms: Jeder Touch-Transfer sperrte SICD 2 s. Bei Display aus belanglos, sonst an Android angleichen |
| UFS | `K/drivers/ufs/host/ufs-exynos.c:1119–1133` [P] | `setup_clocks` PRE_CHANGE |
| PCIe WLAN | `K/drivers/pci/controller/dwc/pcie-gs101-exynos.c:145` (`exynos_pcie_pm_resume`), `:214` (`exynos_pcie_pm_suspend`) | seit r253 geht der Link im Leerlauf aus → gibt SICD frei wie bei Android |
| dwc3 | `K/drivers/usb/dwc3/dwc3-exynos.c:298–309` | Runtime-Suspend/-Resume des Glue |
| Energiedomänen | `K/drivers/pmdomain/samsung/exynos-pm-domains.c:534` (an), `:571` (aus) | alle außer eh, g3d, hsi0, disp, dpu; **`embedded_g3d` einschließen** |
| DSIM | eigene Init/Stopp in `gs101-drm` | bei Display an dauernd beschäftigt (kein ULPS im Port) |
| UART | `samsung_tty.c` | Notifier statt idle-ip; Plan Schritt 7 |
| AoC | Firmware-Start im AoC-Treiber | Sperre wie `aoc.c:638–661` |
| `dbg_core` | ein `regmap_read` auf 0x3E0 | Wert im Port unbekannt [V]; bei dauerhaft 0 wäre SICD nach Androids Regel immer gesperrt |

### 3.3 Reihenfolge

Die Schritte 0–9 des Plans gelten weiter. Aus dieser Durchsicht ergeben sich drei Änderungen:

1. **Schritt 5 (idle-ip) vor Schritt 2 ziehen, als reine Anzeige.** Das Verzeichnis samt Aufrufen ändert kein Verhalten,
   liefert aber zusammen mit dem Trockenlauf (Schritt 1) die Antwort, ob sich SICD im Betrieb überhaupt lohnt: wie oft
   ruhen alle acht Kerne ≥ 10 ms, und welches idle-ip steht dabei im Weg. Erst danach über SICD entscheiden.
2. **CPD (Schritte 2–3) bleibt unabhängig** und kommt zuerst zum Tragen: keine idle-ip, kein Flush, kein Notifier.
3. **Vor Schritt 9 den Timer-Weckweg einzeln klären** (Plan Risiko „Timer weckt nicht“): Android hat kein
   `local-timer-stop` und nutzt je Kern den MCT; im Port ist dieser Weg nie gebraucht worden.

Empfohlene Folge: Lesen am Gerät (Plan Schritt 0) → Trockenlauf + idle-ip-Anzeige → CPD Cluster 2 → CPD Cluster 1 →
`CANCEL_FLAG` → ACPM-Flush → UART-RTS → Reihenfolge/EINT-Masken → SICD im Betrieb. Jeder Schritt hinter einem Schalter
mit Vorgabe aus; der s2idle-Weg (`gs101_tief`) bleibt unberührt.

### 3.4 Risiken

| Risiko | Stand | Gegenmaßnahme |
|---|---|---|
| Transfer bei stehendem Takt (SPI/I2C/UFS/PCIe) – die Fehlerklasse der Touch-Störung [V] | Port ohne idle-ip | SICD erst nach vollständiger Liste; Anzeige „wer ist beschäftigt“ vorher im Trockenlauf prüfen |
| unvollständige Liste: ein Bustreiber des Ports, den Android nicht hat oder anders betreibt (z. B. `gs101-csis`, `gs101-drm`, AoC-Treiber, MCT) | offen | Liste gegen `clk_summary` abgleichen: jeder im Leerlauf eingeschaltete Peripherietakt braucht einen Eintrag oder eine Begründung |
| Timer weckt nicht aus SICD | ungeprüft [V] | eigener Messschritt; Hardware-Watchdog 60 s als Rückfall |
| falscher CPD-Hinweis bei wachem Geschwisterkern | Firmware-Prüfung unbekannt [V] | Androids Prüfung unverändert, zuerst nur Cluster 2 |
| ACPM-Anfrage unterwegs | im Betrieb real | Flush-Prüfung |
| `dbg_core` (0x3E0) im Port dauerhaft 0 | unbekannt [V] | in Schritt 0 lesen |
| eigene 250-ms-Arbeit von `gs101_mif` (`K/drivers/soc/samsung/gs101-mif.c:60, 241–242, 290–291`, nicht aufschiebbar, ungebundene Warteschlange) weckt viermal je Sekunde einen beliebigen Kern | [B] vorhanden; Wirkung auf die CPD/SICD-Quote [V] | im Trockenlauf mitmessen; ggf. auf einen kleinen Kern binden oder im Leerlauf anhalten |
| Hintergrundlast auf CPU 4–7 (keine cpusets wie `init.gs101.rc`) | [P] | Messgröße im Trockenlauf |
| Kosten im Leerlaufpfad (PMU-Lesezugriffe, SMC-Schreiben unter Spinlock) | offen | Latenzprobe im Trockenlauf |

## 4. DVFS-Domänen

### 4.1 Android

[B] Kennungen `A/include/dt-bindings/clock/gs101.h:303–316`. devfreq-Treiber für gs101: `A/drivers/devfreq-whi/google/`
(`A/Kbuild:68`). `freq_info` = Start, Vorgabe-QoS, Suspend, Minimum, Maximum, Neustart (kHz). Governor überall
`SIMPLE_INTERACTIVE` (folgt den PM-QoS-Anforderungen).

| Domäne | Regler / Anforderer | Minimum = Leerlauf | Beleg |
|---|---|---|---|
| MIF | devfreq + ALT-DVFS (Buslast-Zähler), dazu memlat je Cluster; QoS von BTS, MFC, Anzeige, Kamera | 421 MHz (Suspend 421, max. 3172) | `D/gs101.dtsi:822–894` (`freq_info` `:837`, `mif_int_map` `:874–893`), memlat `:1204 ff.` |
| INT | devfreq über QoS; folgt MIF über `mif_int_map`; QoS von BTS (`A/drivers/bts/exynos-bts.c:2105`), G2D, MFC, SMFC, Anzeige (`quellen/display/samsung/exynos_drm_bts.c:984`), Kamera (LWIS), **PCIe 200 MHz, solange der Link an ist** (`D/gs101-pcie.dtsi:39, 82`; `dwc-whi/pcie-exynos-rc.c:1953–1958, 3406–3414, 3655`), **USB 200 MHz, solange eine Rolle aktiv ist** (`D/gs101.dtsi:653`; `A/drivers/usb/dwc3/dwc3-exynos-otg.c:146–151`) | 100 MHz (Suspend 100, max. 533 auf B0) | `D/gs101.dtsi:896–921`, `D/gs101-b0.dts:17–20`. UFS fordert auf gs101 nichts an (kein `ufs-pm-qos`-Knoten; `A/drivers/ufs/ufs-exynos.c:1309–1316`) |
| CPUCL0/1/2 | `exynos-acme` | 300 / 400 / 500 MHz | `D/gs101-cpu.dtsi:245–308` |
| G3D, G3DL2 | Mali-Treiber (nicht in `quellen/`) | 151 MHz (Bestandsaufnahme (j), `powerhint.json`) | – |
| DISP | Anzeige-BTS rechnet je Bild die nötige Stufe aus `dfs_lv` (664/533/465/400/310/267/134 MHz), Display aus → Anforderung 0 | 134 MHz | `D/gs101.dtsi:946–967`, `D/gs101-drm-dpu.dtsi:278–279`, `exynos_drm_bts.c:863–868, 905–919, 940` |
| CAM, INTCAM, TNR | Kamera (LWIS) über QoS | je 67 MHz | `D/gs101.dtsi:923–944, 969–1014`; `quellen/gm-lwis/platform/…:206–232` |
| MFC | Video-Codec | 100 MHz | `D/gs101.dtsi:1016–1037` |
| BO | BigOcean (AV1) | 95 MHz | `D/gs101.dtsi:1039–1060` |
| TPU | EdgeTPU-Treiber; kein devfreq-Knoten, nur DVFS-Manager-Eintrag | Domäne aus ohne Nutzer | `D/gs101.dtsi:784–789` |

Kopplung: `exynos-dm` (`D/gs101.dtsi:735–815`) bindet Mindest-Stufen zwischen CPU-Clustern und MIF/INT. Vor dem
Systemschlaf setzt devfreq jede Domäne auf `suspend_freq` (`A/drivers/devfreq-whi/google/gs-devfreq.c:1912–1974`).

### 4.2 Port

[B] ACPM-Takte `mif`, `int`, `cpucl0–2`, `g3d`, `g3dl2`, `tpu`, `intcam`, `tnr`, `cam`, `mfc`, `disp`, `bo`
(`K/drivers/clk/samsung/clk-acpm.c:44 ff.`, Indizes `K/include/dt-bindings/clock/google,gs101-acpm.h:11–24`; in
`clk_summary` unter diesen Namen). Einzige Messung aller Stufen: `docs/kamera/2026-11-12-kamera-reset-cam-dvfs.log:34–47`
(Modul `tools/dvfsrate`, 22 s nach dem Start, Display an; MIF/INT/CPU standen dabei wegen des Starts oben).

| Domäne | Nutzer im Port | Stufe im Leerlauf | gegen Android |
|---|---|---|---|
| MIF | `gs101_mif` (CPU-Last, GPU) | 421 MHz | gleich |
| INT | `gs101_mif` führt mit, **Untergrenze 200 MHz** (`K/drivers/soc/samsung/gs101-mif.c:57, 112`; „Bootloader-Stufe“) | 200 MHz | **höher**: Android 100 MHz – aber nur ohne WLAN-Link und ohne USB; mit einem von beiden ebenfalls 200 MHz |
| CPUCL0/1/2 | cpufreq über `clk-acpm` (`KD/gs101.dtsi:82–173`), OPP ab 300/400/500 MHz (`:222, 293, 382`) | Mindeststufe je nach Governor | gleich |
| G3D, G3DL2 | panfrost-devfreq (`KD/gs101.dtsi:2856–2858`), OPP ab 151 MHz (`:2871`) | 151 MHz, Domäne im Leerlauf aus | gleich |
| CAM | `gs101-csis` (`KD/gs101-oriole-camera.dtsi:224`) | 67 MHz | gleich |
| INTCAM, TNR | niemand | 67 MHz (gemessen) | gleich |
| MFC | niemand | 100 MHz (gemessen) | gleich |
| BO | niemand | 95 MHz (gemessen) | gleich |
| TPU | niemand | 0 (gemessen), Domäne aus | gleich |
| **DISP** | niemand | **400 MHz** (gemessen, Display an) | **höher** als Androids Minimum 134 MHz; welche Stufe Android für 1080×2400@60 errechnet, ist nicht ausgerechnet [V: unter 400]. Bei Display aus sind DPU/DISP stromlos; dass die Stufe dann nicht mehr auf die Schiene wirkt, legt der Kamera-Befund nahe (`docs/kamera/2026-11-12-kamera-reset-cam-dvfs.md`) [V] |

Ergebnis: Für den Leerlauf mit Display aus bleibt allein **INT**. DISP zählt nur bei Display an. Die übrigen
unbenutzten Domänen stehen nach der Messung schon unten – dort ist nichts zu holen. Einschränkung: eine einzelne Messung
auf einem älteren Kernel (r188/r191); vor einer Entscheidung einmal mit `dvfsrate` auf dem aktuellen Stand wiederholen
(nur lesen, bei ruhender GPU unbedenklich; **nicht** `id=5/6` setzen).

### 4.3 Plan je Domäne

| Domäne | Schritt | Risiko |
|---|---|---|
| INT | Untergrenze wie Android aus Anforderungen bilden: 100 MHz Grundwert, 200 MHz solange der PCIe-Link an ist (Meldung aus `exynos_pcie_pm_resume/suspend`) und solange USB eine Rolle hat, sonst `mif_int_map`. Davor Androids Stufentabelle für INT aus dem ECT lesen (`tools/ect/ect_dvfs.py`), nicht probieren. | [B] r189: hoher MIF bei niedrigem INT setzte das Gerät beim Kamerastart zurück – Reihenfolge „INT zuerst hoch, MIF zuerst runter“ beibehalten. 100 MHz ist im Port nie gelaufen. Nutzen ungemessen [V: klein]. |
| DISP | in `gs101-drm` beim Einschalten die Stufe setzen, die Androids BTS-Rechnung für das Panel ergibt (aus `exynos_drm_bts.c` nachrechnen), beim Ausschalten 134 MHz – nur bei eingeschalteter Domäne | [B] Die Firmware schreibt bei CAM Mux/Teiler des Bustakts selbst (Linux-Taktbaum stimmt danach nicht); bei G3D führte ein Stufenwechsel bei stromloser Domäne zum Reset. Für DISP beides vorab klären. Nutzen nur bei Display an. |
| MIF | 250-ms-Arbeit im Leerlauf entschärfen (3.4) | gering |
| INTCAM, TNR, MFC, BO, TPU | nichts; erst mit den zugehörigen Treibern | – |
| CPU, G3D, CAM | nichts | – |

## 5. Rangliste für den Leerlaufstrom

Messwerte, auf die sich die Einordnung stützt [B]: wach/Display aus ~200 mA, s2idle ~133 mA, deep 43 mA; im s2idle
brachten CPD etwa 10 mA und SICD etwa 10–20 mA (Logbuch 2026-10-18, nach Plan 5.10). Der Abstand wach → s2idle (~67 mA)
besteht also nur zum kleineren Teil aus CPD/SICD; der Rest ist eingefrorener Userspace und schlafende Geräte. **Für CPD
und SICD im Betrieb gibt es keine Messung** – alle Gewinnangaben unten sind [V] und Obergrenzen, weil im Betrieb die
10-ms-Bedingung und Hintergrund-Aufwecker dazukommen.

| Rang | Schritt | Erwartung [V] | Aufwand / Risiko | Begründung |
|---|---|---|---|---|
| 1 | Lesen am Gerät + Trockenlauf mit idle-ip-Anzeige (Plan Schritte 0, 1, 5) | 0 mA, aber entscheidet alles Weitere | klein / keines (kein Hinweis wird geändert) | zeigt, wie oft Cluster und System ≥ 10 ms ruhen und wer SICD sperrt; ohne diese Zahl ist jeder weitere Schritt blind |
| 2 | CPD im Betrieb, Cluster 2, dann Cluster 1 | bis ~10 mA | klein / mittel (falscher Hinweis → Absturz; Androids Prüfung übernehmen) | braucht kein idle-ip, Mechanik vorhanden, wirkt auch bei Display an |
| 3 | Aufwecker verringern: `gs101_mif`-Arbeit, Hintergrund auf CPU 0–3 (cpusets/IRQ-Affinität wie `init.gs101.rc`) | erhöht die Quote von Rang 2 und 4; eigener Gewinn unbekannt | klein / gering | CPD/SICD verlangen 10 ms Ruhe auf allen beteiligten Kernen |
| 4 | SICD im Betrieb mit vollständigem idle-ip, ACPM-Flush, UART-RTS, geprüftem Timer-Wecken | bis ~10–20 mA bei Display aus, WLAN im Leerlauf, Kabel ab | groß / hoch (Transfer bei stehendem Takt, Timer-Wecken) | Voraussetzungen PCIe- und USB-Laufzeit-PM sind seit r245/r253 da; größter Einzelposten, aber nur mit lückenloser Liste vertretbar |
| 5 | INT 100 MHz mit Androids Anforderern | klein, ungemessen | klein–mittel / mittel (r189-Reset) | einzige Domäne, die bei Display aus über Android steht – und auch dort nur, wenn WLAN-Link und USB ruhen |
| 6 | DISP-Stufe nach Androids BTS-Rechnung | nur Display an | mittel / mittel | zählt nicht für den Leerlauf mit Display aus |
| – | INTCAM/TNR/MFC/BO/TPU/CAM anfassen | 0 | – | stehen nach der Messung schon auf Androids Mindeststufe |

Hinweis zur Einordnung: Selbst wenn Rang 2 und 4 ihre Obergrenzen erreichen, bleibt der wache Leerlauf deutlich über dem
s2idle. Der größere Hebel für „Display aus“ bleibt, dass das Gerät überhaupt einschläft (s2idle/deep als Alltagsweg);
CPD/SICD im Betrieb wirken vor allem in der Zeit davor und bei Display an (CPD).

## 6. Offen / nicht geprüft

- Wert von PMU 0x3E0 (`dbg_core`) im Port; SoC-Revision gegen die `init.gs101.rc`-Regel „SICD aus bei Rev. 0/1“ [P].
- Welches Gerät im Port Tick und Broadcast stellt und ob es aus SICD weckt.
- Ob die Firmware beim CPD-Hinweis selbst prüft, dass alle Kerne des Clusters aus sind.
- Aktuelle Stufen aller ACPM-Takte (Messung vom 12.11. wiederholen), Bootloader-Stufe von INT (200 MHz laut Kommentar in
  `gs101-mif.c`, nicht neu belegt), INT-Stufentabelle aus dem ECT.
- Androids DISP-Stufe für das Oriole-Panel bei 60 Hz (nicht ausgerechnet).
- Androids cpuidle-Governor (keine Konfiguration in `quellen/`).
- Die mit [P] markierten Zeilenangaben (pmucal-Folgen, `cpupm.c:194–216`, `ufs-exynos.c:1119–1133` im Port) sind aus dem
  Plan übernommen und hier nicht nachgelesen.
