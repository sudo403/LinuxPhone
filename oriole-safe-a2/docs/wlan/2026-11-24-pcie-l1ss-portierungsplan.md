# PCIe-WLAN: ASPM L1 / L1-Substates wie Android – Portierungsplan

Stand 2026-11-24, nur aus dem Quelltext erarbeitet (kein Gerätezugriff, kein Code geändert). Anlass: Messung
`docs/suspend/2026-11-24-odpm-deep-zerlegung.md` (WLAN verbunden kostet wach rund 75 mA: 272 gegen 196 mA nach
`rmmod bcmdhd4389`). Bezug: Bestandsaufnahme `docs/suspend/2026-11-21-android-kernel-bestandsaufnahme.md` (Tabelle PCIe,
Rang 11), `docs/suspend/2026-11-24-cpd-sicd-leerlauf-plan.md` (2.4).

Kennzeichnung: **[B]** = aus dem Quelltext belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen.

Pfade: `A/` = `quellen/soc/gs/drivers/pci/controller/dwc-whi/`, `D/` = `quellen/devices-gs101/dts/`,
`K/` = `linux-k4/`, `KP/` = `linux-k4/drivers/pci/controller/dwc/`, `W/` = `bcmdhd/` (Zweig `oriole`).

## 0. Kurzfassung

- Android verwaltet ASPM am WLAN-Kanal **vollständig von Hand** im RC-Treiber: `exynos_pcie_rc_set_l1ss()` schreibt für
  `EP_BCM_WIFI` in fester Reihenfolge die L1SS-/LTR-/LNKCTL-Register von RC und Chip. Der PCI-ASPM-Kern des Kernels
  ist daran nicht beteiligt. Eingeschaltet wird ASPM L1 samt allen vier Substates (ASPM L1.1/L1.2, PCI-PM L1.1/L1.2),
  kein L0s.
- **Einziger Aufrufer ist bcmdhd** (`PCIE_L1SS_CTRL_WIFI`): an nach dem Firmware-Start und nach jedem Resume, aus vor
  jedem Suspend und beim Stoppen. Der RC-Treiber schaltet L1ss in dieser Treiberfassung nie von selbst ein.
- Im Port fehlen vier Dinge: (1) die Registerfolge selbst samt ID-Logik, (2) der **I/A-Sequenzer** (Hardware-Ablauf
  für den L1.2-Ausstieg, in C.1 bewusst weggelassen), (3) zwei RC-Einstellungen (`0xB44 = 0xEA`, ASPM-Fähigkeit nicht
  ausblenden, L1SS-Fähigkeit nicht vom DW-Kern löschen lassen), (4) die Abgrenzung gegen den ASPM-Kern von 7.3.
  PHY/PCS-Werte für L1.2, CLKREQ#-Pin, ELBI-Grundeinstellungen sind schon wie bei Android vorhanden.
- Empfehlung: **Androids Weg** (Register direkt, gleiche Reihenfolge und Werte), der Upstream-ASPM-Kern wird mit
  `pcie_aspm=off` stillgelegt. Begründung in Abschnitt 5.3.
- **Wichtige Einordnung:** Android hat zusätzlich `DHD_PCIE_RUNTIMEPM` (`MAX_IDLE_COUNT=5`): der Bus geht im Leerlauf
  in D3 und der Link ganz aus. L1ss deckt bei Android nur die kurzen Pausen dazwischen ab. Wie viel der 75 mA L1ss
  allein holt, steht nicht in den Quellen [V]. Runtime-PM ist ein getrennter zweiter Schritt (Abschnitt 4).
- Umfang: rund 350–400 Zeilen in 8 Dateien, bcmdhd unverändert. Alles hinter dem Schalter `pcie_gs101.l1ss`
  (Vorgabe zunächst aus).

## 1. Was Android tut

### 1.1 Gerätebaum

| Eigenschaft `pcie_1` | Wert | Beleg | Bedeutung für L1ss |
|---|---|---|---|
| `use-l1ss` | `"true"` | `D/gs101-common.dtsi:366–377` (Vorgabe `"false"`: `D/gs101-pcie.dtsi:89`) | ohne sie lehnt `exynos_pcie_rc_l1ss_ctrl` mit `-EINVAL` ab (`A/pcie-exynos-rc.c:4271–4275`) |
| `ep-device-type` | `EP_BCM_WIFI` | `D/gs101-common.dtsi:374` | wählt den WLAN-Zweig in `set_l1ss` und erlaubt `l1_exit` |
| `use-ia` | `"true"` | `D/gs101-common.dtsi:370` | I/A-Sequenzer wird programmiert (1.5) |
| `use-sicd` | `"true"` | `D/gs101-common.dtsi:369` | idle-ip, siehe Abschnitt 4 |
| `use-nclkoff-en` | nicht gesetzt | kein Treffer in `D/` | und selbst gesetzt wirkungslos: `NEED_NCLKOFF` ist auf gs101 nie definiert (`A/pcie-exynos-rc.c:2085–2105`) |
| `pinctrl-names` | nur `"active"` | `D/gs101-pcie.dtsi:70–71`, `D/gs101-common-wlan.dtsi:46–47` | kein Zustand „idle“ (Treiber: „No idle pin state (but it's OK)“, `A/pcie-exynos-rc.c:2038–2044`) |
| `reg` „ia“ | `0x14500000 0x1000` | `D/gs101-pcie.dtsi:63–64` | Registerbereich des I/A-Sequenzers |

### 1.2 Link-Aufbau (vor L1ss)

Diese Einstellungen macht Android bei jedem `exynos_pcie_rc_poweron` – sie sind die Voraussetzung, nicht das Einschalten:

| Schritt | Register / Wert | Beleg Android | Port |
|---|---|---|---|
| PHY: Verzögerung beim L1.2-Eintritt | PMA `0x450 = 0x20` | `A/pcie-exynos-gs101-rc-cal.c:168` | da (`KP/pcie-gs101-cal.c:94`) |
| PHY: Referenztakt-Quelle | PMA `0x5B0 = 0x34` | `…rc-cal.c:167` | da (`cal.c:93`) |
| PCS: „ERIO CLK gating“ bei L1.2 | PCS `0x008` Bits 5:4 = `01` (`PHY_PCS_REFCLK_EN` gesetzt, `PHY_PCS_REFCLK_GATE_L12` gelöscht; Namen `A/pcie-exynos-rc.h:278–279`) | `…rc-cal.c:290–294` | da (`cal.c:184`) |
| PCS: L2-Eintritt/-Verzögerung | PCS `0x154 = 0x700D5`, `0x150 = 0x300FF`, `0x170 = 0x40` | `…rc-cal.c:276–288` | da (`cal.c:181–183`) |
| **I/A-Sequenzer** | 39 Schreibzugriffe, siehe 1.5 | `A/pcie-exynos-rc.c:2530–2655`, Aufruf `:2670` | **fehlt** |
| L1-Ausstieg in Hardware-Modus, NAK | ELBI `0x3BC |= APP_REQ_EXIT_L1_MODE | L1_REQ_NAK_CONTROL_MASTER` | `:3189–3192` | da (`KP/pcie-gs101-drv.c:243`) |
| Q-Channel | ELBI `0x3A8`: PMU/APB/AXI-Gating-Felder gelöscht (ip-ver 0x984500 ≥ 0x889500) | `:3195–3203` | da (`drv.c:245`) |
| NAK bei anstehendem AXI | ELBI `0x474 = 1` | `:3205–3208` | da (`drv.c:246`) |
| DBI weckt nicht aus L1 („use aux_clk in L1.2“) | ELBI `0x1078 = 1` | `:3210–3213` | da (`drv.c:247`) |
| LNKCAP | L1-Exit-Latenz 64 µs, Geschwindigkeit; **ASPM-Feld bleibt wie die Hardware es meldet** | `:2742–2748` | **weicht ab:** ASPM-Feld wird gelöscht (`drv.c:263–271`) |
| AUX-Takt 26 MHz | DBI `0xB40 = 0x1A` | `:2750–2751` | da (`drv.c:273`) |
| **Dauer L1.2/L1.2-Eintritt** | DBI `0xB44 = 0xEA` (`PCIE_L1_SUBSTATES_OFF`, `A/pcie-exynos-rc.h:175–176`) | `:2753–2754` | **fehlt** |
| OSCCLK-Auto-Gating nach dem Aufbau wieder an | CMU_HSI2 `0x14400800` Bit 28 | `:3540–3553` | da (`drv.c:448`) |

Keine L1-Eintrittsverzögerung für WLAN: `PCIE_ACK_F_ASPM_CONTROL` (0x70C) schreibt Android nur im Modem-Zweig
(`A/pcie-exynos-rc.c:3926–3933`) [B].

### 1.3 `exynos_pcie_rc_set_l1ss()` für `EP_BCM_WIFI`

Einschalten (`A/pcie-exynos-rc.c:3960–4045`), alles unter `conf_lock`, in dieser Reihenfolge:

| Nr. | Seite | Register | Wert | Bedeutung |
|---|---|---|---|---|
| 1a | RC | DBI `0x1A0` (L1SS CTL2), ganz geschrieben | `0x69` | T_POWER_ON 130 µs (Skala 10 µs × 13) |
| 1b | RC | DBI `0xB44` | `0xEA` | Kommentar Android: T_POWER_OFF, T_L1.2, T_PCLKACK |
| 1c | RC | DBI `0x70+0x28` (DEVCTL2), lesen/ODER | `PCI_EXP_DEVCTL2_LTR_EN` | LTR-Mechanismus an |
| 1d | RC | DBI `0x19C` (L1SS CTL1), lesen/ODER | `0x40A00000 | 0x2000 | 0xF` | LTR_L1.2_THRESHOLD 160 × 1024 ns, T_COMMON `|= 0x20` (Kommentar: mit Vorgabe 0xA wirksam 42 µs), alle vier Substates an |
| 2a | EP | Config `0x24C` (L1SS CTL2), ganz | `0x69` | T_POWER_ON 130 µs |
| 2b | EP | Config `0x1B4` (LTR Max Snoop/No-Snoop), ganz | `0x10031003` | je 3 × 2^20 ns ≈ 3 ms |
| 2c | EP | Config `0xD4` (DEVCTL2), lesen/ODER | `LTR_EN` | |
| 2d | EP | Config `0x248` (L1SS CTL1), lesen/ODER | `0x40A00000 | 0xA00 | 0xF` | Schwelle wie RC, `WIFI_COMMON_RESTORE_TIME`, alle vier an |
| 3 | RC | DBI `0x80` (LNKCTL), ASPMC löschen, dann ODER | `CCC | ASPM_L1` | nur L1, kein L0s |
| 4 | EP | Config `0xBC` (LNKCTL), Bits 1:0 löschen, dann ODER | `WIFI_CLK_REQ_EN (Bit 8) | WIFI_USE_SAME_REF_CLK (Bit 6) | ASPM L1 (0x2)` | CLKREQ#-Freigabe am Chip |

Registernamen und Werte: `A/pcie-exynos-rc.h:140–158` (RC), `:233–264` (EP). Die EP-Offsets sind bei Android fest
verdrahtet (PCIe-Cap bei 0xAC, LTR-Cap bei 0x1B0, L1SS-Cap bei 0x240) [B]; ob der BCM4389 mit unserer Firmware sie
dort hat, ist am Gerät zu prüfen [V].

Ausschalten (`:4169–4207`), umgekehrt: (1) EP `0xBC` Bits 1:0 löschen (CLKREQ-Freigabe und CCC bleiben stehen, die
Zeile ist auskommentiert), (2) RC LNKCTL ASPMC löschen, (3) EP `0x248 &= ~0xF`, (4) RC `0x19C &= ~0xF`.
LTR, Schwellen und T_POWER_ON bleiben stehen.

### 1.4 ID-Zustandslogik und Aufrufer

`l1ss_ctrl_id_state` ist eine Bitmaske der **Sperrer**; 0 = L1ss erlaubt. Startwert 0 (`A/pcie-exynos-rc.c:5271`).

| Fall | Verhalten | Beleg |
|---|---|---|
| Link nicht oben (`state != STATE_LINK_UP` oder `atu_ok == 0`) | nur Bit setzen/löschen, Rückgabe `-1`, keine Register | `:3853–3866` |
| `enable`, Link oben | Bit löschen; ist die Maske danach 0, wird die Einschaltfolge **immer** geschrieben (auch wenn schon an) | `:3882–3886` |
| `disable`, Link oben | war die Maske 0: Bit setzen und Ausschaltfolge; sonst nur Bit setzen | `:4131–4135` |
| `use-l1ss` nicht „true“ | `-EINVAL`, keine Wirkung | `:4271–4275` |

Ein „später nachholen“ gibt es nicht: `set_l1ss` hat außer `exynos_pcie_rc_l1ss_ctrl` keinen Aufrufer,
`poweron` ruft es nicht (`:3372–3562`) [B]. Nach jedem Link-Aufbau (PERST#, Resets) sind die Register also aus,
bis bcmdhd wieder einschaltet.

| Aufrufer | ID | Wann | Beleg |
|---|---|---|---|
| bcmdhd `dhd_bus_start` | `WIFI`, an | nach Firmware-Download und Sync (JIRA-Hinweis: früher eingeschaltet → Link-Abbruch) | `W/dhd_linux.c:10221–10227`, `W/dhd_custom_google.c:961–969` |
| bcmdhd `dhdpcie_suspend_dev` | `WIFI`, aus | vor `pci_save_state`, also vor D3 und Link aus | `W/dhd_pcie_linux.c:1189–1194` |
| bcmdhd `dhdpcie_resume_dev` | `WIFI`, an | nach `pci_restore_state` | `W/dhd_pcie_linux.c:1302–1312` |
| bcmdhd Stopp (`dhd_stop`-Pfad) | `WIFI`, aus | nur wenn `busstate == DHD_BUS_DOWN` | `W/dhd_linux.c:15820–15826` |
| RC-Treiber, sysfs `l12_state` | `TEST` | Handtest | `A/pcie-exynos-rc.c:683–700` |
| andere IDs (`ARGOS`, `BOOT`, `CAMERA`, `MODEM_IF`, `SPEED`) | – | in `dwc-whi` und in den WLAN-Quellen kein Aufrufer (`SPEED` nur im anderen Treiberordner `dwc/`) | Suche über `quellen/` |

Aktive Schalter in unserem bcmdhd-Bau: `CONFIG_SOC_GOOGLE` (`W/Kbuild:37–38`, damit ist `dhd_plat_l1ss_ctrl` scharf),
`BCMPCIE_OOB_HOST_WAKE` (`:584–586`), `PCIE_INB_DW` (`:145`), `DHD_USE_IDLECOUNT` (`:700`).
**Nicht aktiv:** `DHD_PCIE_RUNTIMEPM` (`:574`, bei Google an: `quellen/bcmdhd4389-a17/Kbuild:569`),
`DHD_PCIE_L1_EXIT_DURING_IO` (in keinem der beiden Kbuilds), `DHD_DISABLE_ASPM`, `DHD_CONTROL_PCIE_ASPM_WIFI_TURNON`,
`USE_EXYNOS_PCIE_RC_PMPATCH` (kein Treffer). `rc_ep_aspm_cap`/`rc_ep_l1ss_cap` prüfen nur, ob die Capabilities
vorhanden sind (`W/dhd_pcie_linux.c:516–538, 632–654`); bcmdhds eigene ASPM-Funktionen (`dhd_bus_aspm_enable_rc_ep`)
laufen im Normalbetrieb nicht, nur über sysfs und bei einem Backplane-Reset (`W/dhd_pcie.c:7355, 7428`).

### 1.5 I/A-Sequenzer (L1.2-Ausstieg)

`exynos_pcie_rc_use_ia()` (`A/pcie-exynos-rc.c:2530–2655`) läuft bei jedem Link-Aufbau direkt nach `phy_config`
(`:2666–2670`, Kommentar „Added for CDR Lock“). Es programmiert einen Hardware-Ablauf, der bei dem Ereignis
„L1.2 EXIT Interrupt“ selbsttätig CDR und AFC des PHY neu anstößt (Kommentare `:2562–2651`):

- ELBI `0x388 = 0x400` (Interruptauswahl für den Sequenzer),
- I/A `0x30/0x34/0x38` = physische Basen ELBI `0x14520000`, PHY `0x14550000`, I/A `0x14500000`,
- I/A `0x40 = 0x00023000` (Schleifenintervall), 32 Schreibzugriffe `0x100…0x17C` (Ablauf SQ0–SQ15),
- I/A `0x000 = 1` (einschalten).

Ohne ihn fehlt beim Aufwachen aus L1.2 das Nachführen der CDR – genau der Teil, den die C.1-Spec zurückgestellt hat
(„Android braucht ihn nur für den L1.2-Ausstieg“, `docs/superpowers/specs/2026-10-14-pixel6-c1-pcie-link-design.md:16`).
**Gehört zwingend zum Port.**

### 1.6 `exynos_pcie_l1_exit()`

`A/pcie-exynos-rc.c:3774–3826`: nur für `EP_BCM_WIFI`, nur wenn die Sperrmaske 0 ist; unter `pcie_l1_exit_lock`:
ELBI `0x06C = 1`, `0x3BC` Bit 0 löschen (Software-Modus), bis 300 × 10 µs auf LTSSM = L0 (0x11) warten, sonst `-EPIPE`;
danach `0x3BC` Bit 0 setzen (Hardware-Modus), `0x06C = 0`. bcmdhd ruft es in keinem der beiden Baue auf
(`dhd_plat_l1_exit` ohne Aufrufer, `dhd_plat_l1_exit_io` ohne `DHD_PCIE_L1_EXIT_DURING_IO` leer,
`W/dhd_custom_google.c:971–983`) [B]. Wird trotzdem portiert (Schnittstelle vollständig, 30 Zeilen).

### 1.7 Was Android **nicht** tut

- Kein `nclkoff` (1.1). Kein PHY-Powerdown durch Software in L1.2: `phy_all_pwrdn` läuft nur bei Link aus
  (`A/pcie-exynos-rc.c:3641–3643, 2713–2714`). In L1.2 schaltet die Hardware (PCS/PMA nach den Werten aus 1.2).
- Keine Zähler für L1.2. Diagnose: PCS `0x188` Bits 2:0 (0 L0, 1 L0s, 2 L1, 3 L2V, 4 L2, 5 L1.1, 6 L1.2;
  `A/pcie-exynos-rc.c:749–773`) und der Verlaufspuffer ELBI `0xC00–0xC88` mit LTSSM/L1sub/D-Zustand
  (`:3445–3456`, `:1250–1267`, `A/pcie-exynos-rc.h:90–99`).

## 2. CLKREQ#

| Punkt | Android | Port |
|---|---|---|
| Pin | `gph2-1`, Funktion 2, Pull-up, 10 mA, im Schlaf „vorher“/Pull-up (`D/gs101-pinctrl.dtsi:367–374`) | identisch (`K/arch/arm64/boot/dts/exynos/google/gs101-pinctrl.dtsi:365–372`) |
| Zustände | nur „active“, beim Probe und bei jedem `poweron` gewählt (`A/pcie-exynos-rc.c:2031–2044, 3420–3421`); kein „idle“ | ein Zustand „default“ (`K/…/gs101.dtsi:2270–2271`) – gleichwertig |
| Wer schaltet | niemand per Software: Funktion 2 gibt den Pin an den Controller; RC und Chip ziehen CLKREQ# im Betrieb selbst (Open-Drain mit Pull-up). Freigabe am Chip: EP LNKCTL Bit 8 in `set_l1ss` (1.3 Nr. 4) | Freigabe fehlt mit dem Stub |

Kein Portierungsbedarf am Pin [B]. Dass Funktion 2 wirklich „PCIE CLKREQ“ ist, steht nur als Name im DT [V].

## 3. Abgleich mit unserem Treiber

### 3.1 Vorhanden

- PHY-/PCS-Folgen vollständig aus Androids CAL erzeugt (`KP/pcie-gs101-cal.c`, `scripts/gen-pcie-gs101-cal.py`), ELBI-Grundeinstellungen (1.2).
- Aufrufstellen: `exynos_pcie_l1_exit`/`exynos_pcie_rc_l1ss_ctrl` als Stubs exportiert (`KP/pcie-gs101-exynos.c:237–248`), IDs im Header (`K/include/linux/exynos-pci-ctrl.h:16–31`).
- Link aus/an mit Sichern/Zurückschreiben des Root-Ports (`pcie-gs101-exynos.c:136–165, 171–193`), Konfigzugriffe unter `cfg_lock` mit Prüfung „Link an“ (`:47–125`).

### 3.2 Fehlt

1. Registerfolgen aus 1.3 und ID-Logik aus 1.4.
2. I/A-Sequenzer: Bereich „ia“ im DT, Ablauf als Daten, Takt. Im DT stehen für I/A nur die SSMT-Takte
   (`K/…/gs101.dtsi:2262–2263`); den eigentlichen Takt `CLK_GOUT_HSI2_PCIE_IA_GEN4A_1_I_CLK`
   (`K/include/dt-bindings/clock/google,gs101.h:436`) hält niemand. Android verwaltet die Takte gar nicht
   (`pcie-clk-num = <0>`, `D/gs101-pcie.dtsi:80–81`), dort bleibt er an. **Bei uns schaltet Linux ungenutzte Takte ab** –
   ein Zugriff auf `0x14500000` ohne Takt kann hängen [V].
3. RC: `0xB44 = 0xEA`; ASPM-Feld in LNKCAP stehen lassen.
4. `dw_pcie_setup_rc()` von 7.3 löscht die L1SS-Fähigkeitsbits des RC, solange der Treiber nicht `l1ss_support`
   setzt (`KP/pcie-designware.c:1216–1238`, Aufruf `pcie-designware-host.c:1149`). Die Capability selbst bleibt –
   deshalb meldet bcmdhd `rc_ep_l1ss_cap: 1`. Android-Kernel kennen dieses Ausblenden nicht.
5. `exynos_pcie_l1_exit`.
6. Diagnose (PCS `0x188`, Verlaufspuffer) und Notschalter.

### 3.3 Upstream-ASPM-Kern (7.3) – wo es kollidiert

- `CONFIG_PCIEASPM=y`, Vorgabe-Richtlinie (`pmaports/…/config-postmarketos-gs101.aarch64:1730–1731`). Auf
  DT-Plattformen schaltet der Kern bei der Aufzählung L0s und L1 selbst ein
  (`K/drivers/pci/pcie/aspm.c:885–929`). Das wäre **vor** dem Firmware-Download – genau der Fall, den bcmdhd
  wegen Link-Abbrüchen vermeidet (1.4) – und mit L0s, das Android nicht nutzt.
- Heute verhindert das Löschen von `PCI_EXP_LNKCAP_ASPMS` jede Kern-Aktivität. Bleibt das Feld gelöscht, sieht der
  Kern nichts – ob der DW-Kern ASPM L1 dann trotz gesetztem LNKCTL-Bit zulässt, ist aus den Quellen nicht zu klären [V].
- `pci_restore_state()` schreibt seit 6.9 auch L1SS CTL1/CTL2 von EP **und Root-Port** zurück
  (`aspm.c:125–`, Aufruf `K/drivers/pci/pci.c:1715–1716`). Unkritisch: bcmdhd schaltet L1ss vor `pci_save_state` ab
  (`W/dhd_pcie_linux.c:1194–1198`), gesichert wird also „aus“; danach schaltet bcmdhd über `l1ss_ctrl(1)` neu ein.
- Der Kern setzt `LTR_EN` bei der Aufzählung ggf. selbst – gleiche Richtung wie Android, kein Konflikt.

**Empfehlung: Androids Weg, ASPM-Kern still.** Gründe: (a) Projektregel; (b) Reihenfolge und Zeitpunkt bestimmt
bcmdhd, der Kern würde zu früh und zusätzlich L0s einschalten; (c) Androids Werte (T_POWER_ON 130 µs, Schwelle 160 µs,
T_COMMON, LTR 3 ms, `0xB44`) rechnet der Kern anders aus (`aspm_calc_l12_info`); (d) der Kern bekäme von den
direkten Schreibzugriffen nichts mit und führte einen falschen Zustand. Umsetzung: Kernel-Zeile **`pcie_aspm=off`**
(„ASPM-Konfiguration nicht anfassen“: `aspm.c:1850–1851`, früher Ausstieg in `pcie_aspm_init_link_state` `:1223`)
im Gerätepaket (`kernel-cmdline.conf`). Der Kanal 1 ist der einzige PCIe-Link im Port. Alternative ohne Kernel-Zeile:
DT-Kindknoten des Root-Ports mit `aspm-no-l0s; aspm-no-l1;` (`aspm.c:880–914`) – braucht einen neuen
Root-Port-Knoten und berührt die INTx-Auflösung, deshalb zweite Wahl.
Bewusste Abweichung von Android: `pci->l1ss_support = true` (nötig, weil 7.3 sonst Fähigkeitsbits löscht, die
Android nie anfasst).

## 4. Suspend/Resume, SICD – Abgrenzung

| Thema | Android | Gehört zum L1ss-Port? |
|---|---|---|
| L1ss um den Systemschlaf | bcmdhd: `l1ss_ctrl(0)` → D3 → `exynos_pcie_pm_suspend` (Link aus); Resume umgekehrt (1.4). Im Schlaf ist der Link aus, L1ss spielt dort keine Rolle | ja, aber ohne Zusatzcode: Reihenfolge kommt von bcmdhd. Zu prüfen: `l1ss_ctrl` bei Link aus merkt nur das Bit |
| Aussage „betrifft wach und s2idle“ (`2026-11-24-odpm-deep-zerlegung.md:63`) | gilt nur, wenn bcmdhd im s2idle **nicht** suspendiert; über `systemctl suspend` schaltet bcmdhd den Link ab (`KP/pcie-gs101-exynos.c:84–91`) | Einordnung dort bei Gelegenheit korrigieren [V] |
| `exynos_pcie_rc_resumed_phydown`, `suspend_noirq`/`resume_noirq` | nur bei Link **aus**: PHY nach dem Aufwachen wieder in Powerdown (`A/pcie-exynos-rc.c:2673–2718, 5437–5500`) | nein – eigener kleiner Punkt (Bestandsaufnahme, Tabelle PCIe) |
| `use-sicd` / idle-ip | `poweron` meldet „aktiv“, `poweroff` „frei“ (`:3399–3404, 3660–3665`). L1.2 gibt SICD **nicht** frei – nur Link aus | nein – gehört zum CPD/SICD-Plan |
| `DHD_PCIE_RUNTIMEPM` (`MAX_IDLE_COUNT=5`) | Link im Leerlauf ganz aus; gibt SICD frei | nein – getrennter Folgeschritt, aber für den Stromvergleich mit Android entscheidend |
| PMU `TCXO_BUF_CTRL` (0x3C10, Bits 2, 3, 10 „TXCO always on“) | Android prüft und setzt es nur in `resumed_phydown` für Kanal 1 (`:2688–2702`) | nein; in der Vorprüfung nur lesen (Schritt 0) |

## 5. Portierungsschritte

Jeder Schritt ist für sich baubar und per RAM-Start prüfbar. Schalter `pcie_gs101.l1ss` (Modulparameter, zur Laufzeit
schreibbar): 0 = heutiges Verhalten (entspricht Androids `use-l1ss = "false"`), 1 = wie Android.

| Nr. | Quelle → Ziel | Inhalt | Umfang |
|---|---|---|---|
| 0 | – | **Vorprüfung am Gerät, nur lesen** (kein Kernelwechsel): `lspci -vv` für `00:00.0` und `01:00.0` (Cap-Offsets 0xAC/0x1B0/0x240 am Chip, L1SS-Fähigkeitsbits, LTR, CLKPM); `clk_summary` für `pcie_ia_gen4a_1`/`gen4b_1` (an? Zähler?); PMU 0x3C10 über die bekannte PMU-Regmap; `pinmux-pins` für gph2-1 | – |
| 1 | `A/pcie-exynos-rc.c:749–773, 1250–1267, 3445–3456` → `KP/pcie-gs101-drv.c` | Diagnose ohne Verhaltensänderung: debugfs `pcie-gs101/l1ss` (Sperrmaske, PCS-Zustand aus `0x188`, LTSSM, RC/EP LNKCTL und L1SS CTL1, Verlaufspuffer); Verlaufspuffer nach dem Link-Aufbau einschalten wie Android | ~70 Zeilen |
| 2 | `A/pcie-exynos-rc.c:2530–2655` → `KP/pcie-gs101-cal.c` (erzeugt, neuer Ablauf `gs101_pcie_ia`), `pcie-gs101-seq.h` (Bereich `GS101_PCIE_RG_IA`), `drv.c` (Aufruf nach `phy_config`, heute `:208`), `scripts/gen-pcie-gs101-cal.py`, `K/…/gs101.dtsi` (`reg` „ia“ `0x14500000 0x1000`, Takt `CLK_GOUT_HSI2_PCIE_IA_GEN4A_1_I_CLK`) | I/A-Sequenzer. Zugriff erst nach `clk_bulk_prepare_enable` (liegt in `power_on`, vor `core_up`) | ~60 Zeilen + DT 4 |
| 3 | `A/pcie-exynos-rc.c:2742–2754` → `drv.c` `gs101_pcie_rc_setup` (`:252–281`), Probe | bei `l1ss=1`: `0xB44 = 0xEA`, ASPM-Feld in LNKCAP nicht löschen, `pci->l1ss_support = true`; Gerätepaket: `pcie_aspm=off`. Wächter: stehen nach der Aufzählung ASPM-Bits in LNKCTL, ohne dass `l1ss_ctrl` sie gesetzt hat → Fehlermeldung, L1ss bleibt gesperrt | ~25 Zeilen + Gerätepaket |
| 4 | `A/pcie-exynos-rc.c:3828–4263, 4265–4282` → `KP/pcie-gs101-exynos.c` (`:244–248`) | `exynos_pcie_rc_l1ss_ctrl` mit ID-Logik (1.4) und den Folgen für `EP_BCM_WIFI` (1.3), Werte und Reihenfolge unverändert, EP-Offsets fest wie Android, vorher einmal gegen `pci_find_capability`/`pci_find_ext_capability` geprüft (Abweichung → ablehnen). Sperre: `gs101_pcie_pm_lock` (Aufrufer sind alle im Prozesskontext); Sperrmaske als reine Funktion mit KUnit | ~150 Zeilen + KUnit ~60 |
| 5 | `A/pcie-exynos-rc.c:3774–3826` → `pcie-gs101-exynos.c` (`:238–242`) | `exynos_pcie_l1_exit` (ELBI, eigener Spinlock) | ~35 Zeilen |
| 6 | `A/pcie-exynos-rc.c:683–700` → `drv.c`/`exynos.c` | Handschalter wie Androids `l12_state`: debugfs `l1ss` schreiben `an`/`aus` = `l1ss_ctrl(1/0, PCIE_L1SS_CTRL_TEST)`; Parameter `l1ss` von 1 auf 0 führt dasselbe „aus“ aus und lehnt danach ab | ~30 Zeilen |
| 7 | – | Abnahme (Abschnitt 7), flashen, Vorgabe `l1ss=1`, Doku (CLAUDE.md Fakten/Notschalter, Ledger, `offene-tests.md`) | – |
| 8 | getrennt | `DHD_PCIE_RUNTIMEPM`, `resumed_phydown`/PM-Ops, idle-ip | eigener Plan |

bcmdhd bleibt unverändert: `dhd_plat_l1ss_ctrl` ruft die Funktion schon mit `PCIE_L1SS_CTRL_WIFI` auf.

Geschätzter Gesamtumfang Schritte 1–6: **350–400 Zeilen in 8 Dateien** (`pcie-gs101-drv.c`, `-exynos.c`, `-cal.c`,
`-seq.h`, `-seq-test.c`, `pcie-gs101.h`, `gs101.dtsi`, `scripts/gen-pcie-gs101-cal.py`) plus eine Zeile im Gerätepaket.

## 6. Risiken

| Nr. | Risiko | Woran zu erkennen | Gegenmittel |
|---|---|---|---|
| 1 | **Link kommt aus L1.2 nicht zurück** (I/A-Ablauf wirkt nicht, falscher Takt, CDR rastet nicht) → Link-Abbruch oder Completion-Timeout; bcmdhd meldet Bus-Fehler, Firmware-Trap möglich. Der Port hat keine automatische Link-Rettung (`drv.c:516–524`) | `Link-Abbruch`/`Completion-Timeout` im Kernelprotokoll, Zähler in `pcie-gs101/status` | `l1ss=0`, `rmmod`/`modprobe bcmdhd4389`; Schritt 2 vor Schritt 4 getrennt abnehmen |
| 2 | **Zugriff auf den I/A-Block ohne Takt** → Busfehler/Hänger wie bei anderen ungetakteten Blöcken; unklar, ob Kanal 1 an „GEN4A“ oder „GEN4B“ hängt [V] (Schluss aus den Namen der übrigen Kanal-1-Takte `…GEN4A…_1`) | Hänger beim Link-Aufbau direkt nach dem Modulstart | Schritt 0 (`clk_summary`), RAM-Test nur mit Rettungsmarke `oriole-testboot` und nach „USB eingerichtet“ |
| 3 | **ASPM-Kern greift doch ein** (Kernel-Zeile fehlt im RAM-Abbild, L0s/L1 schon bei der Aufzählung) → Link-Abbruch beim Firmware-Download | Zeile `ASPM: default states` im Protokoll; LNKCTL ≠ 0 vor `l1ss_ctrl` | Wächter aus Schritt 3; `cat /proc/cmdline` prüfen |
| 4 | DW-Kern ignoriert die L1SS-Freigabe, weil `dw_pcie_setup_rc` die Fähigkeitsbits schon gelöscht hat (`l1ss_support` vergessen oder zu spät gesetzt) | PCS-Zustand erreicht 2 (L1), nie 5/6 | `l1ss_support` vor `dw_pcie_host_init` setzen; `lspci` L1SubCap des RC |
| 5 | Mehr Latenz/weniger Durchsatz, verzögertes Wecken über WLAN | iperf, Ping-Streuung, ntfy-Wecken | Abnahmewerte gegen r248 |
| 6 | Erwartung zu hoch: ohne `DHD_PCIE_RUNTIMEPM` bleibt ein Teil der 75 mA [V] | Akkustrom A/B | Folgeschritt 8 |

Tests laufen über SSH per USB; ein toter WLAN-Link nimmt den Zugang nicht weg.

## 7. Abnahme (RAM-Test, je Schritt)

Vor jedem RAM-Start: Akkustand, Rettungsmarke, „USB eingerichtet“ abwarten. Messungen wie am 2026-11-24:
Lader aus (`tools/lader/lader.py aus`), Display aus, System in Ruhe, `scripts/strom-mittel.py 90`.

| Nach Schritt | Prüfen | Soll |
|---|---|---|
| 1 | `pcie-gs101/l1ss` lesen, WLAN verbunden | PCS-Zustand 0 (L0), Sperrmaske zeigt die bcmdhd-Aufrufe; Strom unverändert ~272 mA |
| 2 | Link-Aufbau, 10× `aus`/`an` über `pcie-gs101/wlan`, `rmmod`/`modprobe`, ein s2idle- und ein deep-Zyklus (`scripts/aufwach-loop.sh`, nie direktes `rtcwake -m freeze`) | Link Gen2 im 1. Versuch, PLL/CDR/OC 1, keine neuen Meldungen, Durchsatz wie r248 |
| 3 (`l1ss=1`, Kern still) | `/proc/cmdline`, `lspci -vv` beider Geräte, Protokoll | `ASPM Disabled` auf beiden Seiten, RC meldet L1SubCap, keine Zeile `ASPM: default states`; WLAN verbindet |
| 4a von Hand | `echo aus`/`an > pcie-gs101/l1ss` bei verbundenem, ruhendem WLAN | nach `an`: LNKCTL RC `ASPM L1`, EP `ASPM L1 + ClockPM`, L1SS CTL1 `…F` auf beiden; PCS-Zustand wechselt in Ruhe auf 6 (L1.2) bzw. 5, LTSSM `L1_IDLE` (0x14), Verlaufspuffer zeigt L1sub-Wechsel; unter Ping zurück auf 0; **keine** Link-Abbrüche/CPL-Timeouts |
| 4b Strom | `strom-mittel.py 90`, zweimal, A/B gegen `l1ss` aus | deutlich unter 272 mA; Zielmarke 196 mA (Chip aus) wird ohne Runtime-PM nicht erreicht [V] |
| 4c Last | iperf3 beide Richtungen 60 s, Ping 200× mit 1 s und mit 0,2 s Abstand, `scp` 100 MB | Durchsatz ≥ 90 % von r248, kein Paketverlust, Zähler in `status` unverändert |
| 4d bcmdhd-Pfade | `nmcli radio wifi off/on` 5×, `rmmod`/`modprobe` 5×, AP-Wechsel | nach jedem Start `Control L1ss RC side 1 ret:0` und Zustand „an“ |
| 4e Schlaf | 20 s2idle-Zyklen und 10 deep-Zyklen mit WLAN an, Wecken per WLAN-Daten (ntfy), Nachtlauf | vor jedem Schlaf `…side 0`, nach jedem Aufwachen `…side 1`; kein Trap `0x84`, WLAN bleibt verbunden; Schlafstrom wie r248 (Link ist dort ohnehin aus) |
| 5 | `exynos_pcie_l1_exit` über einen debugfs-Knopf einmal auslösen, während PCS-Zustand 6 | Rückgabe 0, LTSSM kurz L0 |
| 7 | Kaltstart nach dem Flashen, Alltag einen Tag | wie 4 |

**Notschalter** (in CLAUDE.md eintragen): `echo 0 > /sys/module/pcie_gs101/parameters/l1ss` (zur Laufzeit: schaltet
aus und sperrt), dauerhaft `/etc/modprobe.d/pcie-gs101.conf` mit `options pcie_gs101 l1ss=0`; von Hand
`echo aus > /sys/kernel/debug/pcie-gs101/l1ss` (Sperrer `TEST`, wie Androids `l12_state`). Nach einem Link-Abbruch:
`rmmod bcmdhd4389; modprobe bcmdhd4389`.

## 8. Offene Fragen (aus den Quellen nicht zu klären)

1. Lässt der DW-Kern ASPM L1 zu, wenn das ASPM-Feld in LNKCAP gelöscht ist, und wirken die L1SS-Freigaben in CTL1,
   wenn die Fähigkeitsbits gelöscht sind? Der Plan umgeht beides, indem er den Android-Zustand herstellt.
2. Welcher I/A-Takt gehört zu Kanal 1 (`PCIE_IA_GEN4A_1` oder `…GEN4B_1`), und ist er heute an? (Schritt 0)
3. Liegen die Capabilities des BCM4389 mit unserer Firmware an Androids festen Offsets (0xAC, 0x1B0, 0x240)? (Schritt 0)
4. Anteil von L1ss an den 75 mA gegenüber `DHD_PCIE_RUNTIMEPM`; ob die Chip-Firmware ohne L1.2 überhaupt in ihren
   Tiefschlaf geht (dann wäre der Gewinn groß) – nur messbar.
5. Zustand von PMU `TCXO_BUF_CTRL` (0x3C10) im Port und ob er für den Referenztakt in L1.2 eine Rolle spielt
   (Android setzt ihn nur in `resumed_phydown`).
6. Ob `pinmux`-Funktion 2 an gph2-1 CLKREQ# wirklich dem Controller übergibt (Name im DT, kein Datenblatt).

## Ergebnis 2026-11-24 (r251 geflasht)

- Schritte 0–7 erledigt, Abnahme bestanden (Logbuch 14:55–16:50). Wachstrom 281 → 203,5 mA; Durchsatz unverändert.
- **Berichtigung der Quelle:** gs101 nutzt `dwc-whi/pcie-exynos-rc.c`; Zeilenangaben dieses Plans aus `dwc/` (Zuma) gelten nur, soweit beide gleich sind. `APP_XFER_PENDING` gibt es nur in `dwc/`.
- **Fehler im Port:** `link_up` ohne Recovery-Zustände (behoben r251).
- Zu den offenen Fragen: (I/A-Takt) WLAN-Kanal = `pcie_003` = GEN4A; CMU_HSI2 läuft im Automatikmodus, die Takte schaltet die Hardware. (Capabilities) Chip 0xAC/0x1B0/0x240 wie Android. (Anteil L1ss) praktisch die ganzen 75 mA auch ohne Runtime-PM.
- Offen: ATU einmal je Link-Aufbau wie Android (`atu_ok`), LNKCAP mit 8 GT/s wie Android, PMA-Register sichern/zurückschreiben, `TCXO_BUF_CTRL`, Link-Abbruch-Rettung über den bcmdhd-Rückruf, Schritt 8 (`DHD_PCIE_RUNTIMEPM`).
- Nachtrag 18:06: `TCXO_BUF_CTRL` gelesen (0xf0f, Maske erfüllt – erledigt); Modem-Kanal-PHY isoliert (PMU 0x3EC0 = 0 – erledigt); ATU je Zugriff bleibt als bewusste Abweichung (Mainline-DWC-Kern, gleiche Werte). Stunden-Lauf deep mit L1ss: 43 mA (Bezugswert 44 mA). Offen bleiben LNKCAP 8 GT/s, PMA sichern/zurückschreiben, Link-Abbruch-Rettung, Schritt 8.
- Nachtrag 18:55: Schritt 8 (`DHD_PCIE_RUNTIMEPM`, `MAX_IDLE_COUNT=5`) umgesetzt und geflasht (r252/r253); Wachstrom 201,8 mA gegen 203,5 mA, also ohne messbaren Gewinn, Verhalten jetzt wie Android. Androids idle-ip-Meldung an SICD gibt es bei uns nicht (kein exynos-cpupm-Rahmen).
