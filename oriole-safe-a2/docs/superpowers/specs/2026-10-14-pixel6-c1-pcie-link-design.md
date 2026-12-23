# Pixel 6 (google-oriole) – Phase C.1: PCIe-Link zum WLAN-Chip

Datum: 2026-10-14
Status: vom Nutzer abgenommen (2026-10-14); Ergänzungen aus dem Planen in Abschnitt 7
Vorgänger: Spike `docs/wlan/2026-10-14-wlan-spike.md` (Roadmap C machbar; Schnitt C.1 PCIe-Link, C.2 WLAN-Treiber, C.3 Bluetooth)
Grundlagen: Android `kernel/google-modules/soc/gs` (`drivers/pci/controller/dwc-whi/pcie-exynos-rc.c`, `pcie-exynos-gs101-rc-cal.c`) und `kernel/devices/google/gs101` (`gs101-pcie.dtsi`, `gs101-common.dtsi`, `gs101-pmic.dtsi`), Zweig android-gs-raviole-6.1-android16, lokal unter `quellen/`; pmaports-MR !9368 (`quellen/mr9368/`); Vorab-Tests 2026-10-14 (Logbuch 09:10, `docs/wlan/2026-10-14-vorab-c1/`)

## 1. Ziel und Rahmen

**Ziel:** Ein eigener Treiber `pcie-gs101` baut beim Start den PCIe-Link vom Controller PCIe1 (HSI2) zum WLAN-Chip BCM4389 auf; Linux zählt den Chip als PCI-Gerät auf. Link-An und Link-Aus sind getrennte Abläufe und lassen sich per Entladen/Laden des Moduls bzw. unbind/bind auslösen – so ist das spätere Aus/An durch den WLAN-Treiber (Android-Verhalten) vorbereitet.

**Rahmen:** privat, nichts upstream; Bau auf dem Baurechner; RAM-Boot vor dem Flashen, Flashen nur nach ausdrücklicher Freigabe; jeder Geräteversuch ins Logbuch. Vorlage für Registerwerte und Reihenfolgen ist Googles Treiber (auf dem Pixel 6 in Betrieb) und MR !9368; der Code ist eigener, schlanker Mainline-Stil (Ansatz A, Nutzer 2026-10-14).

**Entscheidungen (Nutzer 2026-10-14):** Chip und Link ab Boot an, Aus/An vorbereitet; ein Treiber (Glue + PHY-Abläufe als Daten), kein getrennter PHY-Treiber; Ziel x1 Gen2.

**Nicht Teil von C.1:** WLAN-Treiber (C.2), Bluetooth (C.3), MSI, ASPM/L1/L1SS samt I/A-Sequenzer (Android braucht ihn nur für den L1.2-Ausstieg), Gen3/x2, S2MPU-Programmierung, Suspend/Host-Wake, Android-kompatible Schnittstelle (`exynos_pcie_pm_resume` usw.), automatische Rettung nach Link-Abbruch.

## 2. Befunde

### 2.1 Hardware (Android-DT, Board-Overlay `gs101-common.dtsi`)

| Punkt | Wert |
|---|---|
| Controller | `pcie@14520000` („GEN4_1“, HSI2), Instanz „003“ (G4X2, GEN4A) |
| Register | ELBI 0x14520000 (0x2000), PHY 0x14550000 (0x2000), PHY-PCS 0x14540000 (0x1000), DBI 0x14800000 (0x301000, iATU bei +0x300000), Config 0x60FFE000 (0x2000), I/A 0x14500000 (ungenutzt) |
| Fenster | MEM 0x60000000, 0xFF0000 groß, nicht vorabrufbar |
| IRQ | SPI 509 (`IRQ_PCIE_GEN4A_1_HSI2`), Pegel; INTx per `interrupt-map` auf dieselbe Leitung, kein MSI (`use-msi = "false"`) |
| Board (Android) | `num-lanes = <1>`, `max-link-speed = <GEN2>`, `use-phy-isol-en`, `vreg1/2-supply = LDO17M/LDO19M`, `pcie,wlan-gpio = gpp14-2` |
| PMU | Offset 0x3ec4, Bit 0: 0 = PHY isoliert, 1 = durchgeschaltet (Android `exynos_pcie_phy_isolation`) |
| Pins | PERST# gph2-0 (GPIO), CLKREQ gph2-1 (Funktion 2), `WL_REG_ON` gpp14-2, host-wake gpa7-0, dev-wake gph2-5 |
| Regler | `LDO17M` „L17M_PCIE1“ 0,85 V, `LDO19M` „L19M_PCIE1“ 1,8 V – bei Android `regulator-always-on` (Initial-Mode SUSPEND), bei uns von Linux abgeschaltet (kein Nutzer) |
| WLAN-Einschalten | bcmdhd: `WL_REG_ON` hoch, dann `WIFI_TURNON_DELAY` = 200 ms, dann Link |

### 2.2 Vorab-Tests (r29 geflasht, nur lesend)

| Frage | Ergebnis |
|---|---|
| CMU_HSI2-Gates der PCIe-Blöcke | `clk_summary`: Bus-Gates `N`, `phy_refclk_in` + `mout_hsi2_pcie_user` `Y`. **CMU_HSI2 läuft in Mainline mit `auto_clock_gate`:** `enable`/`disable` sind NOPs, `N` = Leerlauf. Gate-Register alle `0x00200000` (MANUAL = 0 → Hardware-Gating per Q-Channel), QCH `0x003F0002` |
| CMU_HSI2 `CONTROLLER_OPTION` (0x800) | `0xF1000000` (Bit 28 = OSCCLK-Auto-Gating an) |
| `PLL_CON0_MUX_CLKCMU_HSI2_PCIE_USER` | `0x10` (Bustakt statt Oszillator) |
| PMU 0x3C10 (TCXO always-on) | `0x00000F0F` – Androids Prüfbits 0x40C gesetzt, nichts zu tun |
| PMU 0x3ec4 / 0x3ec0 | **0 / 0** – PHY von PCIe1 und PCIe0 isoliert |
| S2MPU HSI2 (0x14480000) | VERSION `0x11000000`, **CTRL0 = 0 (abgeschaltet → DMA ungehindert)**, CTRL1 3, CFG 0, INFO 0x40; **Lesen von STATUS (+0x68) hängt das Gerät auf** (Watchdog-Neustart) |

Folgerungen: (1) Die Takte laufen bei Zugriff von selbst an; der Treiber holt sie trotzdem per DT (sauber, und falls Auto-Gating einmal wegfällt). Zugriffe auf ELBI/PHY/DBI trotzdem erst nach Aufhebung der PHY-Isolation und nur im Zustand `an` (Lehre 5a/5d: Hänger beim Lesen ungeeigneter Adressen). (2) Für DMA (C.2) ist an der S2MPU nichts zu tun. (3) Die Regler muss der Treiber einschalten.

### 2.3 Mainline 7.3

Vorhanden: CMU_HSI2 mit allen `CLK_GOUT_HSI2_PCIE_GEN4_1_*`-Gates, PMU-Regmap per SMC (`regmap_update_bits`, genutzt seit 5b), Pinctrl `pcie1_clkreq`/`pcie1_perst`, Regler `ldo17m`/`ldo19m` (Namen `vdd085_pcie1`/`vdd18_pcie1`), `PCIE_DW_HOST=y`, `PCI=y`. Fehlt: Glue-Treiber, PHY-Init, DT-Knoten.

## 3. Design

### 3.1 Gerätebaum (neuer pmaports-Patch `0012-dt-pcie-gs101.patch`)

**`gs101.dtsi`** – `pcie_1: pcie@14520000`, `compatible = "google,gs101-pcie"`, `status = "disabled"`:
- `reg` + `reg-names`: `elbi`, `phy`, `pcs`, `dbi`, `config` (Werte 2.1) und `cmu` = 0x14400800 (4 Byte, nur OSCCLK-Auto-Gating, `devm_ioremap` ohne Anforderung wie `cmu-disp` in 5d.2).
- `ranges = <0x82000000 0 0x60000000 0x60000000 0 0xff0000>` (6 Zellen: PCI 3, Eltern 1, Größe 2), `bus-range = <0x00 0xff>`, `device_type = "pci"`, `#address-cells = <3>`, `#size-cells = <2>`, `num-lanes = <1>`, `max-link-speed = <2>`.
- `interrupts = <GIC_SPI 509 IRQ_TYPE_LEVEL_HIGH 0>`, `#interrupt-cells = <1>`, `interrupt-map-mask = <0 0 0 0>`, `interrupt-map = <0 0 0 0 &gic 0 509 IRQ_TYPE_LEVEL_HIGH 0>`.
- `clocks`/`clock-names`: GEN4A-Instanz 003 (`PHY_REFCLK_IN`, `DBI_ACLK_UG`, `MSTR_ACLK_UG`, `SLV_ACLK_UG`, `I_DRIVER_APB`), PCS/PMA (`PHY_UDBG_I_APB`, `PIPE_PAL_PCIE_I_APB`, `PCIEPHY210X2_QCH_I_APB`), `MOUT_HSI2_PCIE_USER`, `UASC_PCIE_GEN4A_DBI/SLV_1` (ACLK+PCLK), `QE_PCIE_GEN4A_HSI2` (ACLK+PCLK), `SSMT_PCIE_IA_GEN4A_1` (ACLK+PCLK). GEN4B (004) bleibt außen vor (Rückfallebene 5).
- `samsung,pmu-syscon = <&pmu_system_controller 0x3ec4>`.
- `pinctrl-names = "default"`, `pinctrl-0 = <&pcie1_clkreq &pcie1_perst>`, `reset-gpios = <&gph2 0 GPIO_ACTIVE_LOW>`.

**`gs101-pixel-common.dtsi`** (Board):
- `wlan_en: regulator-wlan-en` – `regulator-fixed`, `gpio = <&gpp14 2 GPIO_ACTIVE_HIGH>`, `enable-active-high`, `startup-delay-us = <200000>`, Pinctrl `cfg_wlanen` (Ausgang, kein Pull, PDN „vorher“).
- `&pcie_1`: `vpcie-supply = <&wlan_en>`, `vdd085-supply` = ldo17m, `vdd18-supply` = ldo19m, zusätzliche Pinctrl-Zustände `wlan_host_wake` (gpa7-0, Eingang/EINT, Pull-down) und `wlan_dev_wake` (gph2-5, Eingang, Pull-down) – nur damit die Pins nicht offen sind; genutzt erst in C.2/Suspend. `status = "okay"`.
- Kein Pin-Konflikt: die USI7-Gruppen auf gpp14 sind nicht aktiv.

### 3.2 Treiber (neuer pmaports-Patch `0011-pci-gs101.patch`)

Dateien unter `drivers/pci/controller/dwc/`, Kconfig `PCIE_GS101` (tristate, `depends on ARCH_EXYNOS || COMPILE_TEST`, `select PCIE_DW_HOST`), `PCIE_GS101_KUNIT_TEST`; Config `CONFIG_PCIE_GS101=m`.
- `pcie-gs101.c` – Glue: Probe/Remove/Shutdown, Link-An/-Aus, IRQ, debugfs.
- `pcie-gs101-seq.c`, `pcie-gs101-seq.h` – Abläufe als Daten (PHY `config` für 1 Lane, `all_pwrdn`, `all_pwrdn_clear`, ELBI-Reset-Folgen) und ein kleiner Ausführer über die Bereiche ELBI/PHY/PCS (Schreiben, RMW, Warten, Pollen mit Zeitgrenze). Muster wie `gs101_seq` der Anzeige, aber eigenständig (keine Abhängigkeit PCI ↔ DRM).
- `pcie-gs101-seq-test.c` – KUnit (3.6).

### 3.3 Link-An

`pp->ops->init` (Schritte 1–11), danach `dw_pcie_setup_rc` (DW-Kern), dann `pci->ops->start_link` (12–13); `link_up` = LTSSM-Zustand L0.

1. Regler `vdd18`, dann `vdd085` einschalten (Reihenfolge unbelegt – bei Android sind beide dauerhaft an), dann `vpcie` (`WL_REG_ON`, 200 ms Startverzögerung im Regler).
2. PHY-Isolation aufheben: PMU 0x3ec4 Bit 0 = 1 (SMC-Regmap).
3. Takte an (`clk_bulk_prepare_enable`; bei Auto-Gating wirkungslos, siehe 2.2).
4. OSCCLK-Auto-Gating aus: CMU_HSI2 0x800 Bit 28 = 0 (Android `resumed_phydown`/`poweron`).
5. PERST# gesetzt (GPIO), ELBI IRQ0/1/2_EN = 0.
6. PHY: `all_pwrdn_clear`, `config` (Androids CAL für `num_lanes = 1`: Eingangstakt 0xD8, PCS-MUX-Glitch-W/A, CMN/INIT/PORT-RST im ELBI 0x1400–0x1408, PMA-Tabelle Common + Lane 0, PCS-Einstellungen, ERIO-Gating, Reset-Freigabe, XO 0x5D0). Danach PLL-Lock (PHY 0x3F0 Bit 3), CDR-Lock (0xE0C Bit 2), Offset-Kalibrierung (0xDE8 = 0xF) mit Zeitgrenze lesen und protokollieren (wie Android: nur Meldung).
7. Soft-Power-Reset (ELBI 0x3A4 Bit 1: 0, 1 ms, 1); Device-Type RC (ELBI 0x80 = 0x4); Non-Sticky-Reset (Bit 3: 1, 10 µs, 0, 1 ms, 1).
8. EQ aus: DBI 0x890 = 0x12000.
9. PERST# freigeben, 20 ms warten (Android, `EP_BCM_WIFI`).
10. ELBI: 0x3BC |= `APP_REQ_EXIT_L1_MODE` | `L1_REQ_NAK_CONTROL_MASTER`; 0x3A0 = `LINKDOWN_RST_MANUAL`; 0x3A8 &= ~(PMU|APB|AXI-Gating-Masken); 0x474 = `NACK_ENABLE`; 0x1078 = `DBI_L1_EXIT_DISABLE`.
11. Unter DBI-RO-Schreibfreigabe (0x8BC = 1): Vendor/Device-ID wie Android (0x144D / 0xECEC + Kanal 1 = 0xECED), LNKCAP: Geschwindigkeit Gen2, L1-Exit-Latenz 64 µs; AUX-Takt 26 MHz (0xB40 = 0x1A); PM_CTRL = 0; LNKCTL2-Zielgeschwindigkeit Gen2. Androids L1SS-Register (`PCIE_L1_SUBSTATES_OFF` = 0xEA) bleibt unangetastet – ASPM ist in C.1 aus.
12. `start_link`: LTSSM an (ELBI 0x54 = 1), bis 48 ms auf L0 pollen (ELBI 0x2C8 & 0x3F = 0x11, Androids `MAX_TIMEOUT` 4800 × 10 µs).
13. Kein L0: PERST# setzen, LTSSM aus, Takte aus/an, ab Schritt 6 erneut – höchstens 10 Versuche (wie Android). Danach Link-Aus (3.4) und `-ETIMEDOUT`: Probe scheitert sauber, alles stromlos, Log mit LTSSM-Zustand und PLL/CDR/OC je Versuch.
14. Nach `dw_pcie_host_init` (Aufzählung durch den DW-Kern): OSCCLK-Auto-Gating wieder an (Bit 28 = 1, wie Android am Ende von `poweron`); ELBI IRQ0_EN |= INTA–D, IRQ1_EN |= Link-Abbruch, IRQ2_EN |= Completion-Timeout.

### 3.4 Link-Aus (Remove, `.shutdown`, endgültiges Scheitern)

1. ELBI IRQ0/1/2_EN = 0.
2. Nur wenn LTSSM zwischen RCVRY_LOCK und L1_IDLE: PME_Turn_Off senden (wie Android `send_pme_turn_off`), begrenzt auf PM_TO_ACK warten.
3. PERST# setzen, LTSSM aus (ELBI 0x54 = 0), Soft-Power-Reset (Bit 1: 0, 20 µs, 1).
4. PHY `all_pwrdn`, Takte aus, PHY-Isolation (0x3ec4 Bit 0 = 0).
5. `vpcie` (`WL_REG_ON`) aus, dann `vdd085`, `vdd18` aus.

`.shutdown` läuft vor Neustart/Ausschalten und übergibt dem Bootloader den Ausgangszustand (Chip aus, PHY isoliert).

### 3.5 Zustände, IRQ, Sperren, Diagnose

- Zustände `aus`, `an`, `fehler`. Link-An/-Aus nur aus Probe/Remove/Shutdown; debugfs unter Mutex mit Zustandsprüfung.
- IRQ (SPI 509, `IRQF_SHARED` mit dem INTx des Endgeräts): liest ELBI IRQ1/IRQ2, quittiert Link-Abbruch und Completion-Timeout, zählt und meldet (ratelimited); INTx-Bits fasst er nicht an und gibt dann `IRQ_NONE` zurück, wenn nichts Eigenes anstand. Keine automatische Rettung in C.1.
- debugfs `pcie-gs101/status`: Zustand, LTSSM (roh + Name), Breite/Geschwindigkeit aus LNKSTA, Link-Aufbauten, Fehlversuche, Abbrüche, Completion-Timeouts, PLL/CDR/OC beim letzten Aufbau. `pcie-gs101/regs`: ELBI-/PCS-/ausgewählte PHY-Register im Format der bisherigen Dumps – nur im Zustand `an`, sonst „aus: nicht gelesen“.
- Notschalter: `blacklist pcie_gs101` in `/etc/modprobe.d/` (ohne Neubau); dauerhaft `status = "disabled"`.

### 3.6 KUnit

Mit Aufzeichnungs-Regmap (wie 5b/5c):
- PHY-`config` erzeugt genau Androids CAL-Folge für 1 Lane (Reihenfolge, Adressen, Werte, RMW-Ergebnisse bei Bootloader-ähnlichen Startwerten).
- Vergiftungslauf: Startwerte 0xFFFFFFFF bzw. 0 – RMW setzt/löscht genau die vorgesehenen Bits.
- Reset-Reihenfolgen (ELBI) für Link-An und Link-Aus.
- Wiederholungsentscheidung als reine Funktion (LTSSM-Zustand, Versuch → weiter / erneut / aufgeben) inkl. Grenze 10.
- Gegenprobe: ein absichtlich verfälschter Tabelleneintrag macht den Test rot (danach `touch`, Lehre rsync-mtime).

## 4. Abnahmekriterien

| # | Kriterium | Prüfung |
|---|---|---|
| 1 | Link beim Start oben, Chip aufgezählt | `lspci -nn`: Root-Port + `14e4:4441`; `lspci -vv`: LnkSta x1, 5 GT/s (2,5 GT/s zulässig, notiert); BARs zugewiesen; Log: Versuche, PLL/CDR/OC |
| 2 | MMIO zum Chip | BAR0-Fenster (Konfig 0x80) auf ChipCommon 0x18000000, BAR0+0 lesen → Chip 0x4389, Rev. C1 |
| 3 | Aus/An | 10× unbind/bind + 10× `modprobe -r`/`modprobe`: jedes Mal Gerät da, Regler schalten mit, 0 Fehlerzeilen |
| 4 | Neustart/Ausschalten | 5× `reboot`, `reboot bootloader`, `poweroff` ok (`.shutdown`) |
| 5 | Strom | Display aus, je 10 min (`~/stromlog5d.sh`): Chip an/L0 vs. Modul entladen – Werte notiert (Entscheidungsgrundlage Aus/An) |
| 6 | Keine Rückschritte | UFS: 1 GB schreiben/lesen mit Prüfsumme; Anzeige 5× Aus/An; glmark2 (Display an); Phosh; Journal ohne neue Fehler ggü. r29 |
| 7 | Notschalter | `blacklist pcie_gs101` → kein PCIe, Regler aus |
| 8 | Nutzung | ≥ 30 min mit Link an, ohne Fehler |
| 9 | Qualität | KUnit grün inkl. Gegenprobe, W=1 sauber, `dtbs_check` ohne neue Warnungen für den Knoten |

## 5. Risiken und Rückfallebenen

1. **Kein L0:** Vergleich mit MR !9368 (dort I/A + L1SS an; Androids Board-DT hat `use-ia = "true"`). Kommt der Link ohne I/A nicht, wird Androids I/A-Ablauf (`exynos_pcie_rc_use_ia`) als Daten ergänzt. Weitere Stufe: Gen1 (`max-link-speed = <1>`).
2. **Hänger beim ersten Zugriff:** zuerst Reihenfolge Isolation/Takte prüfen, dann GEN4B-Gates dazunehmen; Vergleichsboot mit Auto-Gating-Bit 28 dauerhaft aus.
3. **UFS gestört** (gleiche Domäne HSI2, gemeinsames OSCCLK-Gating-Bit): Android schaltet dasselbe Bit bei laufendem UFS; sonst Notschalter, Bit 28 unangetastet lassen und neu bewerten.
4. **Chip meldet sich nicht trotz L0** (Konfigzugriff liefert 0xFFFFFFFF): iATU/Config-Fenster prüfen (DBI +0x300000, `config` 0x60FFE000), Vergleich mit MR.
5. **Takte doch nötig:** Fällt das Auto-Gating für HSI2 weg (Kernel-Update), greifen die DT-Takte – deshalb vollständig aufführen.
6. **S2MPU-STATUS:** nie lesen (hängt), auch nicht in `regs`.

## 6. Umsetzung

Ablauf wie 5a–5d: Plan (writing-plans), Code und KUnit auf dem Baurechner (`linux-kunit`), Kernel-Commit im Baum `linux/`, Export als pmaports-Patches 0011 (Treiber) + 0012 (DT) per neuem Skript `scripts/export-gs101-pcie.sh`, pkgrel hoch, `pmbootstrap build --lax`, RAM-Boot, Abnahme, Ledger `docs/wlan/2026-10-14-c1-ledger.md`, Review mit frischem Kontext, Flashen nach Freigabe.

## 7. Ergänzungen beim Planen (2026-10-14, Spike-Patch `docs/wlan/2026-10-14-c1-spike.patch`)

Beim Schreiben und Prüfen des Codes (KUnit 6/6 mit Gegenprobe, W=1 und dtb ohne Warnung, checkpatch ohne Befund) ergaben sich diese Abweichungen von den Abschnitten 3–6:

1. **Dateien/Modul:** Glue heißt `pcie-gs101-drv.c`, das Modul `pcie-gs101` (Blacklist-Name `pcie_gs101`) – Kbuild erlaubt kein Objekt mit dem Namen des Moduls. Die PHY-Tabellen stehen in `pcie-gs101-cal.c`, **erzeugt** von `scripts/gen-pcie-gs101-cal.py` aus Googles CAL (streng: unbekannte Zeilen brechen ab); `pcie-gs101-seq.c` enthält nur Ausführer und Helfer.
2. **Patches:** Die DT-Knoten kommen in den bestehenden Patch **0008** (statt eines eigenen 0012: dieselben zwei Dateien hätten ein Hilfs-Tag und Sonderlogik im Export gebraucht). Neu ist nur **0011-pci-gs101.patch** (`drivers/pci/controller/dwc`), Export im bestehenden `scripts/export-gs101-display.sh`.
3. **Wiederholung auch bei zu niedriger Geschwindigkeit** (Android `establish_link`, zweite Prüfung): L0 erreicht, aber LNKSTA langsamer als `max-link-speed` → erneut; nach dem zehnten Versuch wird der langsamere Link genommen (Android meldet es nur). KUnit deckt das ab.
4. **ASPM:** Kernel 7.3 schaltet auf DT-Plattformen L0s/L1 von selbst ein (`pcie_aspm_override_default_link_state`). Damit C.1 wirklich ohne ASPM läuft, meldet der Root-Port in LNKCAP keine ASPM-Unterstützung (`PCI_EXP_LNKCAP_ASPMS` gelöscht); L1SS blendet der DW-Kern ohnehin aus (`l1ss_support` = 0).
5. **MSI:** ein leeres `msi_init` – sonst nähme der DW-Kern die einzige (mit INTx geteilte) SPI als iMSI-RX-Leitung.
6. **IRQ erst nach `core_up` anfordern** (in `host_init`), weil dann die ELBI-Freigaben gelöscht sind; beim Link-Aus erst Freigaben löschen und `synchronize_irq`, dann Zustand „aus“. Sonst könnte ein vom Bootloader hinterlassener Pegel während der 200 ms WL_REG_ON-Verzögerung als unbehandelt gelten.
7. **Zustand „fehler“ entfällt:** Scheitert der Aufbau, bricht der Probe ab und debugfs verschwindet mit; es bleiben „aus“/„an“.
8. **Link-Timeout in 7.3 ist fatal** (`dw_pcie_host_init` bricht bei `-ETIMEDOUT` ab): Die Wiederholungen laufen deshalb vollständig in `start_link` (inkl. erneutem `dw_pcie_setup_rc`).
9. **Abnahme 9:** `dt-validate` ist auf dem Baurechner nicht installiert → statt `dtbs_check` gilt „dtb mit W=1 ohne Warnung“.
10. Erwartbare, harmlose Meldung beim Probe: `Invalid eDMA IRQs found` (DW-Kern findet ggf. eDMA ohne „dma“-IRQ; nicht fatal).
11. **Spec-Abgleich (Reviewer, 2026-10-14) – behoben:** (a) `p->pci.elbi_base` wird vor `dw_pcie_host_init` belegt, sonst fordert `dw_pcie_get_resources()` „elbi“ ein zweites Mal an (`-EBUSY`, Probe scheitert immer). (b) `post_init` quittiert erst alte ELBI-Statusbits (W1C, ELBI überlebt das Aus), setzt dann „an“ und gibt erst danach frei – sonst Interrupt-Sturm beim erneuten bind.
12. **IRQ-Handler wie Android statt Spec 3.5:** Er quittiert alle Statusbits in IRQ0–2, auch INTx, und meldet `IRQ_HANDLED`, sobald eines gesetzt war (Android `exynos_pcie_rc_irq_handler`). Die INTx-Verarbeitung macht in C.2 der WLAN-Treiber auf derselben Leitung.
13. **`soc@0`-ranges (Gerät r30):** `soc@0` übersetzte nur 0x0–0x3FFFFFFF; das Config-/MEM-Fenster 0x60000000 lag außerhalb, `of_address_count()` brach beim 5. `reg`-Eintrag ab („config“/„cmu“ fehlten, Probe -EINVAL ohne Hardwarezugriff). Fix: zweiter Eintrag `<0x60000000 0x0 0x60000000 0x1000000>` in `soc@0` (r31).
14. **Abschluss-Review (r32):** Der IRQ-Handler meldet `IRQ_HANDLED` nur noch bei gesetzten **und** freigegebenen Bits (`gs101_pcie_irq_owned()`, KUnit) – IRQ2 meldet dauerhaft 0x30000000, sonst erkennte Linux eine hängende Leitung nie; Link-Abbruch wird einmal gemeldet und seine Freigabe dann abgeschaltet. `core_up` schaltet zuerst LTSSM aus (`gs101_pcie_core_pre`, KUnit), damit ein nach Warmstart stehengebliebenes LTSSM-Enable nicht vorzeitig trainiert und `rc_setup` (ASPM aus) übersprungen wird.

