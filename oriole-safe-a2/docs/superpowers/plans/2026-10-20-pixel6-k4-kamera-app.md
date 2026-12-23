# Kamera K.4 – Kamera-App benutzbar (V4L2-Videoknoten + libcamera) Implementation Plan (mit Kurz-Spec)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Snapshot (GNOME-Kamera, auf dem Handy installiert) zeigt die Vorschau der Frontkamera und speichert Fotos, mit automatischer Belichtung und automatischem Weißabgleich.

**Architecture:** `gs101_csis` bekommt einen V4L2-Videoknoten (vb2-dma-contig, MC-zentriert, gepacktes RAW10) im Dauerbetrieb und Subdev-Pad-Formate (Senke Sensor, Quelle Video). Der WDMA-Kanal wird nach jedem FRAME_END mit der nächsten Pufferadresse neu geladen (ADDR1 + `ctrl` mit UPDT_PTR_EN, wie die HAL je Bild), ohne freien Puffer in einen Treiber-eigenen Ersatzpuffer. libcamera (postmarketOS-Fassung `temp/libcamera`, schon mit IMX355-Eigenschaften und `imx355.yaml`) erkennt das Media-Device über einen Eintrag im „simple“-Pipeline-Handler; dessen Software-ISP entbayert und regelt Belichtung (Sensor-Controls Belichtung/Analogverstärkung) und Weißabgleich. Snapshot greift über PipeWire (`pipewire-spa-libcamera`) zu.

**Tech Stack:** Linux 7.3 (`linux/` Zweig `k4-video` ab `k3-dma`), V4L2/vb2/Media Controller, KUnit, libcamera 0.7.2 (pmaports `temp/libcamera`), PipeWire, Snapshot 51.

**Spec-Grundlage:** K.2-Spec (Ziele/Anti-Ziele) und K.3-Plan/REA (`docs/kamera/2026-10-20-k3-rea-hal.md`) gelten weiter.

## Kurz-Spec
- **Ziel:** (1) `/dev/videoN` liefert dauerhaft Bilder (≥ 25 fps bei 3280×2464, jeder IMX355-Modus); (2) `cam -l` listet die Kamera, `cam --capture` speichert Bilder; (3) Snapshot zeigt Vorschau, löst aus, Bild landet in `~/Bilder`; Belichtung passt sich hell/dunkel an.
- **Nicht-Ziele:** Video-Aufnahme in Snapshot, Hauptkamera, eigener ISP/IPA, Fokus (IMX355 Fixfokus), manuelle Belichtung in der App (→ K.5).
- **Anti-Ziele:** keine Rückschritte (Display/WLAN/Audio/Suspend), kein Registerzugriff bei Domäne aus, DMA schreibt nie in freigegebenen Speicher (Stopp vor Pufferfreigabe, Ersatzpuffer statt alter Adresse), debugfs `capture` bleibt nutzbar (gegenseitiger Ausschluss mit dem Videoknoten).
- **Getroffene Entscheidungen (meine, Nutzer-Wunsch […]):** Snapshot statt Megapixels (installiert, libcamera-Weg von postmarketOS); simple-Pipeline mit Software-ISP statt eigenem IPA; ein ADDR-Platz je Bild statt Mehrplatz-Ring (HAL programmiert ebenfalls je Bild).
- **Unbekannt (am Gerät klären):** ob ADDR1 beim Neuladen nach FRAME_END rechtzeitig für das nächste Bild greift; CMA-Bedarf (128 MiB geteilt mit Anzeige/GPU) bei vier Vollbild-Puffern; GPU- oder CPU-Debayer im pmOS-libcamera.

## Global Constraints
- Wie K.3 (Bauen nur Baurechner, RAM-Boot, Flashen nur mit Freigabe, Logbuch, Export `git format-patch` → Patches ab 0058, pkgrel+1, Commit-Identität user@example.org, im pmaports-Klon nie pushen, nichts upstream).
- Pixelformate: MEDIA_BUS_FMT_S{RGGB,GRBG,GBRG,BGGR}10_1X10 ↔ V4L2_PIX_FMT_S{RGGB,GRBG,GBRG,BGGR}10P; `bytesperline` = `gs101_csis_dma_stride(width)` (RAW10 gepackt, auf 16 Byte), `sizeimage` = `bytesperline` × Höhe; Breite Vielfaches von 4 (EBUF W/4), Breite/Höhe 64…3280/2464.
- WDMA je Bild: ADDR1..32 = Puffer, `ctrl` = `gs101_csis_dma_ctrl(true)` (0xF83), `resol` = Breite, `stride` = `bytesperline`, `fmt` 7, `skip` 0x80000000, `skip_seq` 0x00010000, `fcntseq` 1.
- libcamera: Eintrag `{ "gs101-csis", {}, true }` in `supportedDevices[]` (`src/libcamera/pipeline/simple/simple.cpp`), als Patch `0007-pipeline-simple-Add-gs101-csis.patch` in `pmaports/temp/libcamera`, pkgrel 5.

## Review Focus
1. STREAMOFF/rmmod/Suspend während des Dauerbetriebs → DMA steht, bevor vb2 die Puffer freigibt; nach Suspend startet der Stream nicht von selbst.
2. Kein freier Puffer (Anwendung hält alle) → DMA schreibt in den Ersatzpuffer, nie in einen zurückgegebenen Puffer; Sequenznummer zählt weiter.
3. Format von Sensor und Videoknoten passen nicht (Bayer-Reihenfolge nach Spiegelung, andere Größe) → STREAMON scheitert mit -EPIPE (link_validate), kein Hänger.
4. debugfs `capture` während Videostream (und umgekehrt) → -EBUSY.
5. Interrupt-Flut / kein FRAME_END → Sturmschutz wie K.3, STREAMOFF kommt trotzdem zurück.

---

### Task 1: Subdev mit zwei Pads und Formaten
**Files:** Modify `gs101_csis_drv.c` (Subdev-Ops, Pads), `gs101_csis.h`, `gs101_csis_hw.{c,h}`, `gs101_csis_hw_test.c`.
**Interfaces:** Produces `int gs101_csis_fmt_info(u32 mbus_code, u32 *pixfmt)` (0 oder -EINVAL), `u32 gs101_csis_fmt_bytesperline(u32 width)` (= `gs101_csis_dma_stride`), Subdev-Pads `GS101_CSIS_PAD_SINK` = 0, `GS101_CSIS_PAD_SOURCE` = 1, Subdev-State-API (`init_state`, `get_fmt` = `v4l2_subdev_get_fmt`, `set_fmt` übernimmt Senke → Quelle, `enum_mbus_code`).
- [ ] KUnit (RED): `fmt_info(MEDIA_BUS_FMT_SRGGB10_1X10)` → `V4L2_PIX_FMT_SRGGB10P`; alle vier Bayer-Codes; `MEDIA_BUS_FMT_SRGGB8_1X8` → -EINVAL. Lauf → FAIL.
- [ ] GREEN, KUnit grün; Subdev-Ops; `stream_on` liest das Format vom eigenen aktiven Sink-Pad-State statt vom Sensor (Sensor bleibt Quelle der Wahrheit für die Größe beim debugfs-`capture`).
- [ ] Gerät: `subdev-fmt.py /dev/v4l-subdev0` liefert Format; `capture` unverändert (Prüfsumme Testbild `04c11fca44e5`).

### Task 2: Videoknoten im Dauerbetrieb
**Files:** Create `gs101-csis/gs101_csis_video.c`; Modify `gs101_csis_dma.c` (Neuladen je Bild, Ersatzpuffer), `gs101_csis_stream.c` (Start/Stopp ohne debugfs-Einzelbild), `gs101_csis_drv.c` (Registrierung, Link Quelle→Video), `Makefile`, `Kconfig` (`VIDEOBUF2_DMA_CONTIG`).
**Interfaces:** Consumes Task 1. Produces Video-Gerät `gs101-csis-video` (`V4L2_CAP_VIDEO_CAPTURE | V4L2_CAP_STREAMING | V4L2_CAP_IO_MC`), vb2-Queue (`dma_contig`, min. 2 Puffer), `link_validate` (Quelle-Pad-Format = Video-Format), Zähler in `dma_counters` (Bilder fertig, Ersatzpuffer-Bilder, zu spät neu geladen).
- [ ] Implementieren: FRAME_END0 → aktiven Puffer fertig (Zeitstempel, Sequenz), nächsten Puffer bzw. Ersatzpuffer laden (ADDR1..32 + `ctrl`); STREAMOFF → `ctrl` 0, ein Bild warten, Puffer mit ERROR zurück.
- [ ] Gerät: `v4l2-ctl --stream-mmap --stream-count=100` (v4l-utils per apk) → ~30 fps, keine Fehler; Format 1640×1232 und 3280×2464; STREAMOFF/rmmod mitten im Stream; s2idle danach.
- [ ] Review-Focus-Tests 1–5.

### Task 3: libcamera erkennt die Kamera
**Files:** Create `pmaports/temp/libcamera/0007-pipeline-simple-Add-gs101-csis.patch`; Modify `pmaports/temp/libcamera/APKBUILD` (source, sha512sums, pkgrel 5).
- [ ] Patch, `pmbootstrap checksum libcamera`, `pmbootstrap build --lax libcamera`, auf dem Handy installieren (alle libcamera-Subpakete gleicher Version, dazu `libcamera-tools`).
- [ ] Gerät: `cam -l` → Kamera; `cam -c1 --capture=20 --file=/tmp/f#.ppm` (bzw. `--stream pixelformat=…`); Bild ansehen; Belichtung ändert sich bei Abdecken/Licht.

### Task 4: Snapshot
- [ ] PipeWire/WirePlumber sehen die Kamera (`wpctl status` → Video/Source); Snapshot öffnet Vorschau (Nutzer am Handy), Foto speichern, Bild holen und ansehen; Leistung (fps, CPU/GPU-Debayer) notieren.

### Task 5: Abschluss
- [ ] Abnahme (Rückschritte, Suspend mit offenem Stream nicht nötig, aber Suspend nach Stream), Doku (Ledger, offene Tests, CLAUDE.md, Logbuch), Abschluss-Review (frischer Reviewer), Fixes, Export, Flash-Freigabe erfragen.
