# Pixel 6 (google-oriole) – Phase 5b: DSIM und D-PHY selbst initialisieren

Datum: 2026-10-13
Status: Entwurf, Spec zur Durchsicht
Roadmap: `docs/roadmap.md` (Teil D „Display richtig“), Vorgänger: `docs/superpowers/specs/2026-10-13-pixel6-phase5a-display-treiber-design.md`, Ledger 5a: `docs/phase5/2026-10-13-phase5a-ledger.md`

## 1. Ziel und Rahmen

**Ziel 5b:** Der Treiber `gs101-drm` stoppt DSIM0 und die D-PHY bei „Display aus“ vollständig und initialisiert sie bei „Display an“ selbst. Der Bootloader-Zustand wird nur noch beim Start übernommen.

Der direkte Akku-Nutzen ist klein. Bei Display aus fallen PLL und D-PHY-Bias weg; erwartet werden einige mA unter den 243 mA von r18. Der eigentliche Wert:
- Der Treiber hängt nach dem ersten Aus/An nicht mehr vom Bootloader-Zustand ab. Das ist Voraussetzung für 5d (Energiedomänen DISP/DPU stromlos) und für Suspend.
- Nach einem DSI-Hänger lässt sich die Verbindung durch Stopp + Neu-Initialisierung retten, ohne Neustart.

**Nutzerentscheidungen (2026-10-13):**
- ULPS bei eingeschaltetem, stehendem Bild (Android-„Hibernation“) kommt **nicht** in 5b, sondern mit 5d. Erst dann spart es spürbar, weil die Energiedomänen mit abschalten.
- Ansatz A: Android-Abbild im eigenen Treiber (kein generischer PHY-Treiber, keine Erweiterung von Mainline-`samsung-dsim`).

**Rahmen (unverändert):**
- privat, **nichts upstream**; alles als `local:`-Patches in pmaports und Export nach `patches/pmaports/`
- schreibende Gerätebefehle (Flashen) nur nach Freigabe; jeder Geräteversuch ins Logbuch
- Builds auf dem Baurechner mit sichtbarem Fortschritt (tmux + `pmbootstrap log`)
- getestet wird per RAM-Boot; geflasht wird erst nach der Abnahme

**Nicht Teil von 5b:**
- ULPS/Hibernation bei Display an (5d)
- DECON-, DSC- und DPP-Initialisierung (5c)
- CMU_DISP, Energiedomänen, Runtime-PM (5d)
- 90 Hz, weitere Ebenen (5e)
- Suspend

## 2. Ausgangslage (Kernel r18, gemessen 2026-10-13)

**Treiber 5a:**
- `gs101_dsim.c` übernimmt den DSIM im Probe (`gs101_dsim_check_boot`), sendet DSI-Befehle im HS-Modus und liest DCS.
- Den Link, die D-PHY und die PLL fasst er nie an. Bei Display aus bleibt die PLL an, die Lanes stehen in LP-11 (nicht-kontinuierlicher Takt).
- Das Panel `panel-samsung-s6e3fc3` schaltet in `prepare` die Versorgung ein **und macht den Reset**. `enable` schickt die Init-Folge, TE-an zuletzt. `unprepare` setzt Reset und schaltet VCI aus.
- Der Encoder ist ein `drm_simple_encoder` ohne eigene enable/disable-Funktionen.
- Strom bei Display aus: **243 mA** (r18).

**Android-Ablauf** (`exynos_drm_dsim.c`, `cal_9845/dsim_reg.c`, `phy-exynos-mipi.c`):
- `_dsim_disable` → `dsim_reg_stop` → `dsim_phy_power_off` (PMU-Isolation an).
- `_dsim_enable` → `dsim_phy_power_on` (Isolation aus) → `dsim_reg_init` → `dsim_reg_start`. Beim Handover (Bootloader hat das Bild an) entfällt `dsim_reg_init`, wenn die PLL schon stabil ist.
- Das S6E3FC3-Panel macht den **Reset erst in `enable`** (`exynos_panel_reset` am Anfang von `s6e3fc3_enable`), also wenn der DSIM läuft und die Lanes LP-11 treiben. `prepare` schaltet nur die Versorgung ein.
- Die Reihenfolge in DRM: Bridge `pre_enable` (Panel prepare) → **Encoder `enable` (DSIM-Init)** → Bridge `enable` (Panel enable). Beim Ausschalten: Bridge `disable` (Panel disable) → **Encoder `disable` (DSIM-Stopp)** → Bridge `post_disable` (Panel unprepare).
- Der Android-DSIM nutzt keine Clock-API; CMU_DISP wird für DSIM-Init und -Stopp nicht gebraucht.

**Externe Register:**
- **PMU `0x17460000 + 0x3eb8`** (`GS101_PHY_CTRL_MIPI_DCPHY_M4M4`), Bit 0 = `EXYNOS_MIPI_PHY_ISO_BYPASS`: 1 = PHY an (Isolation umgangen), 0 = Isolation an. Mainline erlaubt Schreiben über den PMU-Regmap (`gs101_pmu_registers` enthält `GS101_PHY_CTRL_USB20 … GS101_PHY_CTRL_UFS`); `regmap_update_bits` läuft dort per SMC-RMW (`tensor_sec_update_bits`), ohne non-secure Lesezugriff. Derselbe Weg schaltet heute schon die USB-PHY und das Ausschalten (`syscon-poweroff`).
- **SYSREG_DISP `0x1C221008`** (`DISP_DPU_MIPI_PHY_CON`, Android-Knoten `disp_ss@1C221000`): Bit 4 `SEL_RESET_DPHY` (0 = Reset kommt aus dem SYSREG), Bit 0 `M_RESETN_M0` (0 = D-PHY von DSIM0 im Reset). Android greift aus EL1 direkt per `ioremap` zu, lesend und schreibend. Von uns noch **nie gelesen**. Der Block liegt neben CMU_DISP (`0x1C200000`), dessen Lesen das Gerät am 2026-10-13 aufgehängt hat.

**TE-Pin:** Mainline-`gs101-pinctrl.dtsi` hat `disp_te_pri_on` (`gpp0-3`, EINT) und `disp_te_pri_off` (Eingang) schon. 5a lässt den Pin, wie der Bootloader ihn gesetzt hat.

## 3. Registerwerte (Abgleich mit dem Bootloader-Dump)

Quelle: `docs/phase5/2026-10-13-regdump-2.txt`. Grundlage der Berechnung: Panel-Modus 1080×2400 bei 60 Hz, 4 Lanes, `hs_clk` 1120 Mbit/s, PMSK aus dem Android-DT (`gs101-display-timing.dtsi`, Modus `1080x2400`: P 2, M 0xB6, S 2, K 0x4AAB), angeforderter Escape-Takt 20 MHz, DSC mit 2 Slices à 540 Pixel und 8 bpp.

**Abgeleitete Größen (CAL):**
- Wort-Takt = 1120 / 16 = 70 MHz
- Escape-Teiler = 70 / 20 = 3, aufgerundet auf **4**, weil 70 / 3 > 20 → Escape-Takt 17,5 MHz (die CAL rechnet ganzzahlig mit 17)
- `b_dphyctl` für 17 MHz = **0x1A9**
- D-PHY-Timing-Zeile 1120 Mbit/s: `clk_prepare` 44, `clk_zero` 18, `clk_post` 4, `clk_trail` 64, `hs_prepare` 44, `hs_zero` 7, `hs_trail` 57, `lpx` 33, `hs_exit` 6
- `hs_clk` < 1500 → `HSTX_CLK_SEL` = 1, kein Skew-Abgleich
- PLL-Lock-Zeit = 500 × P = **1000** (0x3E8)
- komprimierte Zeilenbreite = 540 × 8 / 24 = 180 je Slice → **360** für 2 Slices

**D-PHY** (Basis `0x1C2E0100`, Bias `0x1C2E0000`): **jeder Wert entspricht der CAL.**

| Register (Offset) | Wert | Herkunft |
|---|---|---|
| BIAS_CON0–4 (Bias +0x00–0x10) | 0x10, 0x110, 0x3223, 0, 0 | Tabelle `DSIM_PHY_BIAS_CON_VAL` |
| PLL_CON0 (+0x000) | 0x1202 | PLL_EN, S 2, P 2 |
| PLL_CON1 (+0x004) | 0x4AAB | K |
| PLL_CON2 (+0x008) | 0x00B6 | M |
| PLL_CON3/4 (+0x00C/0x010) | 0, 0 | kein Dither |
| PLL_CON5 (+0x014) | 0x500 | Tabelle |
| PLL_CON6 (+0x018) | 0x38E | Tabelle 0x8E + `WCLK_BUF_SFT_CNT` 3 |
| PLL_CON7 (+0x01C) | 0x3E8 | Lock-Zeit |
| PLL_CON8 (+0x020) | 0xA28 | Tabelle |
| MC_GNR_CON0/1 (+0x200/0x204) | 0x3, 0x1450 | PHY an + bereit, `T_PHY_READY` |
| MC_ANA_CON0/1 (+0x208/0x20C) | 0x7033, 0 | Tabelle (nur 2 Register) |
| MC_TIME_CON0–4 (+0x230–0x240) | 0x1210, 0x122C, 0x640, 0x4, 0x1A9 | Timing-Zeile, `b_dphyctl` |
| MC_DESKEW_CON0 (+0x250) | 0 | kein Skew-Abgleich |
| MDn_GNR_CON0/1 (+0x300+0x100·n) | 0x3, 0x1450 | je Datenlane 0–3 |
| MDn_ANA_CON0–3 | 0x7033, 0, 0, 0 | Tabelle |
| MDn_TIME_CON0–4 (+0x330+0x100·n …) | 0x1210, 0x072C, 0x0639, 0x30, 0x1A9 | Timing-Zeile, `TTA_GET` 3 |
| PLL_STAT0 (+0x040) | 0x1 | Status (Lock) |

**DSIM0** (Basis `0x1C2C0000`):

| Register | Bootloader | CAL | Entscheidung |
|---|---|---|---|
| CLK_CTRL 0x20 | 0x06131F04 | gleich (Wort-Takt, nicht-kontinuierlich, HS-Anforderung, Wort- und Escape-Takt, 5 Lanes, Teiler 4) | CAL |
| DESKEW_CTRL 0x24 | 0 | gleich | CAL |
| TIMEOUT 0x28 | 0x00FFFFFF | gleich (BTA 0xFF, LPRX 0xFFFF) | CAL |
| ESCMODE 0x2C | 0x01400000 | gleich (`STOP_STATE_CNT` 0xA) | CAL |
| NUM_OF_TRANSFER 0x30 | 0x960 | gleich (2400 Zeilen) | CAL |
| UNDERRUN_CTRL 0x34 | **0x1DA7** (7591) | 0x1E79 (7801, `dsim_calc_underrun` mit `te_idle_us` 700, `te_var` 1) | **Bootloader** |
| THRESHOLD 0x38 | 0x168 | gleich (360) | CAL |
| RESOL 0x3C | 0x09600168 | gleich (2400 × 360) | CAL |
| CONFIG 0x4C | 0x04887CFF | CAL setzt 4 Lanes, EoTp, RGB24, VC 0, Lanes 0x1F, Command-Mode, DSC an; Bit 26 (BURST) und Bit 23 (HSE_DISABLE) setzt die CAL nur im Video-Mode | **ganzer Bootloader-Wert** (die beiden Bits wirken im Command-Mode nicht) |
| INTMSK 0x54 | 0xFFFFE447 | CAL entmaskt einige IRQs in `dsim_reg_start` | **Bootloader** (der Treiber pollt, kein DSIM-IRQ) |
| SFR_CTRL 0x64 | 0x3 | gleich (Shadow an, Shadow-Lesen) | CAL |
| CPRS_CTRL 0x74 | 0xA | gleich (Multi-Slice, 2 Slices) | CAL |
| SLICE01 0x78 | 0x021C021C | gleich (540/540) | CAL |
| SLICE23 0x7C | 0x00180018 | nicht geschrieben (nur bei 4 Slices) | **Bootloader-Wert schreiben** |
| CMD_CONFIG 0x80 | 0 | gleich (kein Packet-Go) | CAL |
| CMD_TE_CTRL0 0x84 | **0x40** | 0x15 (1080 × 2 / 100) | **Bootloader** |
| CMD_TE_CTRL1 0x88 | **0x2B343138** | 0x2B4B3221 (`dsim_reg_get_cmd_timer`) | **Bootloader** |

Alle übrigen DSIM-Register (VIDEO_TIMER, BIST, PLL_GUARD_TIMER, VFP_DETAIL, VT_HTIMING, OPTION_SUITE) betreffen den Video-Mode oder werden von der CAL nicht geschrieben. Sie bleiben auf dem Wert nach dem Software-Reset; die Geräteprüfung (Abnahme 3) dokumentiert, ob dieser dem Bootloader entspricht.

**Regel:** Ziel ist Registergleichheit mit dem Bootloader-Dump. Wo die CAL-Formel abweicht, gilt der Bootloader-Wert als benannte Konstante mit Kommentar (Quelle, CAL-Wert). Die Abläufe entstehen als Daten in `gs101_dsim_seq.c`; KUnit spielt sie gegen ein Registermodell ab und vergleicht jedes einzelne Register mit dem Dump.

## 4. Design

### 4.1 Aufbau

| Datei | Inhalt in 5b |
|---|---|
| **`gs101_dsim_seq.c/.h` (neu, rein)** | Init- und Stoppablauf als Daten (`{Bereich, Art, Offset, Maske, Wert}`, Arten Schreiben/RMW/Warten) nach `dsim_reg_init`/`dsim_reg_start`/`dsim_reg_stop`; Escape-Teiler, `b_dphyctl`, D-PHY-Timing-Zeile, PLL-Werte |
| **`gs101_dsim_seq_test.c` (neu)** | KUnit: Abläufe gegen ein Registermodell abspielen (PLL-Lock, Lane-Bereit, Stop-Zustand, Software-Reset nachgebildet), danach jedes Register gegen die Dump-Werte aus Abschnitt 3; Reihenfolge-Prüfungen |
| `gs101_regs.h` | DSIM-Register für Init/Stopp (SWRST, DPHY_STATUS, CLK_CTRL, CONFIG, …), D-PHY-Register |
| `gs101_dsim.c` | führt die Abläufe aus (`readl`/`writel`/`readl_poll_timeout`, SYSREG per `regmap_update_bits`); PMU-Isolation; Zustandsmaschine, Encoder `atomic_enable/disable`, TE-pinctrl, Rettung, debugfs |
| `gs101_decon.c` | `gs101_decon_quiesce()` (Trigger maskieren, auf laufendes Bild warten), `atomic_disable` setzt `frame_active` zurück |
| `panel-samsung-s6e3fc3.c` | Reset von `prepare` nach `enable`; Status in debugfs; r19-Punkte (Abschnitt 4.6) |
| DT `gs101.dtsi` | DSIM-Knoten: `samsung,pmu-syscon`, `pinctrl-names = "hw_te_on", "hw_te_off"`, ggf. `samsung,disp-sysreg` + SYSREG-Knoten |

Keine Änderung am Gerätepaket. Kernel-Patches 0006–0008 werden neu exportiert, pkgrel +1.

### 4.2 Zustände des DSIM

| Zustand | Bedeutung | `transfer()` |
|---|---|---|
| `übernommen` | Boot, Bootloader-Zustand übernommen (wie 5a) | senden |
| `an` | eigene Init erfolgreich | senden |
| `aus` | gestoppt, PLL aus, PHY isoliert | sofort `-ENODEV`, kein Zugriff auf Register |
| `fehler` | Init gescheitert | sofort `-EIO` |

Übergänge: `übernommen`/`an` → `aus` bei Encoder-`disable`; `aus`/`fehler` → `an` oder `fehler` bei Encoder-`enable`; `übernommen` bleibt beim ersten Encoder-`enable` `übernommen`, weil die Hardware schon läuft (Android-Handover).

Der Zustand steht unter `cmd_lock`, damit kein Befehl in einen Stopp oder eine Init läuft.

### 4.3 Display aus

1. Panel `disable` (unverändert): Display-Off, Sleep-In, 120 ms, Status ins Log.
2. **Encoder `atomic_disable`:**
   1. `gs101_decon_quiesce()`: Trigger maskieren; läuft noch ein Bild (`frame_active`), bis 100 ms auf Bildende warten, sonst Warnung.
   2. `cmd_lock` nehmen.
   3. **Stopp** nach `dsim_reg_stop`:
      1. INTSRC löschen
      2. HS-Takt aus (`TX_REQUEST_HSCLK` = 0), warten auf `STOPSTATE_CLK` (≤ 2 ms)
      3. Link-Takt auf OSC (`CLOCK_SEL` = 0)
      4. D-PHY-Reset setzen (SYSREG `M_RESETN_M0` = 0, falls verfügbar)
      5. PHY-Lanes aus (MC/MDn_GNR_CON0 = 0), warten auf Ready = 0
      6. Escape-Takte der Lanes und Escape-Takt aus, Teiler 0xFF
      7. PLL aus (`PLL_EN` = 0), warten auf Lock = 0
      8. Software-Reset (`SWRST`), warten auf Ende
      9. Einmal ins Log (`dev_dbg`, beim ersten Stopp nach dem Boot `dev_info`): PLL_CON0, PLL_STAT0, MC_GNR_CON0 – Nachweis „PLL und Lanes aus“, gelesen **vor** der Isolation
   4. PMU-Isolation an (Bit 0 = 0).
   5. TE-pinctrl `hw_te_off`.
   6. Zustand `aus`, `cmd_lock` freigeben.
3. Panel `unprepare` (unverändert): Reset, VCI aus.
4. DECON `atomic_disable`: wie bisher, zusätzlich `frame_active` = false.

Fehler im Stopp (Zeitlimit) werden geloggt; der Zustand wird trotzdem `aus`. Die nächste Init beginnt mit einem Software-Reset.

### 4.4 Display an

1. DECON `atomic_enable` (unverändert).
2. Panel `prepare`: **nur** VDDI und VCI an, 10 ms. Kein Reset mehr.
3. **Encoder `atomic_enable`:**
   1. Zustand `übernommen` → nichts tun.
   2. Sonst `cmd_lock` nehmen, PMU-Isolation aus (Bit 0 = 1).
   3. **Init** nach `dsim_reg_init`:
      1. SYSREG: Reset-Quelle SYSREG wählen (`SEL_RESET_DPHY` = 0), falls verfügbar
      2. Link-Takt auf OSC
      3. Software-Reset
      4. Lanes im Link an (CONFIG `LANES_EN` = 0x1F)
      5. Escape-Takte der Lanes an
      6. Wort-Takt an
      7. D-PHY-Reset setzen (falls verfügbar)
      8. Escape-Teiler 4 + Escape-Takt an; Bias, PLL_CON0–8 (Tabelle), Timings, MC/MDn_GNR_CON0/1 (Tabelle: 0, 0x1450), Analog, PMS, `WCLK_BUF_SFT`, Lock-Zeit schreiben (Reihenfolge wie `dsim_reg_set_clocks`)
      9. INTSRC `PLL_STABLE` löschen, PLL an, warten auf Lock (≤ 2 ms)
      10. PHY-Lanes an (MC + 4 × MD GNR_CON0 = 1), warten auf Ready (≤ 2 ms je Lane)
      11. D-PHY-Reset lösen (falls verfügbar)
      12. Link-Takt auf Wort-Takt
      13. Konfiguration nach Abschnitt 3 (Reihenfolge wie `dsim_reg_set_config`: Shadow-Lesen, nicht-kontinuierlicher Takt, Deskew aus, Timeout, LPDT aus, Stop-State, Underrun, Threshold, Auflösung, Transfers, CONFIG, Shadow an, Command-Mode, DSC an, CPRS, Slices, kein Packet-Go, TE-Zeitgeber, INTMSK)
   4. **Start** nach `dsim_reg_start`: HS-Takt anfordern (nicht-kontinuierlich, also ohne Warten), INTSRC löschen.
   5. TE-pinctrl `hw_te_on`.
   6. Zustand `an` bzw. bei einem Zeitlimit `fehler` mit Registerauszug im Log; `cmd_lock` freigeben.
4. Panel `enable`:
   1. Übernommen (Boot): wie 5a, nur Helligkeitssteuerung.
   2. Sonst **Reset 1 → 0 → 1** mit 5/5/10 ms (wie `exynos_panel_reset`), dann Init-Folge wie 5a (TE-an zuletzt).
5. Das erste Bild kommt mit dem nächsten Commit (wie 5a).

Bei Zustand `fehler` scheitert jeder Befehl sofort. Das Panel-`enable` meldet den Fehler, DRM bleibt bedienbar, das Bild bleibt schwarz. Das nächste Aus/An versucht die Init erneut.

### 4.5 Rettung nach DSI-Hänger

- Löst aus: Zeitlimit beim Senden (FIFO wird nicht leer) im Zustand `an` oder `übernommen`.
- Ablauf in einem Work-Item: `drm_atomic_helper_suspend()` und danach `drm_atomic_helper_resume()`. Das ist ein vollständiger Aus/An-Zyklus mit Panel-Neustart und DSIM-Init (wie Androids `exynos_recovery`).
- Nur bei aktivem CRTC, höchstens einmal je 10 s, nach 3 Rettungen in Folge ohne erfolgreiches Bild dazwischen keine weitere (Meldung im Log).
- Testweise auslösbar über debugfs `gs101-drm/recover` (Schreiben von `1`).
- Rettungen laufen nie aus dem Commit selbst, sondern immer im Work-Item, damit sich die Modeset-Locks nicht verklemmen.

### 4.6 Kleine Punkte aus 5a

- DECON `atomic_disable` setzt `frame_active` zurück; das Warten auf ein laufendes Bild übernimmt `gs101_decon_quiesce()` (Ledger 5a: „atomic_disable wartet nicht auf laufendes Bild“).
- Keine FIFO-Erholung nach DSI-Timeout (Ledger 5a) → Abschnitt 4.5.
- Panel-debugfs (Ledger 5a, Spec 5a 4.5): Zustand (übernommen/an/aus), letzter Power-Mode, Panel-ID.
- Helligkeit 0 wird als 4 gesendet (Spec 5a: Werte < 4 → 4).
- `ctx->on` nur noch für „Panel zeigt Bild“; `enable` prüft `ctx->powered`.
- Panel-Probe: Reset-GPIO **vor** dem Einschalten der Regler holen.

### 4.7 SYSREG_DISP: Einzeltest zuerst

Vor jeder Code-Arbeit wird **genau ein Register gelesen**: `0x1C221008`, einmal, mit `devmem2` aus dem laufenden System. Der Nutzer ist am Gerät und auf einen Hard-Reset vorbereitet. Der Versuch wird vorher ins Logbuch geschrieben und per `sync` gesichert.

- **Lesbar:** Der Wert wird dokumentiert. Der DT bekommt einen Knoten `syscon@1c221000` (`google,gs101-disp-sysreg`, `syscon`, Größe 0x10), der DSIM eine Eigenschaft `samsung,disp-sysreg`. Init und Stopp setzen den D-PHY-Reset wie Android, per `regmap_update_bits`.
- **Hängt:** Hard-Reset, Logbuch. Init und Stopp laufen ohne SYSREG-Reset; nur die PHY-eigenen Enable- und Ready-Bits und die PLL werden geschaltet. Kommt die PHY so nicht zuverlässig wieder hoch (Abnahme 3/5), wird das als neue Erkenntnis gewertet und mit dem Nutzer entschieden, ob 5b so abgeschlossen oder zurückgestellt wird.

Der DSIM-Code behandelt den SYSREG als optional (fehlt die Eigenschaft, entfallen die Schritte).

### 4.8 Rückfall und Diagnose

- **Notschalter ohne Neubau:** Modulparameter `gs101_drm.dsim_keep` (Standard 0). Mit 1 stoppt der DSIM nie; das Verhalten entspricht 5a (Init entfällt, weil der Zustand `übernommen` bleibt). Setzen über `/etc/modprobe.d/gs101-drm.conf`. Der Panel-Reset in `enable` ist auch dann richtig, weil die Lanes LP-11 treiben.
- **Notbremse** (Blacklist) bleibt wie in 5a.
- **Rückweg Kernel:** geflasht bleibt r18, bis die Abnahme bestanden ist.
- **debugfs `gs101-drm/`:**
  - `dsim`: zusätzlich Zustand, Zähler (Inits, Stopps, Init-Fehler, Rettungen), DPHY_STATUS, CLK_CTRL, CONFIG, PLL_CON0, PLL_STAT0
  - **`dsim-regs` (neu):** alle Register aus Abschnitt 3 im Zeilenformat des Regdumps (`DSIM0          0x1C2C0020 +0x0020 = 0x06131F04`), damit `diff` direkt gegen `docs/phase5/2026-10-13-regdump-2.txt` geht; RXFIFO wird nicht gelesen
  - `recover` (neu, nur Schreiben)
  - Panel (eigenes Verzeichnis): Zustand, letzter Power-Mode, ID
- Im Zustand `aus` liest debugfs nur DSIM-Register (DISP-Domäne bleibt in 5b an), **keine D-PHY-Register**: Ob die isolierte PHY gefahrlos lesbar ist, ist unbekannt. Ab 5d wird jeder debugfs-Zugriff zusätzlich an `pm_runtime_get_if_active` gekoppelt (Ledger 5a).

## 5. Abnahmekriterien 5b

Gemessen wird am Gerät, per RAM-Boot. Strom im Akkubetrieb mit `~/stromkurz.sh` wie im Logbuch.

0. **SYSREG-Einzeltest** durchgeführt, Ergebnis im Logbuch (lesbar mit Wert oder Hänger).
1. **KUnit:** alle 13 bisherigen Fälle und die neuen Werte-Fälle grün.
2. **Boot:** Übernahme wie in 5a, kein Flackern, Phosh läuft, Touch wie bisher. debugfs zeigt `übernommen`.
3. **Eigene Init:** Nach dem ersten Aus/An zeigt debugfs `an`. `dsim-regs` unterscheidet sich vom Bootloader-Dump höchstens in Status-Registern (LINK_STATUS, DPHY_STATUS, INTSRC, FIFOCTRL, PLL_STAT0) und in den in Abschnitt 3 als „nach Software-Reset“ benannten Registern; jede Abweichung wird dokumentiert.
4. **Display aus:** debugfs zeigt `aus`; die Stopp-Logzeile (4.3, Schritt 2.3.9) zeigt `PLL_CON0` Bit 12 = 0, `PLL_STAT0` = 0 und `MC_GNR_CON0` = 0. Akkustrom **≤ 243 mA**; die Differenz zu r18 wird dokumentiert.
5. **Zyklen:** 20× Aus/An per Power-Taste ohne DSI- oder Bildfehler im Journal. Bild nach jedem Einschalten fehlerfrei (Urteil des Nutzers), Helligkeit bleibt erhalten, Panel-ID wird jedes Mal gelesen.
6. **Leistung:** glmark2 onscreen ≥ 488, Stillstand 0 Bilder in 10 s.
7. **Rettung:** `echo 1 > …/recover` bei Display an → Bild kommt nach einem Aus/An-Zyklus zurück, Journal zeigt die Rettung.
8. **Stabilität:** normale Nutzung ohne DSI- oder Bild-Timeouts im Journal; Neustart und Ausschalten funktionieren.
9. **Rückfall:** `dsim_keep=1` einmal ausprobiert (Aus/An funktioniert wie in 5a, debugfs bleibt `übernommen`); Notbremse einmal ausprobiert.

Erst danach wird dauerhaft geflasht, mit Freigabe des Nutzers.

## 6. Risiken

| Risiko | Folge | Gegenmaßnahme |
|---|---|---|
| SYSREG_DISP-Lesen hängt | Hard-Reset nötig | Einzeltest mit Nutzer am Gerät, Logbuch vorher; Weg ohne SYSREG (4.7) |
| PLL lockt nicht oder PHY wird nach Isolation nicht bereit | schwarz nach dem ersten Aus/An | Zustand `fehler` statt Hänger, SSH bleibt; `dsim_keep=1` ohne Neubau; RAM-Boot |
| DECON überträgt nach DSIM-Reset nicht mehr (DSIMIF-Zustand, DECON bleibt aus 5a übernommen) | Wächter meldet „kein Bildende“ nach Einschalten | DECON-Zustand per debugfs prüfen; notfalls DECON-Stopp/Start (`decon_reg_stop`/`start`) aus 5c vorziehen |
| Panel nimmt Reset in `enable` anders an als in `prepare` | schwarz oder Panel-ID nicht lesbar | Zeiten wie Android (5/5/10 ms); Vergleich mit dem Bootloader-Ablauf; LP-Schalter `lp_cmds` |
| Escape-Takt 17 MHz statt 20 MHz stört LP-Lesen (BTA) | Panel-ID/Power-Mode nicht lesbar | Wert entspricht dem Bootloader; Log zeigt Lesefehler sofort |
| PMU-SMC-Schreiben abgelehnt | Isolation bleibt umgangen, kein Stromgewinn | Fehler loggen, sonst weiter; kein Abbruch |
| Rettung läuft in Schleife | dauerndes Aus/An | höchstens 1 je 10 s, nach 3 erfolglosen Schluss |
| DECON meldet beim DSIM-Stopp Fehler (`INT_PEND_EXTRA`) | Warnung im Log | harmlos, solange das nächste Einschalten klappt; im Logbuch vermerken |
| Strom sinkt kaum | kein Akku-Gewinn | erwartet; 5b zählt als Vorarbeit für 5d, nur dokumentieren |

## 7. Dokumentation

- Logbuch je Versuch (insbesondere SYSREG-Einzeltest)
- `CLAUDE.md`: Status, Fakten (DSIM-Zustände, Notschalter `dsim_keep`, SYSREG-Ergebnis)
- Skill `oriole-ui`: debugfs `dsim`/`dsim-regs`/`recover`, Notschalter
- Roadmap: 5b-Status
- Patches nach `patches/pmaports/` exportieren
- Ledger 5b unter `docs/phase5/`
