# Pixel 6 (google-oriole) – Phase 5a: Display-Treiber, Kern + Panel

Datum: 2026-10-13
Status: Entwurf, Spec zur Durchsicht
Roadmap: `docs/roadmap.md` (Teil D „Display richtig“), Übergabe: `docs/phase5-display-uebergabe.md`

## 1. Ziel und Rahmen

**Gesamtziel Phase 5 (Nutzerentscheidung):** ein **Volltreiber** für die gs101-Anzeige statt simpledrm. Vorrang hat der **Akku**, Vollständigkeit ist das langfristige Ziel. Phase 5 besteht aus fünf Teilprojekten (Abschnitt 3). Jedes bekommt eigene Spec, eigenen Plan und eine eigene Abnahme.

**Ziel 5a:** ein eigener DRM-Treiber, der die vom Bootloader eingerichtete Anzeigekette übernimmt und dabei
- GPU-Puffer **ohne CPU-Kopie** anzeigt,
- **nur bei Bildänderung** überträgt, statt dauerhaft mit 60 Hz aus dem RAM zu lesen,
- das Panel bei „Display aus“ **wirklich abschaltet** (Display-Off, Sleep-In, Reset, VCI aus) und wieder einschaltet,
- die **Helligkeit** über `/sys/class/backlight` regelt.

Der Aufbau ist von Anfang an auf den Volltreiber ausgelegt (Abschnitt 4.1). 5a ist kein Wegwerf-Zwischenschritt.

**Rahmen (unverändert):**
- privat, **nichts upstream**; alles als `local:`-Patches in pmaports und Export nach `patches/pmaports/`
- schreibende Gerätebefehle (Flashen) nur nach Freigabe
- jeder Geräteversuch ins Logbuch
- Builds auf dem Baurechner mit sichtbarem Fortschritt (tmux + `pmbootstrap log`)
- getestet wird per RAM-Boot; geflasht wird erst nach der Abnahme

**Nicht Teil von 5a:**
- eigene Initialisierung von PLL, D-PHY, DSIM-Link, DECON, DSC und DPP (das ist 5b/5c)
- Energiedomänen, CMU_DISP, SysMMU (5d/5e)
- 90 Hz, weitere Ebenen, HBM, LHBM, AOD
- Suspend

## 2. Ausgangslage (gemessen 2026-10-13, Kernel r12)

**Anzeige heute:** simpledrm auf `simple-framebuffer` (`0xfac00000`, 1080×2400, a8r8g8b8). Mit GPU-Rendering kopiert simpledrm jedes Bild per CPU aus dem kmsro-Puffer in den Framebuffer. Eine Helligkeitsregelung gibt es nicht. „Display aus“ zeigt nur Schwarz; das Panel bleibt an.

**Strom im Akkubetrieb** (Logbuch 2026-10-13):

| Zustand | Strom |
|---|---|
| Display schwarz | 313 mA |
| simple-framebuffer gelöst, also VCI aus | 237 mA |

Das Panel kostet also etwa 76 mA.

**Bootloader-Zustand der Anzeigekette** (Dumps: `docs/phase5/2026-10-13-regdump-*.txt`):
- **DECON0** (`0x1C300000`):
  - `GLOBAL_CON` = 0x113, das heißt an, läuft, **Command-Mode**.
  - `TRIG_CON`: Der Bootloader hinterlässt 0x3070 (Hardware-Trigger maskiert). Erst `soc-google-gs101/00-enable-fb.sh` schreibt im Initramfs 0x3061, und seitdem überträgt **jeder TE-Impuls ein Bild**, etwa 60/s.
  - Fenster 5 aktiv, Kanal 0 = DPP L0, Vollbild.
  - `DATA_PATH_CON_0` = 0xB1.
  - DSC0 und DSC1 an, 2 Slices à 540 Pixel, Slice-Höhe 48. Die PPS-Register entsprechen `PPS_SETTING` aus dem Android-Panel-Treiber, bis auf die Felder, die von der Breite je Encoder abhängen: Bildbreite 540 statt 1080 und `initial_dec_delay`.
- **DPU_DMA L0** (`0x1C0B0000`):
  - `RDMA_BASEADDR_Y8` = **0xFAC00000, physisch → die SysMMU wird umgangen**.
  - Format 0 = BGRA8888 (entspricht DRM ARGB8888), `SRC_SIZE` = `IMG_SIZE` = 0x09600438.
  - Master und Slave non-secure.
  - L1–L5 aus.
- **DSIM0** (`0x1C2C0000`): Version 0x02060000, 4 Lanes, Kompression an, `RESOL` 2400×360. Befehle werden im HS-Modus gesendet (`ESCMODE.CMD_LPDT` = 0).
- **D-PHY** (`0x1C2E0000`): PLL an (`PLL_CON0` 0x1202, K 0x4AAB, M 0xB6).

**Panel S6E3FC3** (Android-Treiber `panel-samsung-s6e3fc3.c`):
- Command-Mode mit TE, DSC
- 60 Hz: Pixeltakt 168 498 kHz, H 1080+32+12+26, V 2400+12+4+26, 67×148 mm
- Helligkeit per DCS `0x51` (2 Byte): normal 4–2047 (bis 500 nit), HBM 2048–4095

**Board-Verdrahtung** (Android-DT `gs101-oriole-display.dtsi` und `gs101-whitefin-display.dtsi`):
- Reset `gpp24-1` (aktiv high = Betrieb)
- `vci` = ldo22m (3,025 V)
- `vddi` aus PP1850 (Mainline: bucka, immer an)
- TE primär `gpp0-3` (Funktion 0xf)

**Was non-secure nicht zugänglich ist:** Ein direkter Lesezugriff hängt das Gerät auf bei
- PMU (Energiedomänen; Mainline liest sie per SMC),
- SysMMU DPU0–2,
- CMU_DISP.

Lesbar sind DECON, DECON_SUB, DSIM, D-PHY, DPU_DMA und DPP.

**Upstream:**
- Für gs101 gibt es keinen Display-Treiber.
- Die pmdomain-Serie für gs101 (v8, März 2026) ist nicht gemergt.
- Es gibt keinen CMU_DISP-Treiber und keine Unterstützung für SysMMU v8.
- cmu_dpu ist seit 7.0 in Mainline (mit automatischem Clock-Gating).
- Mesa 26.2 nutzt für jedes reine Anzeige-Gerät automatisch `kmsro` als Rückfall. Unser Mesa-Fork braucht deshalb keine Anpassung.

**Referenzen (nur lesen, GPL-2.0):**
- Android `kernel/google-modules/display`, Zweig `android17-6.18-gs101`, Dateien `samsung/cal_9845/*`, `exynos_drm_{decon,dpp,dsim}.c` und `panel/panel-samsung-{drv,s6e3fc3}.c`
- Android-DT `kernel/devices/google/gs101` und `…/raviole` (`gs101-drm-dpu.dtsi`, `gs101-oriole-display.dtsi`)
- Out-of-tree-Übernahme-Treiber https://github.com/m8l8th814n-eng/gs101-mainline (Zweig `gs101-7.2`), nur als Beleg, dass DSI-Befehle und das Umsetzen der Bildadresse auf dem Bootloader-Zustand funktionieren. Code wird nicht übernommen, sondern selbst geschrieben.

## 3. Zerlegung Phase 5

| Teil | Inhalt | Akku-Nutzen | Risiko |
|---|---|---|---|
| **5a Kern + Panel** (diese Spec) | DRM-Treiber auf dem Bootloader-Zustand; Bild ohne Kopie; Übertragung nur bei Änderung; Panel wirklich aus/an; Helligkeit | hoch (≈ −76 mA bei Display aus, weniger RAM-Last bei Stillstand) | mittel |
| 5b DSIM/D-PHY selbst | PLL, PHY und Link nach `dsim_reg.c` selbst initialisieren; bei Display aus ULPS und PLL aus; Abgleich Register für Register mit dem Bootloader-Dump | mittel | mittel |
| 5c DECON/DSC/DPP selbst | Software-Reset und Neuprogrammierung (`decon_reg_init`, DSC aus `drm_dsc_config`, `dpp_reg_init`); danach unabhängig vom Anzeige-Zustand des Bootloaders | gering, aber Voraussetzung für 5d | mittel |
| 5d Takte + Energiedomänen | Zuerst ein Spike: Ursache der Hänger bei CMU_DISP und SysMMU, Zustand von S2MPU/TZPC nach dem Wiedereinschalten. Dann pmdomain (nach v8-Serie, SMC + DTZPC), CMU_DISP-Taktbaum, Runtime-PM; DISP/DPU bei Display aus stromlos | hoch, Vorarbeit für Suspend | hoch |
| 5e Funktionen | 90 Hz, L1–L5 als Overlays, gegebenenfalls SysMMU | – | mittel |

## 4. Design 5a

### 4.1 Aufbau

**DRM-Treiber `gs101-drm`** unter `drivers/gpu/drm/gs101/`, gebaut als **Modul** (`CONFIG_DRM_GS101=m`):
- Er wird nicht ins Initramfs aufgenommen, sondern aus dem Rootfs geladen.
- Er besteht aus Bausteinen, die der Hardware entsprechen.
- Jeder Baustein ist ein eigener Plattformtreiber mit eigenem DT-Knoten. Das Component-Framework fügt sie zusammen.
- Das Master-Gerät erzeugt der Treiber selbst (wie `exynos_drm_drv`), ohne künstlichen DT-Knoten.

| Datei | Hardware | DRM-Rolle | 5a | später |
|---|---|---|---|---|
| `gs101_drm_drv.c`, `gs101_drm.h` | – | DRM-Gerät, GEM-DMA, Mode-Config, Atomic-Commit, fbdev | Komponenten sammeln, simpledrm verdrängen (aperture), debugfs | – |
| `gs101_decon.c`, `regs-decon.h` | DECON0: Main, Win, Sub, WinCon | CRTC | Zustand prüfen und übernehmen, Shadow-Update, Einzelbild-Trigger, IRQs Bildstart/Bildende, Wächter | 5c: Init inkl. DSC; 5d: Runtime-PM |
| `gs101_dpp.c`, `regs-dpp.h` | DPU_DMA + DPP L0 | Primärebene | Adresse, Größe, Format je Commit | 5c: Init; 5e: L1–L5 |
| `gs101_dsim.c`, `regs-dsim.h` | DSIM0 + D-PHY | Encoder + `mipi_dsi_host`, Panel-Bridge, Bridge-Connector | DSI senden (HS), DCS lesen | 5b: PLL/PHY/Link, ULPS |
| `drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c` | Panel | `drm_panel` + Backlight | Ein/Aus-Folgen, Init mit DSC/PPS, Helligkeit, ID loggen | 5e: 90 Hz |

**Regeln für die Bausteine:**
- Jeder Block hat eine `*_hw_init()` mit zwei Wegen: **„übernehmen“** (5a: Zustand lesen und prüfen) und **„programmieren“** (ab 5b/5c).
- Die Register-Header schreibe ich selbst und schlank: nur die benutzten Register, Inhalte nach den Android-CAL-Headern `cal_9845/regs-*.h`.

**Gerätebaum** (lokaler Patch):
- In `gs101.dtsi`:
  - `decon@1c300000`
    - Register `main`, `win`, `sub`, `wincon` wie im Android-DT
    - IRQs `frame_done` (SPI 337), `frame_start` (338), `extra` (336)
    - cmu_dpu-Takte `PCLK`, `BUSP`, `BUSD`, `DPUF_ACLK_DMA`, `DPUF_ACLK_DPP`
  - `dpp@1c0b0000`: DMA `0x1C0B0000`, DPP `0x1C0D0000`, IRQs 354/361
  - `dsim@1c2c0000`: DSI `0x1C2C0000`/0x300, D-PHY `0x1C2E0100`/0x700, Bias `0x1C2E0000`/0x100, IRQ 345. Den TE-Pin `gpp0-3` lässt 5a so, wie der Bootloader ihn eingestellt hat; ein pinctrl-Eintrag kommt erst mit der eigenen DSIM-Initialisierung in 5b.
- In `gs101-oriole.dts`:
  - Panel `samsung,s6e3fc3` als Kind `panel@0` von DSIM
  - `reset-gpios` = `gpp24 1`
  - `vci-supply` = ldo22m (3,025 V)
  - `vddi-supply` = bucka
- `simple-framebuffer` bleibt im DT als Rückfall.

**Speicher:**
- Die Bildpuffer kommen per GEM-DMA-Helper aus dem CMA-Bereich, physisch zusammenhängend.
- Die DMA-Maske des DPP-Geräts ist 32 Bit, und das DRM-DMA-Gerät ist der DPP, weil `RDMA_BASEADDR_Y8` nur 32 Bit hat.
- CMA wächst von 16 auf **128 MB** über `cma=128M` in der `kernel-cmdline.conf` des Gerätepakets.
- Die SysMMU bleibt umgangen.

**Pakete:**
- `linux-postmarketos-gs101`:
  - neue Patches `0006-drm-gs101-display.patch`, `0007-drm-panel-samsung-s6e3fc3.patch`, `0008-dts-gs101-display.patch`
  - Config: `DRM_GS101=m`, `DRM_PANEL_SAMSUNG_S6E3FC3=m`, dazu nötige Selects
  - pkgrel +1
- `device-google-oriole`: `cma=128M`; `phoc.ini` bekommt zusätzlich `[output:DSI-1] scale = 2.5`. Der neue Connector heißt nicht mehr `Unknown-1`, und die alte Sektion bleibt für den Rückfall. pkgrel +1.
- Der `devmem2`-Hook in `soc-google-gs101` bleibt, weil simpledrm ihn im Rückfall braucht.

**Entwicklung:** in einem lokalen Kernel-Git-Baum auf dem Baurechner (Tarball `e8f42849` + Patches 0001–0005 als Basis-Commit). Die Patches werden per `git format-patch` nach pmaports exportiert.

### 4.2 Bild anzeigen (je Commit)

1. **atomic_check** (Ebene):
   - Vollbild 1080×2400, keine Skalierung oder Rotation
   - Format XRGB8888 oder ARGB8888
   - Zeilenlänge (`pitch`) ein Vielfaches von 4 und ≥ Breite × 4. Mesa/panfrost polstert Scanout-Puffer womöglich auf 64-Byte-Zeilen, also 1088 statt 1080 Pixel.
   - Der DPP hat im genutzten Pfad kein Stride-Register. Die Pufferbreite einschließlich Polsterung steht deshalb in `RDMA_SRC_SIZE` (Breite = `pitch / 4`), der sichtbare Bereich in `RDMA_IMG_SIZE`.
   - Alles andere wird mit `-EINVAL` abgelehnt.
2. **atomic_update** (DPP L0):
   - `RDMA_BASEADDR_Y8` = physische Adresse des GEM-Objekts, nur < 4 GiB, sonst Fehler
   - `RDMA_SRC_SIZE` = (`pitch / 4`, Pufferhöhe), `RDMA_IMG_SIZE` = (1080, 2400)
   - Format in `RDMA_IN_CTRL_0`. Die Zuordnung ist **offen** und wird im ersten Gerätetest mit einem Testbild geklärt (rote, grüne und blaue Flächen sowie eine halbtransparente Fläche):
     - Die Android-Formattabelle (`exynos_drm_format.c`) ordnet DRM ARGB8888 → 3 und XRGB8888 → 7 zu.
     - Der Bootloader nutzt aber 0, und die Farben sind mit simpledrm (a8r8g8b8 = DRM ARGB8888) korrekt.
     - Der Fremdtreiber setzt 0 und 4 ein.
     - Für den Test gibt es einen debugfs-Schalter, der den Formatcode übersteuert.
3. **atomic_flush** (DECON):
   - `SHD_REG_UP_REQ` mit GLOBAL, CMP und Fenster-5-Bit setzen
   - Trigger entmaskieren (`HW_TRIG_EN` setzen, `HW_TRIG_MASK_DECON` löschen)
   - Ereignis vormerken, Wächter starten
4. **IRQ Bildstart:** Trigger maskieren (`HW_TRIG_EN` löschen, `HW_TRIG_MASK_DECON` setzen). Genau ein Bild je Commit, wie bei Android (`decon_reg_set_trigger`).
5. **IRQ Bildende:** Das Ereignis an den Compositor schicken; der alte Puffer ist frei.
6. **Wächter:** Kommt nach 100 ms kein Bildende, wird das Ereignis trotzdem geschickt, mit einer Warnung samt Zustandsausgabe (rate-limitiert).

→ Bei Stillstand gibt es keine Übertragung und keine RAM-Lesezugriffe der DPU. Nachweis über den Bildzähler `FRAME_COUNT` in debugfs.

### 4.3 Display aus und an, Helligkeit, DSI

**Display aus** (CRTC deaktiviert: Phosh-Leerlauf, Power-Taste, DPMS):
1. Auf ein laufendes Bild warten (Bildende oder Wächter); der Trigger bleibt maskiert.
2. Panel `disable`: `0x28` (Display-Off), `0x10` (Sleep-In), 120 ms warten.
3. Panel `unprepare`: Reset low, VCI aus. VDDI (bucka) bleibt an, weil das gesamte 1,8-V-IO daran hängt.
4. DSIM bleibt eingerichtet und ruht im LP-Zustand (nicht-kontinuierlicher Takt). PLL-aus und ULPS kommen erst in 5b.

**Display an:**
1. Panel `prepare`: VCI an, 10 ms warten.
2. Reset 1 → 0 → 1 mit 5/5/10 ms (wie `exynos_panel_reset`).
3. Panel `enable`, Init-Folge nach `s6e3fc3_init_cmds` und `s6e3fc3_enable`, ohne Prototyp/EVT-Befehle und ohne LHBM:
   1. Sleep-Out + 120 ms
   2. TE an `0x35`
   3. CASET `2A 00 00 04 37`, PASET `2B 00 00 09 5F`
   4. Testschlüssel `F0 5A 5A`, FQ-CON `B0 27 F2` / `F2 00`, `F7 0F`, Testschlüssel aus
   5. 60 Hz: `F0 5A 5A`, `60 00`, `F7 0F`, `F0 A5 A5`
   6. DSC: Compression-Mode an, PPS (128 Byte `PPS_SETTING`), `C2 14`, `9D 01`
   7. WRCTRLD `53 20`
   8. Helligkeit `51`
   9. Display-On `29`
4. CRTC: Das erste Bild läuft per Commit wie in 4.2.
5. Panel-ID (DCS-Lesen `0x04` bzw. `0xDA`–`0xDC`) und Power-Mode (`0x0A`) werden einmal ins Log geschrieben.

**Helligkeit:**
- Backlight-Gerät (Typ `raw`), Stufen 0–2047, Startwert 1023.
- Gesendet wird DCS `0x51` mit 2 Byte; Werte unter 4 werden auf 4 angehoben.
- HBM (≥ 2048) ist in 5a gesperrt: Es wird heiß und braucht IRC-Befehle.
- Bei ausgeschaltetem Panel wird der Wert nur gespeichert und beim Einschalten gesetzt.

**DSI-Befehle:**
- Immer im HS-Modus wie bei Android. Der DSIM verschachtelt sie selbst mit den Bildübertragungen.
- Durch einen Mutex serialisiert.
- Ablauf: Payload in `DSIM_PAYLOAD`, Header in `DSIM_PKTHDR`, dann warten, bis `FIFOCTRL` meldet, dass PH- und PL-FIFO leer sind (Polling, Zeitlimit 20 ms).
- Für den Notfall gibt es einen Schalter auf LP-Befehle (`ESCMODE.CMD_LPDT`).
- DCS-Lesen per Header mit BTA und RX-FIFO, nur für ID und Power-Mode.

### 4.4 Start und Übernahme

1. Beim Booten läuft alles wie heute: Bootloader, Hook 0x3061, simpledrm mit Konsole und Plymouth.
2. **Panel-Probe:**
   - `vci` holen und per `regulator_enable` den Referenzzähler übernehmen; die Hardware ist schon an.
   - Die Reset-Leitung mit `GPIOD_ASIS` holen.
   - Startzustand „an, übernommen“.
3. **DECON-Probe:**
   - Takte holen und einschalten (an der Hardware ändert sich nichts).
   - Den Zustand prüfen:
     - Command-Mode, läuft
     - Fenster 5 an, Kanal 0
     - DSC an
     - DSIM0 im Command-Mode
     - DMA L0 aktiv
   - **Passt etwas nicht, bricht der Treiber mit einer Meldung ab und simpledrm bleibt.**
4. **Master-Bind:** erst wenn alle Komponenten da sind, also auch das Panel am DSI-Host hängt.
   1. simpledrm per `aperture_remove_conflicting_devices` verdrängen
   2. DRM-Gerät anmelden
   3. fbdev-Emulation starten
5. **Erster Modeset:** Ist der Zustand „übernommen“, wird die Panel-Einschaltfolge übersprungen. Dann wird der Trigger auf Einzelbild umgestellt und das erste Bild übertragen. Ab dem ersten Aus/An läuft alles normal.

### 4.5 Fehler, Rückfall, Diagnose

- **Kein Entladen** im Betrieb: `suppress_bind_attrs`; der Modul-Ausbau ist gesperrt.
- **Notbremse ohne Neubau:** `/etc/modprobe.d/gs101-drm-aus.conf` mit `blacklist gs101_drm` und `blacklist panel_samsung_s6e3fc3`, dann neu starten. simpledrm läuft dann wie heute.
- **Rückweg Kernel:** geflasht bleibt r12, bis die Abnahme bestanden ist.
- **DSI-Fehler** (Zeitlimit): Logmeldung mit DSIM-Status (`INTSRC`, `FIFOCTRL`, `LINK_STATUS*`). Panel `enable` meldet den Fehler, DRM bleibt bedienbar.
- **debugfs-Verzeichnis `gs101-drm/`** (Dateien `decon`, `dpp`, `dsim`; das Panel hat ein eigenes Verzeichnis):
  - Bildzähler
  - `TRIG_CON`
  - `GLOBAL_CON`
  - aktive und Shadow-Bildadresse L0 (`+0x400`)
  - DSIM-Status
  - Panel-Zustand
  - letzter Power-Mode

  Damit braucht die Diagnose kein `/dev/mem` mehr, nach den drei Hängern vom 2026-10-13.

## 5. Abnahmekriterien 5a

Gemessen wird am Gerät, per RAM-Boot. Der Strom wird im Akkubetrieb gemessen, mit `~/stromkurz.sh` wie im Logbuch. **Vor dem ersten Test** misst der Plan die Ausgangswerte mit r12: „Display schwarz“ und „Display an, Stillstand“.

1. **Bindung:** `gs101-drm` bindet, simpledrm ist verschwunden, Connector `DSI-1` mit 1080×2400 bei 60 Hz. Phosh läuft, das Bild ist fehlerfrei (Urteil des Nutzers), Touch wie bisher.
2. **Ohne Kopie:** Die Ebene zeigt Puffer aus `gs101-drm` (debugfs, DRM-State). glmark2 onscreen erreicht **≥ 488** (r11/r12-Wert) bei 0 GPU-Fehlern.
3. **Stillstand:** Der Bildzähler steht, solange sich nichts bewegt. Er läuft bei Bewegung.
4. **Display aus:** Power-Mode meldet Sleep. Akkustrom **≤ 245 mA** (Referenz: 237 mA beim simple-framebuffer-Versuch; vorher 313 mA).
5. **Display an, Stillstand:** Der Strom liegt messbar unter dem r12-Ausgangswert. Das wird nur dokumentiert, es gibt keinen festen Grenzwert.
6. **Zyklen:** 20× Aus/An per Power-Taste ohne Fehler. Der Helligkeitsregler in Phosh wirkt über den ganzen Bereich, und der Wert bleibt über Aus/An erhalten.
7. **Stabilität:** 30 Minuten normale Nutzung ohne DSI- oder Bild-Timeouts im Log. Neustart und Ausschalten funktionieren.
8. **Notbremse** einmal ausprobiert: Mit Blacklist läuft simpledrm wieder.

Erst danach wird dauerhaft geflasht, mit Freigabe des Nutzers.

## 6. Risiken

| Risiko | Folge | Gegenmaßnahme |
|---|---|---|
| Panel nimmt nach dem Reset keine HS-Befehle an | schwarz nach dem ersten Aus/An | Schalter auf LP-Befehle; SSH bleibt, Neustart |
| DMA-Register werden nicht mit dem DECON-Shadow-Update übernommen | altes Bild bleibt stehen | Shadow-Adresse in debugfs prüfen; dann zusätzlich das Fenster-Update-Bit bzw. die Android-Reihenfolge (`decon_reg_update_req_window`) |
| VCI geht beim Verdrängen von simpledrm kurz aus | Bild weg bis zum Neustart | Panel nimmt VCI vor dem Master-Bind; der Bind wartet auf das Panel |
| CMA liegt über 4 GiB | DPP liest falsche Adresse | Boot-Log prüfen; sonst festen `linux,cma`-Bereich im DT unter 4 GiB |
| Falscher DPP-Formatcode (Widerspruch Android-Tabelle ↔ Bootloader) | vertauschte Farben oder Transparenz | Testbild + debugfs-Override im ersten Test; die gefundene Zuordnung fest eintragen |
| Bildstart-IRQ kommt zu spät zum Maskieren | ein zweites Bild wird übertragen | harmlos (gleicher Inhalt) |
| Phosh/phoc schaltet ohne CRTC-Disable ab (nur Ebene aus) | Panel bleibt an | prüfen, wie phoc DPMS umsetzt; notfalls `atomic_disable` der Ebene → schwarzer Puffer, eigener Schritt |
| cmu_dpu-Takte: Abgeben stoppt die Anzeige | schwarz | kein Entladen (4.5); Takte bleiben belegt |

## 7. Dokumentation

- Logbuch je Versuch
- `CLAUDE.md`: Status, Fakten zu Anzeige, Notbremse
- Skill `oriole-ui`: Prüfen von `gs101-drm`, debugfs, Notbremse, Helligkeit
- Roadmap: Phase 5a–5e
- Patches nach `patches/pmaports/` exportieren
- Register-Dumps bleiben unter `docs/phase5/`
