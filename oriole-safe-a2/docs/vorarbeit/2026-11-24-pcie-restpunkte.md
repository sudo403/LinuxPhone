# PCIe-Kanal 1 (WLAN BCM4389): Restpunkte gegen Android – Vergleich und Portierungsplan

Stand 2026-11-24, **nur aus dem Quelltext erarbeitet** (kein Gerätezugriff, nichts gebaut, kein Code geändert).
Bezug: `docs/wlan/2026-11-24-pcie-l1ss-portierungsplan.md`, Ledger `docs/wlan/2026-10-14-c2-ledger.md`,
Logbuch 2026-11-14/-20/-21/-24 (Hänger „Chip stromlos + deep“).

Kennzeichnung: **[B]** = im Quelltext belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen.

Pfade: `A/` = `quellen/soc/gs/drivers/pci/controller/dwc-whi/`, `D/` = `quellen/devices-gs101/dts/`,
`KP/` = `linux-k4/drivers/pci/controller/dwc/`, `K/` = `linux-k4/`, `W/` = `bcmdhd/` (Zweig `oriole`).
`rc.c` = `A/pcie-exynos-rc.c`, `cal.c` = `A/pcie-exynos-gs101-rc-cal.c`, `drv.c` = `KP/pcie-gs101-drv.c`,
`exy.c` = `KP/pcie-gs101-exynos.c`.

## 0. Kurzfassung (nach Nutzen/Risiko)

1. **Hänger „rmmod bcmdhd4389 + deep“: sehr wahrscheinlich kein PCIe-Fehler, sondern ein Fehler in Googles bcmdhd
   beim Abmelden seines CPU-Hotplug-Rückrufs.** `dhd_unregister_cpuhp_callback()` löscht den *ersten* dynamischen
   Hotplug-Zustand des Kernels (`CPUHP_AP_ONLINE_DYN`) statt des eigenen; der eigene Eintrag „dhd“ bleibt mit Zeigern
   in das entladene Modul stehen [B]. Der nächste CPU-Hotplug-Vorgang ruft in freigegebenen Speicher – und „deep“ sowie
   `pm_test=core/processors` schalten die Nebenkerne ab, s2idle nicht [B]. Das passt zu allen Beobachtungen (hängt nur
   nach `rmmod`, schon bei `pm_test=core`, USB weg, kein Reset) [V]. Android entlädt das Modul nie. Abhilfe: zwei Zeilen
   in `W/dhd_linux_lb.c` (Abschnitt 4). **Bis dahin gilt: nach jedem `rmmod bcmdhd4389` – auch nach „rmmod; modprobe“ –
   vor deep/CPU-Hotplug neu starten.**
2. **Link-Abbruch-Rettung:** Der RC-Teil meldet Link-Abbruch/CPL-Timeout an bcmdhd wie Android; es fehlen Androids
   Zustandswechsel `STATE_LINK_DOWN_TRY` (sperrt sofort alle Zugriffe auf das Endgerät), die Sperrmerker gegen
   Doppelmeldung, die einfrierbare Arbeitswarteschlange und vor allem **die Gegenstelle im Userspace**: bcmdhd schickt
   nur „HANG“ nach oben, das Android-Framework startet daraufhin WLAN neu – unter pmOS reagiert niemand (Abschnitt 3).
3. **IRQ-Leitung bei Link aus:** Android sperrt die (geteilte) SPI 509 mit `disable_irq()`, solange der Link aus ist.
   Bei uns bleibt sie offen; der AER-Dienst des Root-Ports wertet ein „nicht erreichbar“ (0xffffffff) als Fehlerstatus
   und meldet `IRQ_HANDLED` – stünde die Leitung je im Zustand „aus“ an, wäre das eine Endlosschleife (Abschnitt 5.1).
4. **PHY-Werte:** Alle drei CAL-Abläufe (`phy_config`, `phy_all_pwrdn`, `phy_all_pwrdn_clear`) und der I/A-Ablauf
   stimmen Wert für Wert mit Android überein (maschinell verglichen). Es fehlt nur `save_pma_regs`/`restore_pma_regs`
   (2048 PHY-Register nach dem ersten guten Link sichern, nach jedem gescheiterten Versuch zurückschreiben); dazu
   kleine Abweichungen im Wiederholungszweig (Abschnitt 2).
5. **Link-Geschwindigkeit:** Android und wir handeln Gen2 (5 GT/s) aus, mit gleichem Ziel (`LNKCTL2.TLS = 2`), gleicher
   Wiederholungsregel und EQ aus. Einziger Unterschied: Android meldet in `LNKCAP` als Höchstgeschwindigkeit fest 8 GT/s
   (Feld = 3), wir 2. Eine Gen-Umschaltung im Betrieb nutzt bei Android niemand (nur Test-sysfs) (Abschnitt 1).
6. **Takte:** Android führt für Kanal 1 **keinen einzigen Takt** über das Clock-Framework (`pcie-clk-num = <0>`,
   `phy-clk-num = <0>`), und in unserem Kernel sind die Gates von CMU_HSI2 im Automatikbetrieb ohnehin wirkungslos.
   Das von beiden Treibern geschaltete Bit 28 in `0x14400800` ist der **globale Automatik-Schalter der ganzen
   CMU_HSI2**, nicht nur „OSCCLK“. Android setzt/löscht es an anderen Stellen als wir (Abschnitt 5.3).

## 1. LNKCAP / Link-Geschwindigkeit

### 1.1 Android [B]

- DT: Grundknoten `max-link-speed = <LINK_SPEED_GEN3>` (`D/gs101-pcie.dtsi:92`), für Slider/Oriole überschrieben mit
  `max-link-speed = <LINK_SPEED_GEN2>`, `num-lanes = <1>`, `ep-device-type = <EP_BCM_WIFI>`
  (`D/gs101-common.dtsi:366–377`). `ip-ver = <0x984500>` (`D/gs101-pcie.dtsi:77`).
- `exynos_pcie_setup_rc()` (`rc.c:2720–2790`), nach `dw_pcie_setup_rc()` bei jedem Link-Aufbau (`rc.c:3216–3217`):
  - `LNKCAP` (0x70+0x0C): Felder L1-Exit-Latenz und SLS löschen, dann `L1EL = 7` (64 µs) und
    **`SLS = PCI_EXP_LNKCTL2_TLS_8_0GB = 3`** – fest, unabhängig vom DT (`rc.c:2742–2748`).
  - `0xB40 = 0x1A` (AUX-Takt 26 MHz), `0xB44 = 0xEA` (immer), `PM_CTRL = 0` (`rc.c:2751–2757`).
  - `LNKCTL2.TLS = max_link_speed` = 2 (`rc.c:2760–2763`).
  - `DEVCTL2` Bits 3:0 (Completion-Timeout-Bereich) = 0 = Vorgabe 28–44 ms (`rc.c:2785–2789`,
    `rc.h:137–138`).
- EQ aus: DBI `0x890 = 0x12000` vor PERST# (`rc.c:3176`).
- Ablauf nach LTSSM-Freigabe (`rc.c:3229–3358`): bis 4800 × 10 µs auf L0; dann 2,8–3 ms warten, `LNKSTA`-Geschwindigkeit
  lesen; ist sie kleiner als `max_link_speed` (gilt wegen `ip_ver >= 0x982000`), PERST# setzen, LTSSM aus, neu – bis
  zu 10 Versuche, danach wird die kleinere Geschwindigkeit hingenommen. Danach **noch einmal bis 48 ms auf
  L0…L1_IDLE warten** (`rc.c:3332–3342`), Statusbits quittieren, Freigaben setzen, ATU schreiben.
- Gen-Umschaltung im Betrieb: `exynos_pcie_rc_change_link_speed()` (`rc.c:4378–4462`: EP `LNKCTL2.TLS = 3`,
  RC `LNKCTL2.TLS = Ziel`, `0x80C` Bit 17 löschen und setzen, bis 10000 × 80–100 µs warten). **Kein Aufrufer** im
  ganzen Baum außer der Deklaration (`rc.h:390`); bcmdhd ruft sie nicht. `link_speed`-sysfs setzt nur die Variable
  für den nächsten Aufbau (`rc.c:716–735`).
- `exynos_pcie_rc_set_outbound_atu()` (`rc.c:1451–1506`): dritte ATU-Region für den Modem-Bootloader („Only for
  BTL“), Aufrufer nur das Test-sysfs Fall 16 (`rc.c:522`). Für WLAN ohne Bedeutung.

### 1.2 Bei uns [B]

- DT `max-link-speed = <2>`, `num-lanes = <1>` (`K/arch/arm64/boot/dts/exynos/google/gs101.dtsi:2242–2243`).
- `gs101_pcie_rc_setup()` (`drv.c:297–332`): `LNKCAP.SLS = pci->max_link_speed` = **2**, `L1EL = 7`,
  `LNKCTL2.TLS = 2`, `0xB40 = 0x1A`, `PM_CTRL = 0`; `0xB44` nur mit L1ss; `DEVCTL2` wird nicht geschrieben.
  Der DW-Kern von 7.3 schreibt vorher dasselbe (`KP/pcie-designware.c:843–877`).
- Wiederholungsregel wie Android (`gs101_pcie_next_step`, `KP/pcie-gs101-seq.c:81–91`); das zweite Warten auf
  L0…L1_IDLE fehlt (`drv.c:364–386`).

### 1.3 Ergebnis

| Punkt | Android | bei uns | Bewertung |
|---|---|---|---|
| Ausgehandelt | Gen2, x1 | Gen2, x1 | gleich [B] (Zielwert), am Gerät belegt (Ledger: „Gen2 nach 1 Versuch“) |
| `LNKCTL2.TLS` | 2 | 2 | gleich |
| `LNKCAP.SLS` | 3 (8 GT/s) | 2 | **abweichend** |
| EQ (`0x890`) | 0x12000 | 0x12000 | gleich |
| `DEVCTL2[3:0]` | ausdrücklich 0 | nicht geschrieben (Rücksetzwert) | praktisch gleich [V] |
| zweites Warten auf L0 nach Speed-Prüfung | ja, ≤ 48 ms | nein | kleine Abweichung |
| Gen-Umschaltung im Betrieb | vorhanden, ungenutzt | fehlt | nichts zu portieren |

**`LNKCAP.SLS = 3` übernehmen?** Auf dem Draht ändert es nichts: Die Zielgeschwindigkeit begrenzt, was der Port im
Training anbietet [V, PCIe-Spezifikation]. Unter dem PCI-Kern von 7.3 hat der Wert aber eine Nebenwirkung, die es unter
Androids Kernel so nicht gibt: `pcie_get_supported_speeds()` kappt die Geschwindigkeitsliste auf `LNKCAP.SLS`
(`K/drivers/pci/pci.c:6101`), und `pci_bridge_wait_for_secondary_bus()` nimmt bei „schneller als 5 GT/s“ den Zweig
mit `pcie_wait_for_link_delay()` statt des 100-ms-Zweigs (`K/drivers/pci/pci.c:4836 ff.`). Empfehlung: **bewusste
Abweichung, im Ledger festhalten** („SLS = Zielgeschwindigkeit, weil der PCI-Kern von 7.3 daraus das Verhalten beim
Aufwachen ableitet“). Wer es doch angleichen will: eine Zeile in `gs101_pcie_rc_setup()`
(`v |= … | PCI_EXP_LNKCAP_SLS_8_0GB`), Abnahme: `lspci -vv` zeigt „LnkCap: Speed 8GT/s“, „LnkSta: Speed 5GT/s“,
`aufwach-loop.sh 3` und ein deep-Lauf ohne Mehrzeit beim Aufwachen.

**Plan 1 (klein, geringes Risiko):**
- 1a. `DEVCTL2[3:0] = 0` in `gs101_pcie_rc_setup()` wie `rc.c:2785–2789` (macht den Rücksetzwert ausdrücklich).
- 1b. Nach bestandener Speed-Prüfung in `gs101_pcie_start_link()` wie `rc.c:3332–3342` bis 48 ms auf
  LTSSM 0x11…0x14 warten (Ergebnis nicht auswerten, wie Android).
- Abnahme: Link-Aufbau unverändert (debugfs `status`: Gen2, 1 Versuch), Laufzeit eines Aufbaus nicht messbar länger.

## 2. PHY/PMA: Init-Sequenz und Sichern/Zurückschreiben

### 2.1 Vergleich der PHY-Werte [B]

Maschinell verglichen (Reihenfolge, Offset, Wert; `num_lanes = 1`, Zweige für 2 Lanes entfernt):

| Android-Funktion (`cal.c`) | Zugriffe | unser Ablauf (`KP/pcie-gs101-cal.c`) | Ergebnis |
|---|---|---|---|
| `exynos_pcie_rc_phy_all_pwrdn` (:37–66) | 17 Schreibzugriffe + 1 RMW (`0x400` Bit 7 löschen) | `gs101_pcie_phy_pwrdn` (:15–35) | identisch |
| `exynos_pcie_rc_phy_all_pwrdn_clear` (:69–95) | `0xD8 = 0x28`, 1 ms, 17 × 0 | `gs101_pcie_phy_pwrdn_clear` (:37–58) | identisch |
| `exynos_pcie_rc_pcie_phy_config` (:106–322) | 126 Schreibzugriffe/Wartezeiten + 3 RMW (PCS `0x008` Bit 7; PCS `0x008` Bits 5:4 = 01; PHY `0x5D0` Bit 4 an/Bit 3 aus) | `gs101_pcie_phy_config` (:60–191) | identisch |
| `exynos_pcie_rc_use_ia` (`rc.c:2530–2655`) | 38 Schreibzugriffe | `gs101_pcie_ia` (:193–233) | identisch (Basen als feste Werte, im Probe gegen das DT geprüft) |

`exynos_pcie_rc_phy_check_rx_elecidle` ist für gs101 leer (`cal.c:29–34`), OTP-Konfiguration ebenfalls (`cal.c:97–102`).
In den Werten gibt es **keine Abweichung**.

### 2.2 Abweichungen im Drumherum

| # | Android [B] | bei uns [B] | Bewertung |
|---|---|---|---|
| P1 | `save_pma_regs()` (`rc.c:346–365`): beim **ersten** erfolgreichen L0 seit dem Laden alle `NUM_PMA_REGS = 2048` Register der PHY (Offsets 0…0x1FFC, `rc.c:93`) lesen und merken (`pma_regs_valid` bleibt danach gesetzt); Aufruf `rc.c:3287` | fehlt | **fehlt** |
| P2 | `restore_pma_regs()` (`rc.c:367–391`): nach **jedem** gescheiterten L0-Versuch (auch dem letzten) alle 2048 Register lesen, Abweichungen als `diff i=… curr_val=… save_val=…` melden, gesicherten Wert schreiben; Aufruf `rc.c:3251`, vor PERST#/LTSSM-aus und vor dem neuen `phy_config`. Nicht im Zweig „L0, aber zu langsam“ | fehlt | **fehlt** |
| P3 | Wiederholung: PERST# setzen, LTSSM aus, PHY-Takte „aus“ (bei gs101 leer, s. 5.3), dann ab `phy_config` neu (`rc.c:3253–3264`); **kein** `phy_all_pwrdn_clear`, **kein** Löschen der IRQ-Freigaben | `drv.c:399–406`: zusätzlich `core_pre` (LTSSM, IRQ-Freigaben 0) und `phy_pwrdn_clear` (über `gs101_pcie_core_up`, `drv.c:239–246`), alle Takte aus/an | harmlos, aber nicht Androids Folge: `phy_pwrdn_clear` schreibt `0x408 = 0` und wartet 1 ms, `phy_config` setzt `0x408 = 0x20` wieder |
| P4 | Nach dem Soft-Power-Reset: `PHY 0xE18` Bit 7 prüfen, bei 0 nur melden („OC Fail after soft power reset“, mit `0x760/0xE0C/0x3F0/0xFC0`; `rc.c:3151–3160`); vor jedem Versuch `0x5FC` melden (`rc.c:3115`) | fehlt | nur Diagnose |
| P5 | Lock-Prüfungen PLL `0x3F0` Bit 3, CDR `0xE0C` Bit 2, OC `0xDE8 = 0xF`, je 10000 × 1 µs, nur gemeldet (`rc.c:908–940`, `3122–3136`) | gleich (`drv.c:258–266`) | gleich |
| P6 | Soft-Power-Reset 1 ms, Non-Sticky-Reset 10 µs/1 ms, `DEVICE_TYPE = 4`, Reihenfolge der ELBI-Schreibzugriffe (`rc.c:3142–3213`) | gleich (`drv.c:268–293`) | gleich |

### 2.3 Plan 2: `save_pma_regs`/`restore_pma_regs` portieren

- **Wohin:** `drv.c`. Feld `u32 *pma_regs; bool pma_regs_valid;` in `struct gs101_pcie` (`KP/pcie-gs101.h`),
  `devm_kcalloc(dev, 2048, sizeof(u32))` im Probe (Android `rc.c:5251`).
  - Sichern: in `gs101_pcie_start_link()` unmittelbar nach erreichtem L0, vor dem 2,8-ms-Warten (Android `rc.c:3287`,
    also auch dann, wenn die Geschwindigkeit danach nicht reicht).
  - Zurückschreiben: im Zweig „kein L0“ vor `gpiod_set_value_cansleep(p->perst, 1)` (`drv.c:399`) und vor dem
    Aufgeben (`GS101_PCIE_NEXT_GIVE_UP`), nur wenn `pma_regs_valid`; sonst wie Android melden und überspringen.
    Abweichungen als `dev_err` begrenzt melden (Android meldet jede; bei uns Zähler + die ersten paar Zeilen).
  - Im selben Schritt P3 angleichen: im Wiederholungszweig nicht `gs101_pcie_core_up()` als Ganzes, sondern ab
    `phy_config` (ohne `core_pre` und ohne `phy_pwrdn_clear`). Dazu `core_up` in „Vorbereitung“ (PERST#, `core_pre`,
    `phy_pwrdn_clear`) und „PHY + Controller“ teilen.
- **Risiko: mittel.** Das Lesen aller 2048 Register der PHY ist bei Android belegt, bei uns aber noch nie gelaufen;
  ob jedes Offset im Bereich 0…0x1FFC ohne Busfehler lesbar ist, zeigt erst das Gerät (Android liest sie bei
  laufendem Link in L0 – genau dort auch bei uns). Der Rückschreib-Zweig läuft nur im Fehlerfall und ist ohne
  Fehlerinjektion nicht abzunehmen. Empfehlung: Sichern sofort scharf, das Ergebnis über debugfs lesbar machen
  (`pcie-gs101/pma`, nur bei Zustand „an“); Rückschreiben per KUnit auf Speicher prüfen (wie `pcie-gs101-seq-test.c`).
- **Abnahme:** RAM-Start mit Rettungsmarke; Link kommt hoch, WLAN verbindet; debugfs zeigt 2048 gesicherte Werte, die
  Werte an den Offsets aus `phy_config` stimmen mit der Tabelle überein; 50 Link-Zyklen über Runtime-PM ohne
  Fehlerzeile; KUnit für „kein L0 → Rückschreiben vor PERST#“.

## 3. Link-Abbruch-Rettung (Link-Down, CPL-Timeout)

### 3.1 Android, RC-Seite [B]

- IRQ-Handler `exynos_pcie_rc_irq_handler()` (`rc.c:2853–2942`): liest und quittiert IRQ0/1/2, gibt immer
  `IRQ_HANDLED` zurück.
  - `IRQ1` Bit 10 (Link-Down): Zähler; steht schon `cpl_timeout_recovery` oder `sudden_linkdown`, nur melden; sonst
    `sudden_linkdown = 1`, **`state = STATE_LINK_DOWN_TRY`**, `dislink_work` einreihen (`rc.c:2874–2894`).
  - `IRQ2` Bit 24 (CPL-Timeout): Zähler; steht schon eine Rettung, nur melden; sonst `cpl_timeout_recovery = 1`,
    `state = STATE_LINK_DOWN_TRY`, `cpl_timeout_work` einreihen (`rc.c:2896–2921`).
- Wirkung von `STATE_LINK_DOWN_TRY`: Konfigzugriffe auf Bus 1 werden sofort ohne Hardwarezugriff beantwortet
  (`rc.c:1555`, `1569`: nur bei `STATE_LINK_UP`), `exynos_pcie_rc_link_up()` meldet 0 (`rc.c:1633`),
  `exynos_pcie_rc_l1ss_ctrl` und `exynos_pcie_l1_exit` fassen nichts mehr an.
- Arbeit (`rc.c:2472–2528`), auf der **einfrierbaren** Warteschlange `pcie_wq` (`create_freezable_workqueue`,
  `rc.c:5383`): bei `STATE_LINK_DOWN` nichts; sonst unter `conf_lock` Verlaufspuffer, Link-Down-Status und
  Registerabzug ausgeben, dann `exynos_pcie_notify_callback()` (`rc.c:2211–2231`): Abonnent mit passender Maske →
  Rückruf; **ohne Abonnent `poweroff` + `poweron` aus eigener Kraft**.
- Aufräumen: `exynos_pcie_rc_poweroff()` läuft auch aus `STATE_LINK_DOWN_TRY` (`rc.c:3588–3589`);
  `send_pme_turn_off` kehrt bei totem Link sofort zurück (`rc.c:3052–3056`). `poweron` löscht nach erfolgreichem
  Aufbau `sudden_linkdown` und `cpl_timeout_recovery` (`rc.c:3443–3444`).
- `exynos_pcie_rc_chk_link_status()` (`rc.c:4304–4353`), `…_force_linkdown_work()`, `…_set_ready_cto_recovery()`,
  `…_set_sudden_linkdown_state()`, `…_set_cpl_timeout_state()`: in bcmdhd kein Aufruf; unter `quellen/soc/gs` und
  `quellen/bcmdhd4389*` stehen nur die Definitionen (gedacht für den Modem-Treiber [V]).

### 3.2 bcmdhd [B]

- Anmeldung: `dhd_plat_pcie_register_event()` (`W/dhd_custom_google.c:730–752`) mit
  `events = EXYNOS_PCIE_EVENT_LINKDOWN`; `EXYNOS_PCIE_EVENT_CPL_TIMEOUT` nur mit `PCIE_CPL_TIMEOUT_RECOVERY`, und das
  setzt Googles Kbuild **nur für GS201** (`W/Kbuild:966–968`). Für gs101 behandelt bcmdhd CPL-Timeouts also nicht über
  den RC, sondern über sein eigenes CTO-Verfahren (`dhdpcie_cto_recovery_handler`, `W/dhd_pcie.c:1279–1340`).
- Rückruf `dhdpcie_linkdown_cb()` (`W/dhd_pcie_linux.c:2083–2117`): `bus->is_linkdown = 1`,
  `hang_reason = HANG_REASON_PCIE_LINK_DOWN_RC_DETECT`, `dhd_os_send_hang_message()`.
- `dhd_os_send_hang_message()` (`W/dhd_linux.c:17494–17576`) setzt mit `WLAN_ACCEL_BOOT` (`W/Kbuild:225`)
  `wl_accel_force_reg_on` (der nächste Start schaltet WL_REG_ON wirklich aus und an) und reiht `dhd_hang_process`
  ein (`:17401 ff.`): `wl_iw_send_priv_event(dev, "HANG")` und `wl_cfg80211_hang()` →
  `wl_cfgvendor_simple_hang_event()` = nl80211-Vendor-Ereignis `OUI_BRCM (0x001018)`, `BRCM_VENDOR_EVENT_HANGED = 33`
  (`W/wl_cfg80211.c:19268–19330`, `W/wl_cfgvendor.h:32`, `:724`). `IFACE_HANG_FORCE_DEV_CLOSE` ist nicht gesetzt –
  **der Treiber räumt nicht selbst auf.**
- Die eigentliche Rettung macht unter Android das Framework: Es empfängt das Vendor-Ereignis und startet WLAN neu
  (Schnittstelle herunter und hoch → `dhd_stop`/`dhd_open`, Link aus/an, wegen `wl_accel_force_reg_on` mit
  WL_REG_ON-Zyklus) [V – Framework-Quellen liegen nicht unter `quellen/`].
- Zweiter Erkennungsweg ohne RC: liest bcmdhd im Interrupt `0xffffffff` aus dem Mailbox-Register, setzt es
  `is_linkdown`; die HANG-Meldung dort steht aber hinter `CUSTOMER_HW4_DEBUG` (`W/dhd_pcie.c:1231–1250`).

### 3.3 Bei uns [B]

- `gs101_pcie_irq()` (`drv.c:598–628`): Link-Down → Zähler, **Freigabe des Link-Down-Bits abschalten**, einmal melden,
  `gs101_pcie_event_raise(LINKDOWN)`; CPL-Timeout → Zähler, gedrosselt melden, `event_raise(CPL_TIMEOUT)`.
  Der Zustand bleibt „an“.
- `gs101_pcie_event_work()` (`exy.c:541–563`) auf `system_wq` (`schedule_work`, `exy.c:537`): ruft den Abonnenten;
  ohne Abonnent geschieht nichts.
- Konfigzugriffe auf Bus 1 gehen nach einem Abbruch weiter an den DW-Kern; der prüft den Link über unser
  `link_up` (LTSSM 0x0D…0x14, `drv.c:339–344`) und antwortet bei totem Link mit Fehler.
- Im Userspace reagiert niemand auf „HANG“ (NetworkManager/wpa_supplicant kennen das Vendor-Ereignis nicht). Das deckt
  sich mit dem Gedächtnis-Eintrag „WLAN bcmdhd Reload-Fix“ (nach verklemmtem Treiber hilft nur `rmmod`/`modprobe`).

### 3.4 Was fehlt

| # | Android | bei uns | Folge |
|---|---|---|---|
| R1 | `STATE_LINK_DOWN_TRY` ab dem Interrupt | Zustand bleibt „an“ | L1ss-Folgen, `l1_exit` und Konfigzugriffe laufen bis zum Abbau weiter gegen einen toten Link |
| R2 | Sperrmerker `sudden_linkdown`/`cpl_timeout_recovery`, zurückgesetzt im `poweron` | Link-Down: Freigabe aus bis zum nächsten Aufbau (gleichwertig); CPL-Timeout: jede Meldung geht durch | bei CPL-Timeouts mehrfacher Rückruf möglich (bcmdhd hört für gs101 nicht darauf – ohne Wirkung) |
| R3 | einfrierbare Warteschlange | `system_wq` | der Rückruf kann in den Einschlafvorgang laufen [V] |
| R4 | Verlaufspuffer/Registerabzug im Fehlerfall | nur eine Zeile mit IRQ0–2 | Diagnose |
| R5 | ohne Abonnent `poweroff`/`poweron` | nichts | nur ohne bcmdhd von Belang |
| R6 | Framework startet WLAN nach „HANG“ neu | **niemand** | nach einem Link-Abbruch bleibt WLAN tot, bis jemand `rmmod`/`modprobe` oder aus/an macht |

### 3.5 Plan 3

- **3a (Kernel, RC):** Zustand `GS101_PCIE_ABBRUCH` (= `STATE_LINK_DOWN_TRY`) in `enum gs101_pcie_state`
  (`KP/pcie-gs101.h:28–31`). Im Handler bei Link-Down/CPL-Timeout setzen (mit `WRITE_ONCE`, im Handler ist `cfg_lock`
  wegen der Konfigzugriffe zu nehmen wie in `gs101_pcie_set_state`), Merker `abbruch`/`cpl_rettung` wie Android.
  Alle Stellen, die heute `state == GS101_PCIE_AN` prüfen (Konfigwächter `exy.c:63`, `81`, `111`, `127`; `l1_exit`
  `exy.c:400`; `l1ss_ctrl` `exy.c:449`; `link_up` `drv.c:343`), behandeln den neuen Zustand wie „kein Zugriff“;
  `gs101_pcie_suspend_action()` und `gs101_pcie_link_off()` behandeln ihn wie „an“ (abbauen), wie `rc.c:3588–3589`.
  `gs101_pcie_bring_up()` löscht die Merker (`rc.c:3443–3444`). Root-Port-Zugriffe (Bus 0) bleiben im Abbruch-Zustand
  erlaubt (Android: abhängig von der Isolation, nicht vom Link).
  Achtung `gs101_pcie_link_an()` (`exy.c:224–231`) – bcmdhds späte PM-Rückrufe fragen damit, ob BAR-Zugriffe erlaubt
  sind; im Abbruch-Zustand muss die Antwort „aus“ sein.
- **3b:** eigene einfrierbare Warteschlange (`alloc_workqueue("gs101_pcie", WQ_FREEZABLE, 0)`) statt `schedule_work`;
  in der Arbeit vor dem Rückruf Verlaufspuffer (`ELBI 0xC0C + 4·i`, 32 Einträge, vorhandener Leser in `exy.c:674–678`)
  und die Register aus debugfs `regs` ins Protokoll (ohne `conf_lock`-Spinlock: nur ELBI/PCS/PHY, kein DBI).
- **3c:** ohne Abonnent `gs101_pcie_suspend_locked()` + `gs101_pcie_bring_up()` unter `gs101_pcie_pm_lock`
  (`rc.c:2227–2229`).
- **3d (Userspace, Gerätepaket) – der Teil mit dem größten Nutzen:** Dienst, der auf das Vendor-Ereignis
  `0x001018/33` auf `wlan0` hört (nl80211-Multicast-Gruppe „vendor“; `iw event` zeigt Vendor-Ereignisse an) und wie das
  Android-Framework WLAN neu startet: `ip link set wlan0 down; ip link set wlan0 up` (NetworkManager verbindet neu).
  Reicht das am Gerät nicht (Treiber verklemmt), als zweite Stufe `rmmod`/`modprobe` – **erst nach dem Fix aus
  Abschnitt 4**, sonst hinterlässt jeder solche Zyklus den hängenden Hotplug-Eintrag. Das ist eine Nachbildung der
  Framework-Reaktion; wie das Framework genau vorgeht (Wartezeiten, Wiederholungen), wäre per REA der WLAN-HAL bzw.
  aus AOSP zu belegen und im Ledger als Quelle zu nennen.
  Alternative im Treiber: `-DIFACE_HANG_FORCE_DEV_CLOSE` (bcmdhd schließt die Schnittstelle nach „HANG“ selbst,
  `W/dhd_linux.c:17446 ff.`) – weicht von Googles Kbuild ab, daher nur zweite Wahl.
- **Risiko:** 3a mittel (Zustandsautomat an vielen Stellen; KUnit für die Entscheidungen in `pcie-gs101-seq.c`
  ergänzen), 3b/3c gering, 3d gering.
- **Abnahme:** Ein echter Link-Abbruch lässt sich nicht gefahrlos erzeugen. Stattdessen: (1) KUnit für Zustand/Merker;
  (2) bcmdhds eingebauter HANG-Test (`DHD_HANG_SEND_UP_TEST`, `W/Kbuild:422`; Privatbefehl über `wl_android.c:12875`
  bzw. sysfs) löst die Meldung ohne Hardwarefehler aus → Dienst 3d muss WLAN binnen ~10 s neu verbinden;
  (3) Dauerbetrieb über einen Tag: `Link-Abbrüche 0`, `CPL-Timeouts 0` in debugfs `status`.

## 4. Hänger „Chip stromlos (rmmod bcmdhd4389 / WL_REG_ON = 0) + deep“

### 4.1 Was die Protokolle sagen [B, Logbuch]

- Alle Hänger folgten auf **`rmmod bcmdhd4389`** (14.11. und 20./21.11. zusätzlich debugfs `aus` + `chip-aus`, die
  nach dem `rmmod` nichts mehr ändern; 24.11. nur `rmmod`).
- 21.11. 13:00: hängt schon mit **`pm_test=core`** – also ohne Firmware-Schlaf, im Kernel; USB nach 12 s weg, kein
  Reset, Power-Taste ohne Wirkung. Zu der Zeit hatte der RC-Treiber noch gar keine noirq-Rückrufe (die kamen mit r254).
- 16.10. (Suspend-Spike, r62): „nur `rmmod bcmdhd4389` → `pm_test=platform` ✅“, „ohne bcmdhd → `processors` ❌ hängt“,
  „ohne bcmdhd, CPUs 1–7 vorher von Hand aus → System halb hängend“, „CPU-Hotplug im Betrieb ✅“.
- Ein Lauf „debugfs `aus`/`chip-aus` **ohne** `rmmod`, dann deep“ ist nirgends verzeichnet; ebenso wenig „s2idle nach
  `rmmod`“.

### 4.2 Ablauf beider Seiten im Schlafpfad bei Link aus

| Phase | Android [B] | bei uns ab r254 [B] |
|---|---|---|
| `.prepare` | Bypass (`rc.c:5508–5514`), unabhängig vom Link | Bypass nur bei Link aus (`drv.c:882–890`); bei Link an steht er ohnehin |
| PCI-Kern, Root-Port, suspend | Konfigzugriffe auf den Root-Port **gehen an die Hardware**, solange nicht isoliert ist: `rd/wr_own_conf` prüfen nur `phy_control == PCIE_PHY_ISOLATION` (`rc.c:1278–1281`, `1323–1324`) | Konfigzugriffe auf den Root-Port werden bei Zustand „aus“ immer mit 0xffffffff beantwortet (`exy.c:55–85`) |
| `suspend_noirq` | bei `STATE_LINK_DOWN`: isolieren (`rc.c:5443–5447`) | bei „aus“ und nicht versorgt: isolieren (`drv.c:837–844`) |
| `resume_noirq` | bei `STATE_LINK_DOWN`: `resumed_phydown` (`rc.c:2673–2718`): Takte an (leer), IRQ-Freigaben 0, **Bypass**, TCXO prüfen (`PMU 0x3C10` Maske 0x40C, sonst setzen), CMU-Bit 28 löschen, `phy_all_pwrdn`, Takte aus (leer) | gleich bis auf die TCXO-Prüfung (`drv.c:855–874`) |
| PCI-Kern, Root-Port, resume | Root-Port ist wieder erreichbar (Bypass), `pci_restore_state` schreibt echte Register | Root-Port bleibt „nicht erreichbar“ |
| `.complete` | bei Link aus: isolieren (`rc.c:5527–5534`) | gleich (`drv.c:892–899`) |
| IRQ-Leitung | bei Link aus gesperrt (`disable_irq`, `rc.c:3594`, `5368`; `enable_irq` `rc.c:3436`) | offen; Handler meldet bei „aus“ `IRQ_NONE` |
| Regler | der RC-Treiber fasst **keinen** Regler an (`vreg1/2-supply` stehen im DT, `rc.c` enthält kein `regulator_get`); WL_REG_ON treibt er nur im Probe auf 0 (`rc.c:1989–1995`), danach bcmdhd | vdd18/vdd085 (dauernd an), WL_REG_ON über `vpcie` (`drv.c:136–146`) |
| PERST# | 0 im `poweroff` (`rc.c:3622`), sonst unberührt | gleich (`drv.c:460`) |

Der Zustand des RC-Treibers vor dem Einschlafen ist nach `rmmod` **derselbe wie in jeder normalen Nacht**: bcmdhd baut
den Link in seinem `.suspend` selbst ab (`W/dhd_custom_google.c:985–989` → `exynos_pcie_pm_suspend` →
`gs101_pcie_link_off`), danach gilt „aus, nicht versorgt, isoliert, PERST# gesetzt“ – genau wie nach `rmmod`.
Hardwareseitig bleibt als einziger Unterschied WL_REG_ON = 0, softwareseitig: kein Endgerät am Bus, Modul entladen.
Im RC-Pfad selbst ist damit **kein Unterschied zu finden, der einen Hänger erklärt** [B für den Ablauf, V für den
Schluss].

### 4.3 Hypothese H1 (stark): hängender CPU-Hotplug-Rückruf von bcmdhd

**Belegt:**
- bcmdhd meldet beim Anhängen einen Hotplug-Zustand an: `cpuhp_setup_state(CPUHP_AP_ONLINE_DYN, "dhd",
  dhd_cpu_startup_callback, dhd_cpu_teardown_callback)` (`W/dhd_linux_lb.c:326–336`, Aufruf `W/dhd_linux.c:9503`;
  `DHD_LB` ist gesetzt, `W/Kbuild:295`). Für `CPUHP_AP_ONLINE_DYN` vergibt der Kern einen freien Platz aus dem
  dynamischen Bereich und gibt dessen Nummer zurück (`K/kernel/cpu.c:2306–2312`). bcmdhd **verwirft die Nummer**
  (prüft nur `< 0`).
- Beim Abhängen: `cpuhp_remove_state_nocalls(CPUHP_AP_ONLINE_DYN)` (`W/dhd_linux_lb.c:349–360`, Aufruf
  `W/dhd_linux.c:14337`) – also der **erste** Platz des dynamischen Bereichs, nicht der eigene.
  `__cpuhp_remove_state_cpuslocked()` löscht genau den übergebenen Platz (`K/kernel/cpu.c:2591–2626`). Der Kern
  beschreibt die Folge selbst: „… clear the wrong … state, leaving the callbacks of the to be cleared state dangling,
  which causes wreckage on the next hotplug operation“ (`K/kernel/cpu.c:2297–2305`).
- Folge nach `rmmod`: (a) der Eintrag „dhd“ bleibt mit `startup`/`teardown`-Zeigern in den freigegebenen Modulspeicher
  stehen; (b) der erste dynamische Eintrag – er gehört irgendeinem früh gestarteten Kernteil – ist gelöscht.
- „deep“ und `pm_test=core`/`processors` schalten die Nebenkerne ab (`suspend_disable_secondary_cpus`), s2idle nicht.
  Beim Abschalten ruft der Hotplug-Faden jedes Kerns die `teardown`-Rückrufe aller Zustände – auch den hängenden.
- Der Code ist unverändert Googles (kein Unterschied zu `google-basis` in `dhd_linux_lb.c`). Android trifft der
  Fehler nicht, weil das Modul dort nie entladen wird.

**Schluss [V]:** Der Sprung in freigegebenen Speicher lässt den Hotplug-Faden abstürzen; der einschlafende Prozess
wartet für immer auf ihn. Zu diesem Zeitpunkt sind alle Geräte (auch USB) schon in der noirq-Phase – das Handy ist
stumm, kein Reset, keine Taste wirkt (der Hardware-Watchdog ist im Schlafpfad schon angehalten). Das deckt:
nur nach `rmmod`; schon bei `pm_test=core`; `pm_test=platform` nach `rmmod` in Ordnung (16.10.); „ohne bcmdhd →
`processors` hängt“ und „CPUs von Hand aus → halb hängend“ (16.10.); s2idle-Alltag unauffällig.
Nicht gedeckt wäre ein Hänger nach reinem `chip-aus` ohne `rmmod` – ein solcher Lauf ist nicht verzeichnet.

**Zweite Folge, unabhängig vom Hänger [B+V]:** Nach „`rmmod`; `modprobe`“ (Notschalter L1ss, WLAN-Reload-Fix) nimmt
das neu geladene Modul den freigewordenen ersten Platz; der alte Eintrag „dhd“ bleibt mit veralteten Zeigern stehen.
Wird das Modul an dieselbe Adresse geladen, zeigen sie zufällig wieder auf gültigen Code, sonst nicht. Jeder solche
Zyklus ist bis zum Neustart eine Falle für den nächsten deep-Lauf – und deep soll Vorgabe werden.

### 4.4 Plan 4

- **4a (bcmdhd, zwei Zeilen):** in `W/dhd_linux_lb.c` die Rückgabe merken und genau diesen Zustand entfernen:
  `static int dhd_cpuhp_state;` → in `dhd_register_cpuhp_callback()` `if (cpuhp_ret > 0) dhd_cpuhp_state = cpuhp_ret;`
  → in `dhd_unregister_cpuhp_callback()` `if (dhd_cpuhp_state > 0) { cpuhp_remove_state_nocalls(dhd_cpuhp_state);
  dhd_cpuhp_state = 0; }`. Abweichung von Googles Quelle, begründet (Fehler in der Quelle, wirkt nur beim Entladen);
  im Ledger vermerken. Export wie üblich (`scripts/export-bcmdhd.sh`, `bcmdhd-oriole.diff`).
- **4b (Beleg ohne Schlaf, nur lesen):** `cat /sys/devices/system/cpu/hotplug/states` vor und nach `rmmod bcmdhd4389`
  auf dem **heutigen** Kernel. Erwartet, wenn H1 stimmt: die Zeile „…: dhd“ steht nach dem `rmmod` noch da, dafür
  fehlt der erste Eintrag des dynamischen Bereichs (die niedrigste Nummer ab `CPUHP_AP_ONLINE_DYN`). Danach **neu
  starten** (nicht schlafen, keine Kerne abschalten). Mit 4a: „dhd“ verschwindet, der fremde Eintrag bleibt.
- **4c (Abnahme, mit dem Nutzer am Handy):** mit 4a `rmmod bcmdhd4389`, dann zuerst im Betrieb einen Kern aus/an
  (`echo 0 > /sys/devices/system/cpu/cpu7/online; echo 1 > …`) – das prüft denselben Rückrufweg ohne Schlaf und ohne
  dass USB wegfällt; dann `pm_test=processors`, `pm_test=core`, zuletzt `hsi0-strom.sh 300 deep-aus`. Erwartet: jedes
  Mal zurück, `modprobe bcmdhd4389` verbindet. Damit ist auch der offene Test in `docs/offene-tests.md`
  („WLAN-Modul entladen + deep“) erledigt und der Schlafstrom ohne WLAN-Chip messbar.
- **Stolperfalle bis 4a geflasht ist** (für `CLAUDE.md`): nach jedem `rmmod bcmdhd4389` – auch gefolgt von
  `modprobe` – kein deep, kein `pm_test` ab `processors`, kein Abschalten einzelner Kerne; vorher neu starten.
- **Risiko:** gering (rein im Entladepfad). 4b/4c erster Schritt ohne Hänger-Risiko.

### 4.5 Weitere Unterschiede im Schlafpfad (schwächere Hypothesen)

- **H2 [V]: Root-Port für den PCI-Kern „nicht erreichbar“.** Android lässt Root-Port-Zugriffe zwischen `.prepare` und
  `suspend_noirq` sowie zwischen `resume_noirq` und `.complete` an die Hardware (Sinn des Bypass in `.prepare`). Bei
  uns liest der PCI-Kern in dieser Zeit 0xffffffff: `pci_save_state` sichert Einsen, `pci_set_power_state` meldet
  „device inaccessible“ und führt den Port als D3cold, beim Aufwachen läuft der Zweig für D3cold-Brücken
  (`K/drivers/pci/pci-driver.c:906–1000`). Das passiert aber in jeder normalen Nacht genauso und hängt dort nicht;
  als Erklärung des Hängers taugt es nicht. Angleichen hieße: `own_read/own_write` an die Isolation statt an den
  Zustand koppeln. Davor steht die offene Frage, ob DBI-Zugriffe bei heruntergefahrener PHY auf gs101 antworten
  (Android tut es bei jedem Aufwachen mit WLAN aus; bei uns nie geprüft, im Kommentar `exy.c:50–54` steht „Takte aus →
  Hänger“, was seit dem Automatikbetrieb der CMU nicht mehr der Grund sein kann, s. 5.3). **Nicht ohne Not anfassen.**
- **H3 [V]: geteilte IRQ-Leitung bei „aus“** – siehe 5.1. Kein Beleg, dass die Leitung im Zustand „aus“ je ansteht.
- **H4 [V]: WL_REG_ON = 0.** Pins wie Android: `cfg_wlanen` (gpp14-2, PDN „vorheriger Zustand“, Pull-up im PDN),
  CLKREQ# gph2-1 Funktion 2 mit Pull-up (`D/gs101-pinctrl.dtsi:367–374`, `D/gs101-common-wlan.dtsi:14–21`; bei uns
  gleich). Unter Android ist „WLAN aus“ genau dieser Zustand und schläft. Kein Unterschied gefunden.
- **TCXO-Prüfung:** Android stellt in `resumed_phydown` sicher, dass in `PMU 0x3C10` die Bits 2, 3 und 10 stehen
  (`rc.c:80`, `2697–2702`); bei uns einmal von Hand gelesen (0xf0f). Billig nachzuziehen (`regmap_read` +
  `regmap_update_bits` über das PMU-Regmap, Offset `0x3C10`, in `gs101_pcie_resume_noirq`).

## 5. Sonstige Abweichungen

### 5.1 IRQ-Leitung bei Link aus (empfohlen)

- Android [B]: `devm_request_irq(… IRQF_SHARED | IRQF_TRIGGER_HIGH …)` (`rc.c:4918–4919`), danach `disable_irq()` am
  Ende des Probe (`rc.c:5368`); `enable_irq()` im `poweron` vor `establish_link` (`rc.c:3436`); `disable_irq()` im
  `poweroff` als Erstes (`rc.c:3594`). Die Leitung ist geteilt – das sperrt auch die Dienste des Root-Ports.
- Bei uns [B]: Leitung bleibt offen; `gs101_pcie_irq()` gibt bei „aus“ `IRQ_NONE` zurück (`drv.c:603–604`).
  Auf derselben SPI hängen PME und AER des Root-Ports (`CONFIG_PCIEAER=y`, `CONFIG_PCIE_PME=y` in der Paket-Config).
  `aer_irq()` liest `ROOT_STATUS` über die Konfigzugriffe; bei „aus“ kommt 0xffffffff zurück, `status &
  AER_ERR_STATUS_MASK` ist dann ungleich 0, der Handler schreibt zurück und meldet `IRQ_WAKE_THREAD`
  (`K/drivers/pci/pcie/aer.c:1637–1656`). Stünde die Leitung im Zustand „aus“ je an (z. B. Freigaberegister nach dem
  Schlaf im Rücksetzzustand – deshalb löscht `resumed_phydown` sie), gäbe es eine Interrupt-Endlosschleife, die der
  „nobody cared“-Schutz nicht beendet, weil AER „behandelt“ meldet [V].
- **Plan 5.1:** `disable_irq(p->irq)` in `gs101_pcie_link_off()` nach dem Löschen der Freigaben (statt nur
  `synchronize_irq`, `drv.c:442–447`), `enable_irq()` in `gs101_pcie_bring_up()`/`host_init` vor dem Aufbau; Merker
  für das Gleichgewicht (die Leitung wird erst in `host_init` angefordert, `drv.c:498–506`). Risiko gering–mittel
  (Sperrtiefe muss stimmen, sonst bleibt INTx des Chips aus → WLAN ohne Daten). Abnahme: `/proc/interrupts` zählt die
  SPI nur bei Link an; 50 Runtime-PM-Zyklen, s2idle 3/3, deep; `grep gs101-pcie /proc/interrupts` nach `aus` unverändert.

### 5.2 `exynos_pcie_quirks`: kein asynchrones Suspend für PCI-Geräte

Android schaltet für **alle** PCI-Geräte das asynchrone Suspend/Resume ab (`DECLARE_PCI_FIXUP_FINAL(PCI_ANY_ID, …)`
→ `device_disable_async_suspend`, `cal.c:480–485`) und für das Plattformgerät des RC ein (`rc.c:5292`). Bei uns gilt
die Vorgabe des PCI-Kerns (asynchron an). Eltern/Kind-Reihenfolge bleibt in beiden Fällen gewahrt; Unterschiede gäbe
es nur gegenüber Geräten ohne Abhängigkeit (z. B. bcmdhd gegen GPIO/Regler). Portierung: dieselbe Fixup-Zeile in
`drv.c`, beschränkt auf den eigenen Root-Port und dessen Bus (14e4:4441, 144d:eced). Risiko gering, Nutzen unklar [V].

### 5.3 Takte und das CMU-Bit 28

- Android [B]: `pcie-clk-num = <0>`, `phy-clk-num = <0>` (`D/gs101-pcie.dtsi:80–81`); `exynos_pcie_rc_clock_enable`
  und `…_phy_clock_enable` (`rc.c:1212–1248`) sind damit leer. Android schaltet für diesen Kanal nie einen Takt.
- Bei uns [B]: 17 + 2 Takte aus CMU_HSI2 im DT (`gs101.dtsi:2248–2279`), per `clk_bulk_*` geschaltet. CMU_HSI2 läuft
  aber im Automatikbetrieb (`.auto_clock_gate = true`, `K/drivers/clk/samsung/clk-gs101.c:3195–3197`); in diesem
  Betrieb sind `enable`/`disable` der Gates leer (`K/drivers/clk/samsung/clk.c:273–287`). Das Ein- und Ausschalten im
  Treiber wirkt also nicht mehr auf die Hardware – faktisch derselbe Zustand wie bei Android. Die Begründungen
  „Takte aus → Hänger“ in den Kommentaren stammen aus der Zeit davor.
- Das Register `0x14400800` ist `HSI2_CMU_HSI2_CONTROLLER_OPTION` (`clk-gs101.c:2718`); der Takttreiber schreibt es
  beim Start auf `DBG | LAYER2 | PWR_MANAGEMENT | AUTO_GATING | MEM_PWR_GATING` (`K/drivers/clk/samsung/
  clk-exynos-arm64.c:27–35`, `104–112`) und sichert es über den Schlaf (`clk-gs101.c:2824`). **Bit 28 ist
  `OPT_EN_AUTO_GATING` für die ganze CMU** (auch UFS hängt daran), nicht ein OSCCLK-Schalter.
- Wo wird es geschaltet?

  | Stelle | Android [B] | bei uns [B] |
  |---|---|---|
  | Probe | löschen (`resumed_phydown`, `rc.c:5345`) | – (der Aufbau folgt sofort) |
  | `resume_noirq` bei Link aus | löschen (`rc.c:2704–2706`) | löschen (`drv.c:869`) |
  | Beginn Link-Aufbau | **nichts** | löschen (`drv.c:197`) |
  | Ende erfolgreicher Aufbau | setzen (`rc.c:3540–3553`, außerhalb der Sperre) | setzen (`drv.c:524`) |
  | Link-Abbau | **nichts** | setzen (`drv.c:220`) |
  | gescheiterter Aufbau | bleibt, wie es war | setzen (über `power_off`) |

  Bei Android läuft also nur der **erste** Aufbau nach Start/Aufwachen mit abgeschalteter Automatik; alle weiteren
  (Runtime-PM, rund 25 je Minute) laufen mit eingeschalteter. Bei uns schaltet jeder Aufbau die Automatik der ganzen
  CMU kurz ab. Mit WLAN aus bleibt die Automatik bei beiden nach jedem Aufwachen aus, bis der Link wieder aufgebaut
  wird (bei uns seit r254) – wie Android, kostet aber vermutlich Strom in HSI2 [V].
- **Plan 5.3 (gering):** `gs101_pcie_osc_gating(p, false)` aus `gs101_pcie_power_on()` und
  `gs101_pcie_osc_gating(p, true)` aus `gs101_pcie_power_off()` nehmen; Löschen nur in `resume_noirq` und einmal im
  Probe vor dem ersten Aufbau, Setzen wie bisher nach erfolgreichem Aufbau. Namen/Kommentar berichtigen
  (`CMU_OSCCLK_AUTO_GATING` → globale Automatik). Abnahme: 50 Link-Zyklen, Zähler „Versuche zuletzt 1“,
  Durchsatz wie zuvor; UFS unauffällig. Der Zugriff ist ein ungeschütztes Lesen-Ändern-Schreiben auf ein Register des
  Takttreibers – solange dieser es nur beim Start und im Schlafpfad schreibt, unkritisch.
- Die überflüssig gewordenen `clk_bulk_*`-Aufrufe können bleiben (harmlos, und sie halten die Elterntakte in CMU_TOP).

### 5.4 SICD-Sperre und INT-Mindestfrequenz bei laufendem Link

- Android [B]: `use-sicd = "true"` (`D/gs101-common.dtsi:369`) → `exynos_update_ip_idle_status(idx, PCIE_IS_ACTIVE)`
  im `poweron` (`rc.c:3399–3405`), `PCIE_IS_IDLE` im `poweroff` (`rc.c:3660–3666`): **solange der Link steht, ist
  SICD gesperrt.** Dazu `pcie-pm-qos-int = <200000>` (`D/gs101-pcie.dtsi:82`): INT-Bus mindestens 200 MHz bei
  laufendem Link (`rc.c:3406–3415`), 0 nach dem Abbau (`rc.c:3653–3659`).
- Bei uns: kein idle-ip-Mechanismus im Baum (nur als Kommentar in `K/drivers/soc/samsung/exynos-pmu.c:504`); CPD/SICD
  seit r257 nur in der s2idle-Schleife, und dort hat bcmdhd den Link schon abgebaut. Heute ohne Wirkung; **Bedingung
  für `docs/suspend/2026-11-24-cpd-sicd-leerlauf-plan.md`:** SICD im Leerlauf darf nur mit einer Sperre „PCIe-Link
  an“ kommen. Ob INT bei uns je unter 200 MHz fällt, ist nicht geprüft [V].

### 5.5 Kleinere Punkte

- `send_pme_turn_off` läuft bei Android unter `conf_lock` mit gesperrten Interrupts (`rc.c:3608–3643`), bei uns
  schlafend – gleiche Register, gleiche Grenzen (2000 × 10 µs).
- WL_REG_ON im Probe: Android treibt den Pin im RC-Probe auf 0 (`rc.c:1989–1995`), bcmdhd schaltet später ein; bei uns
  schaltet der Regler ihn im Probe ein und der Link wird gleich aufgebaut. Endzustand gleich.
- S2MPU/DMA-Umleitung für das WLAN-Gerät (`rc.c:107–344`, `3501–3510`, DT `s2mpu = <&s2mpu_hsi2>`): hängt an Googles
  Hypervisor, nicht übertragbar.
- Panik-/ITMON-Meldewege, `link_stats`/`power_stats`, Logbuffer: nur Diagnose.
- `use-nclkoff-en`, `use-pcieon-sleep`, `separated-msi`, `use-cache-coherency`, `use-sysmmu`, `use-secure-atu`: für
  Kanal 1 alle aus (`D/gs101-pcie.dtsi:83–90`).

## 6. Reihenfolge

| Rang | Schritt | Nutzen | Risiko | Gerät nötig |
|---|---|---|---|---|
| 1 | 4b: Hotplug-Zustände vor/nach `rmmod` lesen (belegt H1), danach Neustart | klärt den Hänger | keins (ohne Schlaf) | ja, ohne Nutzer |
| 2 | 4a + 4c: cpuhp-Fix in bcmdhd, Abnahme stufenweise | Hänger weg, `rmmod`/`modprobe` wieder gefahrlos, Schlafstrom ohne Chip messbar | gering | 4c mit Nutzer |
| 3 | 3d: Reaktion auf „HANG“ im Userspace | WLAN erholt sich nach Treiber-/Link-Fehlern von selbst | gering | ja |
| 4 | 5.1: IRQ-Leitung bei Link aus sperren | schließt eine mögliche Endlosschleife | gering–mittel | ja |
| 5 | 3a–3c: Abbruch-Zustand, einfrierbare Warteschlange, Abzüge | sauberes Verhalten nach Link-Abbruch | mittel | ja |
| 6 | 2.3: PMA sichern/zurückschreiben, Wiederholungszweig angleichen | nur im Fehlerfall wirksam | mittel | ja |
| 7 | 5.3, 1a/1b, TCXO-Prüfung, 5.2 | Angleichung im Kleinen | gering | ja |
| – | `LNKCAP.SLS = 3`, Root-Port-Zugriffe nach Isolation (H2) | keiner erkennbar | mittel | bewusst nicht |

## 7. Offene Fragen an das Gerät

1. Welcher Kernteil besitzt den ersten dynamischen Hotplug-Platz (wird beim `rmmod` gelöscht)? → 4b.
2. Hängt „debugfs `aus` + `chip-aus` ohne `rmmod`, dann deep“? Erwartung nach 4.2: nein. Erst nach Rang 2 prüfen.
3. Sind alle 2048 PHY-Register in L0 lesbar (Plan 2)?
4. Antwortet DBI bei heruntergefahrener PHY im Bypass (nur für H2 von Belang)?
5. Was genau tut das Android-Framework nach `BRCM_VENDOR_EVENT_HANGED` (Wartezeit, Zahl der Versuche)? → REA/AOSP.
