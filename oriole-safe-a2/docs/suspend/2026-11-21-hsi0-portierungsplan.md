# HSI0 (USB) wie Android verwalten – Portierungsplan

Stand 2026-11-21, nur aus dem Quelltext erarbeitet (kein Gerätezugriff). Bezug: Bestandsaufnahme
`2026-11-21-android-kernel-bestandsaufnahme.md`, Abschnitte (a), (h), Rang 4.

Kennzeichnung: **[B]** = aus dem Quelltext belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen.

Pfade: `A/` = `quellen/soc/gs/`, `D/` = `quellen/devices-gs101/dts/`, `K/` = `linux-k4/`.

## 0. Kurzfassung

- Android schaltet `pd_hsi0` ausschließlich über Runtime-PM: Verbraucher sind `udc` (dwc3-exynos), `usbdrd_phy0` und `sub_pd_hsi0`. Der TCPC meldet per extcon „Daten an/aus“, `dwc3-exynos-otg` nimmt bzw. gibt die Runtime-PM-Referenz des dwc3-Kerns; ist alles suspendiert, schaltet genpd die Domäne ab. Die Regler und der TZPC-SMC hängen an den Haken von `exynos-pd.c`.
- Der Kurzversuch hing, weil zwei Pflichtschritte fehlten (TZPC-SMC vor dem Aus/nach dem An, Rückschreiben der Liste `hsi0_save`) und weil unmittelbar nach dem Wiedereinschalten `gs101-sleep.c` 35 Register in CMU_HSI0 zurückschreibt und danach dwc3/PHY den Block neu initialisieren. Die Vermutungen „clk-syscore“ und „LDO/S2MPU“ treffen nicht zu (Abschnitt 3).
- Der Port kann fast alles mit vorhandenen Bausteinen: Sicher-/TZPC-Mechanik im PD-Treiber, CMU-Runtime-PM-Muster von `cmu_dpu`, Runtime-PM des Mainline-dwc3-Kerns im Gerätemodus (heute nur per `pm_runtime_forbid` gesperrt). Neu nötig: `hsi0`-Liste im Generator (ein unbedingter Schreibschritt vor dem Aus), Runtime-PM im Glue `dwc3-exynos.c`, Orientierungs-Merker im PHY, vier Regler am PD-Treiber, „Rolle hält wach“ im dwc3-Rollenschalter, Entfernen von `clocks` an `sysreg_hsi0`.
- Reihenfolge so, dass bis einschließlich Schritt 5 die Domäne per Schalter **immer an** bleibt (heutiges Verhalten) und nur die Runtime-PM-Kette geprüft wird; erst Schritt 6 schaltet wirklich ab, erst Schritt 8 die Regler.
- Für alle Abnahmen SSH über **WLAN** als zweiten Zugang benutzen – dann ist USB nicht der einzige Weg.

## 1. Android-Ablauf

### 1.1 Wer schaltet `pd_hsi0`

Gerätebaum [B]:
- `D/gs101-pm-domains.dtsi:78–88`: `pd_hsi0` (`reg 0x17462080`, `need_smc = <0x11010204>`, `cmu_id = <0x11000000>`, `power-down-ok = <PD_OK_USB>`, `skip-idle-ip`).
- Verbraucher: `udc: usb@11110000` (`D/gs101.dtsi:640`), `usbdrd_phy0` (`D/gs101.dtsi:675`), `sub_pd_hsi0` (`D/gs101.dtsi:347–351`, `compatible = "exynos-pd-hsi0"`), dazu `dbgdev-pd-hsi0`.
- Regler an `sub_pd_hsi0` (`D/gs101-common.dtsi:342–350`): `vdd_hsi` = L7M, `vdd085` = L8M (AVDD_PLL_USB, AVDD085_USB20/USBDP), `vdd18` = L9M, `vdd30` = L10M (AVDD33_USB20).

Aufrufkette Einstecken (Gerätemodus) [B]:
1. `tcpci_max77759.c:1067–1138` `enable_data_path_locked()`: wenn `attached` und Daten erlaubt (`pd_data_capable || no_bc_12 || bc12_data_capable || debug_acc_connected`, BC1.2 nicht mehr laufend, oder Rolle Host) → `extcon_set_state_sync(EXTCON_USB bzw. EXTCON_USB_HOST, 1)`. Ein reines Ladegerät (DCP) schaltet die Datenstrecke also **nicht** ein.
2. `dwc3-exynos.c:789–804` `dwc3_exynos_device_notifier` → `dwc3_exynos_device_event` (`:488–508`) setzt `device_on` → `dwc3_exynos_set_role` (`dwc3-exynos-otg.c:124–154`): Rolle bestimmen, INT-PM-QoS ≥ 200 MHz (`usb-pm-qos-int`), `schedule_work`.
3. `dwc3_exynos_set_role_work` (`:61–122`) → `dwc3_otg_start_gadget(dotg, 1)` (`:381–446`): Wakelock „dwc3-otg“ **halten** (`:390`), `need_dr_role = 1`, `pm_runtime_get_sync(dwc->dev)` (`:412`).
4. Runtime-Resume, Eltern zuerst: genpd `genpd_power_on` → `exynos_pd_power_on` (`exynos-pd.c:137–183`):
   - `exynos_pd_power_on_pre` (`:93–105`): `exynos_pd_hsi0_vdd_hsi_manual_control(1)` (L7M an), dann `exynos_pd_hsi0_ldo_manual_control(1)` = L8M, L9M, L10M in dieser Reihenfolge (`exynos-pd_hsi0.c:39–59`). Keine eigenen Wartezeiten; es gilt die Einschaltzeit des Reglertreibers (`S2MPG10_ENABLE_TIME_LDO` = 128 µs, `A/include/linux/mfd/samsung/s2mpg10-register.h:336`). Spannungen setzt Android nie (kein `regulator_set_voltage`); im DT stehen nur Bereiche (`D/gs101-pmic.dtsi:342–380`), die Werte kommen aus dem PMIC (Schienennamen: 0,85 V / 1,8 V / 3,0 V; L7M „VDD_HSI“).
   - `pmucal_local_enable` (`cal-if/pmucal_local.c:17–82`): Folge `hsi0_on` (`HSI0_CONFIGURATION` 0x2080 Bit 0 = 1, warten auf `HSI0_STATUS` 0x2084), dann `exynos_pd_tz_restore(0x11010204)` (SMC `PREPARE_PD_ONOFF`, `EXYNOS_WAKEUP_PD_DOWN`, `exynos-pd_el3.c:28–38`), dann `pmucal_rae_restore_seq(hsi0_save)`.
   - `exynos_pd_power_on_post` (`:107–111`): `exynos_usbdrd_s2mpu_manual_control(1)`.
5. `dwc3_exynos_runtime_resume` (`dwc3-exynos.c:1442–1465`): `need_dr_role` → `current_dr_role = DEVICE`, idle-ip = 0, Takte an.
6. Runtime-Resume des dwc3-Kerns (GKI-`core.c`, nicht in `quellen/`): `dwc3_core_init` mit PHY-Init. PHY: `exynos_usbdrd_utmi_init` (`phy-exynos-usbdrd.c:1585–1641`): Link-SW-Reset, Isolation aufheben (PMU 0x3EB0 per `rmw_priv_reg`, `:636–652`), PHY-Takte, `phy_exynos_usb_v3p1_enable`, `pipe_ovrd`, OTP-Abstimmung.
7. Danach ausdrücklich (`dwc3-exynos-otg.c:437–446`): `dwc3_otg_phy_tune(dwc, 0)` (HS/SS-Abstimmwerte), `dwc3_exynos_core_init` (`dwc3-exynos.c:356–398`: PHY-Setup, `dwc3_core_config`, `GFLADJ`, `GCTL.SOFITPSYNC`), `usb_udc_vbus_handler(gadget, true)`, PRTCAP = Gerät.

Aufrufkette Abziehen [B]: extcon 0 → `dwc3_otg_start_gadget(dotg, 0)` (`dwc3-exynos-otg.c:447–473`): `usb_udc_vbus_handler(false)`, `dwc3_exynos_gadget_disconnect_proc` (setzt u. a. `dwc->connected = false`, `dwc3-exynos.c:400–416`), `pm_runtime_put_sync_suspend(dwc->dev)` (sofort, kein Autosuspend: `dwc3-exynos.c:1306`), Wakelock frei. Kern-Suspend → PHY `power_off` (Isolation, `:1988–2002`) und `exit` (`:1434–1454`, PHY aus, Takte aus); `dwc3_exynos_runtime_suspend` (`dwc3-exynos.c:1414–1440`): Takte aus, idle-ip = 1, `current_dr_role = DWC3_EXYNOS_IGNORE_CORE_OPS` (0xff). Dann genpd → `__exynos_pd_power_off` (`exynos-pd.c:195–251`):
   - `power_down_ok()` prüfen (`:236–240`),
   - `exynos_pd_power_off_pre` (`:113–117`): S2MPU-Haken (0),
   - `pmucal_local_disable` (`pmucal_local.c:93–140`): `pmucal_rae_save_seq(hsi0_save)` → `exynos_pd_tz_save(0x11010204)` → Folge `hsi0_off`: **`PLL_CON0_PLL_USB` (0x11000140) Bit 4 = 0**, `HSI0_CONFIGURATION` Bit 0 = 0, warten auf `HSI0_STATUS` = 0 (`flexpmu_cal_local_gs101.h:669–675`),
   - `exynos_pd_power_off_post` (`:119–131`): L8M, L9M, L10M aus, danach L7M aus.

### 1.2 Rolle von `power-down-ok` / `PD_OK_USB`

[B] `exynos_pd_power_down_ok_usb()` = `!dwc3_otg_is_connect()` (`exynos-pd.c:307–314`). `dwc3_otg_is_connect()` liefert `dotg->otg_connection` (`dwc3-exynos-otg.c:590–606`), und das wird **nur im Host-Zweig** gesetzt (`:267`, gelöscht `:282/320/347`). Im Gerätemodus ist es immer 0. Der Haken greift also nur, wenn genpd die Domäne abschalten will, obwohl ein Host-Gerät angeschlossen ist – das ist der Systemschlaf (genpd schaltet in der noirq-Phase ab, egal wie der Runtime-Zustand ist). Dann meldet der Treiber „aus“, lässt die Domäne aber an (`power_down_skipped`), und überspringt beim Aufwachen auch das Einschalten (`:156–159`).

### 1.3 Systemschlaf

[B]
- **Kein USB / nur Ladegerät:** Domäne ist schon per Runtime-PM aus, Regler aus. `exynos_pm`/`pmucal_system` sichern die HSI0-Register nur bedingt (`HSI0_STATUS` = 1), also gar nicht.
- **Gerätemodus mit Datenverbindung:** Der Wakelock „dwc3-otg“ wird in `dwc3_otg_start_gadget(on)` genommen (`:390`) und erst beim Aus freigegeben (`:472`) → Android schläft in diesem Zustand **nie**.
- **Host-Modus:** Wakelock nur während des Umschaltens (`:258`/`:377`); Schlaf möglich, `power_down_ok` hält HSI0 an; beim Aufwachen wartet `exit_sleep` auf den Lock von PLL_USB (bedingt auf `HSI0_STATUS`).
- `exynos_pd_suspend_late` setzt nur `must_resume` (`exynos-pd.c:356–375`); `dwc3_exynos_suspend` schaltet die Takte nur ab, wenn nicht schon Runtime-suspendiert (`dwc3-exynos.c:1468–1478`).

### 1.4 Liste `hsi0_save` (`flexpmu_cal_local_gs101.h:562–667`)

[B] Zurückgeschrieben wird in Listenreihenfolge: `PLL_LOCKTIME_PLL_USB` (0x0004), `PLL_CON2` (0x148), `PLL_CON4` (0x150), `CLK_CON_DIV_DIV_CLK_HSI0_USB31DRD` (0x1800), `CLK_CON_MUX_*` (0x1000/0x1004/0x1008), die sieben `PLL_CON0_MUX_CLKCMU_HSI0_*_USER` (0x600–0x660), `PLL_CON3_PLL_USB` (0x14c), **CHECK_SKIP** (Bit 31 = 0 → Warten auslassen), **WAIT** auf Bit 29 (Lock), `PLL_CON0_PLL_USB` (0x140), `PLL_CON1` (0x144), 26 `QCH_CON_*`/`DMYQCH_CON_*` (0x3000–0x3078), `HSI0_CMU_HSI0_CONTROLLER_OPTION` (0x800), `SYSREG_HSI0_BUS_COMPONENT_DRCG_EN` (0x11020104), `SYSREG_HSI0_MEMCLK` (0x11020108). Die 26 `DBG_NFO_*` sind reine Lesezugriffe (Debug). Die Bedingungsfelder der `SAVE_RESTORE`-Einträge wertet `pmucal_rae_save_seq/restore_seq` nicht aus (`pmucal_rae.c:232–265, 267–290`). Die PLL wird also beim Einschalten erst parametriert und verriegelt, dann erst der Mux (`PLL_CON0` Bit 4) zurück auf die PLL gestellt.

### 1.5 TZPC / S2MPU

- [B] TZPC: SMC `0x82000410` mit `0x11010204` = DTZPC_HSI0 (0x11010000) + 0x204, vor dem Aus („GET_IN_PD_DOWN“) und nach dem An („WAKEUP_PD_DOWN“), jeweils **zwischen** PMU-Schritt und Registerzugriff.
- [B] S2MPU-Haken: `exynos_usbdrd_s2mpu_manual_control()` kehrt ohne Wirkung zurück, wenn der PHY-Knoten keine Eigenschaft `s2mpus` hat (`phy-exynos-usbdrd.c:2019–2020`, `:2162–2186`). In `D/` gibt es `s2mpus` nirgends (`grep -rn s2mpus quellen/devices-gs101` leer) → auf gs101 kein Kernel-Schritt.
- [V] `s2mpu_hsi0` (`D/gs101-s2mpu.dtsi:184–189`) trägt `power-domain-id = <0x11010204>` – dieselbe Kennung wie der TZPC-SMC; einen Linux-Treiber dafür gibt es in `A/` nicht. Die S2MPU wird demnach von EL2/EL3 beim selben SMC gesichert/zurückgeschrieben. Folge für den Port: der vorhandene TZPC-SMC des PD-Treibers genügt, ohne ihn ist auch die S2MPU verloren.

## 2. Ist-Zustand im Port

### 2.1 Wer greift wann auf HSI0-Register zu

| Zugriff | Stelle [B] | wann | tot bei Domäne aus? |
|---|---|---|---|
| CMU_HSI0 Registrierung | `K/drivers/clk/samsung/clk-gs101.c:4718–4737` (ohne Runtime-PM: `exynos_arm64_register_cmu`), `clk-exynos-arm64.c:86–134` (`CONTROLLER_OPTION`), `clk.c:517–547` (schreibt `SYSREG_HSI0` DRCG 0x104/MEMCLK 0x108) | einmal beim Start | nein (Start: Domäne an) |
| CMU_HSI0 Gates/Mux/Div | Taktrahmen, jedes `clk_prepare_enable`/`disable` von dwc3-Glue, dwc3-Kern, PHY | Laufzeit, Suspend/Resume der Treiber | **ja**, solange cmu_hsi0 kein Runtime-PM hat |
| clk-syscore-Sicherung (CMU + SYSREG) | `clk.c:407–434` | Systemschlaf | **nein – auf gs101 abgeschaltet** (`samsung_clk_syscore_aus()`, `clk.c:398–413, 428–429`) |
| `sysreg_hsi0`-Regmap | nur über cmu_hsi0 (`samsung,sysreg`, `gs101.dtsi:2119`); der Knoten hat `clocks` (`:2125`) → der Syscon hält `gout_hsi0_sysreg_hsi0_pclk` dauernd vorbereitet (`K/drivers/mfd/syscon.c:126–141`) | – | hält mit CMU-Runtime-PM die CMU dauernd aktiv (derselbe Fall wie `sysreg_dpu`, Kommentar `gs101.dtsi:2695–2699`) |
| regmap-debugfs `11020000` | von Hand | – | **ja** – nicht lesen, wenn HSI0 aus |
| dwc3-Glue | `K/drivers/usb/dwc3/dwc3-exynos.c`: nur Takte/Regler (Probe `:60–101`, Suspend `:226–238`, Resume `:240–266`); zusätzliche zweite Freigabe von `susp_clk` (`:78–79`), die im Suspend nicht zurückgenommen wird | Probe, Systemschlaf | über die Takte: ja |
| dwc3-Kern (0x11110000) | `core.c`: Probe, `dwc3_suspend_common` (`:2542–2618`), `dwc3_resume_common` (`:2620–2691`), Rollenarbeit `__dwc3_set_mode` (`:165–288`), Gadget-IRQ | Laufzeit; jeder Rollenwechsel des TCPC | ja, außerhalb von Runtime-suspendiert |
| PHY (0x11100000/0x110f0000/0x110e0000) | `K/drivers/phy/samsung/phy-exynos5-usbdrd.c`: `exynos5_usbdrd_gs101_phy_init` (`:1722–1745`), `_exit` (`:1747–1766`), **`exynos5_usbdrd_orien_sw_set` (`:1841–1883`) – schreibt bei jedem Typ-C-Orientierungsereignis, auch beim Abziehen** | Kern-Init/Exit; Typ-C-Ereignisse | Init/Exit nur aus dem Kern heraus; **Orientierungsschalter: ja** |
| PHY-Isolation | PMU 0x3EB0/0x3EB4 (`:583–595`, `exynos-regs-pmu.h:1003–1004`) | Init/Exit | nein (PMU-Alive) |
| `gs101-sleep.c` deep | `gs101_slp_sichern`/`_zurueckschreiben` (`:172–200`): 35 Einträge CMU_HSI0, alle `COND_SAVE` auf `HSI0_STATUS` Bit 0 (`gs101-sleep-cal.h:109–115, 658–683, 914, 946`); `exit_sleep` wartet bedingt auf `PLL_CON3_PLL_USB` Bit 29 (`:1021–1022`) | syscore, nur deep | nein, **wenn** die Domäne zu diesem Zeitpunkt wirklich aus ist (Bedingung wird beim Sichern und beim Zurückschreiben frisch gelesen) |
| `gs101_lpm_init` | `gs101-sleep.c:387–424` | einmal, `late_initcall` | Einträge sind bedingt; `gs101-lpm-cal.h` enthält keine HSI0-Adresse |
| tcpci (max77759) | I²C `hsi2c_12` (PERIC), `tcpci_maxim_core.c` | – | nein, kein HSI0-Register |
| pinctrl | `pinctrl_hsi1` 0x11840000, `pinctrl_hsi2` 0x14440000 | – | nein, gehören nicht zu HSI0 |
| Regler | L7M–L10M `regulator-always-on` (`gs101-pixel-common.dtsi:313–345`), PHY/Glue hängen an `reg_placeholder` (`:1214–1244`) | – | – |

### 2.2 Runtime-PM der Mainline-Treiber

[B]
- **dwc3-Kern:** vollständig vorhanden. Probe: `pm_runtime_use_autosuspend`, 5 s (`core.c:47, 2377–2381`), dann **`pm_runtime_forbid`** (`:2383`) – deshalb ruht der Kern nie, außer man schreibt `auto` nach `power/control`. Im Gerätemodus erlaubt `dwc3_runtime_checks` den Suspend nur bei `!dwc->connected` (`:2693–2707`); Suspend = `dwc3_gadget_suspend` + `dwc3_core_exit` (PHY power_off/exit, Takte, `:994–1001`), Resume = `dwc3_core_init_for_resume` + `dwc3_gadget_resume`. `dwc3_pm_prepare` lässt einen schon ruhenden Kern über den Systemschlaf ruhen (`:2842–2857`). Die Rollenarbeit weckt den Kern (`pm_runtime_get_sync`, `:179`) und gibt ihn mit Autosuspend zurück (`:286`).
- **Glue `dwc3-exynos.c`:** kein Runtime-PM, nur Systemschlaf-Ops (`:268–269`).
- **PHY:** kein Runtime-PM. Der PHY-Kern nimmt aber von selbst Referenzen (`phy_init`/`phy_exit` kurz, `phy_power_on` bis `phy_power_off` dauerhaft; `K/drivers/phy/phy-core.c:232/252, 315/370`), sobald beim Anlegen `pm_runtime_enabled(dev)` gilt (`:1046–1047`).
- **genpd:** Ein angehängtes Gerät **ohne** eingeschaltetes Runtime-PM zählt als „nicht suspendiert“ und hält die Domäne zur Laufzeit an. Im Systemschlaf schaltet genpd die Domäne trotzdem in der noirq-Phase ab (`K/drivers/pmdomain/core.c:1404–1455, 1560–1582`); der lokale Patch 0086 lässt nur vorher schon ausgeschaltete Domänen beim Aufwachen aus.

### 2.3 Kabel ab/an heute

[B] `tcpm_reset_port`/Detach → `tcpm_mux_set(TYPEC_STATE_SAFE, USB_ROLE_NONE, TYPEC_ORIENTATION_NONE)` (`tcpm.c:1215–1235, 5080, 5173`):
1. `typec_set_orientation` → `exynos5_usbdrd_orien_sw_set(NONE)`: nimmt `UTMI_FORCE_VBUSVALID/BVALID` zurück → der Controller sieht VBUS weg → Disconnect-Ereignis → `dwc->connected = false`.
2. `usb_role_switch_set_role(NONE)` → `dwc3_usb_role_switch_set` (`drd.c:450–474`): `NONE` wird wegen `role-switch-default-mode = "peripheral"` zu „Gerät“ → `dwc3_set_mode` → Rollenarbeit ohne Wechsel.
Der Kern bleibt im Gerätemodus aktiv, PHY und Takte laufen weiter. Einstecken: Orientierung setzen (VBUS-Erzwingung), Rolle „Gerät“ (ohne Wechsel), der Host zählt auf. Jeder Systemschlaf baut Kern und PHY schon heute vollständig ab und auf (`core.c:2562–2570, 2626–2634`) – die USB-Verbindung reißt also heute bei jedem Schlaf.

Nebenbefund [B]: `exynos850_usbdrd_utmi_init` setzt die VBUS-Erzwingung nur, wenn es **keinen** Orientierungsschalter gibt (`phy-exynos5-usbdrd.c:1563–1571`). Nach einem PHY-Neuaufbau hängt der Zustand allein daran, dass die Register den Abbau überleben. Mit einer abgeschalteten Domäne gilt das nicht mehr → muss in Schritt 4 behoben werden.

## 3. Warum der Kurzversuch (`3ad065f17`, zurückgenommen `d54b86417`) hängen blieb

Ablauf des Versuchs [B]: `gs101_slp_suspend` (syscore) sichert mit `HSI0_STATUS` = 1 die 35 bedingten CMU_HSI0-Register → `CPU_PM_ENTER`: `PLL_CON0_PLL_USB` Bit 4 = 0, `HSI0_CONFIGURATION` = 0 → Schlaf → `CPU_PM_EXIT`: `HSI0_CONFIGURATION` = 1, warten, Bit 4 zurück → `gs101_slp_resume`.

| Vermutung aus dem Auftrag | Befund |
|---|---|
| clk-syscore-Sicherung von cmu_hsi0/SYSREG_HSI0 greift auf den toten Block zu | **trifft nicht zu** [B]: auf gs101 kehren `samsung_clk_suspend/resume` sofort zurück (`clk.c:398–413, 424–429`). |
| Zugriff von `gs101-sleep` | **trifft zu** [B]: Weil `CPU_PM_EXIT` die Domäne wieder eingeschaltet hat, ist die Bedingung `HSI0_STATUS` = 1 in `gs101_slp_zurueckschreiben` erfüllt → 35 Schreibzugriffe auf CMU_HSI0 sind die **ersten** Zugriffe nach dem Wiedereinschalten, im syscore-Kontext (eine CPU, Interrupts aus, keine Konsole). Dazu das bedingte Warten auf den PLL_USB-Lock (läuft nach 5 ms ab, kein Endloswarten: `gs101-sleep.c:147–157`). |
| fehlender TZPC-Schritt | **trifft zu** [B]: Der Versuch rief den SMC weder vor dem Aus noch nach dem An. Android ruft ihn zwingend zwischen `hsi0_on` und dem Rückschreiben (`pmucal_local.c:42–63`); der eigene PD-Treiber tut es für alle anderen Domänen (`exynos-pm-domains.c:353–423`), und der Mainline-Kommentar sagt, dass ohne TZ-Wiederherstellung nach einem Aus/An kein Registerzugriff aus Linux mehr möglich ist (`:515–518`). [V] Damit enden die Zugriffe aus der Zeile darüber im Busfehler = stiller Absturz im syscore-Resume. Das ist die wahrscheinlichste unmittelbare Ursache; ohne Protokoll nicht beweisbar. |
| fehlende `hsi0_save`-Rückschreibung | **trifft zu** [B]: PLL_USB (LOCKTIME, CON1–CON4), Teiler/Mux 0x1000–0x1008/0x1800, `SYSREG_HSI0` DRCG/MEMCLK stehen nach dem An auf Reset-Werten (`gs101-sleep` sichert sie nicht); der Versuch stellte nur Bit 4 von `PLL_CON0` zurück und schaltete damit auf eine nicht parametrierte, nicht verriegelte PLL. [V] Selbst mit TZPC wäre USB danach ohne Referenztakt. |
| dwc3-/PHY-Resume | [B] Nach dem syscore-Resume initialisieren dwc3-Glue (Takte), dwc3-Kern (`dwc3_core_init_for_resume`) und PHY den Block neu – an sich für Spannungsverlust ausgelegt, im Versuch aber auf einem Block ohne TZPC, ohne S2MPU-Zustand und ohne Takte. Kein PHY-Exit fehlte: der Mainline-Kern hatte den PHY vor dem Schlaf schon abgebaut. |
| fehlende LDO-Schritte | **trifft nicht zu** [B]: L7M–L10M sind `regulator-always-on` und blieben an. |
| fehlender S2MPU-Schritt | kein Kernel-Schritt auf gs101 [B]; [V] steckt im selben SMC, siehe 1.5. |

Zusatz [B]: Android macht diesen Ablauf im Schlaf nie – ohne USB ist HSI0 schon lange vorher per Runtime-PM aus (mit SMC und Sicherung), mit Gadget wird nicht geschlafen, mit Host bleibt HSI0 an. „Nur über den Schlaf“ ist kein Android-Zustand.

## 4. Umsetzungsplan

Grundsatz: Schalter `exynos_pm_domains.hsi0_immer_an` (Schritt 1) hält die Domäne bis einschließlich Schritt 5 an. Jeder Schritt = ein Kernel-Commit, RAM-Boot, Abnahme, erst dann der nächste. Abnahmen über WLAN-SSH, USB-SSH als Prüfgegenstand.

### Schritt 0 – Bestandsaufnahme am Gerät, ohne Kernel-Änderung

Lesen (Kabel gesteckt, zusätzlich WLAN-SSH offen):
- `pm_genpd_summary`; `regulator_summary` für `vdd_hsi`, `vdd085_usb`, `vdd18_usb`, `vdd33_usb` (Spannungen notieren – das sind die Werte, die Android nie setzt); `clk_summary | grep -i -e hsi0 -e usb`.
- Gerätenamen: `ls /sys/bus/platform/devices | grep -e usb -e phy -e 11000000`; je `power/runtime_status`, `power/control`.
- `cat /sys/class/usb_role/*/role`.

Vorab-Test der Mainline-Kette (belegt den Kern von Schritt 5, ohne neuen Code): als Skript mit Selbstrettung über eine Timer-Unit, Ausgabe in eine Datei:
`echo auto > <dwc3-Kern>/power/control` → Kabel ab → nach 8 s `runtime_status` (erwartet `suspended`), `dmesg` → Kabel an → USB-Netz muss von selbst zurückkommen (Rollenarbeit weckt) → am Ende immer `echo on > …/power/control`. Bleibt der Kern nach dem Abziehen `active`, ist `dwc->connected` hängen geblieben (kein Disconnect-Ereignis) → Variante 5b einplanen.
Rückfall: `power/control = on` (Skript-Ende, WLAN-SSH oder Neustart).

### Schritt 1 – (a) `pd_hsi0` im DT, `hsi0`-Liste, Schalter „immer an“

`scripts/gen-gs101-pd-cal.py`:
- `DOMAENEN` um `"hsi0"` ergänzen.
- Vor dem Aus auch unbedingtes `PMUCAL_WRITE` zulassen (heute Abbruch „unbekannter Schritt vor dem Aus“): Prüfung auf `e[0] in ("PMUCAL_COND_WRITE", "PMUCAL_WRITE")`; für `PMUCAL_WRITE` verlangen `base != PMU` und `cbase == coff == 0`, ausgeben als `{ GS101_CAL_WRITE, 0x11000140, 0x00000010, 0x00000000, 0, 0, 0 }, /* PLL_CON0_PLL_USB */`.
- Erwartete Ausgabe: `gs101_cal_hsi0_save[]` mit 46 `SAVE_RESTORE` + `CHECK_SKIP` + `WAIT` in Androids Reihenfolge, `gs101_cal_hsi0_pre_off[]` mit dem einen Eintrag, Tabellenzeile `{ 0x2080, … } /* hsi0 */`. Kopfdatei neu erzeugen, Diff der übrigen Domänen muss leer sein.

`K/drivers/pmdomain/samsung/exynos-pm-domains.c`:
- `exynos_pd_cal_pre_off()` (`:250–266`): Bedingung nur bei `GS101_CAL_COND_WRITE` lesen – heute liest Zeile 260 `cond_pa` immer, bei `cond_pa = 0` wäre das `readl(NULL)`:
  ```c
  if (op->type == GS101_CAL_COND_WRITE) {
  	u32 cond = readl(exynos_pd_cal_va(pd, op->cond_pa));

  	if ((cond & op->cond_mask) != op->cond_value)
  		continue;
  }
  writel((readl(va) & ~op->mask) | (op->value & op->mask), va);
  ```
- Schalter (Notschalter g):
  ```c
  /* gs101: HSI0 (USB) nie abschalten – Verhalten vor der HSI0-Portierung */
  static bool hsi0_immer_an = true;	/* Vorgabe ab Schritt 6: false */
  module_param(hsi0_immer_an, bool, 0444);
  ```
  in `exynos_pd_probe()` vor `pm_genpd_init()` (`:642`): `if (hsi0_immer_an && !strcmp(pd->pd.name, "hsi0")) pd->pd.flags |= GENPD_FLAG_ALWAYS_ON;` (falls `!on`: vorher `exynos_pd_power_on()` rufen, sonst lehnt genpd „always on, aber aus“ ab). Kernel-Zeile: `exynos_pm_domains.hsi0_immer_an=1`.

`K/arch/arm64/boot/dts/exynos/google/gs101.dtsi`:
```dts
/* neben cmu_hsi0 */
dtzpc_hsi0: dtzpc@11010000 {
	compatible = "google,gs101-dtzpc";
	reg = <0x11010000 0x10000>;
};

/* im PMU-Knoten bei den übrigen Domänen */
/*
 * Lokal (S.2.3): HSI0 (USB) wie Android: an, solange der Typ-C-Port eine
 * Datenrolle hat; Verbraucher cmu_hsi0, PHY, dwc3-Glue (Runtime-PM).
 */
pd_hsi0: power-domain@2080 {
	compatible = "google,gs101-pd";
	reg = <0x2080 0x80>;
	#power-domain-cells = <0>;
	label = "hsi0";
	samsung,dtzpc = <&dtzpc_hsi0>;
};
```
Noch **keine** Verbraucher. Abnahme: USB-SSH wie vorher; `pm_genpd_summary` zeigt `hsi0 on`; `/sys/kernel/debug/exynos-pd/hsi0` vorhanden (noch ohne Werte); `dmesg` ohne `SMC for power domain hsi0`. Neu in diesem Schritt ist nur der Probe-SMC aus `exynos_pd_get_access_controller()` (`:496–526`, „GET_IN_PD_DOWN“ bei eingeschalteter Domäne – bei DPU/DISP mit laufendem Display seit 5d bewährt [V für HSI0]). Liefert er `-ENOENT`, setzt der Treiber von selbst `ALWAYS_ON` – dann ist HSI0 auf diesem Weg nicht schaltbar und der Plan endet hier.
Rückfall: Knoten `status = "disabled"`.

### Schritt 2 – (e) Regler am PD-Treiber, zunächst nur als Stimme

`exynos-pm-domains.c`: vier optionale Versorgungen für die Domäne mit `configuration_reg == 0x2080` (nur gs101):
```c
static const char * const gs101_hsi0_supplies[] = { "vdd-hsi", "vdd085", "vdd18", "vdd30" };
struct regulator *hsi0_reg[4];	/* in struct exynos_pm_domain */
```
- Probe: `devm_regulator_get_optional()` je Name (`-ENODEV` = keiner); ist die Domäne an, alle vier in dieser Reihenfolge `regulator_enable()` („vote on“, wie `exynos_pd_hsi0_probe`, `exynos-pd_hsi0.c:207–212`).
- `exynos_pd_power_on()` (`:425`): vor `exynos_pd_power(domain, true)` Reihenfolge `vdd-hsi`, `vdd085`, `vdd18`, `vdd30`; im Fehlerfall rückwärts aus.
- `exynos_pd_power_off()` (`:441`): nach erfolgreichem `exynos_pd_power(domain, false)` erst `vdd085`, `vdd18`, `vdd30`, dann `vdd-hsi` (Android `exynos-pd.c:127–130`).

`gs101-pixel-common.dtsi`:
```dts
&pd_hsi0 {
	vdd-hsi-supply = <&ldo7m_reg>;	/* Marken an ldo7m…ldo10m neu vergeben */
	vdd085-supply = <&ldo8m_reg>;
	vdd18-supply = <&ldo9m_reg>;
	vdd30-supply = <&ldo10m_reg>;
};
```
`regulator-always-on` bleibt in diesem Schritt stehen. Abnahme: `regulator_summary` zeigt je Schiene einen Verbraucher mit `use_count` 1, sonst alles unverändert.

### Schritt 3 – (b) `cmu_hsi0` mit Runtime-PM in der Domäne

- `clk-gs101.c:4730`: Bedingung erweitern
  ```c
  if (of_device_is_compatible(dev->of_node, "google,gs101-cmu-dpu") ||
      of_device_is_compatible(dev->of_node, "google,gs101-cmu-hsi0"))
  	return exynos_arm64_register_cmu_pm(pdev, true);
  ```
  Die Systemschlaf-Ops (`gs101_cmu_suspend_noirq/_resume_noirq`, `:4746–4754`) greifen über `dev->pm_domain` von selbst.
- `gs101.dtsi`: `cmu_hsi0` bekommt `power-domains = <&pd_hsi0>;`. Bei `sysreg_hsi0` (`:2122–2126`) die Zeile `clocks` **entfernen** (Kommentar wie bei `sysreg_dpu`) – sonst hält der Syscon den Takt vorbereitet, die CMU bleibt aktiv und die Domäne ginge nie aus. Das Gate läuft automatisch (HWACG, `auto_clock_gate`).

Wirkung, solange „immer an“: `cmu_hsi0` ruht nur, wenn kein HSI0-Takt vorbereitet ist (kurz nach dem Probe, sonst nie – der Glue hält Takte). Im Systemschlaf sichert/schreibt der CMU-Treiber `hsi0_clk_regs` (`:2323`) – ohne Spannungsverlust, also dieselben Werte.
Abnahme: Start mit und ohne Kabel, USB-SSH; `clk_summary` für HSI0 wie in Schritt 0; je ein s2idle- und ein deep-Durchlauf mit gestecktem Kabel (über `systemctl suspend`, nicht `rtcwake -m`), USB kommt zurück.
Risiko [V]: Die Mainline-Liste schreibt `PLL_CON0` (Mux) vor `PLL_CON3` (Freigabe) und ohne Lock-Warten. Solange der PD-Treiber vorher Androids Reihenfolge herstellt (ab Schritt 6), sind es Schreibzugriffe mit gleichen Werten. Zeigt sich nach einem Zyklus ein gestörter USB-Takt: die sechs PLL_USB-Register aus dem Runtime-Sichern der CMU herausnehmen (sie stehen in `hsi0_save`).
Rückfall: `power-domains` an `cmu_hsi0` entfernen.

### Schritt 4 – PHY: Orientierung merken, nur bei laufendem PHY schreiben, Domänen-Verbraucher

`K/drivers/phy/samsung/phy-exynos5-usbdrd.c`:
- Neues Feld `bool utmi_an;` in `struct exynos5_usbdrd_phy` (unter `phy_mutex`): in `exynos5_usbdrd_gs101_phy_init()` nach erfolgreichem `exynos850_usbdrd_phy_init()` für die UTMI-Instanz setzen, in `exynos5_usbdrd_gs101_phy_exit()` vor `exynos850_usbdrd_phy_exit()` löschen.
- `exynos5_usbdrd_orien_sw_set()` (`:1841`): zuerst unter `phy_mutex` `phy_drd->orientation = orientation;` ist `!utmi_an`, ohne Takt- und Registerzugriff zurück (`return 0`). Sonst wie bisher.
- `exynos850_usbdrd_utmi_init()` (`:1563–1571`): VBUS-Erzwingung aus dem Merker herstellen:
  ```c
  if (!phy_drd->sw || phy_drd->orientation != TYPEC_ORIENTATION_NONE) {
  	/* wie bisher: UTMI_FORCE_BVALID | UTMI_FORCE_VBUSVALID, HSP_VBUSVLDEXT | HSP_VBUSVLDEXTSEL */
  } else {
  	/* wie orien_sw_set(NONE): FORCE_* löschen, HSP_VBUSVLDEXTSEL setzen, HSP_VBUSVLDEXT löschen */
  }
  ```
- Probe (`:2920`): vor der Schleife mit `devm_phy_create()` `devm_pm_runtime_enable(dev);` – dann hält der PHY-Kern die Domäne von `phy_power_on` bis `phy_power_off`. Eigene Runtime-PM-Callbacks braucht der PHY nicht.
- DT: `usbdrd31_phy` bekommt `power-domains = <&pd_hsi0>;`.

Abnahme (Domäne weiter „immer an“): Kabel ab/an, Stecker gedreht, je USB-SSH; ein Systemschlaf mit Kabel; `dmesg` ohne PHY-Lock-Fehler.
Rückfall: `power-domains` am PHY entfernen (der Rest ist verhaltensgleich).

### Schritt 5 – (c)+(d) Glue mit Runtime-PM, Kern freigeben, „Rolle hält wach“

`K/drivers/usb/dwc3/dwc3-exynos.c`:
- Die doppelte Freigabe von `susp_clk` (`:78–79`) entfällt bzw. wird im Runtime-Suspend mit zurückgenommen – sonst bleibt immer ein HSI0-Takt vorbereitet und `cmu_hsi0` ruht nie.
- Callbacks nach Androids Muster (`A/drivers/usb/dwc3/dwc3-exynos.c:1414–1465`): `dwc3_exynos_runtime_suspend` = alle Takte `clk_disable_unprepare`, `dwc3_exynos_runtime_resume` = alle `clk_prepare_enable`. Die Platzhalter-Regler bleiben, wie sie sind.
- Probe: nach den Takten, **vor** `of_platform_populate()`: `pm_runtime_set_active(dev); pm_runtime_enable(dev);` (Kind aktiv ⇒ Eltern aktiv). `remove`: `pm_runtime_disable`.
- Systemschlaf: `DEFINE_SIMPLE_DEV_PM_OPS` ersetzen durch `SYSTEM_SLEEP_PM_OPS(pm_runtime_force_suspend, pm_runtime_force_resume)` + `RUNTIME_PM_OPS(...)` – verhindert das doppelte Abschalten der Takte, wenn der Glue schon ruht (Android: `if (pm_runtime_suspended(dev)) return 0;`, `:1472`).
- Schalter `static bool gs101_rpm; module_param(gs101_rpm, bool, 0444);` (Vorgabe zunächst 0): nur wenn gesetzt, nach dem Populate den Kern freigeben – `pm_runtime_allow(&kern_pdev->dev)` (Android `:1298`). Ist der Kern beim Populate noch nicht gebunden (verzögertes Probe), bleibt es beim alten Verhalten; zum Test geht dasselbe von Hand über `power/control = auto`.
- DT: `usbdrd31` bekommt `power-domains = <&pd_hsi0>;`.

`K/drivers/usb/dwc3/drd.c`, `dwc3_usb_role_switch_set()` (`:450–474`), lokal für gs101 (`of_machine_is_compatible("google,gs101")`): solange der Typ-C-Port eine Datenrolle meldet, eine Runtime-PM-Referenz auf den Kern halten – das ist Androids `pm_runtime_get_sync` in `dwc3_otg_start_gadget/host`:
```c
if (dwc->rolle_haelt_wach) {			/* neues Feld, in dwc3_setup_role_switch gesetzt */
	if (role != USB_ROLE_NONE && !dwc->rolle_gehalten) {
		pm_runtime_get_sync(dwc->dev);
		dwc->rolle_gehalten = true;
	} else if (role == USB_ROLE_NONE && dwc->rolle_gehalten) {
		dwc->rolle_gehalten = false;
		pm_runtime_put_autosuspend(dwc->dev);
	}
}
```
(Aufrufe sind durch `sw->lock` serialisiert, `K/drivers/usb/roles/class.c:85`.) Ohne diese Referenz würde der Kern 5 s nach dem Einstecken wieder ruhen, wenn der Rechner bis dahin nicht aufgezählt hat (schlafender PC, Hub) – und USB-SSH käme erst nach erneutem Stecken. Mit ihr gilt: **Kabel an (Rolle Gerät/Host) → wach; Kabel ab (Rolle none) → nach 5 s Autosuspend aus.**
Bewusste Abweichungen von Android (ins Ledger): (1) 5 s Nachlauf statt sofort (Mainline-Autosuspend; `put_sync_suspend` scheitert, solange das Disconnect-Ereignis noch nicht verarbeitet ist), (2) auch ein reines Ladegerät hält HSI0 an, weil dem Port die BC1.2-Erkennung (`bc_max77759.c`) fehlt – Android schaltet die Datenstrecke dort nicht ein.

Variante 5b (nur falls Schritt 0 zeigt, dass `dwc->connected` nach dem Abziehen stehen bleibt): bei `USB_ROLE_NONE` zusätzlich `usb_udc_vbus_handler(dwc->gadget, false)`, bei Rolle Gerät `…true` – Androids Weg (`dwc3-exynos-otg.c:440, 451`), in Mainline vorhanden (`K/drivers/usb/gadget/udc/core.c:1184`).

Abnahme (Domäne weiter „immer an“, `dwc3_exynos.gs101_rpm=1`): Kabel ab → nach ~6 s Kern, Glue, PHY und `11000000.clock-controller` `suspended`, `pm_genpd_summary` zeigt HSI0 weiter `on`; Kabel an → alles `active`, USB-SSH ohne Zutun; zehnmal wiederholen; Kabel an schlafendem/abgeschaltetem Rechner, später Rechner an → SSH kommt. Damit ist die ganze Kette (Kern-Abbau, PHY-Exit mit Isolation, Takte aus, CMU sichern/zurück) geprüft, ohne dass je Spannung fehlt.
Rückfall: `dwc3_exynos.gs101_rpm=0` oder `echo on > <Kern>/power/control`.

### Schritt 6 – Domäne wirklich schalten (Regler bleiben an)

Nur die Vorgabe `hsi0_immer_an = false`. Ab jetzt läuft bei „Kabel ab“ Androids Folge: `hsi0_save` sichern → TZPC-SMC → `PLL_CON0_PLL_USB` Bit 4 = 0 → `HSI0_CONFIGURATION` = 0 → warten; bei „Kabel an“: `HSI0_CONFIGURATION` = 1 → warten → TZPC-SMC → Rückschreiben mit PLL-Lock-Warten → CMU-Resume → Glue-Takte → Kern-/PHY-Init.

Abnahme über WLAN-SSH: Kabel ab → `pm_genpd_summary`: `hsi0 off-0`; `/sys/kernel/debug/exynos-pd/hsi0` zeigt gesicherte Werte; `dmesg` ohne `Power domain hsi0 … failed: -110` und ohne `Zurückschreiben: Warten auf 0x1100014c`. Kabel an → `on`, „1× zurückgeschrieben“, USB-SSH. Zehn Zyklen, dabei Stecker auch gedreht. Strom ohne Kabel gegen Schritt 5 messen (Display aus, s2idle bzw. wach im Leerlauf).
Verboten bei HSI0 aus: `/dev/mem` auf 0x1100_0000–0x1111_ffff, regmap-debugfs von `11020000` – als Stolperfalle in `CLAUDE.md` eintragen.
Rückfall: `exynos_pm_domains.hsi0_immer_an=1` in `kernel-cmdline.conf`. Scheitert ein An/Aus mit `-110`: Domäne nicht mehr anfassen, Neustart (bekannte Regel der übrigen Domänen).

### Schritt 7 – (f) Systemschlaf

| Fall | Verhalten nach diesem Plan | Android |
|---|---|---|
| Kabel gezogen, s2idle | HSI0 ist vorher aus und bleibt beim Aufwachen aus (Patch 0086, `core.c:1571–1579`); der dwc3-Kern bleibt ruhend (`dwc3_pm_prepare`), Glue per `force_suspend` ohne Wirkung | gleich |
| Kabel gezogen, deep | wie oben; `gs101_slp_sichern` überspringt die 35 HSI0-Einträge, `exit_sleep` wartet nicht auf PLL_USB (Bedingung `HSI0_STATUS`) | gleich – das ist der Zustand, für den die Tabellen gebaut sind |
| Kabel gesteckt | Kern-Suspend baut Kern und PHY ab (wie heute), Glue-Takte aus, CMU gesichert; genpd will in der noirq-Phase abschalten. **Stufe 1 (Vorgabe): HSI0 bleibt über den Schlaf an** – wie heute, kein neuer Ablauf | Gerätemodus: kein Schlaf (Wakelock); Host: HSI0 bleibt an (`power_down_ok`) |

Umsetzung Stufe 1, Androids `power_down_ok`/`power_down_skipped` nachgebaut:
- `dwc3-exynos.c`: `.prepare`-Callback merkt `exynos->vor_schlaf_aktiv = !pm_runtime_suspended(dev);`, `.complete` löscht es; exportiert `bool dwc3_exynos_gs101_verbunden(void)` (Gegenstück zu `dwc3_otg_is_connect()`).
- `exynos-pm-domains.c`, nur Domäne 0x2080: in `exynos_pd_power_off()` – liefert die Funktion wahr, `pd->aus_uebersprungen = true; return 0;` (kein Sichern, kein SMC, keine Regler); in `exynos_pd_power_on()` – ist `aus_uebersprungen` gesetzt, löschen und `return 0`.
Zur Laufzeit ist der Glue beim Abschalten immer ruhend, der Haken greift also nur im Systemschlaf.

Warum nicht gleich „aus über den Schlaf“: (1) Android tut das nie; (2) die Folge „Domäne im `resume_noirq` einschalten“ endete auf gs101 nach echtem s2idle schon einmal im Busfehler (Kommentar zu Patch 0086); (3) die Regler würden in der noirq-Phase geschaltet (ACPM arbeitet zwar im Polling, `K/drivers/firmware/samsung/exynos-acpm.c:451`, ist dort aber ungeprüft).
Stufe 2 (Entscheidung Nutzer, eigener Schritt): entweder wie Android eine Weckquelle halten, solange ein Rechner das Gadget aufgezählt hat (dann schläft das Handy am PC nicht mehr – betrifft die Kabel-Messläufe), oder HSI0 auch mit Kabel über den Schlaf abschalten (Stromgewinn am Ladegerät, bewusste Abweichung).

Abnahme: je s2idle und deep, mit und ohne Kabel, über `scripts/aufwach-loop.sh` bzw. den Einschlafdienst; Wecken per Einstecken (TCPC-Interrupt ist Weckquelle, `tcpci_maxim_core.c:561–575`); `gs101_deep_fehler` bleibt 0; nach dem Aufwachen ohne Kabel `hsi0 off-0`, mit Kabel USB-SSH.

### Schritt 8 – (e) Regler wirklich schalten

Erst wenn Schritt 6/7 stabil laufen. Zwei Teilschritte, je ein RAM-Boot:
1. `regulator-always-on` bei `ldo8m`, `ldo9m`, `ldo10m` entfernen (dafür `regulator-boot-on`).
2. dasselbe bei `ldo7m`; den TODO-Kommentar (`gs101-pixel-common.dtsi:319–323`, „Linux hangs during USB access“) durch den Verweis auf `pd_hsi0` ersetzen – genau diese Verknüpfung fehlte.
Zu prüfen im Reglertreiber (`K/drivers/regulator/s2mps11.c`): „an“ muss für L7M–L10M den Modus „immer an“ schreiben (Android `regulator-initial-mode = <SEC_OPMODE_ON>`, `D/gs101-pmic.dtsi:346/356/366/376`), nicht „folgt PWREN“.
Abnahme: ohne Kabel `regulator_summary` → vier Schienen `use_count 0`, aus; Kabel an → an, USB-SSH; Strom gegen Schritt 6. Rückfall: `regulator-always-on` zurück.

### Schritt 9 – Abschluss

`hsi0_immer_an`-Vorgabe und `gs101_rpm`-Vorgabe endgültig setzen, Notschalter in `CLAUDE.md`, Abweichungen ins Ledger, Kandidat C1 der Bestandsaufnahme (AoC-Absturz nach MIF-Aus) mit HSI0 aus erneut prüfen. Offen danach: BC1.2 (Ladegerät ohne Daten), INT-PM-QoS ≥ 200 MHz bei aktiver Rolle (`usb-pm-qos-int`), idle-ip.

### Notschalter (g)

| Schalter | Wirkung |
|---|---|
| `exynos_pm_domains.hsi0_immer_an=1` (Kernel-Zeile) | Domäne `ALWAYS_ON`, Regler bleiben an – Verhalten wie vor der Portierung, auch im Schlaf |
| `dwc3_exynos.gs101_rpm=0` bzw. `echo on > <dwc3-Kern>/power/control` (zur Laufzeit, sofort) | dwc3 ruht nie → HSI0 zur Laufzeit immer an |
| DT: `power-domains` an `usbdrd31`/`usbdrd31_phy`/`cmu_hsi0` entfernen, `pd_hsi0` `status = "disabled"` | Stand vor Schritt 1 (Neubau) |

## 5. Risiken und Abnahme je Schritt

| Schritt | Risiko | Erkennen (lesen) | Rückfall |
|---|---|---|---|
| 1 | Probe-SMC für HSI0 bei laufendem USB [V] | USB-SSH nach dem Start, `dmesg` | Knoten `disabled` |
| 2 | keiner (nur Zähler) | `regulator_summary` | Eigenschaften entfernen |
| 3 | CMU-Rückschreiben in Mainline-Reihenfolge (PLL) [V]; `sysreg_hsi0` ohne Takt | `clk_summary`, USB nach s2idle/deep | `power-domains` an `cmu_hsi0` weg |
| 4 | VBUS-Erzwingung falsch nach PHY-Neuaufbau | Kabel ab/an/gedreht, Aufzählung | PHY-Commit zurück |
| 5 | Kern wacht beim Einstecken nicht auf; `connected` bleibt hängen; verzögertes Probe des Kerns | `runtime_status` aller vier Geräte, USB-SSH kommt von selbst | `gs101_rpm=0`, `power/control=on` über WLAN |
| 6 | An/Aus scheitert (`-110`), Busfehler nach dem An, PLL_USB ohne Lock | `dmesg`, `pm_genpd_summary`, `exynos-pd/hsi0` | `hsi0_immer_an=1`; RAM-Boot → geflashter Kernel unberührt |
| 7 | Haken greift nicht → HSI0 im noirq aus/an | `exynos-pd/hsi0`-Zähler „zurückgeschrieben“ darf sich über einen Schlaf mit Kabel nicht erhöhen | `hsi0_immer_an=1` |
| 8 | L7M aus bei Zugriff → Hänger (laut DT-Kommentar) | `regulator_summary`, USB-SSH | `regulator-always-on` zurück |

Jeder Schritt wird zuerst im RAM gebootet; der geflashte Kernel (r224) bleibt der Rückweg. Hänger nur mit dichtem Ping-Wächter melden (2 s, ≥ 120 s Stille), Versuche ins `logbuch.md`.

## 6. Offene Punkte / Vermutungen

- [V] Art des Fehlers im Kurzversuch (Busfehler durch fehlenden TZPC-SMC) – belegt ist nur, welche Schritte fehlten und welche Zugriffe als erste folgten.
- [V] S2MPU_HSI0 wird vom TZPC-SMC mitbehandelt (gleiche Kennung 0x11010204).
- [V] Der Probe-SMC und das spätere An/Aus sind für HSI0 in der Firmware implementiert (bei Android ja; der Port prüft es über `-ENOENT`).
- Am Gerät zu lesen: tatsächliche Spannungen L7M–L10M; ob `HSI0_STATUS` beim Kernel-Start 1 ist; ob nach dem Abziehen ein Disconnect-Ereignis kommt (Schritt 0).
- Nicht untersucht: warum das Abhängen von `exynos-dwc3` (Unbind) hängt; USB-Host-Betrieb (Rolle Host) mit der neuen Kette – die Referenz aus Schritt 5 hält den Kern auch dort wach, der `power_down_ok`-Nachbau aus Schritt 7 deckt den Schlaf ab.

## 7. Umsetzung und Abweichungen (Ledger, Stand 2026-11-23, Kernel r246)

Alle Schritte 1–8 sind umgesetzt und geflasht (Verlauf `logbuch.md` 2026-11-21 bis 2026-11-23). Was vom Plan oder von Android abweicht:

| Punkt | Android | Port (r246) | Grund |
|---|---|---|---|
| USB-PHY: Link-Reset | erster Schritt jeder UTMI-Init (`phy_exynos_usb_v3p1_link_sw_reset`) | übernommen (Patch 0125) | fehlte in Mainline; ohne ihn verriegelte die PLL der USB3-PMA beim ersten Init nicht, sobald CMU_HSI0 an der Domäne hing. Im Plan nicht vorgesehen. |
| PLL_USB | nie per Software geschaltet; `hsi0_off` stellt nur den Mux auf den Oszillator, `hsi0_save` stellt sie nach dem An mit Lock-Warten her | `fout_usb_pll` ohne enable/disable/set_rate (0132); exynos-pd schreibt `PLL_CON3` immer eingeschaltet zurück (0131); PLL-Register nicht im Runtime-Sichern der CMU | Mit automatischer Taktsteuerung hält die CMU die unbenutzte PLL selbst an, das Lock-Bit fällt, und Mainlines `clk_enable` wartete vergeblich. Der Plan hatte nur die Reihenfolge des Rückschreibens als Risiko gesehen. |
| Nachlauf beim Abziehen | sofort (`pm_runtime_put_sync_suspend`) | ~5 s (Mainline-Autosuspend des dwc3-Kerns) | `put_sync_suspend` scheitert, solange das Disconnect-Ereignis noch nicht verarbeitet ist. Bewusst. |
| Reines Ladegerät | Datenstrecke bleibt aus (BC1.2-Erkennung in `bc_max77759.c`), HSI0 aus | Rolle „Gerät“ hält den Kern wach, HSI0 bleibt an | dem Port fehlt die BC1.2-Erkennung. Offen (eigene Aufgabe). |
| Gerätemodus mit Datenverbindung im Systemschlaf | Android schläft nicht (Wakelock „dwc3-otg“) | Handy schläft, HSI0 bleibt über den Schlaf an (`power_down_ok`-Nachbau im Domänentreiber über `pm_suspend_target_state`) | Schlafen am Rechner ist für die Messläufe nötig. Stufe 2 (HSI0 mit Kabel im Schlaf aus bzw. Weckquelle halten) ist eine offene Entscheidung des Nutzers. |
| Kriterium „Aus überspringen“ | `!dwc3_otg_is_connect()` (nur Host-Zweig) | jeder Aus-Aufruf während eines Systemschlafs | einfacher und ohne Abhängigkeit zwischen den Treibern; zur Laufzeit ruft genpd das Aus ohnehin nur, wenn alle Verbraucher ruhen. |
| Regler-Gerät | `sub_pd_hsi0` (`exynos-pd-hsi0`) mit `power-domains = <&pd_hsi0>` | `google,gs101-pd-hsi0-supplies` ohne `power-domains`; Anmeldung unter einer Sperre gegen An/Aus | ohne genpd-Anbindung keine zusätzliche Abhängigkeit; die Stimmen hängen am Zustand der Domäne beim Anmelden. |
| Glue/Kern-Freigabe | `pm_runtime_allow` im Glue | Glue zuerst gesperrt (`forbid`), Freigabe von Glue und Kern gemeinsam, wenn der Kern beim Anlegen gebunden ist; Schalter `dwc3_exynos.gs101_rpm` | r239 (Glue frei, Kern gesperrt) hatte nach dem Flashen einmal kein USB im Kaltstart; nicht nachstellbar, mit „beide frei“ 19 von 19 Kaltstarts in Ordnung. |
| INT-PM-QoS ≥ 200 MHz bei aktiver Rolle (`usb-pm-qos-int`), idle-ip | vorhanden | nicht umgesetzt | offen, kein Fehlerbild bekannt. |
| S2MPU-Haken | wirkungslos auf gs101 | entfällt | wie im Plan (1.5). |

Gemessen (r245, am Kabel, Lader aus, je 10 min): deep 70 → 53 mA, s2idle 177 → 135 mA mit abgeschalteter Domäne.

Offen: echter Kabeltest durch den Nutzer, Ladegerät ohne Daten, Nachtlauf ohne Kabel, BC1.2, Kandidat C1 der Bestandsaufnahme (AoC-Absturz nach MIF-Aus) mit HSI0 aus erneut prüfen – deep mit HSI0 aus und laufendem AoC lief in den Tests ohne Absturz.
