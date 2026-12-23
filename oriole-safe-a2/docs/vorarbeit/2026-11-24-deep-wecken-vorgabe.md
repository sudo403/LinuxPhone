# Vorarbeit: Wecken aus „deep“ wie Android – was vor „deep als Vorgabe“ fehlt

Stand 2026-11-24, reine Lese-Analyse am Rechner (kein Gerätezugriff, nichts gebaut, nichts geändert).

**Kennzeichnung:** **[B]** = belegt mit Datei:Zeile; **[V]** = vermutet (Quelle nicht im Repo oder nur Schluss aus anderen Belegen); **[M]** = früher am Gerät gemessen (Logbuch/Doku).

**Kürzel der Pfade:**

- `A/` = `quellen/soc/gs/` (Androids gs101-Kernelmodule)
- `D/` = `quellen/devices-gs101/dts/` (Androids gemeinsamer gs101-Gerätebaum)
- `O` = Stock-Overlay für unser Board: `stock/oriole-cp3a.261005.002.a1/dtbo.img`, Eintrag 0 (id 0x20304, rev 0x10000), für diese Analyse mit `mkdtboimg dump` + `dtc` im Scratchpad dekompiliert (Zeilennummern = dekompilierte Datei, nicht dauerhaft abgelegt)
- `K/` = `linux-k4/` (unser Kernel, Zweig `haupt-r193`, Spitze `763fc8de5`)
- `P/` = `pmaports/device/testing/device-google-oriole/` (Zweig `local/e2-aoc`)

**Nicht im Repo vorhanden** (dort bleibt nur [V]): Androids Bluetooth-Treiber (`goog,nitrous`), Androids Touch-Treiber (`st,fts`, google-modules/touch), Modem-Treiber (cpif), NFC-Treiber, Androids Userspace (libsuspend/SystemSuspend, PowerManager), der GKI-Kern selbst (`kernel/power/`).

---

## 0. Kurzfassung

1. **Mechanik der Weckmasken ist wie bei Android** [B]: `WAKEUP_INT_EN` = 0x100BF, `WAKEUP2_INT_EN` = 0, EINT-Masken 0x3A80/84/88 aus den `enable_irq_wake()`-Aufrufen der Treiber, gleiche EINT-Nummerierung. Zwei Unterschiede im Ablauf: wir schreiben die EINT-Masken schon in `suspend_late` (Android erst im syscore-Suspend), und wir löschen `CPU_INFORM` auch nach normalem Aufwachen.
2. **Weckquellen:** Power, Lautstärke, RTC (über die PMIC-Leitung), WLAN, Bluetooth, AoC-Mailbox, Akku-Messchip, USB-C (TCPC) sind bei uns Weckquelle wie bei Android. **Abweichung: der Lader-Interrupt der MAX77759 (gpa8-3, EINT 60) ist bei Android Weckquelle, bei uns nicht** [B]. Modem, Fingerabdruck, NFC, Titan, Drahtlos-Lader haben bei uns keinen Treiber.
3. **Früh-Aufwach-Erkennung (r225) ist vollständig** [B] (Zähler, Tabelle `earlywkup_sleep`, Zurückschreiben, Hinweis löschen). Es fehlt nur Androids Protokoll. **Der Zweig selbst ist am Gerät noch nie gelaufen** (`gs101_deep_frueh` blieb 0) [M].
4. **Abbruchpfade:** im Kernel gleich, aber im Userspace nicht. Androids libsuspend schreibt `wakeup_count` zurück und macht damit jede Weckquelle während des Einschlafens zum Abbruchgrund [V]; unser Hook liest nur, systemd schreibt nichts [B]. Außerdem **weicht systemd nach einem abgebrochenen deep-Versuch auf s2idle aus** (`SuspendState=mem standby freeze`) – bei Android gibt es das nicht.
5. **Android läuft auf dem Pixel 6 in „deep“** [B für Kernel-Zeile und Treiber, V für den Userspace]: keine `mem_sleep_default`-Angabe in Stock-`vendor_boot` oder im Bootloader, der Kernel wählt dann `deep`; `exynos-pm.c` hängt nur am syscore-Pfad.

---

## 1. Weckquellen im SYS_SLEEP

### 1.1 Wie Android die Masken setzt

**PMU-Systemquellen** – `exynos_set_wakeupmask()` im syscore-Suspend [B]:

- `A/drivers/soc/google/exynos-pm.c:150–167`: erst die EINT-Masken (`eint_wakeup_mask_offset[i]` ← `exynos_eint_wake_mask_array[i]`), dann je Index `WAKEUP_STAT` = 0 und `WAKEUP_INT_EN` aus dem DT.
- Aufruf: `exynos_pm_syscore_suspend` → `exynos_prepare_sys_powerdown` → `exynos_set_wakeupmask` → `cal_pm_enter` (`exynos-pm.c:169–180, 191–232`).
- Werte aus `D/gs101.dtsi:353–426`:
  - `suspend_mode_idx = <8>` (SYS_SLEEP), `:365`
  - `wakeup_stat_offset = <0x3950>, <0x3954>`, `:371`
  - `wakeup_int_en_offset = <0x3944>, <0x3964>`, `:372`
  - **`wakeup_int_en = <0x100BF>, <0x0>`**, `:373`
  - `eint_wakeup_mask_offset = <0x3a80>, <0x3a84>, <0x3a88>`, `:375`
  - `wakeup-stat-eint = <0x30>` (Bits 4/5), `wakeup-stat-rtc = <0>`, `:376–377`

0x100BF nach den Namen in `D/gs101.dtsi:383–415` [B]:

| Bit | Name | im SLEEP frei? |
|---|---|---|
| 0, 1 | RTC_ALARM, RTC_TICK (RTC im SoC) | ja |
| 2, 3 | TRTC_ALARM, TRTC_TICK | ja |
| 4 | EINT (ALIVE, gpa0–5, 9, 10) | ja |
| 5 | EINT_FAR (FAR_ALIVE, gpa6–8, 11) | ja |
| 6 | MAILBOX_APM2AP | **nein** |
| 7 | MAILBOX_AOC2AP | ja |
| 8–15 | PCIe L1SUB/EXT | **nein** |
| 16 | USB_REWA | ja |
| 17–19 | USBDP, MMC_CARD, TIMER | nein |
| 23–30 | nIRQOUT der Kerne | nein (nur im SICD: 0x7f8f00ff, `D/gs101-cpu.dtsi:212–223`) |

Folgen: WLAN weckt nicht über PCIe, sondern über die Leitung `wl_host_wake`; die APM-Mailbox (ACPM, TMU) weckt nicht.

**EINT-Masken** – aus `enable_irq_wake()` [B]:

- `A/drivers/pinctrl/gs/pinctrl-exynos.c:418–453`: `exynos_wkup_irq_set_wake()` löscht bzw. setzt Bit `bank->eint_num + hwirq` in `exynos_eint_wake_mask_bitmap` (Vorgabe alles maskiert, `:418–419`) und überträgt in `exynos_eint_wake_mask_array[3]`.
- EINT-Nummern der Bänke: `A/drivers/pinctrl/gs/pinctrl-gs.c:73–90` – gpa0 = 0, gpa1 = 8, gpa2 = 15, gpa3 = 20, gpa4 = 24, gpa5 = 28, gpa9 = 35, gpa10 = 43, gpa6 = 45, gpa7 = 53, gpa8 = 57, gpa11 = 65.
- Eigenschaften `wakeup-masks`/`eint-wakeup-mask` gibt es nur im Knoten `cpupm` (`D/gs101-cpu.dtsi:212–236`) – sie gelten für SICD im Leerlauf, nicht für den Systemschlaf.

**GIC:** Android führt keine eigene GIC-Weckmaske. `enable_irq_wake()` auf einem GIC-SPI (AoC-Mailbox, USB-REWA) hält den Interrupt nur über `suspend_device_irqs()` hinweg offen (Abbruch des Einschlafens); aus dem SYS_SLEEP weckt allein das zugehörige Bit in `WAKEUP_INT_EN` [B für Mainline: `K/drivers/irqchip/irq-gic-v3.c:1521–1522` `IRQCHIP_SKIP_SET_WAKE | IRQCHIP_MASK_ON_SUSPEND`; V für Androids GKI-Kern, gleiche Flags].

### 1.2 Was unser Code setzt

- `K/drivers/soc/samsung/gs101-sleep.c:53–58`: Offsets 0x3944/0x3950/0x3954/0x3964, `GS101_SLP_WAKEUP 0x100bf`.
- `gs101-sleep.c:301–305` (`gs101_slp_suspend`): `WAKEUP_STAT` = 0, `WAKEUP_INT_EN` = 0x100bf, `WAKEUP2_STAT` = 0, `WAKEUP2_INT_EN` = 0 – Werte und Reihenfolge wie Android [B].
- EINT-Masken: `K/drivers/pinctrl/samsung/pinctrl-exynos.c:478–497` (`gs101_wkup_irq_set_wake`, gleiche Bitrechnung), geschrieben in `:499–522` (`gs101_pinctrl_set_eint_wakeup_mask`, Register `GS101_EINT_WAKEUP_MASK` + 4·i, drei Register `:672–673`), aufgerufen aus `gs101_pinctrl_suspend` `:940–941` über `exynos_set_wakeup` `:872–880`.
- EINT-Nummern: laufender Zähler `eint_num` (`pinctrl-exynos.c:763, 812–813`) über die Bänke `K/drivers/pinctrl/samsung/pinctrl-exynos-arm64.c:2094–2111`. Solange ALIVE (`pinctrl@174d0000`, `K/arch/arm64/boot/dts/exynos/google/gs101.dtsi:2584`) vor FAR_ALIVE (`:2597`) probt, ergibt das **dieselben Nummern wie bei Android** [B aus der Rechnung; M: am 2026-10-17 auf r66 zurückgelesen `0x3a80/84/88 = ffffff3f / f2f7efbf / 7`, d. h. frei EINT 6, 7, 38, 44, 51, 56, 58, 59 – `logbuch.md:771`]. Die Notiz in `docs/superpowers/specs/2026-10-17-pixel6-s1b-wlan-im-schlaf-design.md:26, 73` („FAR_ALIVE-Bits in Mainline anders“) ist damit überholt; die Nummerierung hängt aber an der Probe-Reihenfolge und ist nicht fest verdrahtet wie bei Android.

**Abweichungen im Ablauf:**

| Punkt | Android | Port | Wirkung |
|---|---|---|---|
| Zeitpunkt EINT-Maske | syscore-Suspend, nach allen Treibern (`exynos-pm.c:156–159`) [B] | `suspend_late` des Pin-Treibers (`K/drivers/pinctrl/samsung/pinctrl-samsung.c:1554–1557`) [B] | Ein Weck-IRQ, der erst in `dpm_suspend_noirq` scharf wird (`device_wakeup_arm_wake_irqs`, `K/drivers/base/power/main.c:1666` – das ist der Weg `dev_pm_set_wake_irq`, den der I²C-Kern bei `wakeup-source` nimmt, `K/drivers/i2c/i2c-core-base.c:557–562`), fehlt bei uns in der PMU-Maske. Heute nutzt das kein gpa-Gerät [B: alle heutigen Aufrufe liegen in `.suspend` oder beim Probe, siehe 1.3], es ist eine Falle für spätere `wakeup-source`-Einträge. |
| Modus-Hinweis nach dem Aufwachen | `pmucal_powermode_hint_clear()` nur im Früh-Aufwach-Zweig (`A/drivers/soc/google/cal-if/pmucal_system.c:209`), nicht in `pmucal_system_exit` (`:93–153`) [B] | `CPU_INFORM` = 0 in beiden Zweigen (`gs101-sleep.c:346`) [B] | vermutlich ohne Belang (nach echtem SLEEP setzt der Kern den Hinweis ohnehin neu) [V] |
| EINT-Nummern | fest je Bank | laufender Zähler | gleich, solange die Probe-Reihenfolge bleibt |
| Weckgrund-Protokoll | Namen aus dem DT, `log_abnormal_wakeup_reason`, GIC-Pending (`exynos-pm.c:37–148`) | Rohwerte `gs101_deep_wakeup_stat`, eine Zeile im Log (`gs101-sleep.c:347–350`) | nur Diagnose; den Lesezugriff auf die AoC-Mailbox 0x176A0080 (`exynos-pm.c:66`) **nicht** übernehmen (Stolperfalle E.2) |

### 1.3 Tabelle je Weckquelle

„EINT n“ = Bit n der dreiteiligen Maske (Register 0x3A80 + 4·(n/32)).

| Weckquelle | Android | Port | Abweichung |
|---|---|---|---|
| **Power-Taste** gpa10-1, EINT 44 | `gpio-keys`, `wakeup-source` (`D/gs101-common.dtsi:62–67`; `O:1646–1650`) [B] | `gpio-keys`, `wakeup-source` (`K/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi:62–64`) [B]; Bit frei [M r66] | keine. Aus deep vom Nutzer noch nicht geprüft (`docs/offene-tests.md`). |
| **Lautstärke** leiser gpa7-3 (EINT 56), lauter gpa8-1 (EINT 58) | `wakeup-source` (`D/gs101-common.dtsi:50–61`) [B]. Dass der Bildschirm dabei aus bleibt, entscheidet Androids Framework [V] | `wakeup-source` (`gs101-pixel-common.dtsi:48–57`) [B]; Phosh schaltet das Display ein (`docs/status.md:63`) | Kernel gleich; Userspace-Verhalten weicht ab [V] – bewusst entscheiden und im Ledger festhalten. |
| **RTC-Alarm** (PMIC S2MPG10, Leitung gpa0-6, EINT 6; Sub-PMIC gpa0-7, EINT 7) | `s2mpg10,wakeup = "enabled"` (`D/gs101-pmic.dtsi:39`, `:717`); `enable_irq_wake(s2mpg10->irq)` im Suspend (`A/drivers/mfd/s2mpg10-core.c:561–572`, s2mpg11 `A/drivers/mfd/s2mpg11-core.c:418–419`); RTC `device_init_wakeup` (`A/drivers/rtc/rtc-s2mpg10.c:717`) [B]. Die Bits 0–3 von `WAKEUP_INT_EN` gehören zum RTC im SoC, den Android nicht als Wecker nutzt [V] | `wakeup-source` an beiden PMIC-Knoten (`gs101-pixel-common.dtsi:137–141, 489–492`), `K/drivers/mfd/sec-acpm.c:632–633`, `K/drivers/mfd/sec-common.c:323–341`, `K/drivers/rtc/rtc-s5m.c:809, 842–851` [B]; weckt aus deep [M, Stunden-Läufe] | keine |
| **WLAN** `wl_host_wake` gpa7-0, EINT 53 | `D/gs101-common-wlan.dtsi:24–33, 48–58`; `enable_irq_wake(oob_irq_num)` beim Registrieren, dauerhaft (`quellen/bcmdhd4389/dhd_pcie_linux.c:3067`) [B]. PCIe-Bits in `WAKEUP_INT_EN` aus | derselbe bcmdhd; `wl_host_wake = <&gpa7 0 …>` (`gs101-pixel-common.dtsi:110–115`, Pins `:938–945`) [B]; weckt aus deep per ntfy [M r196/r216] | Kernel keine. Userspace: `SETSUSPENDMODE` setzt bei uns der Hook (`P/oriole-s2idle.sleep:45–46`, `P/wlan-schlafmodus`) nur beim Systemschlaf; Android setzt ihn bei Display aus [V]. |
| **Bluetooth** Host-Wake gpa6-6, EINT 51 | `goog,nitrous`, `host-wakeup-gpios = <&gpa6 6>` (`D/gs101-common-bluetooth.dtsi:33–55`) [B]; Weck-IRQ im Treiber [V, Quelle fehlt] | `hci_bcm`: `device_init_wakeup` `K/drivers/bluetooth/hci_bcm.c:364`, `enable_irq_wake` im Suspend `:932–933`; DT `gs101-pixel-common.dtsi:1218–1227` [B]; Bit frei [M r66] | keine belegt. Wecken per BT aus deep ungetestet. |
| **AoC** Mailbox (GIC-SPI, `WAKEUP_STAT` Bit 7) | `wc_mbox_suspend`: Kanäle aus `wc-mbox-non-wake-channels = <0x7000>` maskieren, `enable_irq_wake` (`quellen/gm-aoc/mailbox-wc.c:267–277`; `D/gs101-aoc.dtsi:9–19`) [B] | gleicher Treiber `K/drivers/soc/google/aoc/mailbox-wc.c:267–277`; DT `K/arch/arm64/boot/dts/exynos/google/gs101.dtsi:2964–2973` mit `0x7000` [B] | keine. Bei uns liest niemand USF/CHRE; Wecken durch den AoC ist ungeprüft (kein Auslöser bekannt). |
| **Akku-Messchip** MAX77759-FG gpa9-3, EINT 38 | `enable_irq_wake` beim Probe, dauerhaft (`quellen/gm-bms/max1720x_battery.c:6218–6224`); DT `O:2342` [B] | `enable_irq_wake` im Suspend (`K/drivers/power/supply/max17042_battery.c:1653–1667`), DT `gs101-pixel-common.dtsi:866–873` [B]; weckt aus deep je 1 % [M] | keine in der Wirkung |
| **USB-C** TCPC MAX77759 gpa8-2, EINT 59 | `enable_irq_wake` beim Probe (`A/drivers/usb/typec/tcpm/google/tcpci_max77759.c:2272–2280`), `device_init_wakeup` `:3711` [B] | `devm_device_init_wakeup` `K/drivers/usb/typec/tcpm/tcpci_maxim_core.c:548`, `enable_irq_wake` im Suspend `:567–576`; DT `gs101-pixel-common.dtsi:781–786` [B]; Bit frei [M r66] | keine. Echter Kabeltest aus deep mit HSI0 aus steht noch aus (Nutzer). |
| **Lader** MAX77759 gpa8-3, EINT 60 | `enable_irq_wake(client->irq)` beim Probe (`quellen/gm-bms/max77759_charger.c:3163–3171`); DT `max77759,irq-gpio = <&gpa8 3>` (`O:2396–2397`) [B] | Leitung an `pmic@66` (`gs101-pixel-common.dtsi:875–884`), **kein** Weck-Aufruf: `grep -n -i wake` in `K/drivers/power/supply/max77759_charger.c` und `K/drivers/mfd/max77759.c` leer; Bit 60 maskiert [M r66: `f2f7efbf`, Bit 28 gesetzt] | **Abweichung.** Lader-Ereignisse (Eingang weg/da, Ladeende, Temperatur) wecken bei uns nicht. Kabel stecken/ziehen weckt trotzdem über den TCPC. |
| **USB-Fernwecken** `USB_REWA` (Bit 16) | Bit frei; PHY-Treiber mit `irq_set_irq_wake` auf „phydrd-wakeup“/„usb2-phydrd-conn“ (`A/drivers/phy/samsung/phy-exynos-usbdrd.c:2193–2213`) [B] | Bit frei, im PHY-Treiber kein REWA (`grep -i rewa K/drivers/phy/samsung/phy-exynos5-usbdrd.c` leer) [B] | fehlt; betrifft nur USB-Host mit angestecktem Gerät im Schlaf. Nachrangig. |
| **Touch** gpa9-0, EINT 35 | DT ohne `wakeup-source` (`D/gs101-fts-touch.dtsi`, `O` Knoten `touchscreen@0`); Touch-Bus geht im Schlaf an den AoC (`touch_bus_negotiator`, `tbn,aoc2ap_gpio = <&gpa8 6>`, `O:4849`) [B]. Tippen zum Wecken läuft über den AoC und dessen Mailbox, nicht über den Touch-EINT [V] | fremder `fts`-Treiber (tensor-master), `device_init_wakeup` `K/drivers/input/touchscreen/fts_spi/fts.c:4976`, aber kein `enable_irq_wake`; udev schaltet `power/wakeup` aus (`P/90-oriole-wakeup.rules:3`); Bit 35 maskiert [M r66]; `aoc_tbn_service_dev` fehlt | Touch ist in beiden Fällen keine EINT-Weckquelle. Tippen zum Wecken fehlt bei uns ganz (bräuchte TBN + USF-Gesten) – eigenes Thema, kein Hindernis für die Vorgabe. |
| **Modem** `cp2ap_wake_up` gpa8-4 (EINT 61), `phone_active` gpa8-5 (EINT 62) | DT `O:3121–3123` [B]; Weck-IRQs im cpif-Treiber [V, Quelle fehlt] | kein Modem-Treiber; Modem aus (PS_HOLD = 0, `docs/suspend/2026-11-11-s2-3-naechste-schritte.md:10`) | entfällt, bis es Telefonie gibt |
| **Fingerabdruck** Goodix gpa9-2, EINT 37 | `enable_irq_wake` in `gf_enable_irq` (`A/drivers/input/fingerprint/gf_spi.c:85–95`, Probe `:342`); DT `O` Knoten `goodixfp` [B] | kein Treiber | entfällt |
| **GNSS** Host-Request gpa6-4, EINT 49 | (nicht gefragt) gleicher Treiberstamm [V] | `enable_irq_wake` solange das Gerät offen ist (`K/drivers/misc/bcm47765/bcm_gps_spi.c:320, 433–434`) [B] | keine belegt |
| Weitere nur bei Android | Titan/GSC gpa9-1 (`A/drivers/soc/google/gsa/gsa_gsc.c:393`), Drahtlos-Lader P9412 gpa9-7 (`quellen/gm-bms/p9221_charger.c:7113–7119`) [B]; NFC gpa8-0 (`O:3856–3859`) [V] | keine Treiber | entfällt |

**Soll-Maske bei uns heute** (aus der Tabelle gerechnet, [V] bis zum Gegenlesen): frei EINT 6, 7, 38, 44, 51, 53, 56, 58, 59 → `0x3a80 = 0xffffff3f`, `0x3a84 = 0xf2d7efbf`, `0x3a88` alles maskiert (liest sich als 7). Mit Lader wie Android: `0x3a84 = 0xe2d7efbf`. Dazu passt das Journal vom 2026-11-23: acht „wake enabled“ beim Einschlafen (vier an 174d0000, vier an 174e0000) plus der dauerhafte WLAN-IRQ (`docs/suspend/2026-11-23-touch-spi-stoerung-journal.txt:19–28`).

---

## 2. `earlywkup_sleep` / Früh-Aufwach-Erkennung

**Android** [B]:

- Vor dem Schlaf, nach `cal_pm_enter`: `apdn_cnt_prev = acpm_get_apsocdn_count()`, dazu `mifdn`, `early_wakeup`, `mif_request` nur fürs Protokoll (`exynos-pm.c:221–229`).
- Nach dem Schlaf: `apdn_cnt == apdn_cnt_prev` → `is_early_wakeup = true` (`:244–250`) → `cal_pm_earlywakeup(mode)` statt `cal_pm_exit(mode)` (`:182–188, 264–269`).
- Zähler: `flexpmu_dbg_base + 16·DID_AP_COUNT_SLEEP + 8 + 4`, `DID_AP_COUNT_SLEEP` = 22 (`A/drivers/soc/google/acpm/acpm_flexpmu_dbg.c:60–84, 128–132`).
- `pmucal_system_earlywakeup`: Folge `earlywkup_sleep`, dann `save_sleep` zurückschreiben, dann Hinweis löschen (`pmucal_system.c:163–220`).
- Tabelle `earlywkup_sleep`: `A/drivers/soc/google/cal-if/gs101/flexpmu_cal_system_gs101.h:2125–2141` (11 Einträge: `WAKEUP_INT_EN`/`WAKEUP2_INT_EN` = 0, GRP27/GRP31 löschen, `GRP2_INTR_BID_ENABLE` = 0, **GRP1** löschen, `CLUSTER0_CPU0_INT_EN` Bit 3 = 0, `EARLY_WAKEUP_DPU_CTRL/DEST`, `SYSTEM_CTRL` 0x3A10 Bit 14 = 0, GRP4 löschen). Gegenüber `exit_sleep` (`:2031–2123`) fehlen das Warten auf die PLLs und die DRCG/MEMCLK/TOP_OUT-Schritte.
- Nur Protokoll: `exynos_show_wakeup_reason(true)` gibt GIC-Pending aus bzw. meldet „sleep abort (by tf-a or acpm)“ (`exynos-pm.c:107–130`); „MIF blocked. MIF request Master was 0x…“ (`:255–262`); „Sequence early wakeup“ (`:252–253`). Der Testschalter `test_early_wakeup` ist auskommentiert (`:217–219`).
- Kein anderer Treiber fragt `is_early_wakeup` ab (`grep -rn is_early_wakeup` nur `exynos-pm.c` und `A/include/soc/google/exynos-pm.h:52`).

**Port (r225, `fcc7a7ff9`)** [B]:

- Puffer suchen, nur lesend, jede Adresse geprüft: `gs101-sleep.c:219–292`; Offset `GS101_FLEXPMU_APSOCDN = 16·22 + 8 + 4` (`:229`) = Androids Stelle.
- Vorher lesen `:312`, Entscheidung `:338`, Folge `gs101_slp_early` `:339–341`, sonst `gs101_slp_exit` `:343`; Zurückschreiben `:345`; Hinweis 0 `:346`; Zähler `gs101_deep_frueh` `:234–235`.
- Tabelle `K/drivers/soc/samsung/gs101-sleep-cal.h:1073–1085`: Eintrag für Eintrag gleich Androids `earlywkup_sleep` (verglichen).

**Was fehlt:**

| Punkt | Art | Bemerkung |
|---|---|---|
| Zweig am Gerät nie durchlaufen | **nur testen** | RAM-Abnahme r225: `gs101_deep_frueh` 0 (`logbuch.md:1931`). Seither kein Lauf mit Zähler > 0 dokumentiert. |
| Protokoll (`mifdn`, „MIF blocked“ mit `mif_request`, `early_wakeup`-Zähler, Namen der Weckbits) | Codeänderung, klein, nur Diagnose | Vorbild `exynos-pm.c:236–262` und `acpm_flexpmu_dbg.c:122–148`. Erspart nach einem vorzeitig geweckten Lauf das Raten. GIC-Pending und AoC-Mailbox nicht lesen. |
| Puffer nicht gefunden (`gs101_flexpmu == 0`) | Verhalten festlegen | Dann nehmen wir immer `exit_sleep` (`:338`); Android hat diesen Fall nicht. Bisher immer gefunden (0x26388). Unkritisch, solange die Firmware gleich bleibt. |
| Was die Firmware bei „Sequence early wakeup“ mit `apsocdn` macht | offen [V] | Android nimmt in jedem Fall nur `apsocdn` als Kriterium – wir auch. Kein Handlungsbedarf, nur beim Testen mitschreiben. |

---

## 3. Ein Wecker kommt während des Einschlafens

### 3.1 Kernel (bei beiden derselbe generische Ablauf)

Abbruchstellen in `K/kernel/power/` und `K/drivers/base/power/` [B]; Androids GKI-Kern liegt nicht im Repo, der Ablauf ist dort derselbe [V]:

1. Einfrieren der Prozesse: `pm_wakeup_pending()` (`K/kernel/power/process.c:69`).
2. Geräte-Suspend, je Gerät: `K/drivers/base/power/main.c:1715, 1970`.
3. Ab `suspend_device_irqs()` (`main.c:1667`): ein Interrupt mit Weck-Markierung setzt `pm_abort_suspend` (`K/kernel/irq/pm.c:22`).
4. Nach `syscore_suspend()`: `*wakeup = pm_wakeup_pending()`; ist etwas anhängig, wird `suspend_ops->enter` übersprungen, Fehler −EBUSY, dann `syscore_resume()` (`K/kernel/power/suspend.c:462–474`).
5. PSCI `SYSTEM_SUSPEND` kehrt zurück, ohne dass der SoC aus war (TF-A oder ACPM brechen ab).

In den Fällen 4 und 5 ist bei Android `exynos_pm_syscore_suspend` schon gelaufen (Masken, Hinweis 4, `save_sleep`, `enter_sleep`). `exynos_pm_syscore_resume` erkennt am unveränderten `apsocdn` den Abbruch und nimmt `earlywkup_sleep` (Abschnitt 2). Bei uns ist das seit r225 gleich [B]. In den Fällen 1–3 kommt der Kern gar nicht bis zum syscore-Suspend; `exynos-pm` bzw. `gs101-sleep` tun nichts.

Treiberseitig bei beiden gleich: `aoc_channel_dev` meldet dem USF im `prepare` „SUSPEND_PREPARE“ und im `complete` „WAKEUP_COMPLETE“ (`quellen/gm-aoc/aoc_channel_dev.c:869–901`, bei uns dieselbe Datei unter `K/drivers/soc/google/aoc/`); `complete` läuft auch nach einem Abbruch. bcmdhd lehnt den Schlaf ab, solange eine seiner Wecksperren gehalten wird („dhdpcie_pci_suspend returns -1“, Logbuch 2026-11-23).

### 3.2 Der Unterschied liegt im Userspace

| Schritt | Android | Port |
|---|---|---|
| Vor dem Schlaf | libsuspend/SystemSuspend liest `/sys/power/wakeup_count` (blockiert, bis keine Weckquelle aktiv ist) und **schreibt den Wert zurück**; der Kern merkt sich den Stand, jede neue Weckquelle bricht danach ab [V – Quelle nicht im Repo; Kernseite belegt: `events_check_enabled` wird nur durch das Schreiben gesetzt, `K/drivers/base/power/wakeup.c:1001–1009`, und nur dann wertet `pm_wakeup_pending()` die Zähler aus, `:877–882`] | Hook liest nur: `timeout 4 cat /sys/power/wakeup_count` (`P/oriole-s2idle.sleep:53`). systemd-sleep 262 fasst `wakeup_count` nicht an (in `strings /usr/lib/systemd/systemd-sleep` kommt es nicht vor) [B]. **Folge:** In den Abbruchstellen 1 und 2 wirkt bei uns nichts; eine Weckquelle, die sich zwischen Hook und `suspend_device_irqs()` meldet (Tastendruck, WLAN-Paket, Akku-Meldung), hält den Schlaf nicht auf. Der Tastendruck landet zwar in der Eingabeschlange, das Handy schläft aber trotzdem ein und zeigt ihn erst nach dem nächsten Wecken. |
| Abbruch (−EBUSY) | Schreiben von `mem` scheitert, SystemSuspend versucht es nach kurzer Pause erneut, immer mit `mem` [V] | systemd probiert nach gescheitertem `mem` die nächsten Einträge von `SuspendState=` (Vorgabe `mem standby freeze`) – also **s2idle** [M: `CLAUDE.md` „Stolperfallen“, `docs/suspend/2026-11-11-s2-3-naechste-schritte.md:150`; Logbuch 2026-11-23 22:21–23:30]. `P/90-google-oriole-suspend.conf` setzt nur `MemorySleepMode`, nicht `SuspendState` [B]. **Folge bei deep als Vorgabe:** ein abgebrochener Versuch endet in s2idle mit dem höheren Strom; ein inzwischen abgelaufener RTC-Wecker weckt nicht mehr. Der Tastendruck, der den Abbruch auslöste, geht dabei unter. |
| Nach gescheitertem Versuch | Schleife in SystemSuspend [V] | `oriole-einschlafen` wartet `SCHLAF_NACH_WECKEN` (20 s) und versucht es wieder (`P/einschlafen:150–158`) [B] – passt, sobald systemd nicht mehr auf s2idle ausweicht. |
| Timeout der Wartezeit | keins (blockiert) [V] | 4 s, danach wird trotzdem eingeschlafen (`:53`) |

---

## 4. Welcher Schlafmodus läuft bei Android auf dem Pixel 6?

1. **Kernel-Zeile ohne `mem_sleep_default`** [B]: Stock-`vendor_boot.img` (aus `stock/oriole-cp3a.261005.002.a1/image-oriole-cp3a.261005.002.a1.zip`, Kopf Version 4, Kernel-Zeile ab Offset 28) enthält `fips140.load_sequential=1 exynos_mfc.load_sequential=1 exynos_drm.load_sequential=1 pcie-exynos-core.load_sequential=1 g2d.load_sequential=1 disable_dma32=on dyndbg="func alloc_contig_dump_pages +p" printk.devkmsg=on cma_sysfs.experimental=Y rcupdate.rcu_expedited=1 rcu_nocbs=all rcutree.enable_rcu_lazy swiotlb=noforce cgroup.memory=nokmem rodata=on at24.write_timeout=100 log_buf_len=1024K android_arch_task_struct_size=784 bootconfig`; die Kernel-Zeile in `boot.img` ist leer. Im Bootloader-Dekompilat kommt `mem_sleep` nicht vor (`grep -n mem_sleep quellen/abl-rea/abl-dekomp.c` leer).
2. **Kein Eintrag in der Geräte-Config** [B]: `quellen/devices-gs101/gs101_defconfig` enthält zum Schlaf nur `CONFIG_PIXEL_SUSPEND_DIAG=m` (`:76`).
3. **Ohne Angabe wählt der Kern `deep`**, sobald die Plattform Suspend-to-RAM anbietet [B für unseren Kern, V für GKI]: `mem_sleep_default = PM_SUSPEND_MAX` (`K/kernel/power/suspend.c:51`), bei der Anmeldung der Plattform `mem_sleep_current = PM_SUSPEND_MEM` (`:236–237`). Die Plattform ist PSCI `SYSTEM_SUSPEND` – dieselbe Firmware, mit der unser deep läuft.
4. **Androids gs101-Treiber kennen nur diesen Weg** [B]: `exynos-pm.c` meldet nur syscore-Ops an (`:299–302, 546`), und die laufen im s2idle nicht; Modus fest `suspend_mode_idx = <8>` = SYS_SLEEP (`D/gs101.dtsi:365`). SICD/CPD gehören zum Leerlauf (`exynos-cpupm.c`), nicht zum Systemschlaf (Bestandsaufnahme Abschnitt 0, Punkte 3 und 4).
5. **Userspace** [V]: SystemSuspend schreibt `mem` nach `/sys/power/state`; `mem_sleep` wird nicht umgestellt. In den Vendor-`init`-Dateien, die im Repo liegen (`quellen/aoc-fw-rea/vendor/x/*.rc`), steht nichts zu `/sys/power`.

**Ergebnis:** Android schläft auf dem Pixel 6 mit `mem` → `deep` → SYS_SLEEP. Unsere Vorgabe `mem_sleep_default=s2idle` (`P/kernel-cmdline.conf:6`) und `MemorySleepMode=s2idle` (`P/90-google-oriole-suspend.conf:5`) ist die Abweichung.

---

## 5. Checkliste vor „deep als Vorgabe“

### 5.1 Codeänderung nötig

| # | Was | Stelle bei uns | Vorbild | Gewicht |
|---|---|---|---|---|
| C1 | **Lader-Interrupt als Weckquelle.** `enable_irq_wake()` auf die Leitung gpa8-3 wie Android, dauerhaft ab Probe. Nicht über `wakeup-source` am I²C-Knoten lösen, solange C2 offen ist (würde erst in `noirq` scharf und käme nicht in die PMU-Maske). Vorher im Treiber prüfen, welche Lader-Interrupts demaskiert sind – sonst weckt es öfter als bei Android (dort `MAX77759_CHG_INT_MASK` nach dem Probe gesetzt, `max77759_charger.c:3175`). | `K/drivers/power/supply/max77759_charger.c` bzw. `K/drivers/mfd/max77759.c`; DT `gs101-pixel-common.dtsi:875–884` | `quellen/gm-bms/max77759_charger.c:3163–3175` | mittel (Verhalten wie Android; für das Wecken per Kabel nicht nötig) |
| C2 | **EINT-Masken im syscore-Suspend schreiben** (zusätzlich oder statt `suspend_late`), damit auch Weck-IRQs aus `dev_pm_set_wake_irq` in der PMU-Maske landen. Zugriff auf `eint_wake_mask_values[]` über eine kleine exportierte Funktion – dieselbe braucht der CPD/SICD-Plan (`docs/suspend/2026-11-24-cpd-sicd-leerlauf-plan.md:155`). | `gs101-sleep.c:301` (Kommentar verweist heute auf den Pin-Treiber), `pinctrl-exynos.c:50, 499–522` | `exynos-pm.c:150–167` | klein; heute ohne Wirkung, schließt eine Falle |
| C3 | **Gerätepaket: kein Ausweichen auf s2idle.** `SuspendState=mem` in `90-google-oriole-suspend.conf`; ein abgebrochener Versuch scheitert dann, `oriole-einschlafen` versucht es nach 20 s erneut. Prüfen, dass der `post`-Zweig des Hooks auch nach einem gescheiterten Versuch läuft (WLAN-Schlafmodus zurück, Marken) [V]. | `P/90-google-oriole-suspend.conf`, `P/oriole-s2idle.sleep:55–75` | Androids Wiederholschleife [V] | **hoch** – ohne das landet jeder abgebrochene Versuch im s2idle |
| C4 | **Gerätepaket: `wakeup_count` zurückschreiben** (lesen, dann denselben Wert schreiben; scheitert das Schreiben, Schlafversuch abbrechen). Erst zusammen mit C3 sinnvoll, sonst führt jeder so erkannte Wecker ins s2idle. | `P/oriole-s2idle.sleep:49–53` | libsuspend [V]; Kernseite `wakeup.c:1001–1009` | **hoch** für „Tastendruck beim Einschlafen geht nicht verloren“ |
| C5 | **Vorgabe umstellen:** `MemorySleepMode=deep`; `exynos_pmu.gs101_deep=1` auf der Kernel-Zeile; `mem_sleep_default=s2idle` streichen (Kern wählt dann wie bei Android `deep`) samt des überholten Kommentars „deep hängt (CPU-Hotplug)“. Notschalter eintragen: `exynos_pmu.gs101_deep=0` → deep scheitert sauber mit −EPERM (`gs101-sleep.c:296–299`); mit C3 heißt das dann „kein Schlaf“ statt „s2idle“ – als Notschalter zusätzlich ein Drop-in mit `MemorySleepMode=s2idle` + `SuspendState=freeze` dokumentieren. | `P/kernel-cmdline.conf:5–6`, `P/90-google-oriole-suspend.conf:1–5`, `CLAUDE.md` „Notschalter“ | Abschnitt 4 | der eigentliche Schritt |
| C6 | Hook aufräumen: `gs101_tief`, C2-Merker und `TIEF_IM_SCHLAF` wirken nur im s2idle (`P/oriole-s2idle.sleep:37–43`); im deep unschädlich, Kommentare anpassen. | `P/oriole-s2idle.sleep`, `P/oriole-s2idle.conf` | – | klein |
| C7 | Protokoll des Aufwachens wie Android (Namen der `WAKEUP_STAT`-Bits, `mifdn`/„MIF blocked“ mit `mif_request`, Früh-Aufwach-Zähler der Firmware). | `gs101-sleep.c:316–351` | `exynos-pm.c:37–148, 236–262`; `acpm_flexpmu_dbg.c:122–148` | klein, nur Diagnose |
| C8 | `CPU_INFORM` nach normalem Aufwachen nicht löschen (nur im Früh-Zweig), falls man es genau wie Android will. | `gs101-sleep.c:346` | `pmucal_system.c:93–153` gegen `:209` | sehr klein; Wirkung vermutlich keine [V] |
| C9 | (später, nicht Voraussetzung) USB-Fernwecken REWA im PHY-Treiber; Tippen zum Wecken über AoC (TBN + USF-Gesten). | `K/drivers/phy/samsung/phy-exynos5-usbdrd.c`; `quellen/gm-aoc/aoc_tbn_service_dev.c` | `A/drivers/phy/samsung/phy-exynos-usbdrd.c:1689–1731, 2193–2213` | eigenes Vorhaben |

### 5.2 Nur testen (kein Code)

Alle Läufe über `systemctl suspend` (Hook), nie direktes `rtcwake -m mem`; Akkustand vorher prüfen; Ergebnisse ins `logbuch.md`.

| # | Test | Erwartung / worauf achten |
|---|---|---|
| T1 | **Masken gegenlesen** nach einem deep-Lauf: PMU 0x3a80/84/88 einzeln über die SMC-Regmap (wie am 2026-10-17). | `ffffff3f` / `f2d7efbf` / `7`; nach C1 `e2d7efbf`. Bestätigt auch die EINT-Nummerierung von FAR_ALIVE auf dem aktuellen Kernel. |
| T2 | **Früh-Aufwach-Zweig einmal durchlaufen.** Ohne Versuchsreihe möglich: Weckquelle, die beim Einschlafen schon ansteht (RTC-Wecker auf 1–2 s, so dass er in der `noirq`-Phase feuert). | `gs101_deep_frueh` +1, Logzeile „vorzeitig, SoC war nicht aus“, danach WLAN, Ton, Kamera, GPU in Ordnung und ein folgender echter deep-Lauf mit `sleep_mif +1`. Nur mit dem Nutzer am Handy (neuer Codepfad, Hänger möglich). `pm_test=core` trifft denselben Zweig, hat aber vor r188 einen Reset ausgelöst – nur wenn der RTC-Weg nicht reicht. |
| T3 | **Power-Taste aus deep** (Nutzer; offen seit r216). Auch: Taste **während** des Einschlafens drücken (erste 1–2 s nach Display aus + Frist). | Display geht an. Vor C3/C4: Druck beim Einschlafen kann verloren gehen bzw. im s2idle enden – als Vergleich festhalten. |
| T4 | Lautstärketasten aus deep. | wecken (wie s2idle); Display-Verhalten notieren (Abweichung zu Android, 1.3). |
| T5 | WLAN-Wecken (ntfy) aus deep über Stunden, mit HSI0 aus und L1ss/Runtime-PM (r253+). | Wecken in 1–2 s; kein `dhdpcie_pci_suspend returns -1` mit Ausweichen auf s2idle; kein „kein Link nach 10 Versuchen“. |
| T6 | Bluetooth-Wecken aus deep (gekoppeltes Gerät sendet). | weckt über gpa6-6; bisher nie geprüft. |
| T7 | Kabel stecken/ziehen im deep bei HSI0 aus (echtes Kabel und reines Ladegerät; `scripts/kabel-rpm.sh`). | TCPC weckt, HSI0 kommt, USB bzw. Laden da. Offener Nutzertest aus dem HSI0-Plan. |
| T8 | Akku-Messchip: Wecken je 1 % im Nachtlauf zählen. | wie Android; nur Häufigkeit und Wiedereinschlafen (`oriole-einschlafen`, 20 s) prüfen. |
| T9 | **Nachtlauf ohne Kabel** mit deep als Vorgabe (noch per Drop-in), WLAN an. | kein Reset, kein Hänger; Strom gegen Bezugswert 43–44 mA; Anteil s2idle-Ausweicher = 0 nach C3. |
| T10 | Offene Fehlerbilder vor der Umstellung abräumen bzw. beobachten: Reset `APM_CPU_WDTRESET` vom 23.11. zusammen mit der Touch-SPI-Störung; „WLAN-Chip stromlos + deep“ (ab r254 mit `resumed_phydown`, nur mit Nutzer); r258 (ungetestet) erst abnehmen. | `docs/offene-tests.md:23, 192, 193`; `docs/suspend/2026-11-24-touch-spi-quellenanalyse.md` |
| T11 | Nach C5: Kaltstart nach dem Flashen des Gerätepakets, dann Alltagsweg (Display aus → 60 s → deep) am Akku. | `cat /sys/power/mem_sleep` zeigt `[deep]`, `gs101_deep` = Y, Journal „suspend entry (deep)“. |
| T12 | AoC als Weckquelle: beobachten, ob `WAKEUP_STAT` Bit 7 je gesetzt ist (`gs101_deep_wakeup_stat`). | Erwartung: nie, solange niemand Sensoren abonniert. Wenn doch: Kanal über das Protokoll aus C7 bestimmen, nicht die Mailbox lesen. |

### 5.3 Reihenfolge (Vorschlag)

1. T1 (Gegenlesen) und T10 (r258 abnehmen) – ohne Änderung.
2. C3 + C4 + C6 als Gerätepaket r33, noch mit `MemorySleepMode=s2idle`; deep weiter per Drop-in. T3, T5, T9.
3. C1, C2, C7 (Kernel r259 ff.), T2 mit dem Nutzer, T1 erneut.
4. C5 (Vorgabe), T11, Alltagstest. C8/C9 nach Bedarf.

---

## 6. Offene Punkte dieser Analyse

- Androids Userspace-Ablauf (libsuspend, Wiederholschleife, Lautstärketasten ohne Bildschirm) ist nicht aus dem Repo belegt [V]. Wer es belegen will: AOSP `system/hardware/interfaces/suspend/` und `frameworks/base` – oder ein `dumpsys suspend_control_internal` vom Stock-System, falls noch einmal Android läuft.
- Bluetooth- (nitrous), Touch-, Modem- und NFC-Treiber von Android fehlen unter `quellen/`; die Zeilen dazu stützen sich auf den Gerätebaum.
- Die Zuordnung der IRQ-Nummern im Journal vom 23.11. zu den Leitungen ist gezählt, nicht per `/proc/interrupts` belegt.
- Ob `post`-Hooks von systemd-sleep nach einem gescheiterten Schreiben von `mem` laufen, ist nicht nachgelesen [V] – vor C3 im systemd-Quelltext (262) prüfen.
- Die Soll-Maske `f2d7efbf` ist gerechnet; der letzte Messwert (r66) stammt von vor dem WLAN-Weckpfad.
