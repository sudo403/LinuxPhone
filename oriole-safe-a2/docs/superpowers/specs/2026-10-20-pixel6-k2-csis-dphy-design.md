# Phase K.2 – CSIS + D-PHY-Empfänger für den Frontsensor IMX355 (Pixel 6, gs101)

Stand 2026-10-20. Vorgänger: K.1 (IMX355 probt, Chip-ID 0x0355, Kernel r113 geflasht). Spike: `docs/kamera/2026-10-19-kamera-spike.md`.

## 1. Absicht

**Langfristziel des Nutzers (2026-10-20):** Die Kameras sollen „so wie unter Android" nutzbar sein – zuerst die
Frontkamera, danach die Hauptkamera. Ein erstes Bild in einer Kamera-App, das deutlich schlechter aussieht als unter
Android, ist ausdrücklich ein Erfolg (Weg: Rohbild + Software-Bildverarbeitung über libcamera; Googles ISP wird nicht
nachgebaut).

**K.2 ist ein Zwischenschritt dorthin:** Der Bildstrom des IMX355 kommt über MIPI CSI-2 im SoC an. Nachweis: Beim
Streamen zählt der CSIS-Empfänger Frame-Start/Frame-Ende im Takt der Bildrate, ohne Protokollfehler. Noch kein Bild im
Speicher (das ist K.3), kein Videoknoten, keine App.

## 2. Ziele, Nicht-Ziele, Anti-Ziele

**Ziele**
1. Energiedomäne `pd_csis` und Takte so einschalten, dass CSIS-/PHY-Register gefahrlos lesbar sind; `csis_version` lesen.
2. D-PHY (DC-PHY 0x0504, D-PHY-Modus) für 4 Lanes konfigurieren, Isolation lösen, Reset freigeben.
3. CSIS-Link konfigurieren (Lanes, VC 0, RAW10, Auflösung des IMX355-Modus) und aktivieren.
4. Herausfinden, **welcher der 8 CSIS-Links** zur Frontkamera gehört (steht in keiner DT; die Android-HAL wählt ihn).
5. IMX355 streamen lassen und Frame-Start/-Ende sowie Fehler-Interrupts zählen; Stop/Start wiederholbar.
6. Bei Nichtnutzung: Domäne aus (kein Mehrverbrauch gegenüber r113).

**Nicht-Ziele (K.2)**
- CSIS-DMA, EBUF, SysMMU, Puffer im Speicher (→ K.3).
- V4L2-Videoknoten, libcamera, Kamera-App, Entbayern (→ K.4).
- Hauptkamera GN1 / Ultraweitwinkel IMX386 (später, eigener Sensortreiber nötig).
- Googles ISP-Blöcke (PDP/IPP/ITP/MCSC/VOTF …), Stromoptimierung über „Domäne aus" hinaus.
- Upstream-Tauglichkeit (privates Projekt, nichts einreichen).

**Anti-Ziele** (wäre ein Fehlschlag, auch wenn es „läuft")
- Registerzugriffe bei abgeschalteter Domäne (gs101 hängt dabei hart auf, siehe 5d.2).
- Ein Treiber, der Display/WLAN/Suspend oder den schon funktionierenden K.1-Stand (slg51000/imx355-Probe) beschädigt.
- Dauerhaft eingeschaltete Kamera-Domäne oder dauerhaft laufender MCLK/Sensor im Leerlauf über das heutige Maß hinaus.

## 3. Fakten (Recherche 2026-10-20)

### 3.1 Adressen, IRQs, Domäne, Takte (Android-Basis-DT `vendor_boot`, Knoten `lwis_csi`)
| Block | Basis | Größe | Bemerkung |
|---|---|---|---|
| CSIS-Link 0…7 | 0x1A440000 + n·0x10000 | 0x1000 | je Link ein Empfänger |
| CSIS-EBUF | 0x1A4C0000 | 0x100 | K.3 |
| CSIS-DMA | 0x1A4D0000 | 0x10000 | K.3; DMA0 ab +0x7000 |
| CSIS-PHY | 0x1A4F0000 | 0x10000 | Bias +0x1000; PHY n bei +0x1300, 0x1B00, 0x2300, 0x2600, 0x2B00, … (DT `mipi_phy_csisN_m0s4s4s4s4s4`) |
| SYSREG_CSIS | 0x1A420000 | 0x10000 | PHY-Reset-Syscon bei +0x500 (8 Byte, Bit = Link) |
| CMU_CSIS | 0x1A400000 | – | fehlt in clk-gs101 (wie früher CMU_DISP) |

- IRQs (GIC SPI): Link n: `src0`, `src1`, `fs`, `fe` → 0x126 + n (je Link vier Namen auf einer Leitung, Level).
  CSIS-DMA 0x12E…, EBUF 0x132… (K.3).
- D-PHY: `samsung,mipi-phy-m0s4s4s4s4s4` = **5 PHYs à 4 Lanes** (S0 @+0x1300 und S1 @+0x1B00 mit Fenster 0x500;
  S2/3, S4/5, S6/7 als Paare zu je 2×0x300, teilbar 2+2). Bei den ungeraden Hälften (Links 3/5/7) liegt die
  Taktlane hinter den Datenlanes (HAL: `m1_dphy_s3c_gnr_con0` @+0x2800) → Google-Fall `0504_0002` „Data lane first".
  PMU-Isolation **0x3EBC** (gemeinsam), Reset-Bit = Link-Nummer in SYSREG_CSIS+0x500 (Polarität unbelegt),
  `owner = 1` (CSIS).
- HAL-Block „csi": `CSIS_SC_CON0..2` bei +0x408…0x410 – vermutlich SYSREG_CSIS (0x1A420408…), Zuordnung
  Link → Ausgang (PDP/OTF/DMA). Unbelegt, ob für FS/FE im Link nötig (siehe 7).
- Energiedomäne: Android `power-domains` = CSIS-Domäne; Mainline hat `pd_csis` (gs101.dtsi, `power-domain@2400`,
  `samsung,dtzpc = <&dtzpc_csis>`), seit 5d.1 abgeschaltet und ohne Verbraucher.
- Takte: Android `UMUX_CLKCMU_CSIS_BUS` + `CIS_CLKn`/`GATE_DFTMUX_CMU_CIS_CLKn`. Mainline CMU_TOP kennt
  `CLK_MOUT/DOUT/GOUT_CMU_CSIS_BUS`; CIS_CLK1 (MCLK) läuft bereits (K.1, CLK_IS_CRITICAL).
- Android markiert `lwis_csi` mit `samsung,tzmp = "true"` (Secure-Kamera möglich) – Normalbetrieb ohne TZ-Schutz erwartet.

### 3.2 Registerkarte
- **Offsets (gs101-genau):** Googles HAL `liblyric_hwl.so` (Stock-APEX `com.google.pixel.camera.hal`) enthält
  Registertabellen {Block, Name, Offset}. Extrahiert nach `docs/kamera/2026-10-20-k2-hal-csis-register.txt`
  (Werkzeuge `tools/hal-sfr/`). CSIS-Link: `csis_version` 0x0, `csis_cmn_ctrl` 0x4, `csis_upd_sdw` 0xC,
  `csis_int_src0` 0x14, `csis_int_msk1` 0x18, `csis_int_src1` 0x1C, `isp_config_chN` 0x40+N·0x10,
  `isp_resol_chN` 0x44+N·0x10, `frm_cnt_ch0` **0x500**, `lrte_config` 0x600, `dbg_option_suite` 0x690,
  `phy_cmn_ctrl` 0x704. Nur Offsets, keine Bitfelder.
- **Bitfelder + Abläufe:** Samsung GPL `fimc-is-hw-csi-v5_2.{c,h}` (Exynos 9825, `quellen/samsung-d2s/…/sensor/csi2/`).
  Offsets stimmen bis auf die gs101-Verschiebungen oben überein (v5.2: `INT_MSK0` 0x10, `FRM_CNT_CH0` 0x100,
  `LRTE` 0x120, `DEBUG_OPTION_SUITE` 0x500; `csis_upd_sdw` 0xC gibt es in v5.2 nicht). Felder u. a. `LANE_NUMBER`
  [9:8], `UPDATE_SHADOW` [19:16], `SW_RESET`, `CSI_EN`, Interrupt-Bits in `INT_SRC0/1`, `DATAFORMAT`/
  `VIRTUAL_CHANNEL` in `ISP_CONFIG`.
- **D-PHY-Ablauf (unbestätigt):** Google GPL `phy-exynos-mipi.c` (`quellen/soc/gs/drivers/phy/samsung/`), Fall
  `__set_phy_cfg_0504_0000_dcphy` (4 Lanes, D-PHY-Modus 0xD): Bias-Register, Takt-/Datenlanes, `SETTLE` je Lane,
  Deskew. **Achtung:** Googles Treiber ruft `phy_cfg_table` selbst nie auf (seine `phy_ops` schalten nur die
  PMU-Isolation; das Reset-Bit wird nur gelesen). Unter Android programmiert die HAL die PHY direkt über LWIS.
  Version 0x0504/0000 und alle Werte sind daher eine plausible, aber unbestätigte Ausgangsbasis; die Version kommt
  vom Aufrufer, nicht aus der Hardware.
- Mainline-Vorlage gleicher IP-Familie: `drivers/media/platform/nxp/imx-mipi-csis.c`.

### 3.3 Sensor
- Mainline `imx355` (lokal: 24,576 MHz MCLK, Reset aktiv-low, Regler einzeln), 4 Lanes, `link-frequencies` 368,64 MHz
  (≈ 737 Mbit/s je Lane), RAW10. **4 Lanes sind belegt per Rechnung:** Android betreibt die Front mit voller
  Auflösung bei 30 fps (HAL-Modus `…medusa_normal_full_16_9_1080p_30fps…`), ≈ 3264×2448×10 bit×30 ≈ 2,4 Gbit/s
  Nutzdaten bei ~700 Mbit/s je Lane → 4 Lanes nötig. Kandidaten-Links daher **0, 1, 2, 4, 6** (4-Lane-fähige PHYs). Android-Front-MIPI-Raten laut `camera_front_mipi_coex_table.csv`: 694,27 / 706,56
  (Einheit vermutlich Mbit/s). Abweichung ist für K.2 unkritisch, solange Settle zur tatsächlichen Rate passt.

## 4. Entscheidungen (vom Nutzer)
- Weg zum Bild: Rohbild + Software-Bildverarbeitung (libcamera), kein Nachbau von Googles ISP.
- Reihenfolge: Frontkamera zuerst, Hauptkamera danach.
- Gebaut wird auf dem Baurechner; Flashen nur mit Freigabe; nichts upstream.

## 5. Entwurf (Claudes Vorschlag; für den Umsetzer)

**Treiber** `drivers/media/platform/samsung/gs101-csis/` (Modul `gs101_csis`, lokaler Patch, Muster wie `gs101-drm`):
- Ein Plattformgerät je benutztem Link (`compatible = "google,gs101-csis"`), `reg` = Link-Register + PHY-Fenster
  (+ SYSREG-Reset per Syscon-Phandle), IRQ des Links, `power-domains = <&pd_csis>`, Takt `CSIS_BUS`,
  PMU-Syscon für die Isolation. DT-Graph: `port@0`-Endpoint ↔ `imx355_ep` (`data-lanes`, `link-frequencies`).
- V4L2: asynchroner Notifier bindet den Sensor; der Treiber registriert `v4l2_device` + `media_device` und Subdev-Knoten
  (dann erscheinen `/dev/media0` und `/dev/v4l-subdev*`; Formate per `media-ctl` setzbar). In K.3 wandert die
  Media-Gerätrolle ggf. zum DMA-/Capture-Treiber.
- D-PHY im selben Treiber (eigene Datei `gs101_csis_phy.c`), Sequenz aus `__set_phy_cfg_0504_0000_dcphy`; Settle aus
  der Bitrate (Formel/Tabelle aus Samsung/Google, im Ledger festhalten). Kein generischer PHY-Treiber in K.2.
- Runtime-PM: Domäne nur während des Streamens (bzw. während Diagnose-Lesungen) an; CMU_CSIS-Bedarf beim ersten
  Einschalten ermitteln (Gates/QCH), ggf. Rückschreiben wie bei CMU_DISP (5d.2).
- Start/Stopp in K.2 über debugfs (`gs101-csis/<link>/stream`: `1`/`0`), weil es ohne Videoknoten keinen
  Benutzer-Startpunkt gibt; Ablauf: Domäne an → PHY → CSIS-Config → Sensor `s_stream(1)` (bzw. `enable_streams`).
- Interrupt-Handler zählt FS/FE je Kanal und Fehlerarten (ECC, CRC, Wrong-Config, Lost-FS/FE, SOT …); debugfs zeigt
  Zustand, Zähler, `frm_cnt_ch0`, `phy_cmn_ctrl`/PHY-Status und einen Registerdump (nur bei Domäne an).
- **Link-Suche:** Diagnosemodus (Modulparameter oder debugfs), der die Kandidaten-Links 0, 1, 2, 4, 6 (4 Lanes)
  nacheinander konfiguriert, den Sensor streamen lässt und je Link PHY-Status/FS-Zähler meldet. Ergebnis kommt
  fest in den DT. Erst Links 0/1 (eigenes 4-Lane-Fenster), dann die Paar-PHYs.
- **Vorgehen bei der PHY (Claudes Entscheidung):** zuerst die Werte aus Googles `0504_0000` und Samsungs v5.2
  probieren; erreicht die PHY keinen HS-Empfang (Stop-State bleibt, SOT-Fehler, keine FS), dann REA-Schritt:
  die PHY-/CSIS-Schreibfolgen aus `liblyric_hwl.so` rekonstruieren (Nutzer-Tipp: REA, wenn Verhalten nicht
  messbar/ableitbar ist). Werte von `CSIS_SC_CON0..2` (SYSREG_CSIS+0x408) beim ersten Einschalten lesen und
  ins Ledger.

**Sicherheit/Notbremse:** `blacklist gs101_csis` in `/etc/modprobe.d/`; Registerdumps nie bei Domäne aus;
kein `/dev/mem` auf 0x1A4x_xxxx. K.1-Verhalten (imx355-Probe) bleibt unverändert, wenn der neue Treiber fehlt.

## 6. Abnahme
1. Domäne an/aus 20× ohne Hänger; `csis_version` lesbar (Wert ins Ledger, mit v5.2 vergleichen).
2. Frontlink identifiziert (PHY verlässt Stop-State bzw. FS-Interrupts nur auf einem Link).
3. 10 s Streamen: FS- und FE-Zähler ≈ Bildrate × 10 (±1), keine ECC/CRC/Wrong-Config-Fehler; `frm_cnt_ch0` zählt mit.
4. 10× Start/Stopp ohne Fehler; danach Domäne aus (`pm_genpd_summary`: `csis off`).
5. Rückschritte: Display, WLAN, BT, Audio, s2idle (ein Zyklus), Neustart unverändert; Strom im Leerlauf wie r113.

## 7. Risiken / dem Umsetzer überlassen
- gs101-Abweichungen von v5.2 (z. B. Schattenregister `csis_upd_sdw` 0xC statt `UPDATE_SHADOW` in `CMN_CTRL`) –
  per Lesen/Experiment klären, im Ledger festhalten.
- CMU_CSIS: welche Gates nötig sind; unbekannte Adressen nie lesen (Hänger-Gefahr).
- DTZPC/Secure-Einstellungen der Domäne (5d.1-Muster: TZPC-SMC beim Einschalten).
- Settle-Wert; tatsächliche Bitrate des IMX355-Modus bei 24,576 MHz MCLK.
- IMX355-Modus/Auflösung: Mainline-Modi verwenden; `ISP_RESOL` muss zum Modus passen.
- Wahl der Testmethode für die Link-Suche.
- Ob `CSIS_SC_CON0..2` (Weiche Link → Ausgang) für FS/FE im Link gesetzt sein muss; falls ja, wird die Link-Suche
  zweidimensional (Weiche × Link).
- Polarität/Bedeutung des PHY-Reset-Bits in SYSREG_CSIS+0x500.

## 8. Claudes Entscheidungen (zur Prüfung durch den Nutzer)
- Eigener Treiber `gs101-csis` (statt LWIS-Port oder Erweiterung von `imx-mipi-csis`), PHY im selben Treiber.
- Start/Stopp in K.2 über debugfs (kein Videoknoten).
- 4 Lanes und Kandidaten-Links 0/1/2/4/6 (Herleitung 3.3).
- PHY erst mit bekannten Werten, REA nur als Rückfall.

## 9. Ergebnis (2026-10-20, Kernel r121)
- Frontsensor auf **Link 4**; CSIS v5.4; Settle-Fenster 16…55 (Tabelle 37); Interrupt-Bitlage von gs101 und
  `ISP_CONFIG`-VC-Feld [17:16] weichen von v5.2 ab (Ledger `docs/kamera/2026-10-20-k2-ledger.md`).
- Abnahme: 1 ✓, 2 ✓, 3 teilweise (30,8 Bilder/s, CRC ≈ 0, aber zeilenweise LOST_FS/H-/VRESOL-Mismatch, ECC/ID/OVER –
  nach K.3), 4 ✓, 5 ✓ (ein Suspend-Zyklus, Rückschritte ok, Leerlaufstrom nicht gemessen).
