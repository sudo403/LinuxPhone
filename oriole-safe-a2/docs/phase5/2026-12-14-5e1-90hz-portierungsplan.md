# 5e.1 – 90 Hz wie Android – Portierungsplan

Stand 2026-12-14, nur aus Quelltext, Stock-Abbild und vorhandenen Protokollen erarbeitet (kein Gerätezugriff, nichts gebaut).
Kernel-Bezug: `linux-k4`, Zweig `haupt-r193`, HEAD `a51b32ada`. Vorarbeit: `docs/phase5/2026-10-14-phase5e1-90hz-notizen.md`.

Kennzeichnung: **[B]** = belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen, **[W]** = Wissen über fremde Software ohne lokale Quelle (phoc, wlroots, AOSP-Framework), vor der Umsetzung gegenzulesen.

Pfade: `P/` = `quellen/display/samsung/`, `D/` = `quellen/devices-gs101/dts/`, `K/` = `linux-k4/`, `G/` = `K/drivers/gpu/drm/gs101/`, `S/` = Stock-`vendor.img` (`stock/vendor-extrakt/vendor.img`, gelesen mit `debugfs -R "cat …"`).

## 0. Kurzfassung

- **Android bietet am Pixel 6 genau zwei Modi:** 1080×2400 bei 60 und bei 90 Hz, gleiche Timings, gleicher DSI-Takt, gleiche DSC-Einstellung. Der Wechsel ist ein einziger Panel-Befehl (`60 08` bzw. `60 00` zwischen Testschlüssel und `F7 0F`) plus zwei DSIM-Register (TE-Schutz/-Timeout, Underrun). Kein Aus/An, kein Gamma-Nachladen, kein PLL-Wechsel.
- **Kernel-seitige Leerlauf-Absenkung gibt es am Pixel 6 nicht.** `panel_idle`/`min_vrefresh`/`idle_delay_ms` wirken nur bei Panels mit `set_self_refresh` (S6E3HC3 im Pixel 6 Pro, NT37290); der S6E3FC3 hat keins. Die Rückkehr auf 60 Hz macht allein SurfaceFlinger: Leerlauf-Zeitgeber **1500 ms**, Touch-Zeitgeber 200 ms, Inhaltserkennung. Unter ≈ 24 nit sperrt Android das Umschalten und bleibt fest auf 90 Hz (Flimmern beim Wechsel).
- **Empfehlung:** in vier Stufen. (1) Panel und DSIM bildratenfähig machen, von Hand per debugfs schalten (Spike am Gerät). (2) Zwei DRM-Modi am Connector, nahtloser Wechsel wie Androids `seamless_mode_changed`; bevorzugter Modus des Kernels bleibt **60 Hz**. (3) Strom messen. (4) Leerlauf-Absenkung im Kernel nach dem Muster von Androids `panel_idle` mit Androids Zahlen (1500 ms, Sperre bei niedriger Helligkeit), danach 90 Hz als Vorgabe über `phoc.ini` im Gerätepaket.
- **Größtes technisches Risiko** ist nicht das Panel, sondern die Hibernation: Nach jedem Austritt richtet der DSIM sich neu ein. Schreibt er dabei die 60-Hz-Werte, verdeckt der TE-Schutz (15,8 ms) jedes zweite TE des 90-Hz-Panels – das Ergebnis wären 45 Bilder/s. Die Init-Folgen müssen die aktuelle Bildrate kennen.
- **Zweites Risiko: 45 statt 90 Bilder/s durch zu wenig Renderzeit.** Der Port meldet den Flip erst beim Bildende (≈ 4,7 ms nach TE); phoc bleiben bei 90 Hz etwa 6,4 ms bis zum nächsten TE (bei 60 Hz 11,9 ms). Android meldet beim TE. Gegebenenfalls Schritt 6.
- **Nutzen unter Phosh:** phoc zeichnet nur bei Änderungen; bei stehendem Bild läuft dank Hibernation nichts mehr auf SoC-Seite, egal ob 60 oder 90 Hz. 90 Hz kostet also nur während Bewegung (1,5-fache Bilder) und im Panel selbst (Abtastung). Sinnvoll nutzbar ja, mit der Leerlauf-Absenkung nahe an Androids Verhalten; was fehlt, ist Androids Inhaltserkennung (Video → 60 Hz).
- **Umfang:** etwa 700–850 Zeilen (Abschnitt 9), 8 Schritte (0–7).

## 1. Befund aus Androids Quellen

### 1.1 Modi

[B] `P/panel/panel-samsung-s6e3fc3.c:479–548` (`s6e3fc3_modes`):

| | 60 Hz | 90 Hz |
|---|---|---|
| Name | `1080x2400x60` | `1080x2400x90` |
| Takt | 168498 kHz | 252747 kHz |
| h: aktiv/hfp/hsa/hbp | 1080/32/12/26 | gleich |
| v: aktiv/vfp/vsa/vbp | 2400/12/4/26 | gleich |
| `te_usec` (TE-Pulsbreite) | 5630 | 140 |
| `vblank_usec` | 120 | 120 |
| DSC | 2 Encoder, 2 Slices, Höhe 48 | gleich |
| `underrun_param` | `te_idle_us` 700, `te_var` 1 (`:470–473`) | gleich |
| `mode_flags` | `MIPI_DSI_CLOCK_NON_CONTINUOUS` | gleich |

- [B] Dazu ein LP-Modus (AOD) `1080x2400x30`, 84249 kHz (`:550–580`) – für den Port ohne Belang (kein AOD unter Phosh).
- [B] Keine weitere Auflösung. PPS ist für beide Modi dasselbe Feld (`:19–36`, `:639`).
- [B] Bevorzugt ist der **erste** Modus der Liste, also 60 Hz: `exynos_panel_get_modes` markiert den ersten, wenn keiner `DRM_MODE_TYPE_PREFERRED` trägt (`P/panel/panel-samsung-drv.c:659–688`); bei Übernahme vom Bootloader gilt er als laufender Modus (`:678–679`). [V] Der Bootloader hinterlässt das Panel also in 60 Hz (passt zu den Bootloader-Werten in `CMD_TE_CTRL1`).
- [B] DSI-Takt: Der PLL-Eintrag wird über den Namensanfang gesucht (`P/exynos_drm_dsim.c:552–575`); beide Modi treffen `1080x2400` (`D/gs101-display-timing.dtsi:65–72`: PMSK 2/0xB6/2/0x4AAB, 1120 Mbit/s). Kein PLL-Wechsel.

### 1.2 Panel-Befehle

- [B] Umschalten (`s6e3fc3_change_frequency`, `:247–259`): `F0 5A 5A` → `60 08` (90 Hz) bzw. `60 00` (60 Hz) → `F7 0F` → `F0 A5 A5`. Nur 60 und 90 sind erlaubt.
- [B] Beim Einschalten: nach der Init-Folge (`:121–158`, darin „FQ CON“ `B0 27 F2`, `F2 00`, `F7 0F`) sendet `s6e3fc3_enable` die Bildrate des laufenden Modus (`:359–361`), erst danach DSC und `29`.
- [B] Im Betrieb: `.mode_set = s6e3fc3_mode_set` (`:436–440`) ruft nur `change_frequency`.
- [B] Nahtlos ist der Wechsel, wenn sich nur der Takt ändert: `s6e3fc3_is_mode_seamless` = `drm_mode_equal_no_clocks` (`:442–447`).
- [B] Keine Gamma- oder Abstimmtabellen je Bildrate im Treiber. Das Panel wählt seine Sätze intern über Register 0x60. `s6e3fc3_update_wrctrld` (Helligkeitssteuerung, HBM, Dimmen, `:261–283`) hängt nicht von der Bildrate ab (Kommentar `:282`: „TODO: need to perform gamma updates“).
- [B] HBM: `set_hbm_mode` (`:387–414`) ohne Bezug zur Bildrate. Nur das lokale HBM (Fingerabdruck) verlangt die höchste Bildrate (`P/panel/panel-samsung-drv.c:4029–4037`) – im Port nicht vorhanden; HBM ist gesperrt.
- [B] TE2 (`s6e3fc3_update_te2`, `:183–245`): zweiter TE-Ausgang für andere Chips, getrennte Register für 60 und 90 Hz mit gleichem Inhalt. Wird nach jedem Moduswechsel neu gesendet (`P/panel/panel-samsung-drv.c:4177–4178`). Der Port nutzt TE2 nicht → entfällt (Abweichung, begründet: kein Abnehmer).
- [B] Rückkehr aus AOD (`set_nolp_mode`, `:285–302`): Display aus, Steuerung, Bildrate, ein Bild warten, Display an – ohne Belang.

### 1.3 Ablauf des Moduswechsels im Kernel

1. [B] Connector-Check: `seamless_possible` = Panel aktiv, Connector unverändert, `is_mode_seamless` (`P/panel/panel-samsung-drv.c:2239–2243`).
2. [B] DSIM-Check (`dsim_atomic_check`, `P/exynos_drm_dsim.c:1174–1215`): nahtlos nur ohne Wechsel von PLL-Eintrag, Betriebsart oder DSC (`dsim_mode_is_seamless`, `:1149–1172`).
3. [B] DECON-Check (`decon_check_modeset`, `P/exynos_drm_decon.c:398–438`): ist der alte Zustand „effektiv aktiv“ (auch Self-Refresh) und der neue aktiv und bliebe die DECON-Konfiguration gleich, dann `seamless_mode_changed = true` und **`crtc_state->mode_changed = false`** (`:429–430`). Damit läuft kein Aus/An.
4. [B] Im Commit, im Flush vor dem Bildstart (`:896–897`, bei `skip_update` `:827–828`): `decon_seamless_mode_set` (`:1097–1136`) ruft erst `drm_bridge_chain_mode_set` (Panel-Befehl), dann `atomic_mode_set` des Encoders (DSIM).
5. [B] Panel-Bridge (`P/panel/panel-samsung-drv.c:4090–4211`): Ist das Panel nicht aktiv, wird der Modus nur gemerkt (`:4161–4165`) und beim Einschalten gesendet. Danach `sysfs_notify("refresh_rate")` (`:4201`).
6. [B] DSIM (`dsim_set_display_mode`, `P/exynos_drm_dsim.c:1083–1111`): Konfiguration neu rechnen, Underrun neu rechnen (`dsim_set_clock_mode`, `:624–640`), und **wenn der DSIM läuft**, `dsim_reg_set_vrr_config` (`:1101–1102`).
7. [B] `dsim_reg_set_vrr_config` (`P/cal_9845/dsim_reg.c:2175–2186`) schreibt im Command-Mode genau zwei Dinge: `UNDERRUN_CTRL` und `CMD_TE_CTRL0/1`.

### 1.4 DSIM-Werte je Bildrate

- [B] TE-Schutz und TE-Timeout: `te_protect = hs × 95 × 100 / fps / 16`, `te_timeout = hs × 110 × 100 / fps / 16` (`P/cal_9845/dsim_reg.c:87`, `:1206–1211`), `hs` = 1120.

| | 60 Hz (CAL) | 60 Hz (Bootloader, im Port) | 90 Hz (CAL) |
|---|---|---|---|
| `CMD_TE_CTRL1` | 0x2B4B3221 | 0x2B343138 | **0x1CDC216B** |
| TE-Schutz | 15,8 ms | 15,8 ms | 10,6 ms |
| `UNDERRUN_CTRL` | 0x1E79 | 0x1DA7 | **0x0F6E** |
| `CMD_TE_CTRL0` (`stablevfp`) | 0x15 | 0x40 | unverändert |

- [B] Underrun (`dsim_calc_underrun`, `P/exynos_drm_dsim.c:2458–2500`): größte Bildzeit = 1 s × 100 / (fps × 101) − 700 µs; kleinste Übertragungszeit = (2400 × 360 × 3 + 2400 × 7) Byte / (2 × 4 × 70 MHz) = 4,66 ms; Rest in Einheiten von 100 Wortakten. Für 90 Hz nachgerechnet: 3950 = 0xF6E.
- **Folge:** 60-Hz-Werte bei 90-Hz-Panel sind nicht „etwas ungenau“, sondern falsch: Der TE-Schutz (15,8 ms) überdeckt das nächste TE (11,1 ms) → nur jedes zweite TE löst aus.

### 1.5 DECON, Bandbreite, DVFS

- [B] Kein DECON-Register hängt im Command-Mode von der Bildrate ab; `decon_is_seamless_possible` verlangt sogar eine unveränderte Konfiguration (`P/exynos_drm_decon.c:386–396`). Von fps hängen nur Zeitlimits ab (`fps_timeout`, `:87–91`; Stopp `:1171–1187`).
- [B] BTS: `decon->bts.fps` folgt dem Modus (`:1020`). Beim Wechsel nach unten bleibt die höhere Stufe noch drei Commits (`decon_seamless_mode_bts_update`, `:1035–1058`).
- [B] DISP-Takt nach `dpu_bts_get_resol_clock` (`P/exynos_drm_bts.c:179–196`) und `:394–396`: Breite × Höhe × fps × 1,162 / ppc (2). Das sind 90,4 MHz bei 60 Hz und **135,5 MHz bei 90 Hz**. Stufen `dfs_lv = 664/533/465/400/310/267/134 MHz` (`D/gs101-drm-dpu.dtsi:278–279`). [V] Android fährt also bei 60 Hz mit 134 MHz und muss bei 90 Hz auf **267 MHz** (135,5 > 134).
- [B] Im Port steht DISP dauerhaft auf 400 MHz, MIF 421, INT 200 MHz bei Display an (`logbuch.md:2517`); der Port stimmt nie über die ACPM-Domäne `disp` ab (`K/drivers/clk/samsung/clk-acpm.c:56` vorhanden, kein Nutzer). Für 90 Hz reicht das. (Die Absenkung auf Androids Stufen wäre ein eigener Strompunkt, nicht Teil von 5e.1.)
- [V] MIF/INT: Android hebt über BTS auch die Busbandbreite. Ob 421/200 MHz bei 90 Hz reichen, zeigt nur das Gerät (DECON-/DSIM-Underrun, `INT_PEND_EXTRA`).

### 1.6 Zeitpunkt des Befehls, TE

- [B] Mit der Connector-Eigenschaft `mipi_sync = sync_refresh_rate` (`P/exynos_drm_connector.c:184–228`) wartet der Kernel vor dem Befehl auf ein Fenster nach der fallenden TE-Flanke und bis 1 ms vor dem nächsten TE (`exynos_panel_check_mipi_sync_timing`, `P/panel/panel-samsung-drv.c:3886–4010`; Fensterbeginn `:3729–3737`: `te_usec` × 1,05, sonst 55 % der Periode). Begründung im Quelltext (`:3911–3913`): Befehl und Bildausgabe sollen in dieselbe VSYNC-Periode fallen.
- [B] Ohne die Eigenschaft wird sofort gesendet (`:4148–4159`). Die HWC im Stock-Abbild kennt die Eigenschaft (Zeichenkette „Fail to set mipi_sync property“ in `S/`). [V] Ob sie sie am Pixel 6 für die Bildrate setzt, ist offen (Abschnitt 8, Frage 6).
- [B] Die neue Rate gilt „ab dem ersten VSYNC nach dem Befehl“ (`:3781` ff.).
- [B] TE kommt über `gpp0-3`, `te_from = 0` (`D/gs101-drm-dpu.dtsi:192–194`); der DECON löst per Hardware-Trigger aus. [V] Bei 60 Hz ist TE 5,63 ms lang, bei 90 Hz 0,14 ms: Das Panel tastet vermutlich immer im 90-Hz-Raster ab und hält bei 60 Hz TE länger.

### 1.7 Wann 60, wann 90 Hz

**Kernel:**
- [B] `panel_idle`, `min_vrefresh`, `idle_delay_ms` (`P/panel/panel-samsung-drv.c:1256–1445`): Steht das Bild (Self-Refresh aktiv) länger als `idle_delay_ms`, senkt `funcs->set_self_refresh` die Panel-Rate, ohne dass sich der DRM-Modus ändert; der nächste Commit hebt sie wieder (`:3527–3537`).
- [B] Eingeschaltet nur, wenn der Panel-Treiber `set_self_refresh` hat (`:4732`, Abbruch `:1283`). Das haben `s6e3hc3-c10` (`:1267`) und `nt37290` (`:1861`), **nicht** der S6E3FC3 (`P/panel/panel-samsung-s6e3fc3.c:590–605`). Die sysfs-Knoten gibt es am Pixel 6, sie bewirken nichts.

**Userspace, Stock-Abbild `CP3A.261005.002.A1`:**
- [B] `S/build.prop:142–158`: `ro.surface_flinger.set_idle_timer_ms=1500` (die ältere Vorgabe 80 ist auskommentiert), `set_touch_timer_ms=200`, `set_display_power_timer_ms=1000`, `use_content_detection_for_refresh_rate=true`, `game_default_frame_rate_override=60`.
- [B] `S/overlay/framework-res__oriole__auto_generated_rro_vendor.apk` (`resources.arsc`, mit eigenem Leser ausgelesen):

| Schlüssel | Wert |
|---|---|
| `config_defaultPeakRefreshRate` | 90 |
| `config_defaultRefreshRate` | 0 (keine Untergrenze) |
| `config_defaultRefreshRateInZone` | 90 |
| `config_brightnessThresholdsOfPeakRefreshRate` | 7, 11 |
| `config_ambientThresholdsOfPeakRefreshRate` | −1, 30 |
| `config_fixedRefreshRateInHighZone` | 60 |
| `config_highDisplayBrightnessThresholdsOfFixedRefreshRate` | 158 |
| `config_highAmbientBrightnessThresholdsOfFixedRefreshRate` | 50000 |
| `config_defaultRefreshRateInHbmHdr` | 60 |

- [B] `S/etc/displayconfig/display_id_4619827677550801152.xml:19–46`: Helligkeit 0,0 → 2 nit, 0,62 → 500 nit, 1,0 → 800 nit; im Sonnenlicht-HBM Bildrate fest 90.
- [W] Bedeutung (AOSP `DisplayModeDirector`): „Smooth Display“ an = Spitze 90 Hz. SurfaceFlinger wählt je Inhalt; ohne neue Bilder fällt es nach dem Leerlauf-Zeitgeber auf die niedrigste Rate, Touch hebt für 200 ms an. In der **unteren Zone** – Helligkeit ≤ 7/255, oder ≤ 11/255 bei ≤ 30 lx – wird das Umschalten gesperrt und fest 90 Hz gefahren. In der oberen Zone (Helligkeit ≥ 158/255 und ≥ 50 000 lx) fest 60 Hz. Energiesparmodus: 60 Hz.
- [V] Umrechnung auf den Port: 7/255 = 0,027 → ≈ 24 nit → DBV ≈ 95; 11/255 → ≈ 37 nit → DBV ≈ 146. Der erste Wert deckt sich mit der ersten Grenze in `s6e3fc3_bl_range` (`P/panel/panel-samsung-s6e3fc3.c:475–477`: 95). 158/255 = 0,62 = Übergang zum HBM, im Port gesperrt.

### 1.8 Hibernation bei Android und Bildrate

- [B] Die Hibernation kennt die Bildrate nicht (`P/exynos_drm_hibernation.c`, kein fps). Beim Austritt richtet `dsim_reg_init` den DSIM aus `dsim->config` ein, das die laufende Rate trägt (`p_timing.vrefresh`, `P/exynos_drm_dsim.c:1055`) – TE-Schutz und Underrun stimmen damit von selbst.
- [B] Das Panel bleibt in der Hibernation versorgt und behält Register 0x60.
- [B] Ein nahtloser Wechsel aus dem Self-Refresh ist erlaubt (`drm_atomic_crtc_effectively_active(old)`, `P/exynos_drm_decon.c:423`): `mode_changed` fällt weg, `active_changed` bleibt, die Einschaltzweige (Austritt) laufen, danach der Modus.

## 2. Ist-Zustand im Port

- [B] **Panel** (`K/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c`): ein fester Modus, 168498 kHz, bevorzugt (`:52–65`, `:304–308`). Die Init sendet fest `60 00` (`:147–151`). `drm_panel` über `drmm_panel_bridge_add` (`G/gs101_dsim.c:1109–1117`); `drm_panel_funcs` hat keinen Moduswechsel-Rückruf. TE-an steht bewusst zuletzt (`:167–173`), weil der DSIM nach TE-Start Befehle bis zum ersten Bild sperrt.
- [B] **DSIM:** `UNDERRUN_CTRL`, `CMD_TE_CTRL0/1` sind Festwerte des Bootloaders (`G/gs101_dsim_seq.c:37–39`, geschrieben `:191`, `:210–211`); die Init-Folge wird einmal beim Probe gebaut (`G/gs101_dsim.c:1242`); dieselben Schreibschritte stecken in der ULPS-Austrittsfolge (`G/gs101_dsim_seq.c:264`, `:340`), laufen also bei jedem Einschalten und jedem Hibernation-Austritt. Encoder ohne `atomic_mode_set` (`:1059–1063`).
- [B] **DECON:** `mode_valid` prüft nur 1080×2400 (`G/gs101_decon.c:341–347`) – ein 90-Hz-Modus käme durch. `atomic_check` (`:349–370`) kennt keinen nahtlosen Wechsel: Ein anderer Modus wäre heute ein voller Modeset (Aus/An mit Panel-Reset, ≈ 0,3 s dunkel). Flip-Ereignis beim **Bildende** (`:326–331`), Wächter 100 ms (`:49`), Trigger wird je Commit für genau ein Bild entmaskiert (Flush, ≈ `:709–768`).
- [B] **Commit-Tail** (`G/gs101_drm_drv.c:257–279`): Abschalten, Einschalten, Ebenen, Flip abwarten. Hier fehlt die Stelle für den Modus.
- [B] **Hibernation** (`G/gs101_hiber.c`, Vorgabe seit Gerät r43): 50 ms nach dem letzten Commit Eintritt (`:47`); DSIM per Runtime-PM in ULPS, DECON gestoppt, Domänen aus. DSI-Befehle in der Hibernation wecken nur den DSIM (`G/gs101_dsim.c:589–630`); die Helligkeit geht so heute schon.
- [B] **Messmittel:** `frame_count` im sysfs liest das Hardware-Register und meldet in der Hibernation 0 (`G/gs101_decon.c:133–146`); nach jedem DECON-Reset zählt es neu. Zuverlässig sind `frame_starts`/`frame_dones` in debugfs `gs101-drm/decon` (`:188–189`, Software-Zähler).
- [B] **Takte:** DISP 400 MHz, nie abgestimmt (Abschnitt 1.5).
- [B] **Userspace:** `phoc.ini` des Gerätepakets setzt nur `scale = 2.5` für `DSI-1`. Phosh reicht Modi über `org.gnome.Mutter.DisplayConfig` an wlr-output-management weiter (`quellen/phosh/phosh-main/src/monitor-manager.c:1585`).
- [W] phoc nimmt ohne `mode =` den bevorzugten Modus des Connectors (`wlr_output_preferred_mode`), nicht den höchsten. Es gibt in phoc/wlroots keine Leerlauf-Absenkung der Bildrate und keine Inhaltserkennung. phoc-Quellen liegen nicht lokal → in Schritt 0 gegen die installierte Version lesen.

## 3. Was „wie Android“ hier heißt

| Thema | Android | Port (Entwurf) | Abweichung |
|---|---|---|---|
| Modi | 60 (bevorzugt) + 90 | gleich | keine |
| Panel-Befehl | `change_frequency` | gleich, Byte für Byte | keine |
| DSIM bei 90 Hz | CAL-Formel | CAL-Formel | keine |
| DSIM bei 60 Hz | CAL-Formel | Bootloader-Werte wie seit 5b | besteht schon (Spec 5b), bleibt |
| nahtlos | `mode_changed = false`, Modus im Flush | gleich | Verdrahtung, Abschnitt 4.2 |
| TE2 | je Wechsel neu | entfällt | kein Abnehmer |
| BTS/DISP-DVFS | 134 ↔ 267 MHz | fest 400 MHz | besteht schon |
| Befehlsfenster (`mipi_sync`) | optional je Commit | zunächst ohne | Frage 6; nachrüstbar |
| Leerlauf → 60 Hz | SurfaceFlinger, 1500 ms | Kernel, 1500 ms, Form von `panel_idle` | bewusst: phoc hat keine solche Regel |
| Sperre untere Zone | Helligkeit + Umgebungslicht | nur Helligkeit (DBV ≤ 146 → fest 90) | Kernel kennt kein Lux; vorsichtige Seite |
| Inhaltserkennung, Spiele-60 | SurfaceFlinger | fehlt | kein Gegenstück in phoc |
| Energiesparmodus → 60 | Framework | offen (Schritt 7) | Userspace |

## 4. Entwurf

### 4.1 Zustände

Drei Größen, bewusst getrennt:
- **Modus-Rate** = Bildrate des DRM-Modus (60/90), von Userspace gewählt.
- **Panel-Rate** = was das Panel zuletzt bekam (Register 0x60). Weicht nur während der Leerlauf-Absenkung von der Modus-Rate ab.
- **DSIM-Rate** = wofür `UNDERRUN_CTRL`/`CMD_TE_CTRL1` zuletzt geschrieben bzw. die nächste Init gebaut ist. Regel: DSIM-Rate ≥ Panel-Rate ist unschädlich (kürzerer Schutz), DSIM-Rate < Panel-Rate nie (45 Bilder/s).

### 4.2 Verdrahtung Panel ↔ gs101-drm

Drei Wege (aus der Vorarbeit):
- **A** Panel wird eigene `drm_bridge` mit `mode_set` (Aufbau wie Android). Ersetzt die Panel-Bridge des Kerns; die erprobte Ein-/Ausschaltreihenfolge (`prepare_prev_first`, Übernahme, Hibernation-Zweige) müsste neu abgenommen werden. ≈ +150 Zeilen.
- **B** `drm_panel` bleibt, dazu eine exportierte Funktion `s6e3fc3_set_refresh(panel, hz)`, die gs101-drm ruft.
- **C** DSIM sendet den Befehl selbst – abgeraten (Panel-Wissen im Host).

**Empfehlung B.** Von Android übernommen werden Befehlsfolge, Zeitpunkt und Zustandsregeln; nur der Aufrufweg weicht ab, weil die Panel-Bridge des Kerns kein `mode_set` weiterreicht. Beide Treiber sind lokal und nur füreinander da. Der Umbau auf A brächte kein anderes Verhalten, aber ein neues Risiko im Ein-/Ausschaltweg.

`s6e3fc3_set_refresh`: unter `ctx->lock`; ist das Panel nicht an, nur merken (wie Android `:4161–4165`); sonst die vier Befehle senden. `s6e3fc3_init` sendet statt fest `60 00` die gemerkte Rate (wie `s6e3fc3_enable` `:361`). Bei Übernahme gilt 60 Hz.

### 4.3 DSIM

- Reine Funktionen in `gs101_dsim_seq.c`: `gs101_dsim_te_ctrl1(hs, fps)` und `gs101_dsim_underrun(...)` nach der CAL, mit KUnit gegen 0x2B4B3221/0x1E79 (60) und 0x1CDC216B/0x0F6E (90).
- `gs101_dsim_init_seq` und `gs101_dsim_ulps_exit_seq` bekommen die Bildrate; beim Probe je zwei Folgen (60: Bootloader-Werte wie bisher, 90: CAL). Abgespielt wird die Folge der DSIM-Rate.
- `gs101_dsim_set_rate(dsim, hz)` wie `dsim_set_display_mode`: Rate merken und, **nur wenn der DSIM an ist**, die zwei Register unter `cmd_lock` schreiben.
- Encoder-`atomic_mode_set` (läuft bei vollem Modeset vor dem Einschalten) setzt beide Raten; so stimmt auch der Wechsel bei ausgeschaltetem Display.

### 4.4 DECON und Commit

- `gs101_decon_atomic_check`: Ist `mode_changed` gesetzt, alter Zustand effektiv aktiv, neuer aktiv, Connector unverändert und `drm_mode_equal_no_clocks(alt, neu)`, dann `mode_changed = false` (wie `decon_check_modeset`). Schalter `gs101_drm.seamless=0` lässt den vollen Modeset stehen.
- `gs101_drm_commit_tail`: nach `commit_modeset_enables` (ein Austritt aus der Hibernation ist dann erledigt, der DSIM läuft) und vor `commit_planes` je aktivem CRTC: weicht die Rate des neuen Modus von Panel- oder DSIM-Rate ab, dann in Androids Reihenfolge erst Panel-Befehl, dann DSIM-Register. Kein eigener CRTC-Zustand nötig – verglichen wird mit dem Hardware-Stand; dieselbe Stelle hebt später auch die Leerlauf-Absenkung auf.
- `mode_valid` am CRTC: 90 Hz nur ohne `gs101_drm.nur_60hz=1`.
- Zeitlimits bleiben (100 ms Wächter, 25 ms Stopp – für 60 Hz bemessen, bei 90 Hz reichlich).

### 4.5 Leerlauf-Absenkung (Form `panel_idle`, Zahlen von SurfaceFlinger)

- Verzögerte Arbeit neben der Hibernation, im äußeren Commit-Tail neu gestellt: `idle_delay_ms` (Vorgabe 1500) nach dem letzten Commit.
- Läuft sie ab und gilt Modus-Rate 90, Panel an, Helligkeit über der unteren Zone (DBV > 146) und `panel_idle=1`: `s6e3fc3_set_refresh(60)`. Der Befehl weckt in der Hibernation nur den DSIM (wie die Helligkeit). DSIM-Rate bleibt 90.
- Nächster Commit: die Stelle aus 4.4 sieht Panel-Rate ≠ Modus-Rate und sendet `60 08` vor dem Bild. Das erste Bild läuft noch im 60-Hz-Raster (bis 16,7 ms Wartezeit auf TE statt 11,1 ms).
- Fällt die Helligkeit in die untere Zone, während das Panel abgesenkt ist: beim nächsten Commit ohnehin zurück auf 90; kein eigener Befehl aus dem Backlight-Pfad (vermeidet Sperrfolgen `ctx->lock`).
- Schalter wie Android benannt: `gs101_drm.panel_idle` (Vorgabe 0 bis zur Abnahme), `gs101_drm.idle_delay_ms`. Zustand und Zähler in debugfs.
- Für Userspace bleibt der Modus 90 Hz – wie bei Androids `panel_idle`.

### 4.6 Userspace

- Kernel-Vorgabe 60 Hz (bevorzugt) – wie Android, und fbdev-Konsole, Übernahme und Greeter bleiben unberührt.
- 90 Hz als Vorgabe über das Gerätepaket: `mode = 1080x2400@90` unter `[output:DSI-1]` in `phoc.ini` [W: Schreibweise prüfen]. Das entspricht Androids „Smooth Display“ (Vorgabe an, abschaltbar).
- Umschalten zur Laufzeit: `wlr-randr --output DSI-1 --mode 1080x2400@60Hz`, Phosh-/GNOME-Einstellungen über DisplayConfig.
- Seit Kernel r317 (2026-12-17): Energiesparprofil → 60 Hz über `gs101_drm.hoechstens_60hz` (tuned-Profil `oriole-sparsam`, Gerät r64), Video → 60 Hz:
  nach 60 Bildern im Abstand von 28 bis 60 ms, das erste schnellere Bild hebt wieder an (`gs101_drm.video_60hz=0` schaltet es ab). Videos mit 50 oder
  60 Bildern/s erkennt der Kernel nicht, Android senkt dort auch ab. KUnit 56/56; das Energiesparprofil setzt den Schalter (r318). Wie es aussieht und die Videoerkennung sind am Gerät noch nicht geprüft.

### 4.7 Zusammenspiel mit der Hibernation

| Fall | Ablauf | worauf achten |
|---|---|---|
| Bild steht, 90 Hz | Eintritt nach 50 ms wie bisher; Panel zeigt aus dem Bildspeicher mit 90 Hz | – |
| Austritt | Runtime-Resume spielt die ULPS-Austrittsfolge der **DSIM-Rate** | Kernpunkt, KUnit + Gerätetest |
| Moduswechsel in der Hibernation | Commit → Austritt (Folge der alten Rate) → Stelle 4.4 → Befehl + Register | Reihenfolge im Tail |
| Leerlauf-Absenkung | 1500 ms nach dem letzten Commit, also in der Hibernation: DSIM wacht für vier Kurzbefehle, geht nach 20 ms wieder in ULPS | Sperre nach ULPS-Austritt ohne Bild (Frage 3) |
| Display aus/an, s2idle, deep | Panel-Reset und Init mit der gemerkten Modus-Rate; DSIM-Init der DSIM-Rate | Panel-Rate nach Init = Modus-Rate setzen |
| Rettung (`recover`) | volle Init | nutzt dieselben Folgen |
| TE-Pin beim ULPS-Austritt | bleibt wie heute abgeschaltet bis nach dem Start | unverändert |

## 5. Schritte

Je Schritt ein Kernelpaket (nächste freie Nummer laut CLAUDE.md, zuletzt r294), RAM-Abnahme mit Rettungsmarke, Eintrag im Logbuch.

### Schritt 0 – Bestandsaufnahme am Gerät, ohne Kernel-Änderung
- phoc-/wlroots-Version, `wlr-randr`, Schreibweise `mode =` in der phoc-Doku; phoc-Quellen der Version nach `quellen/` holen und Moduswahl lesen.
- Bildfolge heute: `frame_dones` über 10 s bei Dauerlast (glmark2 in offener SSH-Sitzung, Display an) – hält der Port 60?
- DVFS-Stand (`dvfs-stand.sh`), Ausgangsstrom bei stehendem Bild und unter Dauerlast (je ≥ 10 min, Kabel ab).
- **Risiko:** keins. **Abnahme:** Werte im Ledger.

### Schritt 1 – Messmittel im Treiber, KUnit (keine Verhaltensänderung)
- debugfs `gs101-drm/decon`: kleinster/mittlerer Abstand der Bildstarts und Bilddauer (Start → Ende) über die letzten 64 Bilder; Zeile „Bildrate Modus/Panel/DSIM“.
- KUnit für die beiden Formeln und für die 90-Hz-Folgen (Init, ULPS-Austritt).
- **Risiko:** gering (nur Zeitstempel im IRQ). **Abnahme:** Abstand ≈ 16,7 ms unter Dauerlast, Bilddauer ≈ 4,7 ms [V] – der zweite Wert entscheidet über Schritt 6. **Notschalter:** entfällt.

### Schritt 2 – Panel und DSIM bildratenfähig, Umschalten von Hand
- 4.2 und 4.3 ohne DRM-Modus. debugfs `gs101-drm/hz` (root): schreibt 60/90, führt Panel-Befehl und DSIM-Register in Androids Reihenfolge aus (sperrt dazu die Hibernation und tritt aus wie der Schalter `hibernation`).
- **Risiko:** mittel – erstes Mal 90 Hz am Panel. Schlimmster Fall: gestörtes Bild bis zum Zurückschalten oder Display aus/an.
- **Abnahme:** Bildstart-Abstand 11,1 ms und `frame_dones` ≈ 900 je 10 s unter Dauerlast; dasselbe **nach** Hibernation-Ein-/Austritt (50× Bild stehen lassen und wieder zeichnen), nach Display aus/an, nach s2idle und deep; keine `INT_PEND_EXTRA`, keine Wächter-Meldungen, `hibernation`-Zähler ohne Fehler; Sichtprüfung durch den Nutzer (Flackern beim Wechsel bei heller und bei niedrigster Helligkeit, Farbstich). Gegenprobe: DSIM absichtlich auf 60 lassen → ≈ 450 je 10 s (belegt die Diagnose aus 1.4, nur RAM).
- **Notschalter:** `echo 60 > …/hz`; Neustart (Vorgabe 60).

### Schritt 3 – DRM-Modi und nahtloser Wechsel
- Zwei Modi im Panel-Treiber (60 bevorzugt), 4.4, Schalter `gs101_drm.nur_60hz` (Vorgabe 0) und `gs101_drm.seamless` (Vorgabe 1). debugfs-Zähler „Moduswechsel nahtlos/voll“.
- **Risiko:** mittel. Die fbdev-Konsole und der Greeter nehmen weiter 60 Hz; neu ist nur der Wechsel-Commit von wlroots (blockierend, mit `ALLOW_MODESET`). Mit `mode_changed = false` darf kein Einschaltzweig doppelt laufen.
- **Abnahme:** `wlr-randr` zeigt beide Modi; 50 Wechsel 60 ↔ 90 im Sekundentakt und aus der Hibernation heraus, Zähler „voll“ bleibt 0, kein Schwarzbild (Nutzer), Bildstart-Abstand folgt; Display aus/an in beiden Modi; Wechsel bei ausgeschaltetem Display wirkt beim Einschalten; KUnit für die Entscheidung im Check.
- **Notschalter:** `gs101_drm.nur_60hz=1` (Kernel-Zeile bzw. modprobe.d), `seamless=0`, in der Sitzung `wlr-randr … @60Hz`.

### Schritt 4 – Strom messen, Vorgabe vorbereiten
- A/B 60 gegen 90 Hz, je ≥ 15 min, Kabel ab, gleiche Helligkeit: (a) stehendes Bild (Hibernation), (b) Dauerbewegung, (c) Alltagsmischung (Scrollen mit Pausen).
- **Abnahme:** Tabelle im Ledger. Erwartung in Abschnitt 7.
- Entscheidung des Nutzers: 90 Hz als Vorgabe ja/nein, falls (c) über einer vereinbarten Grenze liegt.

### Schritt 5 – Leerlauf-Absenkung
- 4.5, Vorgabe `panel_idle=0`, per sysfs einschalten.
- **Risiko:** mittel – DSI-Befehl in der Hibernation ohne Bild, und der Rückweg vor dem ersten Bild. Sichtbares Zucken beim ersten Bild nach dem Leerlauf wäre der Fehlerfall.
- **Abnahme:** Zähler „abgesenkt/angehoben“ laufen; nach 1,5 s Stillstand Panel-Rate 60, erstes Bild danach ohne Störung (Nutzer, auch bei mittlerer Helligkeit); bei DBV ≤ 146 keine Absenkung; Strom (a) aus Schritt 4 mit Absenkung = 60-Hz-Wert; Helligkeitsänderungen während der Absenkung (alle 0,5 s über 5 min) ohne DSI-Fehler.
- **Notschalter:** `echo 0 > /sys/module/gs101_drm/parameters/panel_idle`.

### Schritt 6 – nur bei Bedarf: Flip-Ereignis beim Bildstart
- Greift, wenn Schritt 2/3 unter Last 45 statt 90 Bilder/s zeigen und die Bilddauer (Schritt 1) der Grund ist: Ereignis wie Android beim TE/Bildstart melden statt beim Bildende; der nächste Commit schreibt dann Schattenregister während der laufenden Übertragung.
- **Risiko:** hoch für den Umfang – berührt die Einzelbild-Auslösung, den Wächter und die Hibernation (Eintritt bei laufendem Bild). Eigener kleiner Plan vor der Umsetzung.
- **Abnahme:** ≈ 900 je 10 s; Hibernation-Dauertest wie bei deren Abnahme. **Notschalter:** Modulparameter „Ereignis beim Bildende“.

### Schritt 7 – Vorgabe, Gerätepaket, Abschluss
- Kernel flashen (nach RAM-Abnahme, erster Kaltstart mit dem Nutzer). Gerätepaket: `phoc.ini` mit `mode = …@90`, `gs101_drm.panel_idle=1` auf der Kernel-Zeile.
- Doku: Ledger `docs/phase5/`, `docs/status.md`, CLAUDE.md (Zeile Phase 5, Fakten, Notschalter), `docs/offene-tests.md` (Alltagstest 90 Hz, Akku über einen Tag gegen 60 Hz).
- Offen lassen und eintragen: Energiesparprofil → 60 Hz, Video → 60 Hz, DISP-DVFS wie Android.

### Notschalter (Übersicht)

| Schalter | Wirkung |
|---|---|
| `gs101_drm.nur_60hz=1` | Connector bietet nur 60 Hz |
| `gs101_drm.seamless=0` | Wechsel als voller Modeset (Aus/An) |
| `gs101_drm.panel_idle=0` | keine Leerlauf-Absenkung |
| `gs101_drm.idle_delay_ms` | Wartezeit (Vorgabe 1500) |
| debugfs `gs101-drm/hz` | Rate von Hand (Diagnose) |
| `phoc.ini` ohne `mode =` | Sitzung startet mit 60 Hz |
| bestehend: `hibernation=0`, `dsim_keep`, `decon_keep`, `pd_keep`, Notbremse | unverändert |

## 6. Risiken

| Risiko | Beleg | Folge | Gegenmittel |
|---|---|---|---|
| DSIM-Init mit 60-Hz-Werten nach Hibernation-Austritt | [B] 1.4, `G/gs101_dsim.c:1242` | 45 Bilder/s | Folgen je Rate, KUnit, Test „nach Austritt“ (Schritt 2) |
| zu wenig Renderzeit (Flip beim Bildende) | [B] `G/gs101_decon.c:326–331`; [V] 6,4 ms | 45 Bilder/s, schlechter als 60 Hz | Messung Schritt 1/2, Schritt 6 |
| Flackern beim Wechsel bei niedriger Helligkeit | [B] Androids untere Zone, 1.7 | sichtbares Zucken | Sperre unter DBV 146, Sichtprüfung |
| Befehl trifft ungünstig zum TE | [B] 1.6 | ein gestörtes Bild beim Wechsel | zunächst wie Android ohne `mipi_sync`; bei Befund Fenster nachrüsten |
| DSIM sperrt den Befehl nach ULPS-Austritt ohne Bild | [B] Sperre nach TE-Start (5a); Helligkeit geht in der Hibernation | Absenkung scheitert mit Timeout | Schritt 5 prüft; Ausweg: aus der Arbeit heraus (außerhalb jedes Commits) erst aus der Hibernation austreten, dann senden – der im Treiber als „HIBERNATION-BEFEHLSWEG“ vermerkte Weg (`G/gs101_dsim.c:589`) |
| MIF/INT-Bandbreite bei 90 Hz | [V] 1.5 | Underrun, Streifen | `INT_PEND_EXTRA`-Zähler; ggf. MIF-Stimme über `gs101_mif` |
| Wechsel-Commit als voller Modeset (Check greift nicht) | – | 0,3 s dunkel je Wechsel | Zähler „voll“, KUnit |
| wlroots/phoc verhält sich nach Moduswechsel anders (Neuaufbau, Skalierung) | [W] | Darstellungsfehler | Schritt 3, Nutzerprüfung |
| Wärme/Drosselung unter 90-Hz-Dauerlast | – | GPU fällt zurück, 45 Bilder/s | Temperatur im Test mitschreiben |

## 7. Stromwirkung (Schätzung)

Android-Zahlen liegen lokal nicht vor (`power_profile.xml` im Overlay hat keine Einträge je Bildrate). Alles Folgende ist [V] und in Schritt 4 zu messen; die Gauge löst nur ≈ 6 mA auf.

| Lage | SoC-Seite | Panel | Schätzung 90 gegen 60 Hz |
|---|---|---|---|
| stehendes Bild (Hibernation) | kein Unterschied – DECON/DSIM/Domänen aus | Abtastung 90 statt 60 Hz | +0 bis +10 mA; mit Leerlauf-Absenkung 0 |
| Dauerbewegung | 1,5-fach: Rendern (GPU/CPU), DECON/DSI-Übertragung (Anteil 28 % → 42 % der Zeit) | 90 Hz | +20 bis +45 mA gegen rund 300 mA wach |
| Alltagsmischung | anteilig | meist abgesenkt | wenige Prozent |

Android spart im Stillstand nur den Panel-Anteil (deshalb der Leerlauf-Zeitgeber); der große Posten ist die Bewegung, und dort ist 90 Hz der gewollte Zweck.

## 8. Offene Fragen am Gerät

1. Steht das Panel nach dem Bootloader wirklich auf 60 Hz (Bildstart-Abstand, Schritt 1)?
2. Bilddauer Start → Ende: 4,7 ms (DSI-begrenzt) oder länger?
3. Nimmt der DSIM in der Hibernation den Bildraten-Befehl ohne Bild an, und übernimmt das Panel `60 00`/`60 08` ohne laufende Bildübertragung?
4. Hält phoc mit panfrost 90 Bilder/s in den üblichen Animationen (Übersicht, Scrollen in GTK-Apps)?
5. Reichen MIF 421/INT 200 MHz bei 90 Hz ohne Underrun?
6. Setzt Androids HWC am Pixel 6 `mipi_sync = sync_refresh_rate`? (REA der HWC im Stock-Abbild, nur falls beim Wechsel Störungen sichtbar sind.)
7. Sichtbarer Helligkeits-/Farbsprung beim Wechsel knapp über der unteren Zone – stimmt die Grenze DBV 146 ohne Luxwert, oder muss sie höher?
8. Welche phoc-Version liefert Alpine edge, und nimmt sie `mode = 1080x2400@90`?
9. Bleibt die Panel-Rate über Sleep-In/Sleep-Out ohne Reset erhalten? (Im Port folgt auf Display aus immer ein Reset; nur zur Absicherung.)

## 9. Umfang (Schätzung)

| Teil | Zeilen |
|---|---|
| Panel-Treiber (zweiter Modus, `set_refresh`, Init, debugfs) | ≈ 90 |
| DSIM (Formeln, Folgen je Rate, `set_rate`, `atomic_mode_set`) | ≈ 140 |
| DECON/Commit (Check, Stelle im Tail, Schalter, Messwerte) | ≈ 150 |
| Leerlauf-Absenkung | ≈ 160 |
| KUnit | ≈ 130 |
| Gerätepaket, Skript für die Abnahme, Doku | ≈ 80–150 |
| **Summe** | **≈ 750–820** (ohne Schritt 6, der ≈ 100–150 dazu brächte) |

Aufwand: Schritte 0–3 an einem Arbeitstag mit Gerät machbar, Schritt 4 braucht Messzeit (≥ 1,5 h Laufzeit), Schritt 5 ein weiterer halber Tag; Sichtprüfungen brauchen den Nutzer.

## Anhang – Nachvollziehen der Stock-Werte

- `debugfs -R "cat /build.prop" stock/vendor-extrakt/vendor.img | grep surface_flinger`
- `debugfs -R "dump /overlay/framework-res__oriole__auto_generated_rro_vendor.apk /tmp/fw.apk" …`, `unzip fw.apk resources.arsc`; die Ganzzahlen stehen als kompakte Einträge (Flag 0x08) im Typ `integer`, die Felder im Typ `array`.
- `debugfs -R "cat /etc/displayconfig/display_id_4619827677550801152.xml" …`

## Nachtrag 2026-12-14 03:05 – Schritte 0–2 am Gerät (r294, nur RAM)

- **Schritt 0:** phoc 0.57.0-r1, phosh 0.57 (Fork r100); `phoc.ini` nur Skalierung.
- **r294** (Patch 0174, Kernel `b75acc00c`, pmaports `18aebbd74b`, Export 0256): Messmittel (Bildabstand/Bilddauer, Klassen) + Umschalten per debugfs `gs101-drm/hz`, Notschalter `gs101_drm.nur_60hz=1`; `gs101-drm` hängt jetzt am Modul `panel-samsung-s6e3fc3` (Initramfs löst das auf).
- **Messung** (Display an, Hibernation zur Laufzeit aus, Sperrbildschirm – Bilder nur in Schüben, ~42 je 10 s):
  - 60 Hz: Abstand Median 16 667 µs, 55/64 in 14–20 ms, keine 33-ms-Lücken; **Bilddauer 4,79 ms** (min 4,64, max 4,93).
  - `echo 90`: Panel 90, DSIM 90, Register 0x0F6E / 0x1CDC216B, 0 Timeouts, 0 EXTRA-IRQs; **Abstände nur zu 21–23/64 bei 11 ms, 30–33/64 bei 22 ms (45/s)** – Plan-Risiko 2 tritt ein: phoc erhält den Flip erst am Bildende und verpasst bei 90 Hz jedes zweite TE. → **Schritt 6 (Flip beim Bildstart) ist Voraussetzung**, bevor 90 Hz nutzbar ist.
  - 90 Hz bleibt über Display aus/an, 43 Hibernation-Eintritte (0 Fehler) und deep (1/1) erhalten; `echo 60` zurück ohne Fehler.
- Danach Paket r293 zurückgespielt.

## Nachtrag 2026-12-14 03:15 – Schritt 6: Flip-Ereignis beim Bildstart (Kurzplan und Umsetzung r295, nur gebaut)

### Befund Android (`P/exynos_drm_decon.c`, sofern nicht anders genannt)

- [B] **Stellen im Flush:** `decon_atomic_flush` nimmt unter `decon->slock` `decon_reg_start` (`:902`), zählt `frames_pending` hoch (`:903`) und stellt das Ereignis (`decon_arm_event_locked`, `:743–760`, Aufruf `:905`). `decon_reg_start` (`P/cal_9845/decon_reg.c:1905–1933`) fordert das Shadow-Update an, **löscht einen anstehenden Bildstart** („to ensure next frame start reflects new update“, `:1920–1921`) und entmaskiert den Trigger (`:1930–1931`).
- [B] **Flip beim Bildstart:** `decon_fs_irq_handler` (`:1745–1756`) → `decon_check_fs_pending_locked` (`:1722–1741`) → `decon_send_vblank_event_locked` (`:1734`, Funktion `:717–732`: `drm_send_event_locked` + `drm_crtc_vblank_put`). Das Bildende (`decon_irq_handler`, `:1679–1687`) schickt nichts: nur `frames_pending` herunter und `wake_up_all(&decon->framedone_wait)`.
- [B] **vblank getrennt vom Flip:** im Command-Mode aus dem TE-GPIO-IRQ (`decon_te_irq_handler`, `:2020–2052`, `drm_crtc_handle_vblank` `:2048`), im Video-Mode aus dem Bildstart (`:1735–1736`).
- [B] **Commit-Ablauf:** `exynos_atomic_commit_tail` (`P/exynos_drm_fb.c:742–852`): `commit_planes` → `exynos_crtc_wait_for_flip_done` (`:825`) → `drm_atomic_helper_wait_for_flip_done` (`:829`) → `commit_hw_done` (`:847`) → `cleanup_planes` (`:849`). `decon_wait_for_flip_done` (`:1449–1506`) wartet `fps_timeout` (`:87`) auf `flip_done`; bleibt der Bildstart aus: „framestart timeout“, `decon_force_vblank_event`, Rettung (`:1478–1491`); danach **Trigger maskieren** (`:1499–1502`).
- [B] **Puffer-Freigabe:** `cleanup_planes` läuft nach `flip_done`, also **nach dem Bildstart, nicht nach dem Bildende**. Es gibt keine eigene Release-Fence am Bildende; Out-Fences hängen am selben Ereignis. Das ist richtig so: Beim Bildstart übernimmt der DECON die Schattenregister, gelesen wird ab da der neue Puffer; der alte wurde im Bild davor gelesen, und das ist fertig, bevor ein neues starten kann. Der **neue** Puffer bleibt bis zum nächsten Flip am Ebenen-Zustand hängen.
- [B] **Bildende zählt nur fürs Abschalten:** `_decon_wait_for_framedone` (`:1343–1366`) vor Hibernation-Eintritt (`:1387`) und Display aus (`:1435`); Zeitüberschreitung → WARN und Reset.
- [B] `decon_wait_earliest_process_time` (`:763–803`) verzögert den Flush bis höchstens eine Periode minus 2 ms vor `expected_present_time` (von der HWC). Ohne HWC gibt es den Wert nicht.

### Ist-Zustand Port (bis r294)

- Flush (`G/gs101_decon.c`): Ereignis übernehmen, Startfolge (EN, Shadow-Update, RUN_STATUS), Trigger entmaskieren, Wächter 100 ms. IRQ Bildstart: Trigger maskieren, `frame_active`. IRQ Bildende: Wächter abräumen, **Flip-Ereignis**. Wächter: läuft das Bild, bis 10 × 100 ms warten, dann Ereignis erzwingen.
- Commit-Tail (`G/gs101_drm_drv.c`): `hw_done` → `wait_for_flip_done` → `cleanup_planes`. Hibernation: +50 ms nach dem Tail; vor DSIM-Stopp/Self-Refresh wartet `gs101_decon_quiesce` bis 100 ms auf `frame_active = 0` (entspricht `_decon_wait_for_framedone`).
- Kein vblank (`drm_vblank_init` fehlt); `drm_crtc_send_vblank_event` stempelt mit „jetzt“.

### Umsetzung (Kernel `f9c790b7a`, Patch 0175, r295)

- IRQ Bildstart: maskieren **und** Ereignis schicken; Bildende nur noch Zähler, `frame_active`, Wächter.
- Eine Sperre wie `decon->slock`: `reg_lock` deckt INT_PEND lesen/löschen, Trigger und Ereignis in IRQ, Flush und Wächter (Reihenfolge `reg_lock` → `event_lock` → `stat_lock`). Der Flush löscht wie `decon_reg_start` den anstehenden Bildstart, stellt das Ereignis, entmaskiert. Ein Bildstart ohne gestellten Commit meldet nichts.
- Wächter: Das Bildende räumt ihn nur ab, wenn kein Ereignis aussteht (sonst hat der nächste Commit schon ausgelöst – ohne das hinge ein Commit ohne Wächter). Kein Bildstart → Ereignis erzwingen („kein Bildstart nach … ms“, `timeouts`); nur kein Bildende → eigener Zähler.
- Notschalter `gs101_drm.flip_bei_start=0` (Kernel-Zeile oder zur Laufzeit `/sys/module/gs101_drm/parameters/flip_bei_start`, gilt ab dem nächsten Commit).
- Messmittel in debugfs `gs101-drm/decon`: Zeile „Flip-Ereignis“ (Zähler Bildstart/Bildende/Wächter/sonst), „Commits bei laufendem Bild“, Ring „Commit→Bildstart“.
- KUnit 51/51, W=1 ohne Warnung, checkpatch 0 Fehler/0 Warnungen.

### Bewusste Abweichungen

- Kein vblank-Zähler aus dem TE-IRQ (phoc/wlroots brauchen nur das Flip-Ereignis; TE-GPIO-IRQ wäre ein eigener Schritt).
- Maskiert wird im IRQ Bildstart statt nach `flip_done` im Commit-Ablauf – gleicher Zeitpunkt, ohne Umweg über den Arbeiter.
- Kein `decon_wait_earliest_process_time`.

### Risiken, am Gerät zu prüfen

1. [V] **Zwei Bilder in einer TE-Periode bei 60 Hz:** TE ist bei 60 Hz 5,63 ms lang, das Bild 4,8 ms. Löst der nächste Commit aus, bevor TE fällt, und wertet der DECON den Pegel statt der Flanke, startet er sofort noch ein Bild (Tearing möglich). Bisher kam der Commit dafür fast immer zu spät (Flip erst nach 4,8 ms). Android bremst hier über `expected_present_time`. Zu sehen an der Klasse „<9 ms“ und kleinen Werten in „Commit→Bildstart“ bei 60 Hz. Abhilfe dann: Notschalter bzw. Flush bis zum TE-Ende verzögern.
2. Panel-Befehle beim Display aus (Bridge-Kette vor dem Encoder) können jetzt in ein noch laufendes Bild fallen; `gs101_decon_quiesce` wartet erst danach. Helligkeitsbefehle kamen schon immer mitten im Bild, der DSIM reiht sie ein.
3. Hibernation: Der Tail endet 4,8 ms früher, der Eintritt also frühestens 45 ms nach dem Bildende statt 50 ms; `quiesce` sichert das laufende Bild ab.
4. Wächter-Umbau: Ein Fehler hier hieße hängender Compositor („flip_done timed out“ nach 10 s). Prüfen: `timeouts` und „vom Wächter“ bleiben 0.
5. Der neue Puffer wird noch übertragen, wenn der Compositor das Ereignis bekommt – er darf ihn nicht beschreiben (tut wlroots nicht: Er hängt als aktueller Puffer am Ausgang).

## Nachtrag 2026-12-14 03:30 – Schritt 6 am Gerät (r295, nur RAM)

- r295 (Patch 0175, Kernel `f9c790b7a`, pmaports `5d2df82bf0`, Export 0257): Flip-Ereignis beim Bildstart, Notschalter `gs101_drm.flip_bei_start=0`.
- **Sperrbildschirm unter phoc** (Hibernation zur Laufzeit aus): 60 Hz unverändert (56/64 bei 16,7 ms, keine Abstände < 9 ms – Risiko 1 „zwei Bilder je TE“ nicht beobachtet), 0 Timeouts, Flip nur beim Bildstart. 90 Hz: 33/64 bei 11 ms, 27/64 bei 22 ms; Gegenprobe `flip_bei_start=0`: 28/32 – **nur kleine Besserung**.
- **Ohne phoc** (`systemctl stop greetd`, `kmscube -D /dev/dri/card1 -c 900`, legacy Pageflip mit vsync): **60 Hz 60,06 Bilder/s, 90 Hz 90,13 Bilder/s dauerhaft**, 0 Timeouts. Die Anzeigekette (Panel, DSIM, DECON, Flip) trägt 90 Hz vollständig; die 45/s unter phoc kommen vom Inhalt (Renderzeit von phoc/Sperrbildschirm), nicht vom Treiber.
- Nächste Schritte: Schritt 3 (DRM-Modi, nahtloser Wechsel) und Prüfung mit entsperrter Oberfläche und echter Bewegung (Scrollen) durch den Nutzer; Schritt 5 Leerlauf-Absenkung.
- Danach Paket r293 zurückgespielt; `kmscube` auf dem Handy nachinstalliert (Paket aus Alpine).

## Nachtrag 2026-12-14 03:45 – Schritte 3 und 5 umgesetzt (r296, nur gebaut, nicht am Gerät)

r296: Kernel `a39a5f382`, Patch 0176, pmaports `9080bc9b61`, Export 0258. KUnit 54/54 (bisher 51), W=1 ohne Warnung, checkpatch 0/0.

### Schritt 3 – Modi und nahtloser Wechsel
- **Modi:** Panel meldet `1080x2400x60` (168498 kHz, bevorzugt) und `1080x2400x90` (252747 kHz), Namen wie Androids `s6e3fc3_modes`. wlroots rechnet daraus genau 60000 und 90000 mHz. `mode_valid` des CRTC lässt nur 60/90 Hz durch; `gs101_drm.nur_60hz=1` nimmt den 90-Hz-Modus aus der Liste (wirkt beim nächsten Abfragen der Modi, also vor dem Start von phoc setzen).
- **Check:** wie `decon_check_modeset` – Modi nur im Takt verschieden, alter Zustand effektiv aktiv, neuer aktiv, Connector unverändert → `mode_changed = false`.
- **Flush:** vor `decon_reg_start` `gs101_dsim_flush_begin()`: eingestellte Bildrate gegen Panel (zuletzt gesendet) und DSIM-Rate; bei Abweichung erst Panel-Befehl, dann DSIM-Register. Die Sperre `hz_lock` bleibt bis nach dem Auslösen des Bildes gehalten; debugfs `hz` und die Leerlauf-Absenkung nehmen dieselbe.
- **Volle Init** (Display an, Schlaf, Rettung): Encoder-enable übernimmt die Bildrate des Modus, das Panel merkt sie nur und sendet sie in seiner Init → der erste Flush sendet nichts (Sperre TE-an bis erstes Bild).
- **debugfs `hz`:** legt jetzt von Hand fest (60/90 statt der des Modus, `0` = wieder Modus); schaltet die Leerlauf-Absenkung ab.
- **`gs101_drm.seamless=0`:** voller Modeset nur bei laufendem DECON. Aus der Hibernation bleibt der Wechsel nahtlos (der DRM-Kern hat dort keinen Abschaltzweig) – für einen erzwungenen vollen Modeset zusätzlich `hibernation=0`.

### Schritt 5 – Leerlauf-Absenkung
- Jeder Flush stellt eine verzögerte Arbeit auf `idle_delay_ms` (1500, mindestens 100). Läuft sie ab: `s6e3fc3_idle_lower()` → Panel 60 Hz, Modus und DSIM bleiben 90. Der nächste Flush sendet vor dem Bild wieder 90.
- Gesperrt bei zuletzt gesendeter Helligkeit ≤ `idle_min_dbv` (146) oder unbekannt, bei von Hand festgelegter Bildrate, bei Display aus, im 60-Hz-Modus.
- **Hibernation (Entscheidung):** Befehl 1500 ms nach dem letzten Bild über den DSI-Befehlsweg (wie die Helligkeit): weckt nur den DSIM samt Domänen, kein Commit, kein Bild, 20 ms später wieder ULPS – je Stillstand genau ein zusätzliches Wecken der Domänen. Nicht beim Eintritt gesendet (wäre 50 ms statt 1500 ms).
- Schalter `gs101_drm.panel_idle` (Vorgabe 1, wirkt nur im 90-Hz-Modus), `idle_delay_ms`, `idle_min_dbv`. Messmittel in debugfs `gs101-drm/decon`: Zeilen „Bildrate“, „Moduswechsel“, „Leerlauf“.

### Befund Userspace (Quelltext gelesen: phoc v0.57.0, wlroots 0.20, kmscube 2022-09-02)
- [B] **`wlr-randr --mode 1080x2400@90` wirkt unter phoc 0.57 nicht:** `phoc_output_config_head_to_output_config` (`src/output.c`) übernimmt den Modus des Kopfes nur, wenn er der bevorzugte ist, sonst `custom_mode` – den wlroots beim Setzen eines Modus auf 0 stellt. Folge: phoc nimmt wieder den bevorzugten Modus (60 Hz). Stattdessen **`wlr-randr --output DSI-1 --custom-mode 1080x2400@90Hz`** (phoc sucht dann den Listenmodus mit genau 90000 mHz) oder `phoc.ini`.
- [B] **`phoc.ini`:** `mode = 1080x2400@90Hz` – das „Hz“ ist Pflicht (`g_assert` in `settings.c`, ohne stürzt phoc ab). Abschnitt 4.6 und Schritt 7 entsprechend lesen.
- [B] **wlroots hängt beim Moduswechsel einen leeren (schwarzen) Puffer an**, wenn der Compositor keinen mitgibt (`output_ensure_buffer` → `output_acquire_empty_buffer`); phoc gibt keinen mit. Der Kernel schaltet nahtlos, zu sehen ist aber vermutlich ein schwarzes Bild bis zum nächsten gezeichneten. Beim Start mit `phoc.ini` fällt das nicht auf.
- [B] Der Wechsel-Commit von wlroots ist blockierend mit `ALLOW_MODESET | PAGE_FLIP_EVENT`, ein einziger Commit mit `ACTIVE = 1`, ohne Aus/An.
- [B] phoc speichert den Stand in `$XDG_STATE_HOME/phoc/outputs.gvdb`; gibt es einen `[output:DSI-1]`-Abschnitt in `phoc.ini` (bei uns: Skalierung), gilt der.
- [B] kmscube: Modus per `-v 1080x2400x90` (Vergleich mit dem Namen des DRM-Modus), ohne `-v` der bevorzugte.

### Am Gerät zu prüfen (Abnahme r296)
1. `cat /sys/class/drm/card1-DSI-1/modes` → `1080x2400x60`, `1080x2400x90`.
2. kmscube ohne phoc: `-v 1080x2400x90` → ~90 Bilder/s, „Moduswechsel nahtlos“ +1; ohne `-v` 60.
3. Unter phoc: `--custom-mode 1080x2400@90Hz` und zurück, Zähler „mit voller Init“ bleibt, kein Aus/An; Schwarzbild von wlroots beurteilen.
4. Leerlauf: nach 1,5 s Stillstand „abgesenkt“ +1 und Panel 60; nächstes Bild „angehoben“ +1 und Panel 90; bei Helligkeit ≤ 146 „gesperrt“ +1.
5. Display aus/an, Hibernation (50×), s2idle, deep im 90-Hz-Modus: Panel/DSIM danach 90, 0 Fehler, 0 Timeouts.
6. Offen aus Abschnitt 8: Frage 3 (nimmt der DSIM den Bildraten-Befehl in der Hibernation ohne Bild an – jetzt bei jeder Absenkung und bei jedem Anheben nach dem Austritt) und Frage 7 (Schwelle).

## Nachtrag 2026-12-14 03:55 – Schritte 3, 4, 5 am Gerät (r296, nur RAM)

- r296 (Patch 0176, Kernel `a39a5f382`, pmaports `9080bc9b61`, Export 0258): Modi `1080x2400x60` (bevorzugt) und `x90`, nahtloser Wechsel, Leerlauf-Absenkung (`panel_idle`, `idle_delay_ms` 1500, `idle_min_dbv` 146). gs101-drm ist jetzt `card2`.
- **kmscube** `-v 1080x2400x90`: 89,99 Bilder/s, Moduswechsel ohne Fehler (beim Beenden stellt kmscube 60 Hz zurück).
- **phoc mit `mode = 1080x2400@90Hz`** (zweiter `[output:DSI-1]`-Abschnitt in `phoc.ini`, vorübergehend): Modus 90 übernommen, 4 nahtlose Wechsel, 1 mit voller Init; Leerlauf: 2× abgesenkt, 2× angehoben, 1× wegen Helligkeit gesperrt, 0 Fehler, 0 Timeouts. `phoc.ini` danach zurück (Vergleich ok).
- **Schritt 4, Strom in Dauerbewegung** (kmscube, Helligkeit 600, USB am Kabel, ODPM, je 20 s, 2 Runden): Panel VSYS_PWR_DISPLAY **239 → 270 mW (+31 mW)**; Summe der Kanäle (MIF, INT, CPU, G3D, LLDO4, Display) 564/507 mW bei 60 Hz gegen 601/602 mW bei 90 Hz – **+40 bis +95 mW (≈ +10 bis +25 mA)** nur bei Bewegung; MIF schwankt stark (35–89 mW).
- Offen mit Nutzer: Sichtprüfung (Flackern beim Wechsel/Absenken, bei hell und dunkel; Scrollen flüssig unter phoc?), Entscheidung über 90 Hz als Vorgabe (Schritt 7: `phoc.ini` im Gerätepaket, Kernel r296 flashen).
