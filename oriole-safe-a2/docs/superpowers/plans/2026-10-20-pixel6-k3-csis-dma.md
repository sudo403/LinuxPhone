# Kamera K.3 – RAW-Bild per CSIS-DMA Implementation Plan (mit Kurz-Spec)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Ein RAW10-Bild des Frontsensors IMX355 landet per CSIS-DMA im Speicher und ist auf dem Rechner als Bild ansehbar; die zeilenweisen Rahmungsfehler aus K.2 sind weg.

**Architecture:** `gs101_csis` übernimmt die per REA aus Googles HAL gewonnene Konfiguration (Einschalt-Resets, SYSREG `SC_CON`, Link-Register, EBUF, DMA gemeinsam) und bekommt einen DMA-Kanal mit einem kohärenten Puffer (32-Bit-DMA-Maske, CMA unter 4 GiB, SysMMU im Reset-Bypass). debugfs `capture` nimmt ein Bild auf, `frame` liest es aus; ein Host-Skript macht daraus ein PNG.

**Tech Stack:** Linux 7.3 (`linux/` Zweig `k3-dma` ab `k2-csis`), KUnit, pmbootstrap, Python 3 (Host).

**Spec-Grundlage:** K.2-Spec `docs/superpowers/specs/2026-10-20-pixel6-k2-csis-dphy-design.md` (Ziele/Anti-Ziele gelten weiter), REA-Befunde `docs/kamera/2026-10-20-k3-rea-hal.md` (verbindliche Registerwerte).

## Kurz-Spec
- **Ziel:** (1) HAL-Konfiguration → K.2-Fehler (LOST_FS/H-/VRESOL-Mismatch, ECC, ID, OVER) verschwinden oder werden selten; (2) DMA schreibt ein vollständiges Bild (FRAME_END der DMA, Puffer gefüllt); (3) Bild als PNG ansehbar (Graustufen/einfaches Entbayern reicht).
- **Nicht-Ziele:** V4L2-Videoknoten/libcamera (K.4), Mehrfachpuffer-Ring, SysMMU-Treiber, Hauptkamera.
- **Anti-Ziele:** wie K.2 (kein Registerzugriff bei Domäne aus, keine Rückschritte); DMA darf nie in fremden Speicher schreiben → Puffer per `dma_alloc_coherent`, Größe ≥ Stride × Zeilen, DMA vor Freigabe gestoppt.
- **Unbekannt (per Versuch/REA klären):** welche CSIS-WDMA-Instanz (0–3, Basis 0x7000 + n·0x1000) Daten von Link 4 bekommt; ob EBUF im Pfad nötig ist.

## Global Constraints
- Wie K.2-Plan (Bauen nur Baurechner, RAM-Boot, Flashen nur mit Freigabe, Logbuch, Export `git format-patch` → Patches ab 0045, pkgrel+1, Commit-Identität).
- Registerwerte exakt aus `docs/kamera/2026-10-20-k3-rea-hal.md`: SC_CON0..2 = 7; `cmn_ctrl` = CSI_EN | (Lanes−1)<<8 | 3<<10 | 2<<13 (4 Lanes → 0x4F01); `isp_config_ch0` = DATAFORMAT<<2 | 2<<12 | VC<<16 (RAW10, VC 0 → 0x20AC); `isp_config_chN` (N = 1..3) = 0x3F<<2 | 2<<12 | N<<16; `lrte_config` = 0x7FFF7FFF; `dbg_option_suite` |= BIT(23); `upd_sdw` = 0xF; EBUF[i] (Basis i·0x20): `chid0_size` 0x24 = (W/4) | H<<16, `out_sync_ctrl` 0x18 = 0x2C, `ctrl_en` 0x14 = 1, `buffer_level_threshold` 0x1C = 0x42, `gen_fake_signal` 0x20 = 0; DMA gemeinsam: `clk_ctrl` 0x14 = 1, `cmn_dma_ctrl` 0x08 = 2, `cfg_csis1` 0x48 = 0x100, `qurgent_en` 0xA0 = 3; DMA-Kanal (Instanzbasis b): `stride` b+0xA8 = ALIGN(W·10/8, 16), `resol` b+0xA4 = H, `fmt` b+0x04 = 7, `skip` b+0x08 = 0, `addr1` b+0x10 = Pufferadresse, `fcntseq` b+0xB0 = 1, `ctrl` b+0x00 = ENABLE | UPDT_PTR_EN (0x3); DMA-Interrupts Quelle b+0x408, Maske b+0x404 (FRAME_END0 = Bit 8, FIFO_FULL 12, LASTDATA/ADDR_ERROR 14/15, OVERLAP0 20, FRAME_DROP0 24); DMA-IRQ = GIC SPI 302 + n (n = CSIS-WDMA-Instanz).

## Review Focus
1. DMA läuft nach Stopp/rmmod/Suspend weiter und schreibt in freigegebenen Speicher → Stopp setzt `ctrl` = 0 und wartet auf Leerlauf, bevor der Puffer frei wird.
2. Puffergröße kleiner als Stride × Zeilen (anderer Sensormodus) → `capture` lehnt ab (`-EINVAL`).
3. `frame` lesen bei laufender DMA/abgeschalteter Domäne → nur Speicher lesen (kein MMIO), Inhalt des letzten fertigen Bildes.
4. Kein FRAME_END der DMA (falsche Instanz) → `capture` endet nach Timeout (1 s) mit `-ETIMEDOUT`, kein Hänger.
5. DMA-Interrupt-Flut → gleicher Sturmschutz wie Link-IRQ.

---

### Task 1: HAL-Konfiguration (Link, SYSREG, EBUF, DMA gemeinsam)
**Files:** Modify `gs101-csis/gs101_csis_regs.h`, `gs101_csis_hw.{c,h}`, `gs101_csis_hw_test.c`, `gs101_csis_stream.c`.
**Interfaces:** `u32 gs101_csis_cmn_ctrl(u32 old, unsigned int lanes, bool enable)` → setzt zusätzlich INTERLEAVE 3 und DESKEW 2; `u32 gs101_csis_isp_config(u32 old, u32 vc, u32 dataformat)` → VC in [20:16], PIXEL_MODE 2; neu `u32 gs101_csis_ebuf_size(u32 width, u32 height)`.
- [ ] KUnit anpassen/ergänzen (RED): `cmn_ctrl(0x4000, 4, true) == 0x000F4F01`; `cmn_ctrl(0x000F4F01, 4, false) == 0x000F4F00`; `isp_config(0, 0, 0x2B) == 0x000020AC`; `isp_config(0, 1, 0x3F) == 0x000120FC`; `ebuf_size(3280, 2464) == 0x09A00334`. Lauf → FAIL.
- [ ] Implementieren (GREEN), KUnit grün, Gegenprobe.
- [ ] Stream-Start: beim Einschalten alle 8 Links SW-Reset (poll ≤ 20 ms) und DMA-gemeinsam Reset (`0x08` = 1, poll Bit 0 ≤ 20 ms); SYSREG SC_CON0..2 = 7; Link: CH0..3, `lrte_config`, `dbg_option_suite` |= BIT(23), `upd_sdw`; EBUF-Index = Modulparameter `ebuf` (Vorgabe 0), Register wie Global Constraints, `ebuf_num_of_cameras` 0x04 = 1, `ebuf_ctrl` 0x00 unverändert lassen; DMA gemeinsam wie Global Constraints.
- [ ] Gerät: 10 s Stream → Fehlerzähler mit K.2 vergleichen (Erwartung: deutlich weniger; ERR_OVER darf bleiben, bis DMA in Task 2 abnimmt). Ledger.
- [ ] Commit + Export.

### Task 2: DMA-Kanal, Aufnahme eines Bildes
**Files:** Create `gs101-csis/gs101_csis_dma.c`; Modify `gs101_csis.h`, `gs101_csis_drv.c` (Puffer, debugfs, IRQs, DMA-Maske), DT (`interrupts` + 4 DMA-IRQs, `interrupt-names`).
**Interfaces:** `int gs101_csis_capture(struct gs101_csis *c)` (nimmt c->lock; Stream an, DMA scharf, wartet ≤ 1 s auf FRAME_END0 der DMA, DMA aus, Stream aus); Puffer `c->buf` (`dma_alloc_coherent`, Größe Modulparameter-unabhängig 16 MiB, DMA-Maske 32 Bit); debugfs `capture` (schreiben `1`), `frame` (`debugfs_create_blob` auf den Puffer), `dma_counters`; Modulparameter `wdma` (0–3, Vorgabe 0).
- [ ] KUnit (RED→GREEN): `gs101_csis_dma_stride(3280) == 4112`; `gs101_csis_dma_ctrl(true) == 0x3`.
- [ ] Implementieren; DMA-Interrupt zählt Bits von b+0x408 (W1C) mit Namen.
- [ ] Gerät: `capture` → Erwartung FRAME_END0 ≥ 1, Puffer nicht nur Nullen (`od`/Prüfsumme). Ohne FRAME_END: `wdma` 0..3 durchprobieren; danach REA (Zuordnung Link → WDMA).
- [ ] Review-Focus-Tests 1–4 (rmmod während `capture`, Timeout bei falscher Instanz, `frame` bei Domäne aus).
- [ ] Commit + Export.

### Task 3: Bild ansehen
**Files:** Create `scripts/raw10-png.py` (Host): liest gepacktes RAW10 (Stride-Bytes je Zeile, 4 Pixel in 5 Byte), schreibt 8-Bit-PNG (Graustufen und 2×2-Halbauflösung RGB aus Bayer-Muster des Sensors laut `media-ctl`), ohne Fremdpakete (zlib + struct).
- [ ] Testbild-Test (RED→GREEN): `python3 scripts/raw10-png.py --selftest` erzeugt aus einem synthetischen 8×2-RAW10 bekannte Pixelwerte.
- [ ] Gerät: `frame` holen (`scp -l 16000`), PNG erzeugen, ansehen; dem Nutzer schicken.
- [ ] Commit.

### Task 4: Abschluss
- [ ] Abnahme: 5× `capture` hintereinander ok, Rückschritte (Display/WLAN/Audio/Suspend), Domäne danach aus; Doku (Ledger, offene Tests, CLAUDE.md), Abschluss-Review (frischer Reviewer), Fixes, Export, Flash-Freigabe erfragen.
