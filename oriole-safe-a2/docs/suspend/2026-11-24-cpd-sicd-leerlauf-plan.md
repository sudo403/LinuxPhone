# CPD und SICD im normalen Leerlauf wie Android – Portierungsplan

Stand 2026-11-24, nur aus dem Quelltext erarbeitet (kein Gerätezugriff, nichts gebaut). Bezug: Bestandsaufnahme
`2026-11-21-android-kernel-bestandsaufnahme.md`, Abschnitt (c) und Rang 9; Vorarbeit S.2.2
`docs/superpowers/specs/2026-10-18-pixel6-s2-2-cpd-sicd-design.md`.

Kennzeichnung: **[B]** = aus dem Quelltext belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen.

Pfade: `A/` = `quellen/soc/gs/`, `D/` = `quellen/devices-gs101/dts/`, `K/` = `linux-k4/` (Zweig `haupt-r193`, Spitze `f7b9a19c8`),
`cal/` = `A/drivers/soc/google/cal-if/`, `cpupm.c` = `A/drivers/soc/google/exynos-cpupm.c`, `pmu.c` = `K/drivers/soc/samsung/exynos-pmu.c`.

## Stand 2026-11-25 (Umsetzung)

- Schritte 0–3 (CPD im Betrieb, Trockenlauf): Kernel r265, Schalter `gs101_cpd_betrieb`/`gs101_cpd_zaehlen`, gemessen ohne Stromgewinn (Logbuch 2026-11-25 09:00).
- **Schritte 5 und 6 programmiert (Kernel-Zweig `haupt-r193`, ab `6d7e4b976`, noch nicht gebaut/getestet):**
  - idle-ip-Verzeichnis in `exynos-pmu.c` (`exynos_get_idle_ip_index`, `exynos_update_ip_idle_status`, festes Feld mit 64 Plätzen; ein schon bekannter Name bekommt seinen Eintrag zurück – Abweichung von Android, sonst liefe das Feld bei `-EPROBE_DEFER`/Modul-Neuladen voll), externes idle-ip `dbg_core` = PMU `IDLE_IP(0)`, SICD-Sperre `exynos_cpupm_sicd_sperren/_freigeben` (= `disable/enable_power_mode(SYSTEM)`).
  - Schalter **`exynos_pmu.gs101_sicd_zaehlen`** (Vorgabe 0): Trockenlauf von Androids `entry_allow()` für „sicd“ samt `cluster_busy()`, `ip_busy()` und ACPM-Flush (`exynos_acpm_fvp_geleert()`, im Trockenlauf nur ein Blick statt Androids 5 ms Warten); schaltet die CPD-Zählung mit ein. debugfs `gs101-cpupm/time_in_state`: Zeile `sicd`, „IDLE-IP statistics“ wie Android (mit „jetzt beschäftigt/ruhend“) und die Ablehnungsgründe.
  - Teilnehmer wie Android: Energiedomänen ohne `skip-idle-ip` (DT wie Android: eh, g3d, hsi0, disp, dpu mit `skip-idle-ip`; eine beim Probe schon ausgeschaltete Domäne gilt sofort als ruhend), HS-I2C (Takt offen), SPI (Runtime-PM), UFS (`setup_clocks` PRE_CHANGE), PCIe-WLAN (`use-sicd = "true"`, PHY versorgt), dwc3-Glue (Runtime-PM), DSIM (eigene Init bis eigener Stopp; „übernommen“ = beschäftigt), AoC (SICD-Sperre 2 s beim Firmware-Start; bei gescheitertem GSA-Start wieder freigegeben – Android ließe sie stehen).
- **Gebaut als Kernel r267** (Patch 0153, 11 Commits), RAM-Test offen: Trockenlauf mit `scripts/sicd-trocken.sh` (Display aus; Phase „usb“ = dwc3 beschäftigt, Phase „ab“ = Kabel ab nachgestellt → „eintritte“ sollte steigen; Display an → `dsim` beschäftigt).
- **Schritte 4, 7, 9 programmiert auf dem Vorarbeitszweig `vorarbeit-sicd`** (Worktree `linux-wt-sicd`, Bauordner `linux-out-sicd`, auf r267 `df75d5e80`; nicht im Paket):
  - Schritt 4: `exynos_pmu.gs101_nscode_probe=1` prüft die Seite 0xBFFFF000 (`region_intersects` – liegt sie im Linux-RAM, wird sie nicht genutzt) und bildet sie ab; danach liefert sie den Abbruch-Merker (Bit 5). Ohne Merker gilt jeder Austritt als Abbruch (`earlywkup_sicd`, Obermenge, wie im s2idle).
  - Schritt 7: SICD-Notifier-Kette wie Android (`exynos_sicd_notifier_register`, debugfs `gs101-cpupm/sicd_notify` zum Handtest), Teilnehmer BT-UART: vor SICD TX=1, TX/RTS als Ausgang 1, TX-FIFO leeren (höchstens 25 ms statt Androids HZ/4 – jiffies stehen mit IRQs aus); danach UART-Funktion. Direkt auf CON/DAT der Bank gpa3 (Alive-Pinctrl +0x60), weil `pinctrl_select_state()` im Port schlafen kann (mux_lock). DT `samsung,rts-gpio-control`, `google,rts-bank`, `google,rts-pins = <1 2>`.
  - Schritt 9: `exynos_pmu.gs101_sicd_betrieb=1` (nur mit `gs101_cpd_betrieb=6`): Eintritt wie `enter_power_mode()` (ACPM-Flush bis 5 ms, Notifier, Hinweis 3, Weckmasken, EINT-Masken aus dem Pinctrl über `gs101_eint_weckmaske()`), Austritt im ersten aufwachenden Kern wie `exit_power_mode()`.
  - Schritt 8 (s2idle-Weg umstellen) zurückgestellt: seit Gerät r34 ist deep Vorgabe, der s2idle-Weg ist erprobt.
- Reihenfolge der Abnahme: r267-Trockenlauf → Vorarbeitszweig im RAM: `sicd_notify` 100× bei verbundenem BT (Schritt 7), `gs101_nscode_probe` (Schritt 4), dann `gs101_cpd_betrieb=6` + `gs101_sicd_betrieb=1` mit Display aus und Kabel ab (Timer-Probe `sleep 0.5`-Schleife, Wecken per Taste/RTC/WLAN) – nur kurz und mit Rettungsmarke.

## 0. Kurzfassung

- **CPD ist kernelseitig nur ein Hinweis.** `cal_cluster_disable` schreibt `CPU_INFORM` des eintretenden Kerns = 2; die Cluster-Folgen der Kernel-Tabelle sind leer. Alles Weitere macht die ACPM-Firmware. Was Android zusätzlich hat und dem Port fehlt, ist allein die **Eintrittsentscheidung**: alle Kerne des Clusters ruhen, nächster Timer jedes Kerns ≥ 10 ms entfernt, kein anderer Kern des Clusters „last core detecting“.
- **Die Mechanik im Port stimmt schon** (`gs101_tief_enter/exit` für s2idle). Für den Betrieb fehlen: Verweilzeit-Prüfung (Mainline liefert `cpuidle_device.next_hrtimer` ohne Vendor-Hook), die Last-Core-Prüfung über PMU-Statusregister statt eigener Buchführung, das Aufwecken der Kerne beim Abschalten des Schalters. CPD im Betrieb ist damit ein kleiner, in sich geschlossener Schritt.
- **SICD im Betrieb hängt an idle-ip – und Androids idle-ip-Liste ist länger als in der Bestandsaufnahme:** zusätzlich **DSIM** (beschäftigt, solange das Display nicht im ULPS/Hibernation ist) und der **AoC-Treiber** (sperrt SICD 2 s beim Firmware-Start). Dazu PCIe-WLAN (`use-sicd = "true"`: beschäftigt, solange der Link eingeschaltet ist) und dwc3 (beschäftigt bei USB-Datenverbindung). Nach Androids Regeln käme der Port heute im Betrieb **nur bei Display aus, WLAN-Link aus und ohne USB-Daten** in den SICD. Der große Gewinn „SICD bei wachem Gerät“ setzt also PCIe-Laufzeit-PM (bcmdhd `DHD_PCIE_RUNTIMEPM`) und DECON-Hibernation voraus – beides fehlt.
- **Drei Angaben der Bestandsaufnahme sind zu berichtigen** (Abschnitt 1.6): `exynos-acme` sperrt CPD auf gs101 nicht (kein `need-awake` im DT); das externe idle-ip `dbg_core` gilt als beschäftigt, wenn PMU 0x3E0 **gleich 0** ist (nicht „muss 0 sein“); die im S.2.2-Spec genannte Abweichung „AOC/BUS1/BUS2/HSI2 an“ ist keine – diese Domänen sind bei Android `disabled` und nehmen an idle-ip nicht teil.
- Reihenfolge: erst lesen (Schritt 0), dann Trockenlauf mit Zählern (Schritt 1), dann CPD je Cluster (Schritte 2–3), dann die SICD-Voraussetzungen einzeln (Schritte 4–8), SICD selbst zuletzt (Schritt 9). Jeder Schritt hat einen Schalter mit Vorgabe aus; der s2idle-Weg (`gs101_tief`) bleibt unverändert.

## 1. Android-Ablauf

### 1.1 Gerätebaum

[B] `D/gs101-cpu.dtsi:171–243`, Knoten `cpupm` (`compatible = "samsung,exynos-cpupm"`):

| Modus | `type` | `target-residency` | `siblings` | `entry-allowed` | `cal-id` |
|---|---|---|---|---|---|
| `cpd_cl0` | CLUSTER (0) | 10000 µs | 0–3 | – (fehlt → nie) | 0 |
| `cpd_cl1` | CLUSTER | 10000 µs | 4–5 | 4–5 | 1 |
| `cpd_cl2` | CLUSTER | 10000 µs | 6–7 | 6–7 | 2 |
| `sicd` | SYSTEM (1) | 10000 µs | 0–7 | 0–7 | – |

- `wakeup-mask`: `WAKEUP_INT_EN` 0x3944 = 0x7f8f00ff (Status 0x3950), `WAKEUP2_INT_EN` 0x3964 = 0xc (Status 0x3954); `eint-wakeup-masks` 0x3a80/0x3a84/0x3a88 (`:212–236`).
- `idle-ip { extern-idle-ip = "dbg_core"; }` (`:239–242`).
- Keine Eigenschaft `disable-on-boot` → alle Modi ab Start erlaubt.
- Leerlaufzustände (`:125–155`): je Kerntyp ein Zustand „c2“, `arm,psci-suspend-param = <0x0010000>`, 70/160/2000 µs (Ananke), 150/190/2500 µs (Enyo), 235/220/3500 µs (Hera). **Kein `local-timer-stop`** (`grep -rn local-timer-stop D/` leer). CPD und SICD sind keine eigenen cpuidle-Zustände; sie hängen am selben C2-Eintritt.

### 1.2 Eintritt (`CPU_PM_ENTER`)

[B] `cpupm.c:979–1013` `exynos_cpu_pm_notify_callback` (Priorität `INT_MAX`):
- `system_rebooting` → `NOTIFY_BAD`; `system_suspended` (gesetzt in `suspend_noirq`, `:1444–1448`) → `NOTIFY_OK` ohne jede Wirkung; `system_is_in_itmon` → `NOTIFY_BAD`; `hotplug_ing` des Kerns → `NOTIFY_BAD`.
- sonst `exynos_cpupm_enter(cpu)` (`:921–948`), unter `cpupm_lock`, Interrupts aus:
  1. `cal_cpu_disable(cpu)` (`cal/pmucal_cpu.c:54–85`): `CPU_INFORM` des eigenen Kerns = 1 (C2), dann Folge `coreNN_off` (`cal/gs101/flexpmu_cal_cpu_gs101.h:9–12` usw.): `GRP2_INTR_BID_ENABLE` (0x17470200) Bit cpu = 1; anstehendes `GRP1` (Lesen 0x17470108, Löschen 0x1747010c) für Bit cpu und Bit cpu+8.
  2. Kern-Zustand = IDLE.
  3. Für `modes[CLUSTER]`, dann `modes[SYSTEM]` (Reihenfolge der Aufzählung, `A/include/soc/google/exynos-cpupm.h:16–20`): `entry_allow()` → `enter_power_mode()`.

[B] `entry_allow()` (`cpupm.c:812–830`), alle Bedingungen müssen gelten:

| Bedingung | Stelle | Bedeutung |
|---|---|---|
| `mode->disable` == 0 | `:814` | Zähler; sysfs-Schalter je Modus, `disable_power_mode()` |
| Kern in `entry_allowed` | `:817` | Cluster 0 nie |
| `cpus_busy()` falsch | `:728–749` | **jeder** Online-Kern der `siblings`: Zustand IDLE **und** `next_hrtimer − jetzt ≥ target_residency`. `next_hrtimer` kopiert der Vendor-Hook `android_vh_cpu_idle_enter` aus `dev->next_hrtimer` (`:387–395`). Gilt auch für den eintretenden Kern selbst. |
| `cpus_last_core_detecting()` falsch | `:751–764`, `cal/pmucal_powermode.c:28–44` | kein **anderer** Online-Kern der `siblings`, dessen `CPU_INFORM` = 2 (CPD) oder 3 (SICD) ist **und** dessen `CLUSTERn_CPUm_STATUS` Bit 0 = 1 (Kern noch/schon versorgt). Schutz gegen zwei gleichzeitige „letzte Kerne“ (einer fährt noch herunter oder schon wieder hoch). |
| `system_busy()` falsch (nur SICD) | `:790–802` | `cluster_busy()` (`:767–788`): jeder Cluster-Modus außer dem des Boot-Kerns muss IDLE sein → SICD nur, wenn `cpd_cl1` **und** `cpd_cl2` betreten sind; `ip_busy()` (`:275–295`): kein idle-ip beschäftigt. |

[B] `enter_power_mode()` (`:853–885`):
- CLUSTER: `cal_cluster_disable(cal_id)` → `pmucal_cpu_cluster_disable` (`cal/pmucal_cpu.c:171–198`): **nur** `pmucal_powermode_hint(cpu_inform_cpd)` = `CPU_INFORM` des **eintretenden Kerns** (0x17460860 + 4·cpu, `cal/gs101/flexpmu_cal_powermode_gs101.h:1–10`) = 2 per SMC (`set_priv_reg`). Die Folgen `cluster1/2 .on/.off` der Kernel-Tabelle sind leer (`flexpmu_cal_cpu_gs101.h:236–264`, `num_on = num_off = 0`); die Folgen mit `cluster*_noncpu_up/down` stehen im `#else`-Zweig (`ACPM_FRAMEWORK`, ab `:275`) und gehören der Firmware. Danach Rückruf `set_cluster_enabled_cb(cluster, 0)` an den Pixel-Scheduler (`cal/cal-if.c:389–406`, `A/drivers/soc/google/vh/kernel/sched/core.c:417–420`).
- SYSTEM, in dieser Reihenfolge: `system_disabled` schon gesetzt → nichts; `is_acpm_ipc_flushed()` falsch → nichts; `exynos_sicd_notify(SICD_ENTER)` ≠ 0 → nichts; `cal_pm_enter(SYS_SICD)` (`cal/pmucal_system.c:27–83`: `CPU_INFORM` = 3; `save_sicd` und `enter_sicd` sind leer, `flexpmu_cal_system_gs101.h:230–234`); **danach** `set_wakeup_mask()` (`cpupm.c:832–850`): je Maske erst Status = 0, dann Maske; dann die drei EINT-Masken aus `exynos_eint_wake_mask_array` (Pinctrl, Bit = 1 heißt maskiert, Vorgabe alles maskiert, `irq_set_wake` löscht Bits: `A/drivers/pinctrl/gs/pinctrl-exynos.c:418–441`); `system_disabled = 1`.
- Modus-Zustand = IDLE, Statistik.

[B] `is_acpm_ipc_flushed()` (`A/drivers/soc/google/acpm/acpm_ipc.c:94–120`): Kanal 0 (`IPC_AP_FVP_CAL`, der DVFS-Kanal), wartet bis zu 501 × 10 µs darauf, dass `tx_ch.front == rx_ch.front` (jede Anfrage beantwortet). Nötig, weil `exynos_acpm_set_rate` ohne Antwort sendet (`cal/acpm_dvfs.c`, `config.response = false`).

[B] SICD-Notifier (`cpupm.c:194–216`), zwei Teilnehmer:
- `exynos_tty.c:2560–2614`: bei `SICD_ENTER` für jede Schnittstelle, die nicht `UART_PM_STATE_OFF` und nicht im Suspend ist: `rts_alive_control` → Auto-Flusskontrolle aus (die Eigenschaft `samsung,rts-alive-control` setzt im gs101-DT niemand); `rts_control` (DT `samsung,rts-gpio-control`, nur `serial_16` = Bluetooth, `D/gs101-usi.dtsi:955–969`) → `change_uart_gpio(RTS_PINCTRL)` (`:396–441`): erst Pinctrl-Zustand „tx_dat“ (gpa3-1 Wert 1), 10 µs, dann „rts“ (gpa3-2 als Ausgang = 1, gpa3-1 Funktion 1; `D/gs101-pinctrl.dtsi:127–142`) – RTS wird also als GPIO hochgehalten, die Gegenstelle darf nicht senden. Danach `exynos_serial_fifo_wait()` (`:2527–2543`): je Schnittstelle bis HZ/4 warten, bis der Sende-FIFO leer ist. Bei `SICD_EXIT` zurück auf „default“.
- `A/drivers/soc/google/debug/exynos-ehld.c:863 ff.` (Hardlockup-Erkennung; für den Port ohne Belang).

### 1.3 Austritt (`CPU_PM_EXIT`)

[B] `cpupm.c:1006–1009`: `cancel = readl(nscode_base + 0x2C + 4·cpu) & BIT(5)`; `nscode_base = ioremap(0xBFFFF000, 4K)` (`:178–184`, `:1501`). Dann `exynos_cpupm_exit(cpu, cancel)` (`:950–977`):
1. Für jeden Modus des Kerns im Zustand IDLE: `exit_power_mode()` (`:887–915`) – der **erste** aufwachende Kern räumt auf, Modus = BUSY.
   - CLUSTER: `cal_cluster_enable` = nur `CPU_INFORM` des aufwachenden Kerns = 0 (`cal/pmucal_cpu.c:135–160`), Scheduler-Rückruf.
   - SYSTEM: `cancel` → `cal_pm_earlywakeup(SYS_SICD)`, sonst `cal_pm_exit(SYS_SICD)`; dann `exynos_sicd_notify(SICD_EXIT, cancel)`, `system_disabled = 0`.
2. Kern = BUSY, `cal_cpu_enable(cpu)`: `CPU_INFORM` = 0, Folge `coreNN_on`: `GRP2_INTR_BID_ENABLE` Bit cpu = 0, anstehendes `GRP2` (0x17470208 → 0x1747020c) löschen.

[B] Folgen (`cal/gs101/flexpmu_cal_system_gs101.h:236–250`; `PMUCAL_CLEAR_PEND` = Pending-Register lesen, gelesene Bits ins Clear-Register schreiben, `cal/pmucal_rae.c:224–230`; Schreiben auf 0x1746xxxx per SMC, `:149–155`):

| Schritt | `exit_sicd` | `earlywkup_sicd` |
|---|---|---|
| `WAKEUP_INT_EN` 0x17463944 = 0 | ja | ja |
| `WAKEUP2_INT_EN` 0x17463964 = 0 | ja | ja |
| `GRP27` anstehend löschen (0x17471b08 → 0x17471b0c, alle Bits) | ja | ja |
| `GRP31` anstehend löschen (0x17471f08 → 0x17471f0c, alle Bits) | ja | ja |
| `SYSTEM_CTRL` 0x17463a10 Bit 14 = 0 | – | ja |
| `GRP4` Bit 0 anstehend löschen (0x17470408 → 0x1747040c) | – | ja |
| `CPU_INFORM` = 0 (`pmucal_powermode_hint_clear`, `cal/pmucal_system.c:209`) | – (folgt in `cal_cpu_enable`) | ja |

### 1.4 idle-ip

[B] Verzeichnis `cpupm.c:221–361`: `exynos_get_idle_ip_index(name)` legt einen Eintrag an (Anfangszustand **beschäftigt**, `:357`), `exynos_update_ip_idle_status(index, idle)` setzt 0 = beschäftigt / 1 = ruhend. Extern (`:1400–1442`, `__ip_busy` `:262–268`): PMU `IDLE_IP(0)` 0x3E0 lesen, **beschäftigt, wenn der Wert 0 ist**. Wer das Register schreibt, steht nicht im Kernel [V: Debug-Kern/Firmware].

| Teilnehmer | beschäftigt (0) | ruhend (1) | Beleg |
|---|---|---|---|
| jede Domäne ohne `skip-idle-ip` (g2d, mfc, csis, pdp, itp, dns, g3aa, ipp, mcsc, gdc, tnr, bo, tpu) | vor dem Einschalten | nach dem Ausschalten | `A/drivers/soc/google/exynos-pd.c:93–96, 119–122, 460–463`. `skip-idle-ip` haben eh, g3d, hsi0, disp, dpu (`D/gs101-pm-domains.dtsi:54, 65, 87, 108, 120`); aoc, bus1, bus2, hsi2 sind `disabled` (`:17–46, 90–98`) und registrieren nichts |
| HS-I2C | während eines Transfers, falls der Takt von Hand eingeschaltet wird; sonst über Runtime-PM (Resume 0, Suspend 1) | sonst | `A/drivers/i2c/busses/i2c-exynos5.c:1056–1070, 1130–1140, 1273` |
| SPI | Runtime-Resume | Runtime-Suspend | `A/drivers/spi/spi-s3c64xx.c:1632, 1747, 1880, 1918, 1964` |
| UFS | Takte an (`setup_clocks(on, PRE_CHANGE)`) | Takte aus | `A/drivers/ufs/ufs-exynos.c:177–185, 650–657, 1699–1701` |
| PCIe (nur mit `use-sicd = "true"`: `pcie_0` Modem, **`pcie_1` WLAN**, `D/gs101-common.dtsi:352–369`) | `exynos_pcie_rc_poweron` | `exynos_pcie_rc_poweroff` | `A/drivers/pci/controller/dwc/pcie-exynos-rc.c:3855–3860, 4099–4104, 5755–5762` |
| dwc3 | Probe, Runtime-Resume | Runtime-Suspend | `A/drivers/usb/dwc3/dwc3-exynos.c:1230–1231, 1353, 1429, 1454` |
| **DSIM** (Anzeige) | `_dsim_enable`, `_dsim_exit_ulps_locked` | `_dsim_disable`, `_dsim_enter_ulps_locked` (Runtime-Suspend = DECON-Hibernation) | `quellen/display/samsung/exynos_drm_dsim.c:232–248, 278–297, 410–436, 444–483, 2731–2735, 2806–2818` |
| PWM, EH | – | – | `A/drivers/pwm/pwm-exynos.c:140–145, 758`; `A/drivers/soc/google/eh/eh_main.c:468, 732, 744, 780` (im Port nicht vorhanden) |
| **AoC** (kein idle-ip, aber Sperre) | `disable_power_mode(0, POWERMODE_TYPE_SYSTEM)` beim Firmware-Start, 2 s, dann `enable_power_mode` („AOC needs DRAM while booting“) | | `quellen/gm-aoc/aoc.c:636–661` |

Durchsucht wurden `quellen/soc/gs`, `display`, `gm-aoc`, `gm-lwis`, `gm-bms`, `gm-trusty`, `samsung-d2s`, `bcmdhd4389`. Der Mali-Treiber liegt nicht in `quellen/` → ob er idle-ip nutzt, ist offen [V: nein, weil `pd_g3d` `skip-idle-ip` trägt].

### 1.5 Schalter und Statistik

[B] sysfs `/sys/devices/system/cpu/cpupm/cpupm/`: je Modus `cpd_cl1`, `cpd_cl2`, `sicd` (0/1) und `<modus>_target_residency` (`cpupm.c:1061–1122, 1337–1356`); `idle_ip`, `time_in_state`, `profile` (`:580–632`). Abschalten weckt beim ersten Mal alle Kerne der `siblings` per IPI (`__disable_power_mode`, `:665–679`), damit ein schon betretener Modus verlassen wird. Hotplug: `cpuhp_cpupm_offline/online` (`:1146–1195`) – im Port vorhanden (`42098589b`).

### 1.6 Berichtigungen zur Bestandsaufnahme

| Aussage dort | Befund [B] |
|---|---|
| „`exynos-acme` sperrt CPD während Frequenzwechseln“ | nur mit DT-Eigenschaft `need-awake` (`A/drivers/cpufreq/exynos-acme.c:104–110, 132–144, 1356–1371`); `grep -rn need-awake D/` ist leer → auf gs101 keine Sperre. Für den Port ist keine cpufreq-Kopplung nötig. |
| „extern: PMU `IDLE_IP` 0x3E0 muss 0 sein“ | umgekehrt: Wert 0 = beschäftigt (`cpupm.c:262–268`). |
| S.2.2-Spec „Android betritt SICD nur, wenn AOC, BUS1, BUS2, HSI2 aus sind“ | diese Domänen sind `disabled` und kein idle-ip. Keine Abweichung. |
| idle-ip-Liste | es fehlen DSIM und die AoC-Sperre (1.4). „SICD auch bei eingeschaltetem Display“ gilt nur im ULPS (stehendes Bild, DECON-Hibernation). |

## 2. Ist-Zustand im Port

### 2.1 Was schon da ist

[B]
- C2 je Kern wie Android: `__gs101_cpu_pmu_offline/online` (`pmu.c:448–472, 383–404`) = `coreNN_off/on` samt Hinweis 1/0; Notifier mit Priorität `INT_MAX` (`:546–553`); Hotplug-Sperre `in_cpuhp` (= `hotplug_ing`), Neustart-Sperre.
- Leerlaufzustände wie Android (`K/arch/arm64/boot/dts/exynos/google/gs101.dtsi:182–212`), zusätzlich `local-timer-stop` (`:189, 199, 209`). Eintritt über `psci_enter_idle_state` → `CPU_PM_CPU_IDLE_ENTER_PARAM_RCU` (`K/drivers/cpuidle/cpuidle-psci.c:218–223`) → `cpu_pm_enter()`.
- CPD/SICD-Mechanik für s2idle: `gs101_tief_enter` (`pmu.c:296–334`), `gs101_tief_exit` (`:342–362`), nur wenn `in_s2idle` (`:419, 498`), Stufe `gs101_tief` 0/1/2, Zähler `gs101_cpd_zahl`/`gs101_sicd_zahl`. Hinweise landen wie bei Android im `CPU_INFORM` des eintretenden Kerns (`:333`).
- CPD-Hinweis beim Hotplug des letzten Kerns (`:517–525`).

### 2.2 Abweichungen der vorhandenen Mechanik von Android

| Punkt | Android | Port [B] | Bewertung |
|---|---|---|---|
| Verweilzeit | ≥ 10 ms für jeden Kern des Modus | keine Prüfung | im s2idle belanglos (Timer stehen), im Betrieb Pflicht |
| „letzter Kern“ | Hinweis + `CPU_STATUS` der anderen Kerne lesen | eigene Buchführung `tief_cpd[cl]` = meldender Kern; neue Meldung erst, wenn dieser Kern aufgewacht ist (`:311–316, 360–361`) | strenger als Android, aber anderes Verfahren; für den Betrieb auf Androids Prüfung umstellen |
| SICD-Voraussetzung | beide Cluster-Modi IDLE, idle-ip, ACPM-Flush, Notifier | beide Cluster gemeldet oder ohne Online-Kern (`:319–322`); sonst nichts | idle-ip/Flush/Notifier fehlen |
| Reihenfolge SICD | Hinweis 3, **dann** Weckmasken | Weckmasken, **dann** Hinweis (`:323–333`) | angleichen (Schritt 9) |
| EINT-Masken 0x3a80–0x3a88 | bei jedem SICD-Eintritt | nie; nur Pinctrl beim Systemschlaf (`K/drivers/pinctrl/samsung/pinctrl-exynos.c:500–521`, Aufruf `:878`) | im Betrieb steht dort der Wert vom letzten Schlaf bzw. vom Bootloader [V] → in Schritt 9 schreiben |
| SICD-Austritt | `exit_sicd` oder, bei `CANCEL_FLAG`, `earlywkup_sicd` | immer die Obermenge `earlywkup_sicd`, Merker ungelesen (`:337–358`) | bewusst (Ledger S.2.2); für den Betrieb Merker lesen (Schritt 4) |
| Löschen anstehender Gruppen | schreibt immer | schreibt nur, wenn etwas ansteht (`:286–293`) | ohne Wirkung |
| Systemschlaf | `CPU_PM_ENTER` ignoriert | s2idle: C2/CPD/SICD aktiv | bewusst (Port nutzt s2idle); bleibt |
| Modus abschalten | weckt Kerne | `gs101_tief` wird nur gelesen | für den Betrieb nachziehen |

### 2.3 Was für den Betrieb fehlt

| Baustein | Stand im Port [B] | Ersatz / Quelle |
|---|---|---|
| Sleep-Länge je Kern | Mainline setzt `dev->next_hrtimer = tick_nohz_get_next_hrtimer()` vor dem Eintritt und 0 danach (`K/drivers/cpuidle/cpuidle.c:386, 393`; Feld `K/include/linux/cpuidle.h:98`) – dieselbe Größe, die Androids Vendor-Hook kopiert | `per_cpu(cpuidle_devices, cpu)->next_hrtimer` lesen; kein Hook nötig. Im s2idle-Pfad wird das Feld nicht gesetzt → dort die Prüfung auslassen. |
| Last-Core-Prüfung | fehlt | `CPU_INFORM` und `CLUSTERn_CPUm_STATUS` (0x1004, 0x1084, 0x1104, 0x1184, 0x1304, 0x1384, 0x1504, 0x1584; `flexpmu_cal_cpu_gs101.h:15–114`) per `regmap_read` (Lesen ist direkter Zugriff, `K/drivers/soc/samsung/gs101-pmu.c:380–384`) |
| idle-ip-Verzeichnis | fehlt | Androids Code (`cpupm.c:221–361`, ~140 Zeilen) als Ganzes übernehmen |
| idle-ip-Aufrufe | fehlen | Einhängepunkte: Domänen `K/drivers/pmdomain/samsung/exynos-pm-domains.c:421–571` (an/aus); I2C `K/drivers/i2c/busses/i2c-exynos5.c:847–863` (Takt nur im Transfer); SPI `K/drivers/spi/spi-s3c64xx.c:1466–1478`; UFS `K/drivers/ufs/host/ufs-exynos.c:1119–1133`; PCIe `K/drivers/pci/controller/dwc/pcie-gs101-exynos.c` (poweron/poweroff, `:195 ff.`); dwc3-Glue `K/drivers/usb/dwc3/dwc3-exynos.c:298–309`; DSIM in `gs101-drm` (eigener Init/Stopp, 5b); AoC-Treiber (Firmware-Start) |
| externes idle-ip | Registerbereich bekannt (`GS101_IDLE_IP(n)`, `K/include/linux/soc/samsung/exynos-regs-pmu.h:680`) | ein `regmap_read` |
| ACPM-Flush | fehlt. Der Port sendet DVFS auf Kanal 0 (`K/drivers/clk/samsung/clk-acpm.c:63`) ebenfalls ohne Antwort (`K/drivers/firmware/samsung/exynos-acpm-dvfs.c`, `acpm_set_xfer(…, false)`); `achan->tx.front`/`rx.front` sind dieselben SRAM-Zeiger wie bei Android (`K/drivers/firmware/samsung/exynos-acpm.c:562–567` gegen `acpm_ipc.c:971–978`) | kleine Funktion in `exynos-acpm.c`, 1:1 nach `is_acpm_ipc_flushed` |
| UART-RTS | `samsung_tty.c` kennt nur Auto-Flusskontrolle per Termios (`:1568–1577`); DT `serial_16` hat nur `pinctrl-0 = <&uart16_bus>` (`gs101.dtsi:2621`) | Pinctrl-Zustände „rts“/„tx_dat“ wie `D/gs101-pinctrl.dtsi:127–142`, Umschalten bei SICD (Schritt 7) |
| `CANCEL_FLAG` | ungelesen | `ioremap(0xBFFFF000)` wie Android (Schritt 4) |
| Weckmasken EINT | Werte liegen in `eint_wake_mask_values[]` (statisch, `pinctrl-exynos.c:50`) | kleiner Zugriff (exportierte Funktion) |
| Diagnose | zwei Zähler | debugfs nach Androids `time_in_state`/`idle_ip` |
| Hintergrundlast auf Cluster 1/2 | keine cpusets (Bestandsaufnahme (j)) | bestimmt, wie oft CPD erreicht wird; nicht Teil dieses Plans, aber Messgröße in Schritt 1 |

### 2.4 Folgerung für SICD im Betrieb

[B aus 1.4 + Portstand] Nach Androids Regeln ist im Port dauernd beschäftigt:
- **PCIe-WLAN:** der Link bleibt an, solange WLAN an ist (kein `DHD_PCIE_RUNTIMEPM`, `bcmdhd/Kbuild:574`). Android schaltet den Link nach 5 Leerlauf-Ticks ab und gibt damit SICD frei.
- **DSIM:** kein ULPS/keine Hibernation im Port → bei Display an immer beschäftigt.
- **dwc3:** bei USB-Datenverbindung (auch SSH über USB).

Damit bleibt für SICD im Betrieb zunächst der Fall „Display aus, WLAN aus, kein USB-Datenkabel“. Der Nutzen bei wachem Gerät entsteht erst mit PCIe-Laufzeit-PM (Bestandsaufnahme (h), „mittel“) und DECON-Hibernation ((j), „groß“). Der s2idle-SICD des Ports läuft dagegen heute **mit** eingeschaltetem WLAN-Link – eine bestehende, erprobte Abweichung von Androids idle-ip-Regel (Dauertest 30/30, Nächte), die hier nicht angefasst wird.

## 3. Risiken

| Risiko | Was bekannt ist | Folge im Port | Gegenmaßnahme |
|---|---|---|---|
| Kern geht per PSCI aus, ohne dass Hinweis/Weck-Freigabe stimmen | [B] Logbuch 2026-10-16/17 („C2 im s2idle: zufälliger Hänger ~1 von 5“): Ursache war `sys_insuspend` – kein `CPU_INFORM`, keine `GRP2`-Freigabe → Kern wurde nie mehr geweckt (`338b1170c`) | stiller Hänger einzelner Kerne oder des Systems | C2-Teil nicht anfassen; neue Logik schreibt nur den Hinweis um (2/3 statt 1). Jeder frühe Rücksprung im neuen Code muss den C2-Hinweis stehen lassen. |
| Falscher CPD-Hinweis (Geschwisterkern wach oder gleich wieder wach) | Android verlässt sich auf Buchführung + Last-Core-Prüfung; was die Firmware selbst prüft, ist unbekannt (bl31 verschlüsselt, Logbuch 2026-11-11) [V] | Cluster-Logik weg, während ein Kern läuft → Absturz/Reset | Androids Prüfung unverändert übernehmen, alles unter `cpupm_lock`; Trockenlauf (Schritt 1) vor dem ersten echten Hinweis; zuerst nur Cluster 2 |
| Verweilzeit falsch gelesen (`next_hrtimer` = 0 oder veraltet) | [B] Mainline setzt das Feld nur im normalen `cpuidle_enter`, nicht im s2idle | CPD wird nie oder zu oft betreten (Latenz, Ruckeln) | Zustand IDLE zuerst prüfen (wie Android), Wert 0 = „nicht erlaubt“ außerhalb s2idle; Zähler „abgelehnt wegen Verweilzeit“ |
| Timer weckt nicht aus SICD | [B] Android nutzt je Kern den lokalen MCT-Tick (Rating 500, `A/drivers/clocksource/exynos_mct.c:456–458`), kein `local-timer-stop`. Mainline auf arm64: MCT-Rating 350 (`K/drivers/clocksource/exynos_mct.c:54–61`), Tick = Arch-Timer (Rating 450, mit `local-timer-stop` C3STOP, `arm_arch_timer.c:680–682`), Broadcast vermutlich `mct-comp` (globaler Komparator G0, `:321–325`) [V]. Im s2idle wurde Timer-Wecken nie gebraucht – **dieser Weg ist ungeprüft**. | System schläft im SICD, bis ein anderer Interrupt kommt | Schritt 0 liest die Timer-Lage; Schritt 9 misst gezielt das Aufwachen per Timer; Hardware-Watchdog (60 s, Gerät r29) als Rückfall. Falls G0 nicht weckt: lokale MCT-Ticks wie Android bevorzugen (Rating) – eigener Schritt. |
| Zugriff auf einen getakteten Block im SICD / Transfer bei stehendem Bustakt | Zweck von idle-ip; Stolperfallen `CLAUDE.md` (Registerzugriff auf stromlose/ungetaktete Blöcke hängt das Gerät auf) | Bus-Hänger, abgebrochene I²C/SPI/UFS-Transfers | SICD erst nach vollständigem idle-ip (Schritte 5–6); Trockenlauf zeigt, wer blockiert |
| ACPM-Anfrage unterwegs beim SICD-Eintritt | im Betrieb real: cpufreq (ondemand), `gs101-mif`, GPU-DVFS senden laufend ohne Antwort | Firmware bearbeitet DVFS und SICD gleichzeitig [V] | Flush-Prüfung (Schritt 6) |
| Bluetooth-Zeichenverlust | [B] Android hält RTS im SICD hoch; im Port im s2idle schon heute möglich (ungeprüft) | HCI-Fehler | Schritt 7; bis dahin SICD-Tests mit BT aus |
| `pinctrl_select_state` im Notifier (Interrupts aus, Spinlock) | [B] Android ruft es so auf (`exynos_tty.c:405–426`); im Mainline-Pinctrl liegt darunter ein Mutex [V: nur unbestritten gefahrlos] | „scheduling while atomic“ | im Port die zwei Pins (gpa3-1, gpa3-2) ohne Pinctrl-Kern setzen oder vorab prüfen (offener Punkt 5.6) |
| Lesen von 0xBFFFF000 | [B] Android liest bei jedem `CPU_PM_EXIT`; im Port laut Logbuch in `sec_dram`; im Port-DT kein eigener Knoten gefunden | `ioremap` auf RAM scheitert (WARN) oder external abort [V] | Schritt 4 als Einzelprobe im RAM-Test, vorher `/proc/iomem` (Schritt 0) |
| Kosten im Leerlaufpfad | zusätzliche PMU-Lesezugriffe und bis zu drei SMC-Schreibzugriffe je Eintritt unter `raw_spinlock`, auf allen Kernen | Latenz, Durchsatz | Messung in Schritt 1 (Trockenlauf enthält alle Lesezugriffe) |
| Domänen-Sichern nach Schlaf (external abort CSIS, 2026-11-11) | [B] Ursache genpd-Reihenfolge, behoben mit Patch 0086 | kein Bezug zu CPD/SICD | nach Schritt 3 und 9 trotzdem die Suspend-Schleifen wiederholen |
| AoC/Audio | [B] Logbuch 2026-11-14: eingeschalteter TDM-Pfad verhindert SICD im Schlaf fast ganz (+70 gegen +780) | SICD-Zähler schwankt stark | bei Abnahmen Audiozustand festhalten |
| SICD auf frühen SoC-Revisionen | [B] Bestandsaufnahme (j): `init.gs101.rc` schaltet `cpupm/sicd` bei `ro.boot.hw.soc.rev` 0/1 ab | falls das Gerät so meldet, liefe SICD unter Android nie | Schritt 0: Revision lesen |
| Wechselwirkung mit dem Schlafpfad | `gs101_tief_reset()` in `suspend_noirq`/`resume_noirq` setzt die Buchführung zurück (`pmu.c:735–755`) | Laufzeit-Zustand und s2idle-Zustand vermischt | eine gemeinsame Buchführung; beim Übergang alle Kerne wecken (wie Androids Abschalten) |

## 4. Umsetzungsplan

Grundsätze:
- Neuer Code in einer eigenen Datei `K/drivers/soc/samsung/gs101-cpupm.c` (Modi, Entscheidung, idle-ip, Notifier, Statistik – Androids `exynos-cpupm.c` Abschnitt für Abschnitt übernommen, Modi als feste Tabelle mit den DT-Werten aus 1.1), aufgerufen aus `gs101_cpu_pmu_offline/online`. Der C2-Teil und der s2idle-Weg (`gs101_tief`) bleiben unverändert.
- Schalter `exynos_pmu.gs101_leerlauf` (Bitmaske, **Vorgabe 0**, zur Laufzeit schreibbar): Bit 0 = `cpd_cl1`, Bit 1 = `cpd_cl2`, Bit 2 = `sicd` – entspricht Androids drei sysfs-Schaltern. Jede Änderung weckt alle Kerne (`wake_up_all_idle_cpus()`), wie `__disable_power_mode`. Dazu `gs101_leerlauf_us` (Vorgabe 10000).
- Jeder Schritt = ein Kernel-Commit, RAM-Boot mit Marke `oriole-testboot`, Abnahme, Logbuch-Eintrag; erst dann der nächste. Geflasht wird erst nach Freigabe.
- Rückfall in allen Schritten: `echo 0 > /sys/module/exynos_pmu/parameters/gs101_leerlauf`; bei Hänger Watchdog/Neustart in den geflashten Kernel (Schalter ist dort ohnehin 0).

### Schritt 0 – Lesen am Gerät, ohne Kernel-Änderung

| Was | Wie | Wozu |
|---|---|---|
| Tick- und Broadcast-Gerät | `sudo cat /proc/timer_list` (Abschnitte „Tick Device“, „Broadcast device“), `cat /sys/devices/system/clocksource/clocksource0/current_clocksource`, `grep -i mct /proc/interrupts` | Risiko „Timer weckt nicht“ |
| Wie oft ruhen die Cluster | `/sys/devices/system/cpu/cpu*/cpuidle/state1/{usage,time}` über 60 s: Display an (Leerlauf), Display aus | Erwartung für CPD |
| `dbg_core` | PMU 0x3E0 gezielt lesen (ein Register; Android liest es bei jeder SICD-Prüfung) | externes idle-ip |
| SoC-Revision | `/sys/devices/soc0/revision` bzw. Bootloader-Variable `hw.soc.rev` | SICD unter Android überhaupt aktiv? |
| NSCODE-Seite | `sudo grep -i -e bfff -e b72 /proc/iomem`; `/sys/firmware/devicetree/base/reserved-memory/` | Schritt 4 |
| Firmware-Zähler | `scripts/acpm-flexpmu.py` (`sicd_frueh`, `sicd_soc`, `sicd_mif`) vor/nach 5 min wach | Ausgangswert: im Betrieb darf heute nichts zählen |
| Strom-Ausgangswert | wach/Display aus und wach/Display an, je 10 min, Kabel ab (Gauge; zusätzlich `tools/odpm` für die CPU-Schienen) | Vergleich für Schritte 2, 3, 9 |

### Schritt 1 – Trockenlauf: Androids Entscheidung, nur Zähler

Inhalt: Buchführung „Kern IDLE“ auch im Betrieb; `cpus_busy` (mit `next_hrtimer`), `cpus_last_core_detecting` (PMU-Lesezugriffe), `cluster_busy`; **kein** Hinweis wird geändert. Zähler je Modus: „möglich“, „abgelehnt: Kern wach / Verweilzeit / last core“. debugfs `gs101-cpupm/time_in_state` im Format Androids.
Schalter: `gs101_leerlauf_zaehlen` (Vorgabe 0).
Abnahme: Zähler für `cpd_cl1`/`cpd_cl2` steigen im Leerlauf; Verhältnis „möglich“ zu C2-Eintritten notieren; Latenzprobe (`cyclictest` oder `perf bench sched pipe`) mit Schalter 0/1 ohne messbaren Unterschied; s2idle-Schleife (`scripts/aufwach-loop.sh`) unverändert.
Rückfall: Schalter 0.

### Schritt 2 – CPD Cluster 2 (CPU 6–7)

Inhalt: bei erfüllter Entscheidung `CPU_INFORM` = 2 statt 1 (wie `gs101_tief_enter`, `pmu.c:332–333`), Modus IDLE; Austritt: erster Kern setzt den Modus BUSY (der Hinweis wird ohnehin in `__gs101_cpu_pmu_online` gelöscht). Abschalten des Bits weckt die Kerne.
Schalter: `gs101_leerlauf` Bit 1.
Abnahme:
- debugfs-Zeile „Cluster 2“ aus `CLUSTER2_NONCPU_STATUS` (PMU 0x1604, `flexpmu_cal_cpu_gs101.h:122–124`), gelesen von einem kleinen Kern (`taskset -c 0`): im Leerlauf 0, unter Last 1. Bleibt sie trotz steigendem Zähler 1, folgt die Firmware dem Hinweis nicht → anhalten, REA.
- Belastung 30 min: Last an/aus im Sekundentakt auf CPU 6–7 (`taskset -c 6,7`), dabei Hotplug cpu6/cpu7 aus/an, Frequenzwechsel (ondemand), 20 × s2idle und 5 × deep (`scripts/aufwach-loop.sh`, `scripts/deep-loop.sh`).
- Strom wach/Display aus gegen Schritt 0.
Rückfall: Bit 1 = 0.

### Schritt 3 – CPD Cluster 1 (CPU 4–5), dann beide

Wie Schritt 2 mit Bit 0 (`CLUSTER1_NONCPU_STATUS` 0x1404), danach Maske 3. Zusätzlich Alltagsprobe (Bedienung, Video, Kamera) auf Ruckeln; `gs101_leerlauf_us` bleibt 10000 (Android-Wert). Danach ist CPD im Betrieb fertig und kann unabhängig von SICD freigegeben werden.

### Schritt 4 – `CANCEL_FLAG` lesen

Inhalt: `ioremap(0xBFFFF000, 4K)`; einmalige Probe über einen Schreib-Parameter (Muster `gs101_deep_probe`, `K/drivers/soc/samsung/gs101-sleep.c:207–217`), erst danach Lesen bei `CPU_PM_EXIT` (`+0x2C + 4·cpu`, Bit 5) und Zähler „Abbruch“ je Modus (Androids `cancel_count`).
Schalter: `gs101_leerlauf_abbruch` (Vorgabe 0).
Abnahme: Probe ohne Oops; Abbruch-Zähler plausibel (klein gegen Eintritte).
Rückfall: Schalter 0; scheitert schon die Probe, bleibt es beim immer ausgeführten `earlywkup_sicd` – dann als Abweichung im Ledger führen.

### Schritt 5 – idle-ip-Verzeichnis und Aufrufe (ohne Wirkung)

Inhalt: `exynos_get_idle_ip_index`/`exynos_update_ip_idle_status` aus `cpupm.c:221–361` übernehmen; externes `dbg_core` (PMU 0x3E0, beschäftigt bei 0); Aufrufe an den Stellen aus 2.3 in dieser Reihenfolge, je ein Commit: Domänen, I2C, SPI, UFS, PCIe, dwc3-Glue, DSIM (`gs101-drm`: beschäftigt von eigener Init bis eigenem Stopp), AoC (Sperre 2 s beim Firmware-Start). debugfs `gs101-cpupm/idle_ip` mit „busy n/m“ wie Androids `time_in_state`.
Abnahme (Trockenlauf-Zähler „SICD möglich“):
- Display aus, WLAN aus, Kabel ab (Protokoll per Timer-Unit in eine Datei): „möglich“ steigt.
- WLAN an: `pcie` beschäftigt → 0. Display an: `dsim` beschäftigt → 0. USB-Daten: `dwc3` beschäftigt → 0. Kamera läuft: `csis` beschäftigt.
- Kein Teilnehmer dauernd beschäftigt, der es nach 1.4 nicht sein dürfte (z. B. UFS: nach dem Taktgating ruhend).

### Schritt 6 – ACPM-Flush-Prüfung

Inhalt: `acpm_ipc_flushed(kanal 0)` in `exynos-acpm.c` nach `acpm_ipc.c:97–119`; im Trockenlauf mitzählen („nicht geleert“).
Abnahme: unter cpufreq-/MIF-Last gelegentlich > 0, im Leerlauf 0. Bleibt der Zähler dauernd > 0, quittiert die Firmware antwortlose Anfragen im Port anders als angenommen → klären, bevor Schritt 9 folgt.

### Schritt 7 – UART: RTS im SICD halten

Inhalt: DT `serial_16` um die Zustände „rts“ und „tx_dat“ ergänzen (Werte `D/gs101-pinctrl.dtsi:127–142`), SICD-Notifier-Kette aus `cpupm.c:191–216`, in `samsung_tty.c` das Gegenstück zu `exynos_serial_sicd_notifier` und `exynos_serial_fifo_wait`. Aufruf zunächst nur über debugfs („SICD_ENTER/EXIT von Hand“), damit die Umschaltung ohne SICD prüfbar ist.
Abnahme: BT verbunden (A2DP oder HID), 100 × von Hand ENTER/EXIT im Abstand 50 ms: `btmon` ohne Hardware-Fehler/Verbindungsabbruch; kein „scheduling while atomic“.

### Schritt 8 – Früh-Aufwachen und Reihenfolge angleichen (noch im s2idle prüfbar)

Inhalt: SICD-Eintritt in Androids Reihenfolge (Hinweis 3, dann `WAKEUP*_STAT` = 0 und Masken, dann EINT-Masken 0x3a80/84/88 aus dem Pinctrl-Feld); Austritt je nach `CANCEL_FLAG` `exit_sicd` oder `earlywkup_sicd` (Tabelle 1.3). Hinter `gs101_leerlauf_abbruch`, wirkt auch auf den s2idle-Weg.
Abnahme: s2idle-Dauertest 30 × 60 s wie S.2.2 (CPD/SICD-Zähler, `acpm-flexpmu.py` `sicd_soc` steigt, WLAN/RTC/Power wecken); Abbruch-Zähler gegen `sicd_frueh` der Firmware vergleichen.
Rückfall: Schalter 0 = heutiges Verhalten.

### Schritt 9 – SICD im Betrieb

Voraussetzung: Schritte 3–8 abgenommen.
Inhalt: `enter_power_mode(SYSTEM)` wie `cpupm.c:864–878` (Flush, Notifier, Hinweis, Masken), `exit_power_mode` wie `:902–913`.
Schalter: `gs101_leerlauf` Bit 2 (nur wirksam mit Bits 0 und 1).
Abnahme, Protokoll in eine Datei, Start per Timer-Unit, Kabel ab, WLAN aus, Display aus:
- `gs101-cpupm/time_in_state`: `sicd` Eintritte/Zeit; `acpm-flexpmu.py`: `sicd_soc` steigt **im Betrieb**.
- **Timer-Wecken:** `sleep 0.5` in einer Schleife mit Zeitstempeln – Abweichung < 10 ms; fällt sie auf Sekunden, weckt der Timer nicht (Risiko 3) → Bit 2 aus, Timer-Schritt einschieben.
- Wecken durch Power-Taste, Touch (Display an → `dsim` beschäftigt, SICD endet), RTC, Lader an/aus.
- Strom 10 min gegen Schritt 3 (wach, Display aus, WLAN aus).
- Danach mit WLAN an: Zähler steht (PCIe beschäftigt), Funktion unverändert. 20 × s2idle, 5 × deep.
Rückfall: Bit 2 = 0; Watchdog.

### Danach (eigene Pläne, hier nur Abhängigkeit)

- PCIe-Laufzeit-PM für WLAN (`DHD_PCIE_RUNTIMEPM`) und DECON-Hibernation/DSIM-ULPS – erst sie bringen SICD bei wachem Gerät mit WLAN bzw. stehendem Bild.
- cpusets/IRQ-Affinität wie `init.gs101.rc` (Hintergrund auf CPU 0–3) – erhöht die CPD-Quote.
- Entscheidung, ob `gs101_tief` (s2idle) in den gemeinsamen Schalter aufgeht.

## 5. Offene Punkte und was am Gerät gelesen werden muss

1. [V] Prüft die Firmware beim CPD-Hinweis selbst, ob alle Kerne des Clusters aus sind? Nicht aus dem Kernel ersichtlich; bl31 verschlüsselt. Indiz nur über Schritt 2 (`NONCPU_STATUS`). Ggf. REA der ACPM-Firmware (`docs/suspend/2026-11-11-s2-3-acpm-rea.md` behandelt bisher nur SLEEP/SICD-Folgen).
2. [V] Welches Gerät ist im Port Tick und Broadcast, und weckt es aus dem SICD (Schritt 0, Schritt 9)? Android nutzt lokale MCT-Ticks; ob der globale Komparator dieselbe Weckwirkung hat, ist unbelegt.
3. [V] Ist 0xBFFFF000 im Port lesbar und nicht Teil der Speicherkarte (Schritt 0, Schritt 4)?
4. [V] Wer schreibt PMU `IDLE_IP` 0x3E0 („dbg_core“), und welchen Wert hat es im Port? Bei dauerhaft 0 wäre SICD nach Androids Regel immer gesperrt. Nachtrag 2026-11-25: In `quellen/soc/gs` schreibt kein Treiber `IDLE_IP(n)` (grep auf `IDLE_IP(`, `0x3e0`, `dbg_core`) – vermutlich ein Hardware-Eingang (Debug-Block); der Trockenlauf in r267 zeigt den Wert als „jetzt beschäftigt/ruhend“.
5. [V] Rückt die Firmware `rx.front` auch bei antwortlosen DVFS-Anfragen nach (Voraussetzung der Flush-Prüfung, Schritt 6)?
6. [V] `pinctrl_select_state` im atomaren Kontext: unter Android so aufgerufen; für den Port ist die sichere Form zu wählen (direktes Setzen der zwei Pins gegen Pinctrl-Kern). Zu klären, ob der BT-UART-Takt (APM-Block) im SICD überhaupt steht.
7. [V] SoC-Revision des Geräts gegen die `init.gs101.rc`-Regel (SICD aus bei Rev. 0/1). Die rc-Datei selbst wurde hier nicht neu gelesen (Angabe aus der Bestandsaufnahme).
8. Nicht geprüft: idle-ip-Nutzung im Mali-Treiber und in LWIS-Kameratreibern außerhalb von `quellen/gm-lwis` (dort kein Treffer); EHLD-/ITMON-Kopplung ist für den Port ohne Gegenstück.
9. [V] Wirkung der im Betrieb nie neu geschriebenen EINT-Weckmasken (2.2) auf das Wecken aus SICD durch nicht als Weckquelle markierte GPIO-Interrupts (z. B. Touch); Android schreibt dieselbe Maske, das Verhalten sollte also gleich sein, sobald Schritt 8 sie schreibt.
10. Stromgewinn: weder für CPD noch für SICD im Betrieb gibt es eine Messung. Anhalt aus dem s2idle (Logbuch 2026-10-18): CPD ≈ −10 mA, SICD ≈ −10…20 mA bei stehendem System; im Betrieb wegen der 10-ms-Schwelle und der Hintergrundlast eher weniger [V].
