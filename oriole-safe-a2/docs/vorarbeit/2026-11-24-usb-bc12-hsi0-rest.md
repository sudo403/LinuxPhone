# USB/HSI0 – Restpunkte: BC1.2, Nachlauf, PLL_USB, INT-QoS, Eingangsstrom, Lademodus, Wecken

Stand 2026-11-24 23:10, nur aus dem Quelltext erarbeitet (kein Gerätezugriff, nichts gebaut). Bezug:
`docs/suspend/2026-11-21-hsi0-portierungsplan.md` (Abschnitt 7, Ledger) und
`docs/suspend/2026-11-11-s2-3-naechste-schritte.md` (Abschnitt 2026-11-23 22:25, Punkt „HSI0 Schritt 9“).

Kennzeichnung: **[B]** = aus dem Quelltext belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen.

Pfade:
- `T/` = `quellen/soc/gs/drivers/usb/typec/tcpm/google/` (Androids Typ-C-Module)
- `A/` = `quellen/soc/gs/`, `B/` = `quellen/gm-bms/` (Lader/Akku), `D/` = `quellen/devices-gs101/dts/`
- `BL/` = `quellen/abl-rea/abl-dekomp.c` (Bootloader-Dekompilat)
- `K/` = `linux-k4/` (unser Kernel, Zweig `haupt-r193`, Stand `763fc8de5`)

## 0. Kurzfassung

1. **BC1.2 ist bei Android nicht nur der HSI0-Schalter, sondern auch die einzige Stromquelle für alle Anschlüsse ohne Rp-1,5/3,0 und ohne PD** (USB-A→C-Kabel am Rechner, alte Ladegeräte). Android: Chip erkennt selbsttätig (VENDOR_BC_STATUS1 0x87), `bc_max77759.c` meldet den Typ an das Netzteil-Objekt `usb`, das die Stromgrenze wählt **und** dem TCPC sagt, ob Daten möglich sind; nur dann meldet der TCPC „Daten an“ an dwc3. [B]
2. **Neuer Befund, wichtiger als der Auftrag annahm:** Unser Gerätebaum hat am Typ-C-Stecker **`pd-disable`** (`K/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi:838`, aus `tensor-master` übernommen). Es gibt bei uns **keine PD-Aushandlung**, also nie mehr als 5 V. Android handelt 9 V/2,2 A bzw. PPS aus (`D/gs101-common-typec.dtsi:142–148`). [B]
3. **Zweiter neuer Befund:** An einer Quelle mit **Rp-Default** (jedes A→C-Kabel) liefert tcpm bei uns die Stromgrenze 0 (`K/drivers/usb/typec/tcpm/tcpm.c:1281–1287`, tcpci hat kein `get_current_limit`), und der Mainline-Lader schaltet bei Grenze 0 den Lader **ganz aus** (`K/drivers/power/supply/max77759_charger.c:620–631`). Laut Code lädt das Handy an solchen Kabeln gar nicht und läuft aus dem Akku. [B Code, V Gerät – ein Lesebefehl klärt es, Abschnitt (e)]
4. Der 5-s-Nachlauf ist strommäßig belanglos, hat aber eine echte Nebenwirkung: Schläft das Handy innerhalb der 5 s nach dem Abziehen ein, bleibt HSI0 den ganzen Schlaf an (Abschnitt (b)). [B Code, V Wirkung]
5. PLL_USB und das Schienen-Gerät ohne `power-domains`: keine Abweichung in Verhalten oder Strom. [B]
6. INT-QoS ≥ 200 MHz: bei uns schon immer erfüllt, weil `gs101_mif` INT nie unter 200 MHz lässt. Nichts zu tun, solange Androids 100-MHz-Leerlaufstufe nicht eingeführt wird. [B]
7. Selbststart am Kabel: Der Bootloader startet bei gestecktem Lader mit Boot-Modus `charger` (wenn `off-mode-charge` an ist). Der Modus kommt vermutlich per **bootconfig**, das unser Kernel nicht liest (`CONFIG_BOOT_CONFIG` aus). Abbildbar als kleiner Lade-Zielzustand in systemd. [B Bootloader/Config, V Übergabeweg]
8. Wecken per Kabel: gleiche Weckquelle wie Android (TCPC-Interrupt gpa8-2) ist vorhanden und wurde am 2026-10-18 bestanden; die Zeile S.1 in `CLAUDE.md` führt den Punkt noch als offen.

Empfohlene Reihenfolge: (e1) Lesebefehl zum Rp-Default-Befund → (a)+(e) gemeinsam als ein Arbeitspaket „BC1.2 + Stromwahl“ → PD einschalten (eigenes Paket, größter Ladezeit-Gewinn) → (f) Lademodus → (b) nur als Zweizeiler, (c)/(d) nur ins Ledger.

---

## (a) BC1.2-Erkennung und Datenpfad

### a.1 Wie Android es macht [B]

**Register (TCPC, I²C 0x25, Vendor-Bereich; `T/bc_max77759.h:10–44`, `T/tcpci_max77759_vendor_reg.h:29–33, 94–96`):**

| Register | Adr. | Bits |
|---|---|---|
| `VENDOR_ALERT1` | 0x80 | Bit 0 `CHGTYPINT`, 1 `DCDTMOINT`, 2 `PRCHGTYPINT`, 3 `CHGTYPRUNRINT` (Erkennung läuft), 4 `CHGTYPRUNFINT` (fertig), 5 `DNVDATREFINT` |
| `VENDOR_ALERT2` | 0x81 | (u. a. Flash-ADC) |
| `VENDOR_ALERT_MASK1` | 0x82 | 0xff = alle frei |
| `VENDOR_ALERT_MASK2` | 0x83 | Bit 1 `MSK_FLASH_ADCINT` |
| `VENDOR_BC_STATUS1` | 0x87 | Bits 1:0 `CHGTYP` (0 nichts, 1 SDP, 2 CDP, 3 DCP), Bit 2 `DCDTMO`, Bit 6 `CHGTYPRUN` |
| `VENDOR_BC_STATUS2` | 0x88 | nur protokolliert |
| `VENDOR_BC_CTRL1` | 0x8F | Bit 0 `CHGDETEN` (Erkennung an, Hardware-Vorgabe an), Bit 1 `CHGDETMAN` (von Hand anstoßen), Bit 5 `NOBCCOMP`, Bit 7 `DCDCPL` |
| `VENDOR_BC_CTRL2` | 0x90 | Bit 4 `DPDNMAN`, Bits 3:2 `DPDRV` (2 = 3,0 V, 3 = offen) |
| `TCPC_VENDOR_USBSW_CTRL` | 0x93 | 0x9 = D+/D− zum AP, 0 = getrennt |
| `TCPC_ALERT` | 0x10 | Bit 15 = Vendor-Alert (`T/tcpci_max77759.c:117`) |

**Ablauf:**
1. Probe: `usb_psy_setup()` legt das Netzteil `usb` an (`T/tcpci_max77759.c:3506`, `T/usb_psy.c:813–966`), danach `bc12_init()` (`:3515`, `T/bc_max77759.c:213–270`): schreibt `VENDOR_ALERT_MASK1 = 0xff` (`:262`). Das Vendor-Bit steht in der Alert-Maske (`T/tcpci_max77759.c:815–820`).
2. Kabel an: Der Chip startet die Erkennung selbst (`CHGDETEN` ist Hardware-Vorgabe, `T/bc_max77759.c:247–248`). Vendor-Alert im IRQ-Thread: Masken 0x82/0x83 auf 0, `VENDOR_ALERT` (16 Bit ab 0x80) lesen, `process_bc12_alert()`, Alert zurückschreiben (löschen), am Ende des Durchlaufs Masken wieder 0xff (`T/tcpci_max77759.c:1939–1958, 2143–2150`).
3. `process_bc12_alert()` liest 0x87/0x88 und stellt eine Arbeit ein (`T/bc_max77759.c:148–168`); `vendor_bc12_alert()` (`:57–146`):
   - `DCDTMOINT` + `DCDTMO`: einmal je Anstecken von Hand neu anstoßen (`CHGDETMAN`, `:81–96`); der Merker wird beim nächsten Toggling-Start zurückgesetzt (`T/tcpci_max77759.c:2372–2376`).
   - `CHGTYPINT`: `CHGTYP` → SDP/CDP/DCP/unbekannt, per `power_supply_set_property(usb, USB_TYPE)` an `usb_psy` (`:97–124`); bei SDP den Aufzähl-Wecker starten (`:126–127`).
   - `CHGTYPRUNRINT`/`CHGTYPRUNFINT`: Rückruf `max77759_bc12_is_running(chip, true/false)` (`:130–139`).
4. `usb_psy` (`T/usb_psy.c:447–460`): merkt den Typ, ruft `tcpc_set_port_data_capable()` → `max77759_set_port_data_capable()` (`T/tcpci_max77759.c:2746–2771`): **SDP/CDP → `bc12_data_capable = true`, DCP/unbekannt → `false`**, jeweils `enable_data_path_locked()`.
5. `enable_data_path_locked()` (`T/tcpci_max77759.c:1067–1164`) – die eine Stelle, die über die Datenrolle entscheidet:
   `enable_data = ((pd_data_capable || no_bc_12 || bc12_data_capable || debug_acc_connected) && !bc12_running) || data_role == TYPEC_HOST` (`:1079–1081`).
   - an (`attached && enable_data && !data_active`): BC1.2 abschalten (`bc12_enable(false)`, `:1092`, gegen Fehlerkennung beim PR-Swap), `USBSW_CTRL = 0x9` (`:1120`), bei CDP ohne PD ein 100-ms-D+-Puls (`:1049–1065, 1124–1128`), dann `extcon_set_state_sync(EXTCON_USB bzw. EXTCON_USB_HOST, 1)` (`:1130`).
   - aus (`data_active && (!attached || !enable_data)`): extcon 0 (`:1149`), im Host-Fall Schalter trennen (`:1157–1158`).
6. Wer `attached`/`data_role` setzt: tcpm ruft den **eigenen Rollenschalter des TCPC-Treibers** (`max77759_usb_set_role`, `T/tcpci_max77759.c:2592–2660`, registriert `:3183–3221` mit dem Stecker-Knoten als fwnode). dwc3 hängt nicht am Rollenschalter, sondern am extcon des TCPC (`D/gs101-common.dtsi:75`). Beim Abziehen wird BC1.2 wieder eingeschaltet (`:2629–2630, 2646–2647`) und der Typ auf „unbekannt“ zurückgesetzt (`T/usb_psy.c:513–541`).
7. PD: `set_partner_usb_comm_capable` setzt `pd_data_capable` (`T/tcpci_max77759.c:2405–2414`) – Daten auch ohne BC1.2-Ergebnis, wenn der Partner im PD-Vertrag „USB-Kommunikation“ meldet.
8. dwc3-Seite wie im HSI0-Plan 1.1: extcon → `dwc3_exynos_set_role` → Runtime-PM-Referenz → HSI0 an.
9. SDP ohne Aufzählung: Wecker 600 s beim ersten Anstecken nach dem Start, danach 5 s, sobald die Benutzerseite `update_sdp_enum_timeout` geschrieben hat (`T/usb_psy.c:57–58, 469–487, 743–788`); läuft er ab, wird der Typ auf DCP gesetzt (`:790–801`) → Daten aus, 1,5 A.

**Für oriole gilt BC1.2:** `no-bc-12` steht nur am abgeschalteten `fusb307b`-Knoten (`D/gs101-common-typec.dtsi:17–28`), nicht an `max77759tcpc` (`:103–117`). [B]

**Folge für HSI0:** Reines Ladegerät (DCP) ohne PD → `enable_data` falsch → kein extcon → dwc3 bleibt ruhend → HSI0 aus. Ein PD-Ladegerät hält HSI0 nur an, wenn es „USB-Kommunikation“ meldet (übliche Netzteile tun das nicht). [B Logik, V Verhalten einzelner Netzteile]

### a.2 Was unser Mainline-Treiber davon hat [B]

| Baustein | Android | bei uns (`K/drivers/usb/typec/tcpm/`) |
|---|---|---|
| Vendor-Alert | freigegeben, ausgewertet | Bit 15 fehlt in der Alert-Maske (`tcpci_maxim_core.c:95–100`); 0x80 wird nur gelöscht (`:71`); 0x82 nie geschrieben |
| BC1.2-Register | `bc_max77759.c` | keine Definition, kein Zugriff (`tcpci_maxim.h` kennt nur 0x85, 0x89, 0x8c–0x8e, 0x91); die Regmap erlaubt 0x00–0x95 (`tcpci_maxim_core.c:40–52`) – Zugriff wäre möglich |
| `USBSW_CTRL` 0x93 | bei jedem „Daten an“ | nur aus `set_partner_usb_comm_capable` (`tcpci_maxim_core.c:296–308`), das tcpm nur im PD-Vertrag ruft (`tcpm.c:5592, 5887`) – mit `pd-disable` also nie. Dass USB trotzdem läuft, passt zu Androids Kommentar, dass der Chip die Schalter nach der Erkennung selbst stellt (`T/tcpci_max77759.c:1116–1119`) [V] |
| Rollenschalter | eigener im TCPC, dwc3 per extcon | tcpm ruft dwc3 direkt (`tcpm.c:1227–1232`, DT `gs101-pixel-common.dtsi:852–858, 1247–1259`); Rolle „Gerät“ bei jedem Sink-Anschluss (`tcpm.c:1326–1330`) |
| Netzteil `usb` | `usb_psy.c` | fehlt; dwc3 hätte die Anbindung (`usb-psy-name`, `K/drivers/usb/dwc3/core.c:2177–2241`, `gadget.c:3156–3175`), im DT nicht gesetzt |
| Kontaminations-Erkennung | `max77759_contaminant.c` | `maxim_contaminant.c` vorhanden (nicht Teil dieser Frage) |
| Lader | `B/max77759_charger.c` + gcpm + google_charger | `K/drivers/power/supply/max77759_charger.c`: liest nur `tcpm-source-psy` (`:594–631, 659–676`), kennt keinen BC1.2-Typ |

### a.3 Portierungsplan

Grundsatz wie beim HSI0-Plan: jeder Schritt ein Commit, RAM-Start mit Rettungsmarke, **WLAN-SSH als zweiter Zugang**, weil USB der Prüfgegenstand ist. Schalter `tcpci_maxim.bc12` (Vorgabe zunächst 0 = heutiges Verhalten, entspricht Androids `no-bc-12`).

**Schritt A0 – nur lesen (kein neuer Kernel).** Am Gerät mit `i2cget`-artigem Einzelzugriff per `I2C_RDWR` (Regel aus `CLAUDE.md`, Muster `tools/lader/lader.py`) von Bus 12/Adresse 0x25 die Register 0x87, 0x88, 0x8F, 0x93 lesen – je einmal am Rechner (C→C), am Rechner mit A→C-Kabel, am Ladegerät. Erwartet [V]: `CHGTYP` 1/2 am Rechner, 3 am Ladegerät, `CHGDETEN` = 1. Damit ist belegt, dass der Chip ohne Treiber erkennt. Risiko: keins (nur lesen; `I2C_SLAVE_FORCE` neben dem Treiber, eine Transaktion je Register).

**Schritt A1 – Register und Vendor-Alert.**
- Vorbild: `T/bc_max77759.h:10–44`, `T/tcpci_max77759.c:815–820, 1939–1958, 2143–2150`.
- Ziel: `K/drivers/usb/typec/tcpm/tcpci_maxim.h` (Definitionen), `tcpci_maxim_core.c`: Alert-Maske um `BIT(15)` ergänzen (`:95–100`), in `max_tcpci_init_regs()` `VENDOR_ALERT_MASK1 = 0xff`; in `_max_tcpci_irq()` (`:310–405`) den Vendor-Zweig: Maske 0x82 auf 0, 0x80 (16 Bit) lesen, auswerten, zurückschreiben, am Ende 0x82 wieder 0xff. `VENDOR_ALERT_MASK2` (0x83) zunächst nicht anfassen – Android schreibt dort 0xff, das gehört aber zu seiner Kontaminations-Erkennung (`T/max77759_contaminant.c:478`); bewusste, zu dokumentierende Abweichung.
- Zunächst nur protokollieren (`dev_dbg`): Alert, 0x87, 0x88.
- Risiko: Interrupt-Sturm, falls ein Vendor-Bit nicht gelöscht wird (Pegel-Interrupt). Erkennen: `/proc/interrupts` für gpa8-2, CPU-Last. Rückfall: Schalter `bc12=0` lässt Maske und Bit 15 weg.
- Abnahme: Protokoll zeigt je Anstecken „läuft → fertig → Typ“; USB-SSH unverändert; `suspend_stats` unverändert (Vendor-Alerts wecken nicht zusätzlich).

**Schritt A2 – BC1.2-Baustein und Netzteil `usb`.**
- Vorbild: `T/bc_max77759.c` ganz (274 Zeilen), aus `T/usb_psy.c` nur Typ, Zurücksetzen beim Abziehen und die Stromwahl (Abschnitt (e)); ohne gvotable, ohne logbuffer.
- Ziel: neue Datei `K/drivers/usb/typec/tcpm/maxim_bc12.c` (im selben Modul wie `tcpci_maxim_core.o`/`maxim_contaminant.o`, `K/drivers/usb/typec/tcpm/Makefile`), Felder in `struct max_tcpci_chip` (`tcpci_maxim.h:55–64`): `usb_type`, `bc12_an`, `bc12_laeuft`, `bc12_daten`, `retry_done`, `struct power_supply *usb_psy`.
- Netzteil `usb` (Typ USB; Eigenschaften `USB_TYPE`, `ONLINE`, `CURRENT_MAX`, `INPUT_CURRENT_LIMIT` schreibbar) – Name wie bei Android, damit dwc3 mit `usb-psy-name = "usb"` (`D/gs101-common.dtsi:88`) andocken kann.
- DCD-Zeitüberschreitung: einmal `CHGDETMAN` (`T/bc_max77759.c:81–96`); Rücksetzen des Merkers in `max_tcpci_start_toggling()` (`tcpci_maxim_core.c:443–452`, Android `T/tcpci_max77759.c:2372–2376`).
- Risiko: gering (noch keine Wirkung auf Rolle oder Strom). Abnahme: `cat /sys/class/power_supply/usb/usb_type` zeigt `[SDP]`/`[CDP]`/`[DCP]` passend zu A0; nach dem Abziehen `[Unknown]`.

**Schritt A3 – Datenpfad-Tor (der eigentliche HSI0-Gewinn).**
- Vorbild: `max77759_usb_set_role()` (`T/tcpci_max77759.c:2592–2660`), `enable_data_path_locked()` (`:1067–1164`), `max77759_bc12_is_running()` (`:2735–2744`), `max77759_set_port_data_capable()` (`:2746–2771`), Registrierung `:3183–3221`.
- Ziel: `tcpci_maxim_core.c` registriert wie Android einen **eigenen Rollenschalter**; statt extcon ruft `enable_data_path_locked()` den echten Schalter von dwc3: `usb_role_switch_set_role(chip->dwc_sw, USB_ROLE_DEVICE/HOST/NONE)`. dwc3 bleibt unverändert – „Rolle hält wach“ (`K/drivers/usb/dwc3/drd.c:476–488`) sieht bei einem Ladegerät dann `NONE` und HSI0 geht aus.
- Gerätebaum [V, ungeprüft]: wie Android den Stecker auf den TCPC zurückführen (`D/gs101-common-typec.dtsi:166–185`): Endpunkt `usbc0_role_sw` (`gs101-pixel-common.dtsi:852–858`) zeigt auf einen neuen `port` im Knoten `usb-typec@25`, der `usb-role-switch;` bekommt und einen zweiten Endpunkt zu `usbdrd31_dwc3_role_switch` hat. tcpm findet über `fwnode_usb_role_switch_get(Stecker)` dann den Zwischenschalter (`K/drivers/usb/roles/class.c:126–137, 190–203`, `tcpm.c:8924–8926`), der TCPC-Treiber über `usb_role_switch_get(chip->dev)` den von dwc3. Zu prüfen: dass die Suche vom TCPC-Knoten aus nicht sich selbst findet (Reihenfolge der Endpunkte; notfalls dwc3 über einen benannten phandle holen).
- `pd_data_capable` aus `max_tcpci_set_partner_usb_comm_capable()` (`tcpci_maxim_core.c:296–308`) mitführen (wirkt erst, wenn PD eingeschaltet wird). `debug_acc_connected` aus `TCPC_POWER_STATUS_DBG_ACC_CON` wie Android (`T/tcpci_max77759.c:1591–1603`).
- SDP-Wecker (Rückfall auf DCP ohne Aufzählung): zunächst **nicht** übernehmen bzw. nur mit 600 s – ein Rechner, der gerade nicht aufzählt (schlafend), würde sonst USB-SSH verlieren. Als Abweichung ins Ledger.
- Risiken: (1) Fehlerkennung „DCP“ am Rechner → kein USB-Netz. Mildern: Schalter `bc12=0`; Zusatzschalter „Daten immer“ (Androids `force_device_mode_on`, `T/tcpci_max77759.c:2859–2903`) als sysfs/debugfs; WLAN-SSH. (2) `fastboot boot`-Übernahme: Der Bootloader hat BC1.2 schon durchlaufen; meldet der Chip nach dem Probe kein neues `CHGTYPINT`, bleibt der Typ „unbekannt“ → **beim Probe 0x87 einmal lesen und als Ergebnis werten**, wenn `CHGTYPRUN` = 0 und VBUS anliegt (bei Android nicht nötig, weil dort der Kaltstart der Normalfall ist – bewusste Ergänzung) [V]. (3) Verriegelung zwischen tcpm-Sperre, Rollenschalter-Sperre und der neuen `data_path_lock` – Android ruft `usb_psy_set_attached_state()` bewusst außerhalb der Sperre (`:2640`).
- Abnahme: Rechner C→C und A→C: USB-SSH wie bisher, `usb_type` SDP/CDP; Ladegerät ohne PD: nach ~6 s `pm_genpd_summary` → `hsi0 off-0`, Rolle `none`; je zehnmal umstecken, Stecker drehen; Kaltstart mit Kabel am Rechner und am Ladegerät (RAM-Abnahme deckt den Kaltstart nicht ab); Strom am Ladegerät im s2idle/deep gegen heute (erwartet der Gewinn aus dem HSI0-Ledger: deep 70 → 53 mA, s2idle 177 → 135 mA).
- Rückfall: `tcpci_maxim.bc12=0` auf der Kernel-Zeile (Tor immer offen); DT-Rückbau = alter Stand.

---

## (b) 5 s Nachlauf gegen „sofort“

**Android [B]:** Der Glue schaltet beim Kern das Autosuspend ausdrücklich ab (`A/drivers/usb/dwc3/dwc3-exynos.c:1306`, direkt nach `pm_runtime_allow`, `:1298`). Beim Abziehen: `usb_udc_vbus_handler(gadget, false)` (`A/drivers/usb/dwc3/dwc3-exynos-otg.c:454`), `dwc3_exynos_gadget_disconnect_proc()` setzt `dwc->connected = false` von Hand (`:456–458`, `A/drivers/usb/dwc3/dwc3-exynos.c:400–416`), dann `pm_runtime_put_sync_suspend()` (`:466`). Android wartet also nicht auf das Disconnect-Ereignis des Controllers.

**Bei uns [B]:** `DWC3_DEFAULT_AUTOSUSPEND_DELAY` 5000 ms (`K/drivers/usb/dwc3/core.c:47, 2379–2380`), Rückgabe mit `pm_runtime_put_autosuspend()` (`K/drivers/usb/dwc3/drd.c:485`). `dwc3_runtime_checks()` verweigert, solange `connected` steht (`core.c:2693–2699`); `connected` fällt erst mit dem Disconnect-Ereignis, das nach dem Orientierungswechsel asynchron kommt.

**Bewertung:**
- Strom: 5 s HSI0 je Abziehen ≈ 0,06 mAh – belanglos.
- **Nebenwirkung [B Code, V Wirkung]:** Der Domänentreiber überspringt jedes „Aus“, das während eines Systemschlafs kommt (`K/drivers/pmdomain/samsung/exynos-pm-domains.c:585–590`). Beginnt der Schlaf innerhalb der 5 s nach dem Abziehen, ist der Kern noch aktiv, genpd will im noirq abschalten, der Treiber überspringt – HSI0 bleibt den ganzen Schlaf an (deep rund 70 statt 53 mA laut Ledger). Im Alltag selten (Einschlafen erst nach Leerlauf), bei Skripten mit `kabel-sim.sh` und sofortigem Schlaf möglich. Prüfbar am Zähler in debugfs `exynos-pd/hsi0` („Aus im Systemschlaf n× übersprungen“).

**Plan (klein, eigener Commit):**
- Variante 1 (empfohlen, zwei Zeilen): im Glue nach der Freigabe (`K/drivers/usb/dwc3/dwc3-exynos.c:158–161`) `pm_runtime_set_autosuspend_delay(&kern->dev, nachlauf_ms)` mit Schalter `dwc3_exynos.gs101_nachlauf_ms` (Vorgabe z. B. 200). Wirkt nur nach Rolle `none`, weil sonst die Rollen-Referenz hält. Nicht 0: läuft der Zeitgeber ab, bevor das Disconnect-Ereignis verarbeitet ist, lehnt `dwc3_runtime_idle()` ab und niemand stößt neu an (in `gadget.c` gibt es nach dem Disconnect keinen Runtime-PM-Aufruf) [B].
- Variante 2 (genau wie Android): im Zweig `USB_ROLE_NONE` von `dwc3_usb_role_switch_set()` Androids `disconnect_proc` nachbilden (DCTL `INITU1ENA`/`INITU2ENA` löschen, `speed`, `usb_gadget_set_state(NOTATTACHED)`, `connected = false`) und `pm_runtime_put_sync_suspend()`. Haken: `usb_udc_vbus_handler()` ist in Mainline asynchron (`K/drivers/usb/gadget/udc/core.c:1184–1192`), in Androids 5.10 lief es vermutlich synchron [V] – die Reihenfolge ließe sich nur mit zusätzlichem Warten sichern. Höheres Risiko ohne messbaren Gewinn.
- Risiko Variante 1: Kern ruht nicht (bleibt `active`) → erkennbar an `runtime_status`, HSI0 bleibt an; Rückfall Schalter auf 5000.
- Abnahme: Kabel ab → nach < 1 s `hsi0 off-0`; 20 Zyklen ab/an in schneller Folge; Abziehen und sofortiger Schlaf → Zähler „übersprungen“ steigt nicht.

---

## (c) PLL_USB ohne Software-Schalten, Schienen-Gerät ohne `power-domains` (nur Bewertung)

**PLL_USB [B]:** Android schaltet die PLL nie über den Taktrahmen; `hsi0_off` stellt nur den Mux auf den Oszillator (`PLL_CON0_PLL_USB` Bit 4 = 0), `hsi0_save` parametriert und verriegelt sie nach dem Einschalten (HSI0-Plan 1.1/1.4). Bei uns: `fout_usb_pll` ohne enable/disable/set_rate (`K/drivers/clk/samsung/clk-gs101.c:2446–2464`), der Domänentreiber schreibt `PLL_CON3` eingeschaltet zurück (`K/drivers/pmdomain/samsung/exynos-pm-domains.c:79, 382–393`). Ergebnis ist in beiden Fällen: PLL läuft, solange die Domäne an ist, und ist stromlos, wenn sie aus ist. **Keine Abweichung in Verhalten oder Strom.** Einziger denkbarer Unterschied wäre „Domäne an, aber kein Takt gebraucht“ – das gibt es weder bei Android noch bei uns als Dauerzustand (Domäne an = Rolle aktiv).

**Schienen-Gerät [B]:** Androids `sub_pd_hsi0` hat zwar `power-domains = <&pd_hsi0>` (`D/gs101.dtsi:347–351`), der Treiber macht im Probe aber nur `pm_runtime_enable()` ohne je eine Referenz zu nehmen (`A/drivers/soc/google/exynos-pd_hsi0.c:199–206`) – das Gerät ist dauernd „ruhend“ und hält die Domäne nie. Die Regler schaltet der Domänentreiber über direkte Funktionsaufrufe. Unser `google,gs101-pd-hsi0-supplies` ohne `power-domains` (`gs101-pixel-common.dtsi:1402–1408`) verhält sich gleich: Stimmen beim Anmelden nach dem Zustand der Domäne, danach An/Aus mit der Domäne in Androids Reihenfolge (`exynos-pm-domains.c:510–531, 554, 600`). **Keine Abweichung in Verhalten oder Strom**; der Grund für das Weglassen (fw_devlink/CMU-Probe im `__init`) steht als Stolperfalle in `CLAUDE.md`.

Beides bleibt als begründete Abweichung im Ledger; keine Arbeit nötig.

---

## (d) INT-PM-QoS ≥ 200 MHz bei aktiver USB-Rolle

**Android [B]:** `usb-pm-qos-int = <200000>` (`D/gs101.dtsi:653`). `dwc3_exynos_otg_init()` legt eine Anforderung der Klasse `PM_QOS_DEVICE_THROUGHPUT` an (`A/drivers/usb/dwc3/dwc3-exynos-otg.c:707–715`), `dwc3_exynos_set_role()` setzt sie bei Rolle ≠ `none` auf 200000 und sonst auf 0 (`:146–151`). `PM_QOS_DEVICE_THROUGHPUT` ist die Mindestfrequenz des devfreq-Reglers INT (`D/gs101.dtsi:896–902`), dessen Leerlaufstufe auf B0 100 MHz ist (`D/gs101-b0.dts:17–20`: Start/Vorgabe/Suspend/Minimum 100000). Sinn: Der Bus soll bei aktiver USB-Verbindung nicht auf 100 MHz fallen.

**Bei uns [B]:** INT wird von `gs101_mif` über den ACPM-Takt `GS101_CLK_ACPM_DVFS_INT` gesetzt (`K/drivers/soc/samsung/gs101-mif.c:320–342`, `K/include/dt-bindings/clock/google,gs101-acpm.h:12`). Die Abbildung hält INT **immer ≥ 200 MHz** (`INT_BASIS_KHZ`, `gs101-mif.c:57, 104–112`; Kommentar `:22–27`: Androids 100-MHz-Stufe ist bei uns ungeprüft). Damit ist Androids USB-Anforderung dauernd übererfüllt – **kein Fehlerbild, kein Handlungsbedarf**.

**Gegenstück, falls die 100-MHz-Stufe je eingeführt wird (dann Pflicht, vorher nicht):**
- Vorbild: `A/drivers/usb/dwc3/dwc3-exynos-otg.c:146–151, 707–715`.
- Ziel: in `gs101-mif.c` neben den MIF-Quellen eine INT-Mindestanforderung (`gs101_int_anfordern(quelle, khz)`, neue Quelle `GS101_INT_USB` in `K/include/linux/soc/samsung/gs101-mif.h`), in `mif_setzen()` `intz = max(mif_int_zu(ziel), int_anf_max)`; Aufruf aus `dwc3_usb_role_switch_set()` an derselben Stelle wie „Rolle hält wach“ (`K/drivers/usb/dwc3/drd.c:476–488`): 200000 bei Rolle ≠ `none`, 0 bei `none`.
- Risiko: keins über das der 100-MHz-Stufe selbst hinaus (die birgt das Reset-Risiko aus r189). Abnahme: `…/gs101_mif/parameters/stand` zeigt INT 200 MHz mit Kabel, 100 MHz ohne.
- Strom [V]: Android spart ohne USB gegenüber uns die Differenz INT 100 ↔ 200 MHz im wachen Leerlauf – das ist eine Abweichung des Speichertakt-Treibers, nicht von USB.

`idle-ip` (`exynos_update_ip_idle_status`, `A/drivers/usb/dwc3/dwc3-exynos.c:1230–1231, 1429, 1454`) hat bei uns kein Gegenstück und braucht keins, solange es kein Android-artiges SICD-Idle-IP-Gating gibt.

---

## (e) Eingangsstromgrenze (ICL)

### e.1 Android [B]

Kette: Quellen stimmen in der Wahl `USB_ICL_PROTO` ab (Rangfolge nach `T/usb_icl_voter.h:20–28`: `BC12_SDP` < `USB_SUSPEND_UNCFG` < `DEAD_BATTERY` < `USB_CONFIGURED` < `USB_SUSPEND` < `BC12_CDP_DCP` < `USB_ICL_TYPEC` < `USB_ICL_PD`; `T/usb_psy.c:573–585, 666–669` – dass der höhere Rang gewinnt, ist aus der Aufzählung und den Kommentaren geschlossen, der Vergleicher von gvotable liegt nicht in `quellen/` [V]) → Minimum mit der Thermik-Stimme (`USB_ICL_COMBINED`, `:622–632`) → `USB_ICL` (Minimum, weitere Stimmen: `B/google_charger.c:3447–3470` Eingang sperren/Benutzer, `B/overheat_mitigation.c:175–203`, `T/usbc_cooling_dev.c:187–231`, `T/tcpci_max77759.c:419–497`) → `usb`.`CURRENT_MAX` → Lader `gcpm` (`chg-psy-name`, `D/gs101-common-typec.dtsi:113`; `T/usb_psy.c:170–187`) → `max77759_chgin_set_ilim_max_ua()` (`B/max77759_charger.c:1445–1473`): `CHG_CNFG_09.CHGIN_ILIM` = `0x04 + (µA − 125000)/25000`, über 3,2 A 0x7f, bei 0 Eingang gesperrt.

| Quelle | Android: Grenze | Beleg |
|---|---|---|
| SDP, erkannt, nicht aufgezählt | 100 mA | `SDP_HS_CONN_UA`, `T/usb_psy.c:35, 303–306` |
| SDP, USB 3 verbunden | 150 mA | `SDP_SS_CONN_UA`, `:37, 234–240` |
| SDP, konfiguriert | 500 mA (HS) / 900 mA (SS) | `:36, 38, 241–247`; vom Gadget über `INPUT_CURRENT_LIMIT` (`:438–446`) |
| SDP, Bus-Suspend | 2,5 mA | `:34, 216–227` |
| SDP ohne Aufzählung nach Wecker (600 s / 5 s) | wie DCP | `:57–58, 790–801` |
| CDP | 1500 mA, 3 s nach der Erkennung | `CDP_DCP_ICL_UA`, `BC_VOTE_DELAY_MS`, `:32, 42, 298–302, 456–459` |
| DCP | sofort 500 mA, nach 3 s 1500 mA | `expedite_connect`, `:274–287, 452–454` |
| unbekannt / nichts erkannt | alle BC-Stimmen aus → 0 (Eingang gesperrt), außer „leerer Akku“ | `:307–317, 645–651` |
| leerer Akku (früh nach dem Start) | 500 mA, bis USB konfiguriert ist oder der Akkutreiber freigibt (spätestens 45 min) | `DEAD_BATTERY_UA`, `:39, 258–263, 676–696, 936–944`; `B/google_charger.c:1339–1365` |
| Typ-C Rp-Default | tcpm meldet 0 → **wird ignoriert**, BC1.2 entscheidet | `T/tcpci_max77759.c:2449–2455` |
| Typ-C Rp-1,5 A / Rp-3,0 A (ohne PD) | 1500 / 3000 mA (über die Stimme `USB_ICL_PD`), wegen `slow-charger-loop` zuerst 500 mA | `T/tcpci_max77759.c:2443–2467, 2471–2511`; `D/gs101-common-typec.dtsi:129` |
| PD | ausgehandelter Strom; Senken-PDOs 5 V/3 A, 9 V/2,2 A, PPS 5–11 V/3 A | `D/gs101-common-typec.dtsi:142–148` |
| Abziehen eines ≥ 1,5-A-Netzteils | Entprellen mit 500 mA | `T/tcpci_max77759.c:2488–2497` |
| Wärme am Stecker / Überhitzung | zusätzliche Minimum-Stimmen | `T/usbc_cooling_dev.c`, `B/overheat_mitigation.c` |

### e.2 Bei uns [B]

`psy_work_item()` (`K/drivers/power/supply/max77759_charger.c:594–657`): liest `CURRENT_MAX` und `ONLINE` von `tcpm-source-psy`; ist beides ≠ 0 → `CHGIN_ILIM` setzen (`:347–359`, gleiche Skala wie Android: 100 mA + 25 mA je Schritt ab 0x3, `:69–72`) und Modus „Lader + Buck“; sonst **Modus aus** (`:629–631`). tcpm: `current_limit` aus Rp (`tcpm.c:1268–1291`), bei Rp-Default 0, weil tcpci kein `get_current_limit` hat (kein Treffer in `tcpci.c`/`tcpci_maxim_core.c`); mit `slow-charger-loop` zuerst höchstens 500 mA (`tcpm.c:5800–5804`, `PD_P_SNK_STDBY_MW` 2500 mW), in `SNK_READY` der volle Rp-Wert (`:5994–5995`). PD ist per `pd-disable` abgeschaltet (`gs101-pixel-common.dtsi:834–839`; der Kommentar dort stammt aus dem Upstream-Baum).

| Quelle | Android | bei uns | Folge |
|---|---|---|---|
| **PD-Netzteil** | 9 V/2,2 A (≈ 20 W) bzw. PPS | **kein PD**: nur der Rp-Wert bei 5 V, also 7,5 W oder 15 W | **Ladezeit: etwa halbe bis ein Drittel der Leistung** |
| Rp-3,0 A ohne PD | 3000 mA | 3000 mA | gleich |
| Rp-1,5 A ohne PD | 1500 mA | 1500 mA (so im Logbuch 2026-10-12: „5 V/1,5 A Type-C“) | gleich |
| **Rp-Default + DCP** (altes Ladegerät, A→C) | 500 → 1500 mA | **0 → Lader aus** | **lädt laut Code nicht** |
| **Rp-Default + CDP** | 1500 mA | **0 → Lader aus** | **lädt laut Code nicht** |
| **Rp-Default + SDP** (Rechner, A→C) | 100 / 500 / 900 mA | **0 → Lader aus**; USB-Daten laufen trotzdem | **lädt laut Code nicht**, Akku entlädt sich am Kabel |
| SDP an Rp-1,5/3,0 (Rechner C→C) | Rp-Wert (Rang über BC1.2) | Rp-Wert | gleich |
| Bus-Suspend / nicht konfiguriert | 2,5 mA / 100 mA (nur wenn BC1.2 entscheidet) | – | ohne Belang, solange Rp-Default bei uns 0 ist |
| leerer Akku | 500 mA | – | ohne Belang (Bootloader lädt vor dem Start) [V] |
| Wärme-Stimmen | ja | **keine** | Sicherheit: bei heißem Stecker keine Drosselung des Eingangs |
| AICL (Quelle bricht ein) | Interrupt ausgewertet, Meldung (`B/max77759_charger.c:2719–2744`, `T/tcpci_max77759.c:3261–3299`) | Interrupt nur als Ereignis (`max77759_charger.c:485–491`) | nur Anzeige |

**Sicherheit auf der Eingangsseite:** Wir ziehen nie mehr, als die Quelle per Rp zusagt – in diesem Punkt gibt es keine gefährliche Abweichung. Eine Portierung muss das erhalten: 1500 mA nur bei erkanntem CDP/DCP, 100 mA bei SDP bis zur Konfiguration.

**Nebenbefund Akkuseite (sicherheitsrelevant, außerhalb des Auftrags):** Der Mainline-Lader lädt fest mit 4,30 V / 2,27 A (`max77759_charger.c:27–28, 556–559`; der Lader-Knoten hat kein `monitored-battery`), ohne Temperaturtabelle. Android begrenzt nach Temperatur und Spannung (`D/gs101-raviole-battery.dtsi:22–31`: 0–10 °C höchstens 30 % C, ab 48 °C 30 % bzw. 0; Stufen bis 4,45 V). Ob die JEITA-Schaltung des Chips das abfängt, ist ungeprüft [V]. Eigene Aufgabe.

### e.3 Plan

**Schritt E0 – lesen (klärt den Rp-Default-Befund, kein neuer Kernel).** Handy mit A→C-Kabel an Rechner oder altes Ladegerät: `cat /sys/class/power_supply/tcpm-source-psy-5-0025/{online,current_max}`, `cat /sys/class/power_supply/max77759-charger/{online,status,input_current_limit}`, `tools/lader/lader.py status`. Erwartet laut Code: `current_max` 0, Lader-Modus „aus“, Akkustrom negativ. Trifft das nicht zu, ist die Analyse an dieser Stelle falsch und (e) neu zu bewerten.

**Schritt E1 – Stromwahl aus BC1.2 (zusammen mit A2).**
- Vorbild: `set_bc_current_limit()` (`T/usb_psy.c:289–324`), `expedite_connect()` (`:274–287`), `set_sdp_current_limit()` (`:203–268`), Regel „Rp-Default-0 ignorieren“ (`T/tcpci_max77759.c:2449–2455`).
- Ziel: Netzteil `usb` aus A2 berechnet `CURRENT_MAX` = Rp-Wert von tcpm, wenn ≠ 0, sonst nach BC1.2-Typ (SDP 100 mA bzw. der vom Gadget gemeldete Wert, CDP 1500 mA nach 3 s, DCP 500 mA sofort/1500 mA nach 3 s, unbekannt 0). `K/drivers/power/supply/max77759_charger.c`: `psy_changed()`/`psy_work_item()` hören zusätzlich auf `usb` und nehmen dessen `CURRENT_MAX`, wenn tcpm 0 meldet und `ONLINE` gesetzt ist. Die Rangfolge der acht Stimmen lässt sich ohne gvotable als feste Auswahl schreiben; Androids Wärme-Stimmen bleiben offen (Ledger).
- Für SDP 500/900 mA: `usb-psy-name = "usb";` an `usbdrd31_dwc3` (`gs101-pixel-common.dtsi:1247–1259`), Mainline-dwc3 meldet dann `vbus_draw` (`K/drivers/usb/dwc3/core.c:2177–2241`).
- Risiko: zu hoher Strom an schwacher Quelle bei Fehlerkennung (DCP statt SDP) – die 3 s Verzögerung und der Start mit 500 mA sind Androids Schutz, mitübernehmen. Rückfall: Schalter `bc12=0` (dann wie heute 0 an Rp-Default).
- Abnahme: A→C am Rechner: `input_current_limit` 100 mA → nach Aufzählung 500 mA (USB 2) bzw. 900 mA; altes Ladegerät: 500 mA → nach 3 s 1500 mA, Akkustrom positiv; C→C unverändert.

**Schritt E2 – PD einschalten (eigenes Paket, größter Gewinn bei der Ladezeit).**
- Vorbild: Androids Stecker-Knoten ohne `pd-disable` (`D/gs101-common-typec.dtsi:119–148`); Spannungsvorgabe an den Lader über `VOLTAGE_MAX` (`T/tcpci_max77759.c:2499–2504`).
- Ziel: `pd-disable` und `typec-power-opmode` aus `gs101-pixel-common.dtsi:834–839` entfernen. Vorher klären, worauf sich der Upstream-Kommentar bezieht („Until bootloader is updated to set those two when console is enabled“ – vermutlich die SBU-/UART-Umschaltung, vgl. Bootloader-Zeile `tcpci_max77759.conf_sbu=0`, `logbuch.md:69`) [V], und ob der Mainline-Lader bei 9 V etwas einstellen muss (Android setzt nur die Meldung; die Eingangsregelung macht der Chip) [V].
- Risiko: mittel – 9 V am Eingang, Rollentausch (dual-role), Hard-Reset-Pfade schreiben die Register neu (`tcpci_maxim_core.c:290–292, 394–397`); mit HSI0-Runtime-PM ungetestet. Nur mit dem Nutzer am Handy, zuerst an einem PD-Netzteil ohne Daten.
- Abnahme: `tcpm-source-psy`: `usb_type` `[PD]`, `voltage_now` 9 V, `current_max` 2,2 A; Ladeleistung am Akku-Gauge; zehnmal umstecken; s2idle/deep am PD-Netzteil.

---

## (f) Bekannte Auffälligkeiten

### f.1 „Ausschalten am Kabel: Gerät startet nach ~30 s von selbst“

**Bootloader [B]:**
- Es gibt den Befehl `fastboot oem off-mode-charge <0|1>` (Behandler `BL/:31305–31332`, Texte „off_mode_charge <0|1>“, „failed to set off mode charge“).
- Beim Start: Ist der Boot-Modus leer oder „normal“ **und** liefert die Prüfung „off-mode-charge eingeschaltet und Lader angeschlossen“ wahr (`BL/:119500–119530`, Text „off-mode charge is not enabled“ im anderen Zweig), setzt der Bootloader den Modus auf **`charger`** (`BL/:118722–118730`) und übergibt ihn zusammen mit `serialno`, `bootreason`, `slot_suffix` (`BL/:118705–118757`, Protokolltext „bootmode: %s“).
- In den Modi `recovery` und `charger` ändert der Bootloader außerdem den TCPC-Knoten im Gerätebaum (`BL/:192–200`, Pfade `/hsi2c@10D50000/max77759tcpc…`) – was genau, ist nicht ausgewertet [V: Senke-only].

**Android [B/V]:** Der Kernel kennt den Modus (`T/tcpci_max77759.c:196–197, 1582–1585`: im Modus `charger` wird bei VBUS ein CC-Ereignis nachgeschoben). Die Benutzerseite startet bei `androidboot.mode=charger` nicht das System, sondern nur die Ladeanzeige (`on charger`; in der Bestandsaufnahme `docs/suspend/2026-11-21-android-kernel-bestandsaufnahme.md:254` vermerkt: Kerne 1–3 und 5–7 offline, SICD an). Dass das Handy bei gestecktem Lader nach dem Ausschalten wieder anläuft, ist also **auch unter Android so** – es zeigt dann nur das Akkusymbol statt hochzufahren. Ursache des Wiederanlaufs ist die Hardware (PMIC startet bei anliegendem VBUS) [V]; ein Software-Schalter dagegen ist im Bootloader nicht zu sehen (mit `off-mode-charge 0` startet er lediglich normal statt im Lademodus).

**Bei uns [B]:** Die Bootloader-Zeile enthält `bootconfig` (`logbuch.md:69`), der Kernel ist aber mit `# CONFIG_BOOT_CONFIG is not set` gebaut (`pmaports/device/testing/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64:234`). Bei Boot-Header 4 stehen die `androidboot.*`-Angaben im bootconfig-Anhang der Ramdisk, nicht auf der Kernel-Zeile [V – Android-Konvention; am Gerät zu lesen]. pmOS sieht den Modus also nicht und fährt normal hoch.

**Abbildung auf pmOS (sinnvoll, klein):**
1. Kernel-Config `CONFIG_BOOT_CONFIG=y`; lesen: `cat /proc/bootconfig` nach Start per Taste gegen Start durch Einstecken (erwartet `androidboot.mode = "charger"` nur im zweiten Fall). Risiko: gering (ein fehlerhafter Anhang gibt nur eine Warnung); der Schlüsselname ist [V].
2. Gerätepaket: früher Dienst `oriole-lademodus` (vor `greetd`), der bei Modus `charger` in ein eigenes Ziel wechselt: kein Phosh, WLAN/BT aus, CPU-Kerne wie Android offline, Display kurz mit Ladestand, dann aus; Power-Taste lang → `systemctl isolate graphical.target` (oder Neustart); Kabel ab → `systemctl poweroff`. Vorbild für die Kern-/SICD-Einstellungen: Androids `on charger` (noch per REA aus `init.gs101.rc` zu belegen – liegt nicht in `quellen/`).
3. Abnahme: Ausschalten am Kabel → Handy kommt nach ~30 s im Lademodus hoch (kein Phosh, USB-SSH nur falls gewollt), Power lang → normaler Start; Ausschalten ohne Kabel → bleibt aus; Einstecken im ausgeschalteten Zustand → Lademodus.
4. Risiko: Fehlerkennung des Modus sperrt den normalen Start → Notschalter (Datei `/etc/oriole-lademodus-aus` bzw. `systemctl mask`), `oriole-testboot`/Kaltstart-Rettung beachten (im Lademodus darf die Rettung nicht „kein USB“ als Fehler werten).

Wer das Wiederanlaufen ganz vermeiden will, kann es nach heutigem Wissen nicht per Software – das wäre keine Android-Entsprechung.

### f.2 „Aufwachen per USB (Kabel stecken) aus dem Schlaf“

**Android [B]:** Weckquelle ist der **TCPC-Interrupt** `gpa8-2` (`D/gs101-common-typec.dtsi:110–111, 201–207`): `enable_irq_wake()` gleich beim Anfordern (`T/tcpci_max77759.c:2262–2282`), `device_init_wakeup()` (`:3711`), und der Behandler hält das System 10 s wach (`pm_wakeup_event(…, PD_ACTIVITY_TIMEOUT_MS)`, `:60, 1891, 2242, 2255`). Zusätzlich ist der Lader-Interrupt Weckquelle (`B/max77759_charger.c:3156–3171`, CHGIN/AICL/WCIN/BAT frei, `:2777–2787`) und der SDP-Wecker (`T/usb_psy.c:803–811`).

**Bei uns [B]:** Der TCPC-Interrupt ist Weckquelle: `devm_device_init_wakeup()` (`K/drivers/usb/typec/tcpm/tcpci_maxim_core.c:548`), `enable_irq_wake()` im Suspend (`:567–576`), `pm_wakeup_event()` im Behandler (`:437`), Pin `gpa8-2` (`gs101-pixel-common.dtsi:784`), Weckmaske über `gs101_wkup_irq_set_wake` (`K/drivers/pinctrl/samsung/pinctrl-exynos.c:478–522`). Der Lader-Interrupt (MFD `K/drivers/mfd/max77759.c`, `gpa8-3`) ist **keine** Weckquelle (kein `enable_irq_wake`) – nicht nötig, weil VBUS/CC schon über den TCPC wecken.

**Stand:** bestanden am 2026-10-18 im s2idle (`docs/offene-tests.md:52`, `logbuch.md:852`). Die Tabellenzeile S.1 in `CLAUDE.md` nennt „Aufwachen per USB“ noch als offen – veraltet. Wirklich offen: dieselbe Probe **im deep und mit abgeschalteter HSI0** (Plan Schritt 7 nennt sie als Abnahme; im Ledger steht kein Ergebnis) und nach der BC1.2-Portierung (Vendor-Alerts dürfen im Schlaf nicht dauernd wecken – `suspend_stats`/`wakeup_sources` prüfen).

---

## Übersicht: Arbeitspakete

| Nr. | Paket | Vorbild | Ziel bei uns | Risiko | Abnahme |
|---|---|---|---|---|---|
| E0/A0 | Lesen: Rp-Default-Fall, BC-Register | – | nur sysfs, I²C lesend | keins | Werte wie in (e) E0 und (a) A0 |
| A1 | Vendor-Alert + Register | `T/bc_max77759.h`, `T/tcpci_max77759.c:815–820, 1939–1958, 2143–2150` | `tcpci_maxim.h`, `tcpci_maxim_core.c:60–118, 310–405` | Interrupt-Sturm | Protokoll je Anstecken, keine Mehrweckungen |
| A2+E1 | BC1.2-Baustein, Netzteil `usb`, Stromwahl | `T/bc_max77759.c`, `T/usb_psy.c:203–324, 447–460`, `T/tcpci_max77759.c:2443–2467` | neu `maxim_bc12.c`; `max77759_charger.c:594–676`; DT `usb-psy-name` | Fehlerkennung → zu viel Strom | `usb_type`, `input_current_limit` je Quelle |
| A3 | Datenpfad-Tor | `T/tcpci_max77759.c:1067–1164, 2592–2660, 2735–2771, 3183–3221` | `tcpci_maxim_core.c` (eigener Rollenschalter), DT-Graph | USB-SSH weg bei Fehlerkennung; Kaltstart | Ladegerät → `hsi0 off-0`; Rechner → SSH; Kaltstarts |
| E2 | PD einschalten | `D/gs101-common-typec.dtsi:119–148` | `gs101-pixel-common.dtsi:834–839` | mittel (9 V, Rollentausch) | 9 V/2,2 A, Zyklen, Schlaf |
| B | Nachlauf 200 ms | `A/…/dwc3-exynos.c:1306`, `…-otg.c:454–466` | `dwc3-exynos.c:158–161` | Kern ruht nicht | `hsi0 off-0` < 1 s, Zähler „übersprungen“ |
| F1 | Lademodus | `BL/:118722–118730`, Android `on charger` | Config `BOOT_CONFIG`, Gerätepaket-Dienst | Start gesperrt bei Fehlerkennung | drei Fälle aus f.1 |
| C, D | nur Ledger | – | – | – | – |

## Offene Punkte / Vermutungen

- [V] Rangrichtung der Android-Stimmen (höherer Aufzählungswert gewinnt) – gvotable-Quelle fehlt in `quellen/`.
- [V] Der Chip stellt die D+/D−-Schalter nach der BC1.2-Erkennung selbst (unser USB läuft ohne Schreibzugriff auf 0x93).
- [V] Nach `fastboot boot` bzw. Kaltstart mit gestecktem Kabel liegt das BC1.2-Ergebnis schon vor und muss beim Probe gelesen werden.
- [V] Rp-Default: Lader aus – aus dem Code zwingend, am Gerät nicht gesehen (E0).
- [V] `androidboot.mode` kommt per bootconfig; Ursache des Wiederanlaufs ist der PMIC.
- [V] Bedeutung des Upstream-Kommentars zu `pd-disable`.
- Nicht untersucht: Androids `init`-Abschnitt `on charger` (liegt nicht in `quellen/`), `google_cpm`/PPS-Direktladen (`pca9468`), drahtloses Laden, Host-Modus mit BC1.2 (Android schaltet BC1.2 vor „Daten an“ ab).
