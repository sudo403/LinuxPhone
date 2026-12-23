# Pixel 6 (google-oriole) – Phase 5c: DECON, DSC und DPP selbst initialisieren

Datum: 2026-10-13
Status: Entwurf, Spec zur Durchsicht
Roadmap: `docs/roadmap.md` (Teil D „Display richtig“). Vorgänger: Spec 5b `docs/superpowers/specs/2026-10-13-pixel6-phase5b-dsim-dphy-design.md`, Ledger 5b `docs/phase5/2026-10-13-phase5b-ledger.md`
Grundlagen: Registertabelle `docs/phase5/2026-10-13-phase5c-registertabelle.md` (Android-CAL gegen Bootloader-Dump), Reset-Messung `docs/phase5/2026-10-13-reset-probe/` (Logbuch 2026-10-13 18:36)

## 1. Ziel und Rahmen

**Ziel 5c:** Bei „Display aus“ stoppt `gs101-drm` den DECON0 und setzt DECON0, beide DSC-Encoder sowie DPU_DMA/DPP L0 per Software-Reset zurück. Bei „Display an“ baut der Treiber alles selbst wieder auf: DECON, Datenpfad, DSC, Fenster 5, DPP. Nur beim Start übernimmt er noch den Bootloader-Zustand, wie in 5a/5b.

Der direkte Akku-Nutzen ist klein. Ein gestoppter DECON spart höchstens wenige mA, die Takte laufen weiter (5d). Der eigentliche Wert:
- Nach dem ersten Aus/An hängt die ganze Anzeigekette nicht mehr vom Bootloader ab. Damit ist 5c die Generalprobe für 5d: Schaltet dort die Energiedomäne ab, sind alle Register weg.
- Die Init ist nachweislich vollständig: Nach dem Reset stehen gemessene Reset-Werte in den Registern, und nach der eigenen Init gleichen sie wieder dem Bootloader-Dump.

**Nutzerentscheidungen (2026-10-13):**
- **Reset-Tiefe „alles“:** DECON-Reset, DSC-Reset und IDMA/DPP-Reset. Android setzt nur den DECON zurück; DSC und DPP lässt es stehen.
- **5b-Reste kommen mit in 5c** (Abschnitt 4.9).
- **Reset-Messung vorgezogen:** Was die Resets löschen, wurde vor dieser Spec am Gerät gemessen (Abschnitt 3.1).

**Rahmen (unverändert):**
- privat, **nichts upstream**; alles als `local:`-Patches in pmaports, Export nach `patches/pmaports/`
- schreibende Gerätebefehle (Flashen) nur nach Freigabe; jeder Geräteversuch ins Logbuch
- Builds auf dem Baurechner mit sichtbarem Fortschritt (tmux + `pmbootstrap log`); Code auf dem Laptop x1 (Arbeitsteilung wie 5b)
- getestet wird per RAM-Boot, geflasht erst nach der Abnahme

**Nicht Teil von 5c:**
- CMU_DISP, Energiedomänen, Runtime-PM, Hibernation/ULPS (5d)
- Urgent/DTA einschalten, mehr SRAM, mehrere Ebenen, Mischfunktionen außer „Kopieren“, 90 Hz, SysMMU (5e)
- DQE, HDR-Block (`0x1C0E0000`), Partial Update, Writeback
- Register, die die Software-Resets nicht löschen und die die CAL nicht schreibt (Abschnitt 3.4): erst in 5d, wenn ein Domänen-Aus zeigt, ob sie verloren gehen

## 2. Ausgangslage (Kernel r22, geflasht 2026-10-13)

**Treiber nach 5b:**
- `gs101_decon.c` übernimmt den DECON beim Probe (`gs101_decon_check_boot`). Er schreibt nur TRIG_CON (Trigger maskieren/entmaskieren), SHD_REG_UP_REQ und INT_EN. Bei Display aus maskiert er den Trigger und schaltet die IRQs ab; der DECON bleibt an (`GLOBAL_CON` 0x133, RUN_STATUS 1).
- `gs101_dpp.c` schreibt je Commit nur Format, SRC_SIZE, SRC_OFFSET, IMG_SIZE und BASEADDR_Y8. Eine DPP-Init gibt es nicht, die Ebene hat kein `atomic_disable`.
- `gs101_dsim.c` stoppt und initialisiert DSIM und D-PHY selbst (5b). Die Abläufe sind Daten in `gs101_dsim_seq.c`, ausgeführt von `gs101_dsim_run()`.
- Commit-Ablauf: `drm_atomic_helper_commit_planes(…, DRM_PLANE_COMMIT_ACTIVE_ONLY)`. Bei einem Modeset nimmt `drm_atomic_helper_check_modeset` die Ebenen mit in den Commit (`drm_atomic_add_affected_planes`). Beim Einschalten läuft also DPP-`atomic_update` vor DECON-`atomic_flush`. Beim Ausschalten sieht die Ebene nichts, weil ihr CRTC inaktiv wird.
- Strom bei Display aus: **237 mA** (r20/r21).

**Android-Ablauf** (`exynos_drm_decon.c`, `cal_9845/decon_reg.c`, `exynos_drm_dpp.c`, `cal_9845/dpp_reg.c`):
- `decon_enable` → `decon_reg_init` (SRAM, Betriebsart, Blender, Urgent, Trigger, Datenpfad, DSC/PPS, Ausgabe-FIFO, IRQs löschen) → `decon_reg_set_interrupts`. Gestartet wird erst im `atomic_flush` mit `decon_reg_start` (DECON_EN|EN_F, Shadow-Update, auf RUN_STATUS warten ≤ 2 ms, Trigger entmaskieren), und zwar bei jedem Commit.
- `decon_disable` → `_decon_reinit_locked` (alle Fenster aus, DPP deinit) → `decon_reg_stop`: Trigger maskieren, per-frame aus, Shadow-Update, ≤ 25 ms auf RUN_STATUS 0 warten, sonst sofort aus. Danach, weil Display aus ein Modeset ist, `decon_reg_reset` (GLOBAL_CON.SRESET).
- Fenster und DPP konfiguriert Android bei jedem Ebenen-Update (`decon_reg_set_window_control`, `dpp_reg_init` beim ersten Update nach „aus“, `dpp_reg_configure_params`).
- `dsc_reg_swreset` ist fehlerhaft (schreibt 0 statt des Reset-Bits) und wird ohnehin nie aufgerufen: Android setzt den DSC nie zurück.

## 3. Registerwerte

### 3.1 Reset-Messung (2026-10-13 18:37, r22, Display aus)

`scripts/reset-probe.sh`, Dumps `docs/phase5/2026-10-13-reset-probe/`. Kein Hänger. `CLOCK_CON` (0x1C305000) ist lesbar, Wert 0.

| Reset | Wirkung | Löscht | Lässt stehen |
|---|---|---|---|
| DECON per-frame aus | GLOBAL_CON 0x133 → 0x122, RUN_STATUS sofort 0 | – | – |
| **GLOBAL_CON.SRESET** (Bit 28) | löscht sich selbst; GLOBAL_CON danach **0x20** (nur IDLE) | DECON main: INT_EN, INT_EN_EXTRA, DATA_PATH_CON_0, SRAM_EN_*, BLD_BG_IMG_SIZE_PRI, OF_SIZE_0–2, OF_TH_TYPE, Schatten, FRAME_COUNT; **WINCON5** (→ 0) | **TRIG_CON** (0x3070), TRIG_CON_SECURE, INT_TIMEOUT_VAL, OF_WM_CON, WAIT_CYCLE, alle **DECON_WIN**-Register, ganz **DECON_SUB** (DSC, DSIMIF) |
| **DSC_CONTROL_1.DSC_SW_RESET** (Bit 28), je DSC0/DSC1 | wirkt sofort, löscht sich selbst (Lesewert 0x20) | CONTROL_0 (→ 0), CONTROL_1 (→ 0x20), CONTROL_3 (→ 0), PPS04_07 … PPS32_35, PPS76_79 … PPS84_87 | PPS00_03, PPS36_39 … PPS72_75, PPS56/57, CRC_0, **TZ_CONTROL** |
| **RDMA_ENABLE.IDMA_SRESET** (Bit 8) + **DPP_COM_SWRST_CON.DPP_SRESET** (Bit 0) | beide löschen sich selbst | RDMA_IRQ (→ 0xFF6), IN_CTRL_0 (→ 0x00400000), SRC_SIZE, IMG_SIZE, BASEADDR_Y8, RECOVERY_CTRL/DEADLOCK_CTRL (→ 0xFFFFFFFE), Schatten; DPP IRQ_MASK (→ 3), LC_CON, IO_CON, IMG_SIZE (→ 0) | RDMA_ENABLE (MO 0x40), QoS-LUTs, BUS_CTRL, DYNAMIC_GATING, **MST/SLV_SECURITY** (1), **DPP_COM_TZPC** (1) |

Folgerungen:
- **TE-Polarität geht nicht verloren:** TRIG_CON überlebt den Reset. Der Treiber schreibt trotzdem den ganzen Ruhewert 0x3070 (Abschnitt 3.2).
- **DSC_CONTROL_0 = 0xE gibt es nur vom Bootloader.** Die CAL schreibt es nie; nach dem DSC-Reset steht 0 darin. Der Treiber schreibt 0xE.
- **PPS36–75 überleben den DSC-Reset** (VESA-Standardwerte, gleich der Panel-PPS). Die CAL schreibt sie nie, auch nicht nach einem Domänen-Aus. Vermutlich sind es also Reset-Werte; gemessen ist nur, dass der Software-Reset sie stehen lässt. 5c schreibt sie nicht (Abschnitt 3.4).
- **Die TZPC-/Security-Register überleben alle drei Resets.** Bliebe der DMA „secure“, würde er nicht mehr lesen; das passiert in 5c nicht. Erst ein Domänen-Aus (5d) kann sie löschen.
- **Nach dem Reset kann der Bootloader wieder übernehmen:** Neustart aus dem Reset-Zustand brachte das Bild zurück, r22 bootete normal und übernahm.

### 3.2 Init-Werte DECON0

Regel wie in 5b: Ziel ist Registergleichheit mit dem Bootloader-Dump `docs/phase5/2026-10-13-regdump-2.txt`. Wo die CAL-Formel bzw. das Android-DT abweicht, gilt der Bootloader-Wert als benannte Konstante mit Kommentar (Quelle, CAL-Wert). Reihenfolge wie `decon_reg_init`.

**DECON main (`0x1C300000`):**

| Register (+Off) | Wert | Herkunft |
|---|---|---|
| CLOCK_CON (+0x5000), Maske 0x11011111 | 0 | CAL `set_clkgate_mode(0)`; gemessen 0 |

**Schreibregel:** Register, die ein Software-Reset löscht (Abschnitt 3.1), schreibt die Init vollständig (Schreiben statt Lesen-Ändern-Schreiben). Ausgenommen ist nur GLOBAL_CON mit seinen Statusbits. So hängt das Ergebnis nicht von Reset-Werten ab; das prüft der Vergiftungslauf (4.8).
| SRAM_EN_OF_PRI_0 (+0x210) | **0x00001111** | **Bootloader** (CAL 0x11111111) |
| SRAM_EN_OF_PRI_1 (+0x214) | **0** | **Bootloader** (CAL 0x00011111) |
| SRAM_EN_OF_SEC_0 (+0x218) | 0x00001111 | CAL = Bootloader |
| GLOBAL_CON (+0x20), Masken 0x100 / 0x100000 | Command-Mode, 8 bpc | CAL |
| BLD_BG_IMG_SIZE_PRI (+0x220) | 0x09600438 | CAL |
| OF_URGENT_EN, OF_RD_URGENT_0/1, OF_WR_URGENT_0, OF_DTA_CONTROL, OF_DTA_THRESHOLD (+0x2C0–0x2D4) | **alle 0** | **Bootloader** (Android-DT: rd 0x800/0x400/0x10, DTA 0x3200/0x600 an) |
| TRIG_CON (+0x30) | **0x00003070** | Bootloader-Ruhewert: HW-Trigger von DDI0 maskiert, EN 0, Bits 5/6/12/13 wie gemessen (CAL setzt nur EN/SEL/MASK) |
| OF_PIXEL_ORDER (+0x2A0), Maske 0x70 | 0 (RGB, weil DSC) | CAL |
| DATA_PATH_CON_0 (+0x200) | 0xB1 (DSCC, DSC1, DSC0, DSIMIF0; Dither/DQE aus) | CAL |
| OF_SIZE_0 / OF_SIZE_1 / OF_SIZE_2 (+0x290/0x294/0x298) | 0x096000B4 / 0xB4 / 0x003000B4 | CAL |
| OF_TH_TYPE (+0x29C) | 5 (1H) | CAL (dort Maske 0x7; hier ganz geschrieben, Schreibregel) |
| GLOBAL_CON, Maske 0x1 | EN_F 0 (per-frame aus, wie `configure_lcd`) | CAL |
| INT_PEND / INT_PEND_EXTRA (+0x70/0x74) | 0x00303000 / 0x11 (löschen) | CAL |
| INT_EN (+0x60) | **0x00003011** (FRAME_DONE, FRAME_START, EXTRA, INT_EN) | CAL ohne DQE-Bits; Bootloader 0x3000 (IRQs aus), 5a/5b 0x3001 |
| INT_EN_EXTRA (+0x64) | 0x11 (RESOURCE_CONFLICT, TIME_OUT) | CAL = Bootloader |

**DECON_SUB (`0x1C320000`):**

| Register | Wert | Herkunft |
|---|---|---|
| DSIMIF0_SEL (+0x8000) | 0 (DSIM0) | CAL |
| DSC0/DSC1 CONTROL_0 (+0x0000/+0x1000) | **0x0000000E** | **Bootloader** (CAL schreibt nicht; Reset 0) |
| DSC0/DSC1 CONTROL_1 (+0x0004) | 0x222 | CAL |
| DSC0/DSC1 CONTROL_3 (+0x000C) | 0x30B4 | CAL |
| PPS00_03 … PPS32_35 (+0x020 … +0x040) | 0x11000089, 0x30800960, 0x021C0030, 0x021C021C, **0x020001B4**, 0x002004A6, 0x0007000C, 0x020B021F, 0x180010F0 | CAL; **PPS16_19 Bootloader** (`initial_dec_delay` 436; CAL und Panel-PPS 526 = 0x0200020E) |
| PPS56_59 (+0x058), Maske 0xFFFF | 0x0102 (oberes Halbwort 0x7D7E bleibt, Reset-Wert) | CAL |
| PPS76_79 / 80_83 / 84_87 (+0x06C/0x070/0x074) | 0x1AB62AF6 / 0x2B342B74 / 0x3B746BF4 | CAL (`is_scrv4` 0) |

PPS-Herleitung (`dsc_calc_pps_info`, 2 Encoder à 1 Slice von 540 × 48, 8 bpp) und Gegenprobe mit der Panel-PPS: Registertabelle, Abschnitt 2.3.

**Fenster 5** (`DECON_WIN` `0x1C315000`, `DECON0_WINCON` `0x1C335000`):

| Register | Wert | Herkunft |
|---|---|---|
| WIN5 FUNC_CON_0 (+0x4) | **0x00000102** (PD_FUNC_COPY, Alpha-Quelle AF) | **Bootloader** (CAL USER_DEFINED 0x00FF0D02; COPY gibt bei einer opaken Ebene dasselbe Bild) |
| WIN5 FUNC_CON_1 (+0x8) | **0** | **Bootloader** (CAL 0x06000600, bei COPY ohne Wirkung) |
| WIN5 START_POSITION / END_POSITION (+0xC/+0x10) | 0 / 0x095F0437 | CAL |
| WIN5 COLORMAP_0/1, START_TIME_CON (+0x14/0x18/0x1C) | 0 | CAL |
| WINCON0–4 CON | 0 | CAL (`_decon_reinit_locked`) |
| WINCON5 CON | 0x1 (EN, Kanal 0 = DPP L0, keine Füllfarbe) | CAL |

**Start (je Commit, nach dem Ebenen-Update):** GLOBAL_CON Maske 0x3 → DECON_EN|EN_F; SHD_REG_UP_REQ = GLOBAL|CMP|WIN5 (wie bisher `gs101_shd_up_req()`); ≤ 2 ms auf RUN_STATUS (Bit 4) = 1 warten; Trigger entmaskieren (wie bisher).

### 3.3 Init-Werte DPU_DMA und DPP L0

**Einmal nach Reset (`dpp_reg_init`):**

| Register | Wert | Herkunft |
|---|---|---|
| RDMA_IRQ (+0x004) | **0** (Masken 0, IRQ_ENABLE 0) | **Bootloader** (CAL IRQ_ENABLE 1; der Treiber fordert die DMA-IRQ nicht an; Reset 0xFF6) |
| RDMA_QOS_LUT_LOW/HIGH (+0x130/0x134) | 0x44444444 | CAL |
| RDMA_DYNAMIC_GATING_EN (+0x140) | 0 | CAL |
| RDMA_IN_CTRL_0 (+0x008) | 0xFF400000 (Alpha 0xFF, IC_MAX 0x40, Rest 0; ganz geschrieben) | CAL |
| RDMA_ENABLE (+0x000), Maske 0xFF000000 | 0x40000000 (ASSIGNED_MO 0x40) | CAL |
| RDMA_RECOVERY_CTRL (+0x070) | **0x001339E0** | **Bootloader** (CAL: Laufzeit-Takt `rcv_num`, hier 630000 fest) |
| RDMA_DEADLOCK_CTRL (+0x100) | **0x03D487A1** | **Bootloader** (EN 1, 630000 × 51) |
| DPP_COM_IRQ_MASK (+0x014) | **0** | **Bootloader** (Reset 3) |
| DPP_COM_IRQ_CON (+0x010) | **0** | **Bootloader** (CAL IRQ_EN 1) |
| DPP_COM_LC_CON (+0x020) | 0x1 | CAL |

**Je Commit (`dpp_reg_configure_params`, wie 5a ergänzt):** RDMA_SRC_OFFSET 0; RDMA_SRC_SIZE (pitch/4 × Höhe, wie 5a); RDMA_IMG_SIZE; **DPP_COM_IMG_SIZE** (neu); RDMA_IN_CTRL_0 Maske 0x7F7F (Format, SBWC-Lossy aus, keine Drehung, CSET aus, keine Kompression, kein Block); RDMA_BASEADDR_Y8; **RDMA_BASEADDR_C8 = 0** (neu); **DPP_COM_IO_CON** (neu): ARGB8888 → 0x80 (Alpha je Pixel), XRGB8888 → 0 (CAL `dma_dpp_reg_set_format`). Die Formatcodes bleiben die gemessenen aus 5a: ARGB8888 → 0, XRGB8888 → 4 (die Android-Tabelle 3/7 stimmt hier nicht).

### 3.4 Was 5c bewusst nicht schreibt

Diese Register überleben die Software-Resets und werden von der CAL nicht geschrieben: DSC PPS36_39 … PPS72_75 und das obere Halbwort von PPS56_59 (vermutlich Reset-Werte); DECON TRIG_CON_SECURE, INT_TIMEOUT_VAL, OF_WM_CON, WAIT_CYCLE_AFTER_SFR_UPDATE; DSIMIF0/1 TE_TIMEOUT_CON, DSIMIF1_SEL; WIN0–5 SECURE_CON; DSC TZ_CONTROL, CRC_0; RDMA_BUS_CTRL, MST/SLV_SECURITY; DPP_COM_TZPC. In 5c bleiben sie unverändert. Ihre Werte stehen als **5d-Kandidaten** in der Spec von 5d: Dort zeigt erst ein Domänen-Aus, welche davon verloren gehen und ob sie non-secure überhaupt schreibbar sind. Für die TZPC-Register hat Android `need_smc` an den Energiedomänen; die stellt EL3 wieder her.

## 4. Design

### 4.1 Aufbau

| Datei | Inhalt in 5c |
|---|---|
| **`gs101_seq.{c,h}` (neu, aus `gs101_dsim_seq.h` herausgelöst)** | gemeinsames Schrittformat `{Bereich, Art, Offset, Maske, Wert}`; Bereiche DSIM, DPHY, BIAS, SYSREG, **DECON, WIN, WINCON, SUB, DMA, DPP**; Arten Schreiben/RMW/Warten (≤ 2 ms) und **Warten auf Bild** (≤ 25 ms); gemeinsamer Ausführer `gs101_seq_run()` (bisher `gs101_dsim_run()`), auch für DECON und DPP |
| **`gs101_decon_seq.{c,h}` (neu, rein)** | DECON-Init mit Fenster 5, IRQs an, Start, Stopp per-frame, Stopp sofort, Reset (DECON + DSC); DPP-Init, DPP-Commit (aus Puffergröße, Adresse, Format), DPP-Stopp (Deinit + Resets); alle Konstanten aus Abschnitt 3.2/3.3 |
| **`gs101_decon_seq_test.c` (neu)** | KUnit: Registermodell mit **gemessenen** Reset-Werten (Abschnitt 4.8); Stopp → Reset → Init → Commit-Werte; jedes Konfigurationsregister gegen den Bootloader-Dump; Reihenfolge-Prüfungen |
| **`gs101_seq_test.c` (neu)** | KUnit für `gs101_seq_run()` auf Speicherpuffern statt MMIO: Schreiben, RMW, Warten erfüllt, Warten mit Zeitlimit, „best effort“ läuft nach einem Zeitlimit weiter (5b-Rest „STOPSTATE bleibt 0“) |
| `gs101_dsim_seq_test.c` | Modell mit den gemessenen DSIM-Resetwerten aus `docs/phase5/2026-10-13-dsim-regs-r20-aus.txt` statt 0 (5b-Rest) |
| `gs101_regs.h` | DECON-, DSC-, Fenster-, DMA- und DPP-Register für Init/Stopp/Reset |
| `gs101_hw.{c,h}` | reine Helfer: `gs101_dpp_io_con(fourcc)`, Start-/Stopp-Entscheidung (Abschnitt 4.4), KUnit in `gs101_hw_test.c` |
| `gs101_decon.c` | Zustände, Init/Stopp/Reset über `gs101_seq_run()`, Start im `atomic_flush`, `decon_keep`, debugfs `decon` (erweitert) und `decon-regs` (neu) |
| `gs101_dpp.c` | Init nach Reset, vollständige Commit-Werte, `atomic_disable` (Deinit + Reset), debugfs `dpp-regs` (neu) |
| `gs101_dsim.c` | nutzt `gs101_seq_run()`; 5b-Reste (Abschnitt 4.9) |
| DT | unverändert (DECON hat `sub` schon; DPP `dma`/`dpp`) |

Keine Änderung an Gerätepaket und Panel-Treiber. Die Kernel-Patches 0006–0008 werden neu exportiert, pkgrel steigt jeweils um 1.

### 4.2 Zustände von DECON und DPP

| Zustand | DECON | DPP |
|---|---|---|
| `übernommen` | Boot, Bootloader-Zustand (wie 5a/5b) | Boot, Bootloader-Zustand |
| `an` | eigene Init erfolgreich | nach Reset eigene Init geschrieben |
| `aus` | gestoppt **und** zurückgesetzt | zurückgesetzt |
| `aus-ohne-reset` | Stopp gescheitert (RUN_STATUS blieb 1), daher kein Reset (wie Android) | – |
| `fehler` | Init gescheitert | – |

Übergänge DECON: `übernommen`/`an` → `aus` (bzw. `aus-ohne-reset`) im CRTC-`atomic_disable`; `aus`/`aus-ohne-reset`/`fehler` → `an` bzw. `fehler` im CRTC-`atomic_enable`. Aus `aus-ohne-reset` und `fehler` setzt die Init zuerst zurück (DECON + DSC). `übernommen` bleibt beim ersten Einschalten `übernommen`, solange vorher kein Aus kam.

DPP: `übernommen`/`an` → `aus` in `atomic_disable`; `aus` → `an` beim nächsten `atomic_update` (vor dem Commit-Teil die Init).

### 4.3 Display aus

Reihenfolge in DRM (unverändert aus 5b): Panel `disable` → DSIM-Encoder `disable` (DECON quiesce, DSIM-Stopp) → Panel `unprepare` → **CRTC `atomic_disable`**:

1. Wie bisher: Trigger maskieren, INT_EN-Hauptschalter aus, Wächter abbrechen, offenes Flip-Ereignis senden, `frame_active` = false.
2. Mit `decon_keep` = 1: hier Schluss (Verhalten 5b).
3. **Stopp per-frame** (`decon_reg_stop_perframe_dsi`): INT_EN Maske 0x11 → 0; alle WINCON EN = 0; Trigger maskieren; GLOBAL_CON EN_F = 0; SHD_REG_UP_REQ = GLOBAL|CMP; ≤ 25 ms auf RUN_STATUS = 0.
4. Scheitert 3: **Stopp sofort** (`decon_reg_stop_inst_dsi`): GLOBAL_CON EN|EN_F = 0; SHD_REG_UP_REQ; ≤ 25 ms auf RUN_STATUS = 0.
5. Hat 3 oder 4 geklappt: **Reset**: GLOBAL_CON.SRESET, ≤ 2 ms auf Bit 28 = 0; DSC0 und DSC1 je CONTROL_1 Bit 28 setzen (löscht sich selbst, gemessen); INT_PEND/INT_PEND_EXTRA löschen. Zustand `aus`. Sonst: Fehler ins Log, Zustand `aus-ohne-reset`.
6. **Ebenen aus:** `drm_atomic_helper_disable_planes_on_crtc(old_state, false)` → DPP `atomic_disable`: RDMA_IRQ-Status löschen und alles maskieren, DPP-IRQ-Status löschen und maskieren (`dpp_reg_deinit`), dann IDMA_SRESET und DPP_SRESET, je ≤ 2 ms auf Bit = 0. Zustand DPP `aus`.
7. Einmal ins Log (beim ersten Aus nach dem Boot `dev_info`, sonst `dev_dbg`): GLOBAL_CON, TRIG_CON, DATA_PATH_CON_0, WINCON5, DSC0 CONTROL_1, RDMA_IN_CTRL_0. Das ist der Nachweis „zurückgesetzt“ für Abnahme 4.

Warum diese Reihenfolge: Der DECON steht, bevor der DPP zurückgesetzt wird. Beim Reset liest also kein DMA mehr.

### 4.4 Display an

Reihenfolge in DRM: **CRTC `atomic_enable`** → Panel `prepare` → DSIM-Encoder `enable` (DSIM-Init) → Panel `enable` (Reset, Befehle, TE-an zuletzt) → **DPP `atomic_update`** → **DECON `atomic_flush`** → erstes Bild beim nächsten TE.

1. **CRTC `atomic_enable`:**
   1. Zustand `übernommen` oder `an` (nicht gestoppt, z. B. mit `decon_keep`) → keine Init; nur Trigger maskieren und IRQs an wie bisher.
   2. Zustand `aus-ohne-reset`/`fehler` → zuerst Reset (4.3, Schritt 5).
   3. Sonst **Init-Ablauf** nach Abschnitt 3.2 (DECON main, DECON_SUB, Fenster 5). Zustand `an`. Die Init enthält keine Warteschritte; ein Fehler kann nur aus dem Ausführer kommen (falscher Bereich) → Zustand `fehler`.
   4. In allen Fällen: INT_PEND/INT_PEND_EXTRA löschen, INT_EN = 0x3011, INT_EN_EXTRA = 0x11. Damit gilt das auch im übernommenen Zustand; bisher war es 0x3001.
   5. Nach einer eigenen Init ist der DECON konfiguriert, aber nicht gestartet (DECON_EN 0): Bis zum ersten Commit liest niemand Speicher.
2. **DPP `atomic_update`:** Zustand `aus` → zuerst die DPP-Init (Abschnitt 3.3), Zustand `an`. Dann die Commit-Werte (3.3). Ohne Puffer oder unsichtbar schreibt er wie bisher nichts; der DECON-`atomic_check` verlangt die Primärebene, sobald der CRTC aktiv ist.
3. **DECON `atomic_flush`:** Flip-Ereignis vormerken (wie bisher); **Start** nach Abschnitt 3.2 (EN|EN_F, Shadow-Update, ≤ 2 ms auf RUN_STATUS); Trigger entmaskieren; Wächter stellen. Wird RUN_STATUS nicht 1: Warnung mit GLOBAL_CON, der Trigger wird trotzdem entmaskiert; der Wächter liefert das Flip-Ereignis.
   - Der Start läuft bei **jedem** Commit, wie bei Android. Im übernommenen und im laufenden Zustand ist er eine Nulloperation (EN|EN_F stehen schon, RUN_STATUS ist 1).
   - Die DPP-Werte vor dem Start sind Pflicht: Nach dem Reset steht `RDMA_BASEADDR_Y8` auf 0. Die DRM-Reihenfolge (Ebenen vor `atomic_flush`) garantiert das. Zusätzlich startet `atomic_flush` den DECON nur, wenn die DPP `an` oder `übernommen` ist; sonst gibt es eine Warnung, kein Start und das Flip-Ereignis sofort.

### 4.5 Notschalter, Rückfall

- **`gs101_drm.decon_keep`** (Modulparameter, bool, 0644, Standard 0): DECON und DPP werden bei Display aus nie gestoppt oder zurückgesetzt, Verhalten wie r22. Unabhängig von `dsim_keep`. Wirkt zur Laufzeit ab dem nächsten Aus; dauerhaft über `/etc/modprobe.d/gs101-drm.conf`.
  - Wird `decon_keep` gesetzt, während DECON/DPP schon `aus` sind, läuft beim nächsten An trotzdem die eigene Init (es gibt nichts zu übernehmen).
- **Notbremse** (Blacklist) wie in 5a/5b.
- **Rückweg Kernel:** geflasht bleibt r22, bis die Abnahme bestanden ist.

### 4.6 Rettung (aus 5b)

Unverändert: `disable_all` + `commit_duplicated_state` unter einem Sperrsatz. Neu ist nur, dass die Rettung jetzt auch DECON, DSC und DPP zurücksetzt und neu aufbaut. Das hilft auch bei einem hängenden DECON.

### 4.7 Diagnose (debugfs `gs101-drm/`)

- `decon` (erweitert): Zustand, Zähler (Inits, Stopps, Stopp sofort, Resets, Init-Fehler, Starts ohne RUN_STATUS), dazu wie bisher GLOBAL_CON, TRIG_CON, INT_EN, INT_PEND, INT_PEND_EXTRA, Bildzähler.
- **`decon-regs` (neu):** DECON0 (+0x0000–0x034C, +0x0800–0x0B4C, dazu CLOCK_CON +0x5000), DECON_WIN, DECON0_WINCON, DECON_SUB, in denselben Bereichen und im Zeilenformat von `scripts/dpu-regdump.py`. So geht `diff` direkt gegen `regdump-2.txt` bzw. die Reset-Dumps.
- **`dpp-regs` (neu):** DPU_DMA_L0 und DPP_L0 in den Bereichen des Dump-Skripts.
- `dpp` (erweitert): Zustand.
- Hinweis: Der sysfs-Bildzähler `frame_count` (FRAME_COUNT) beginnt nach jedem Display aus wieder bei 0. Der Reset löscht ihn (gemessen).

### 4.8 KUnit-Modell

- Je Bereich ein Registerfeld. Startwert jedes Registers ist der **Bootloader-Dump** (`regdump-2.txt`), damit „übernommen“ den Ausgangspunkt bildet.
- Die Software-Resets im Modell setzen genau die in Abschnitt 3.1 gemessenen Register auf ihre gemessenen Reset-Werte, die Dumps sind Wort für Wort übernommen. Alle übrigen Register lassen sie stehen, wie am Gerät.
- Ein **Vergiftungslauf** prüft, dass die Init vollständig ist: Alle Register, die die Resets löschen, stehen vorher auf 0xDEADBEEF. Danach Init und Commit-Werte für den Bootloader-Puffer (1080×2400, ARGB8888, Adresse 0xFAC00000). Ergebnis: jedes Konfigurationsregister gleich dem Dump.
- Ausnahmen, je mit Begründung: Status- und Zählerregister (FRAME_COUNT, HW_TE_CNT, RSC_STATUS, INT_PEND, Schattenbereiche, OF_LEVEL, Debug), GLOBAL_CON Bit 4/5 (RUN/IDLE), TRIG_CON EN/MASK (Übergang), INT_EN (0x3011 statt 0x3000), RDMA_IRQ/RDMA_ENABLE Statusbits.
- Ein Stopp-Fall: per-frame gelingt im Modell (RUN_STATUS geht auf 0) → Reset läuft. Ein zweiter Fall: RUN_STATUS bleibt 1 → Stopp sofort, dann ebenfalls Zeitlimit → kein Reset (Zustandsentscheidung in `gs101_hw.c`).
- Die Reihenfolge prüft das Modell auch: Window aus vor dem Stopp, Stopp vor dem Reset, DPP-Reset erst nach dem DECON-Stopp (Treiberreihenfolge, in `gs101_decon_seq` als getrennte Abläufe).

### 4.9 5b-Reste

1. **D-PHY-Lesepfade an die tatsächliche Isolation koppeln:** `gs101_dsim_phy_power()` liefert den Fehler zurück. Der DSIM merkt sich `phy_isolated`; das wird nur gesetzt, wenn der SMC-Schreibzugriff „isolieren“ gelang, und gelöscht, wenn „einschalten“ gelang. debugfs `dsim`/`dsim-regs` und `gs101_dsim_log_stop()` lesen die D-PHY nur bei `!phy_isolated`. Die Init bricht ab (Zustand `fehler`), wenn „einschalten“ scheitert.
2. **Lebensdauer `recover`/Work:** Die debugfs-Datei `recover` entsteht erst nach `mipi_dsi_host_register()` und wird über eine devm-Aktion wieder entfernt. Eine zweite devm-Aktion ruft `cancel_work_sync(&recover_work)` auf. Beides ist heute unerreichbar (kein `module_exit`, `suppress_bind_attrs`), aber korrekt.
3. **KUnit-Modell DSIM mit gemessenen Resetwerten** (`dsim-regs-r20-aus.txt`) und Fall „STOPSTATE bleibt 0“: im Ausführer-Test (`gs101_seq_test.c`) und im DSIM-Modell. Erwartet: Stopp liefert `-ETIMEDOUT`, schaltet PLL und Lanes trotzdem aus.

## 5. Abnahmekriterien 5c

Gemessen wird am Gerät per RAM-Boot. Strom im Akkubetrieb mit `~/stromkurz.sh`, wie im Logbuch.

0. **Reset-Messung** durchgeführt, Ergebnis im Logbuch ✅ (2026-10-13 18:37).
1. **KUnit:** alle bisherigen 21 Fälle sowie die neuen Fälle (Ausführer, DECON/DPP-Abläufe, Vergiftungslauf, Stopp-Entscheidung, DSIM-Modell mit Resetwerten) grün; W=1 ohne Warnungen.
2. **Boot:** Übernahme wie in 5b (kein Flackern, Phosh, Touch). debugfs zeigt DECON und DPP `übernommen`, `decon-regs`/`dpp-regs` gleich dem Bootloader-Dump bis auf Status- und Formatregister.
3. **Display aus:** DECON `aus`, DPP `aus`. `decon-regs`/`dpp-regs` zeigen die gemessenen Reset-Werte (GLOBAL_CON 0x20, DATA_PATH 0, WINCON5 0, DSC CONTROL_1 0x20, RDMA_IN_CTRL_0 0x00400000, BASEADDR 0); die Logzeile aus 4.3 Schritt 7 belegt den Reset. Akkustrom **≤ 237 mA**; die Differenz zu r22 wird dokumentiert.
4. **Eigene Init:** Nach dem ersten Aus/An sind DECON und DPP `an`, Bild korrekt (Urteil des Nutzers, Farben normal). `decon-regs`/`dpp-regs` gleichen dem Bootloader-Dump; Abweichungen nur in Status-Registern und den in 4.8 benannten Ausnahmen, jede dokumentiert.
5. **Zyklen:** 20× Aus/An per Power-Taste, dabei Helligkeitsschleife und debugfs-Leseschleife (`decon-regs`, `dpp-regs`, `dsim`) wie in 5b. Keine DSI-, DECON- oder Bildfehler im Journal; Bild jedes Mal korrekt.
6. **Leistung:** glmark2 onscreen ≥ 488 (5b: 857), Stillstand ohne Übertragungen außer phoc-Commits (Gegenprobe wie 5b).
7. **Rettung:** `echo 1 > …/recover` bei Display an und **während glmark2** → Bild kommt zurück, Journal zeigt die Rettung, kein WARNING/Oops.
8. **Stabilität, Neustart, Ausschalten:** normale Nutzung ohne Timeouts; Neustart aus Display aus (alles zurückgesetzt) → Bootloader-Bild, pmOS mit Bild; Ausschalten bleibt aus.
9. **Rückfall:** `decon_keep=1` einmal ausprobiert (Aus/An wie r22, DECON bleibt `übernommen`/`an`, kein Reset); Notbremse einmal ausprobiert.
10. **5b-Reste:** Code-Review der Punkte 4.9; im Zustand `aus` keine D-PHY-Lesezugriffe (debugfs zeigt „isoliert, nicht gelesen“).

Erst danach wird dauerhaft geflasht, mit Freigabe des Nutzers.

## 6. Risiken

| Risiko | Folge | Gegenmaßnahme |
|---|---|---|
| Init unvollständig (ein Register vergessen) | schwarz, Streifen oder falsche Farben nach dem ersten Aus/An | Vergiftungslauf in KUnit; `decon-regs`/`dpp-regs` gegen den Dump; `decon_keep=1` ohne Neubau; RAM-Boot |
| DSC-PPS passt nicht zum Panel | Bildmüll | PPS-Werte = Dump (Bootloader-Bild läuft damit); Register-diff zeigt jede Abweichung |
| DMA liest nach Reset von Adresse 0 | Bus-Fehler, im schlimmsten Fall Hänger | DPP-Werte vor dem DECON-Start (DRM-Reihenfolge); `atomic_flush` startet nur bei DPP `an`/`übernommen`; DECON_EN 0 bis dahin |
| RUN_STATUS wird nach dem Start nicht 1 | kein Bild, Wächter-Meldungen | Warnung mit Registern; nächstes Aus/An setzt zurück; Abnahme 4 |
| DECON-Stopp hängt (RUN_STATUS bleibt 1) | kein Reset | Stopp sofort als Rückfall; `aus-ohne-reset` + Reset vor der nächsten Init (gemessen: per-frame wirkt sofort) |
| EXTRA-IRQ (INT_EN Bit 4) feuert dauernd | Logflut, CPU-Last | Meldung ist ratelimitiert; bei Dauerfeuer INT_EN_EXTRA im IRQ-Handler zählen, im Zweifel Bit 4 wieder aus (Ruling) |
| Security-/TZPC-Register gehen doch verloren | DMA liest nicht (secure) | gemessen: überleben alle drei Resets; erst 5d betroffen |
| IDMA-Reset beim laufenden Bus-Zugriff | Hänger | DPP-Reset erst nach DECON-Stopp (RUN_STATUS 0), Messung lief ohne Hänger |
| Rettung dauert länger (voller Reset) | kurzer Schwarzblitz | erwartet; Abnahme 7 |
| Strom sinkt kaum | kein Akku-Gewinn | erwartet; 5c zählt als Vorarbeit für 5d |

## 7. Dokumentation

- Logbuch je Versuch
- `CLAUDE.md`: Status, Fakten (DECON/DPP-Zustände, `decon_keep`, debugfs `decon-regs`/`dpp-regs`, Reset-Befunde, `frame_count` ab 0 nach Aus)
- Skill `oriole-ui`: debugfs `decon`/`decon-regs`/`dpp-regs`, Notschalter `decon_keep`
- Roadmap: 5c-Status
- Patches nach `patches/pmaports/` exportieren
- Ledger 5c unter `docs/phase5/`
- 5d-Kandidaten (Abschnitt 3.4) in die Übergabe an 5d
