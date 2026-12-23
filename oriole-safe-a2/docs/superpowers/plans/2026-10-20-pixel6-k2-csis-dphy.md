# Kamera K.2 – CSIS + D-PHY-Empfänger Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Der Frontsensor IMX355 streamt über MIPI CSI-2 in einen CSIS-Link des gs101; der Treiber zählt Frame-Start/-Ende ohne Protokollfehler.

**Architecture:** Neuer lokaler Kerneltreiber `gs101_csis` (V4L2-Subdev + Media-Gerät, async an den Sensor gebunden) mit integrierter DC-PHY-Ansteuerung. Reine Registerlogik (Werte, PHY-Ablauf als Daten) liegt getrennt und läuft in KUnit; Hardware nur über Runtime-PM mit `pd_csis`. Start/Stopp und Diagnose in K.2 über debugfs.

**Tech Stack:** Linux 7.3 (`linux/`, Zweig `k1-kamera` → neuer Zweig `k2-csis`), V4L2/Media-Controller, genpd/Runtime-PM, KUnit (arm64, LLVM), pmbootstrap (Baurechner), RAM-Boot.

**Spec:** `docs/superpowers/specs/2026-10-20-pixel6-k2-csis-dphy-design.md`

## Global Constraints

- Lokal für das Pixel 6, **nichts upstream**; Kommentare/Meldungen deutsch wie in `gs101-drm`; Dateikopf „Lokal für das Pixel 6, nicht für upstream."
- Kernel bauen nur auf dem Baurechner (`pmbootstrap build --lax linux-postmarketos-gs101`, tmux `pixel6-build` + `pmbootstrap log`); Commits mit `user@example.org`.
- Gerätetests per RAM-Boot (`fastboot stage vendor_boot.img && fastboot boot boot.img`); **Flashen nur mit Freigabe**; jeder Geräteversuch ins `logbuch.md`.
- **Registerzugriffe auf 0x1A40_0000–0x1A4F_FFFF nur bei eingeschalteter Domäne** (`pm_runtime_active`), nie per `/dev/mem`, nie Adressen, die nicht in Spec 3.1/3.2 stehen.
- Exportweg: pro Kernel-Commit `git format-patch -1` → `pmaports/device/testing/linux-postmarketos-gs101/00NN-*.patch` (ab 0036), `APKBUILD` `source=`+`pkgrel`+1, `pmbootstrap checksum`, pmaports-Commit `local: …`, danach `patches/pmaports/` neu exportieren (`docs/laptop-setup.md`).
- Werte aus der Spec: Link-Basis 0x1A440000 + n·0x10000 (Größe 0x1000), CSIS-PHY 0x1A4F0000 (0x10000, Bias +0x1000), PHY-Fenster S0 +0x1300, S1 +0x1B00, S2 +0x2300, S3 +0x2600, S4 +0x2B00, S5 +0x3000, S6 +0x3300, S7 +0x3800; SYSREG_CSIS 0x1A420000 (Reset +0x500, `CSIS_SC_CON0..2` +0x408…0x410); PMU-Isolation 0x3EBC Bit 0 = Bypass; Link-IRQ = GIC SPI 0x126 + n (Level); RAW10 `DATAFORMAT` 0x2B; Kandidaten-Links 0, 1, 2, 4, 6; 4 Lanes.
- CSIS-Offsets gs101 (HAL): `VERSION` 0x0, `CMN_CTRL` 0x4, `UPD_SDW` 0xC, `INT_SRC0` 0x14, `INT_MSK1` 0x18, `INT_SRC1` 0x1C, `ISP_CONFIG_CHn` 0x40+n·0x10, `ISP_RESOL_CHn` 0x44+n·0x10, `FRM_CNT_CH0` 0x500, `PHY_STATUS` 0x700 (v5.2), `PHY_CMN_CTRL` 0x704. `INT_MSK0` vermutlich 0x10 (v5.2, in der HAL nicht gelistet).
- Bitfelder (v5.2): `CMN_CTRL` `CSI_EN`[0], `SW_RESET`[1], `UPDATE_SHADOW_CTRL`[2], `LANE_NUMBER`[9:8] (= Lanes−1), `UPDATE_SHADOW`[19:16], `PHY_SEL`[21]; `ISP_CONFIG` `VIRTUAL_CHANNEL`[1:0], `DATAFORMAT`[7:2], `PIXEL_MODE`[13:12]; `ISP_RESOL` `HRESOL`[15:0], `VRESOL`[31:16]; `PHY_CMN_CTRL` `ENABLE_CLK`[0], `ENABLE_DAT`[4:1]; `PHY_STATUS` `STOPSTATECLK`[0], `ULPSCLK`[1], `STOPSTATEDAT`[7:4], `ULPSDAT`[11:8].

## Review Focus

1. debugfs-Lesen (Register, Status) bei abgeschalteter Domäne → muss „Domäne aus" melden statt zuzugreifen (sonst Hänger). Test in Task 1.
2. Interrupt-Sturm (Fehler-IRQs pro Zeile, falscher Link/Settle) → Zähler laufen, System bleibt bedienbar; Handler nur zählen + quittieren, Meldungen ratenbegrenzt; nach 10 000 Fehlern je Sekunde Fehlermasken aus. Test in Task 3.
3. `rmmod gs101_csis` oder Sensor-Unbind während des Streamens → sauberer Stopp, Domäne aus, kein Oops. Test in Task 3.
4. System-Suspend (s2idle) während des Streamens → Stream wird vorher gestoppt (PM-Notifier oder `suspend`-Callback), Aufwachen ohne Hänger. Test in Task 4.
5. imx355 nicht gebunden (z. B. SLG-Fehler) → `gs101_csis` probt trotzdem, `stream` liefert `-ENODEV`, kein Deferred-Endlosschleifen-Log. Test in Task 3.

---

### Task 1: Treibergerüst, DT-Knoten, Domäne an/aus, Version lesen

**Files:**
- Create: `linux/drivers/media/platform/samsung/gs101-csis/{Kconfig,Makefile,gs101_csis.h,gs101_csis_drv.c,gs101_csis_regs.h}`
- Modify: `linux/drivers/media/platform/samsung/Kconfig`, `…/samsung/Makefile` (Unterordner einhängen)
- Modify: `linux/arch/arm64/boot/dts/exynos/google/gs101-oriole-camera.dtsi` (Knoten `csis: csis@1a440000`)
- Modify: `pmaports/device/testing/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64` (`CONFIG_VIDEO_GS101_CSIS=m`)

**Interfaces:**
- Produces: `struct gs101_csis` (in `gs101_csis.h`) mit `struct device *dev; void __iomem *link[8]; void __iomem *phy; struct regmap *sysreg, *pmu; struct clk *bus_clk; int irq[8]; unsigned int link_id; struct dentry *dbg;`
- Produces: `int gs101_csis_power(struct gs101_csis *c, bool on)` (Runtime-PM get/put; bei `on` danach `clk_prepare_enable(bus_clk)`); `bool gs101_csis_powered(struct gs101_csis *c)`.
- Produces: Modulparameter `link` (uint, Vorgabe aus DT-Eigenschaft `google,csis-link`, sonst 0).
- DT-Knoten: `compatible = "google,gs101-csis"`; `reg` = 8 Link-Fenster (je 0x1000) + PHY-Fenster (0x10000), `reg-names` `link0`…`link7`, `phy`; `interrupts` 8× `GIC_SPI 0x126+n IRQ_TYPE_LEVEL_HIGH`; `power-domains = <&pd_csis>`; `clocks = <&cmu_top CLK_GOUT_CMU_CSIS_BUS>`, `clock-names = "bus"`; `samsung,sysreg = <&sysreg_csis>` (neuer `syscon`-Knoten 0x1A420000, Größe 0x1000); `samsung,pmu-syscon = <&pmu_system_controller>`; `port { csis_in: endpoint { remote-endpoint = <&imx355_ep>; data-lanes = <1 2 3 4>; }; }` und am Sensor `remote-endpoint = <&csis_in>`.

- [ ] **Step 1: Neuen Kernelzweig anlegen**
Run: `git -C linux switch -c k2-csis k1-kamera` → Expected: `Zu neuem Branch 'k2-csis' gewechselt`.

- [ ] **Step 2: Gerüst schreiben** – Probe: Ressourcen mappen (ohne Zugriff), `devm_pm_runtime_enable`, `pmu` per `exynos_get_pmu_regmap_by_phandle(np, "samsung,pmu-syscon")` (Muster `gs101_dsim.c:737`), `sysreg` per `syscon_regmap_lookup_by_phandle`, debugfs `gs101-csis/` mit `power` (schreiben `1`/`0`) und `status` (lesen). `status` gibt bei abgeschalteter Domäne nur `Domäne aus` aus; sonst je Link `VERSION`, `CMN_CTRL`, `PHY_STATUS`, `PHY_CMN_CTRL` sowie `SYSREG +0x500` und `+0x408…0x410` im Regdump-Format (`ADRESSE: WERT`).

- [ ] **Step 3: Bauen, RAM-Boot, Gerätetest**
Auf dem Handy (root): `cat /sys/kernel/debug/gs101-csis/status` → Expected `Domäne aus`. Dann `echo 1 > …/power; cat …/status` → `VERSION` aller 8 Links lesbar (gleicher Wert, ≠ 0, ≠ 0xffffffff), `pm_genpd_summary` zeigt `csis on`. `echo 0 > …/power` → `csis off-0`. 20× an/aus in einer Schleife mit Ping-Wächter (Gedächtnis `suspend-test-waechter`) → kein Hänger. Werte (VERSION, SYSREG +0x500/+0x408…) ins Ledger `docs/kamera/2026-10-20-k2-ledger.md`.

- [ ] **Step 4: Commit + Export** (Patch 0036, pkgrel+1) – `git commit -m "media: gs101-csis: Gerüst, Domäne, Version (Kamera K.2 Task 1)"`.

### Task 2: Registerwerte und DC-PHY-Ablauf als reine Funktionen (KUnit)

**Files:**
- Create: `linux/drivers/media/platform/samsung/gs101-csis/gs101_csis_hw.{c,h}`, `gs101_csis_hw_test.c`, `.kunitconfig`
- Modify: `…/gs101-csis/Kconfig` (`VIDEO_GS101_CSIS_KUNIT_TEST`), `Makefile`

**Interfaces:**
- Produces (alle rein, ohne MMIO):
  - `u32 gs101_csis_settle(u32 mbps, u32 settle_override)` – `settle_override` ≠ 0 gewinnt; sonst Samsung-Tabelle `fimc-is-hw-settle-8nm-lpp.h` (Suche wie `fimc_is_hw_find_settle`, auf 10 aufgerundet). Startwert, im Gerät per Modulparameter `settle` überschreibbar.
  - `u32 gs101_csis_cmn_ctrl(u32 old, unsigned int lanes, bool enable)` – setzt `LANE_NUMBER`=lanes−1, `PHY_SEL`=0, bei `enable` `UPDATE_SHADOW`=0xF und `CSI_EN`=1, bei `!enable` `CSI_EN`=0; andere Bits bleiben.
  - `u32 gs101_csis_isp_config(u32 old, u32 vc, u32 dataformat)` – `VIRTUAL_CHANNEL`, `DATAFORMAT`, `PIXEL_MODE`=1 (DUAL, wie v5.2 `CSIS_PIXEL_MODE_DUAL`), `DECOMP_EN`=0, `POTF_ONLY`=0.
  - `u32 gs101_csis_isp_resol(u32 width, u32 height)`; `u32 gs101_csis_phy_cmn_ctrl(unsigned int lanes, bool on)` (`ENABLE_DAT`=(1<<lanes)−1, `ENABLE_CLK`=1 bzw. 0).
  - `int gs101_csis_dcphy_seq(struct gs101_csis_wr *out, int max, unsigned int lanes, u32 mbps, u32 settle, bool clk_after_data)` – füllt eine Liste `{u8 region /* 0=PHY-Fenster, 1=Bias */; u16 off; u32 mask; u32 val;}` (mask 0 = ganzes Register schreiben) nach Googles `__set_phy_cfg_0504_0000_dcphy` (4 Lanes) bzw. `…_0504_0002_dcphy` (`clk_after_data`, Links 3/5/7); Rückgabe = Anzahl; `usleep_range(200,201)` wird als Eintrag mit `region = 0xff` (Pause) kodiert.

- [ ] **Step 1: KUnit-Tests schreiben** (`gs101_csis_hw_test.c`):
  - `settle_tabelle`: `gs101_csis_settle(740, 0) == 37`, `(735, 0) == 37` (aufgerundet auf 740), `(740, 12) == 12`.
  - `cmn_ctrl_vier_lanes`: `gs101_csis_cmn_ctrl(0, 4, true) == 0x000F0301`; `gs101_csis_cmn_ctrl(0x000F0301, 4, false) == 0x000F0300`.
  - `isp_config_raw10`: `gs101_csis_isp_config(0, 0, 0x2B) == 0x10AC` (`PIXEL_MODE`=1 → 0x1000, `DATAFORMAT` 0x2B<<2 = 0xAC).
  - `isp_resol`: `gs101_csis_isp_resol(3280, 2464) == 0x09A00CD0`.
  - `phy_cmn_ctrl`: `(4, true) == 0x1F`, `(4, false) == 0x0`.
  - `dcphy_0504_vier_lanes`: Liste für `lanes=4, mbps=740, settle=37, clk_after_data=false` ist identisch zu einer im Test von Hand aus `quellen/soc/gs/drivers/phy/samsung/phy-exynos-mipi.c:516-600` abgeschriebenen Erwartungsliste (u. a. Bias +0x0000=0x10, +0x0004=0x110, +0x0008=0x3223; `SC_GNR_CON1` +0x0004=0x1450; je Lane i=1..4 `SD_TIME_CON0` +0x0030+i·0x100 mask 0xFF val 37 und mask 0x100 val 0x100 (settle_clk_sel=1 bei < 1500 Mbit/s); `SD_DESKEW_CON4` +0x0050+i·0x100 = 0x81A; zuletzt `SD_GNR_CON0` = 1).
- [ ] **Step 2: KUnit laufen lassen – rot**
Run: `cd linux && ./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir=../linux-kunit-csis --kunitconfig=drivers/media/platform/samsung/gs101-csis --jobs=24` → Expected: Build-Fehler bzw. FAILED (Funktionen fehlen).
- [ ] **Step 3: `gs101_csis_hw.c` implementieren.**
- [ ] **Step 4: KUnit grün** (gleicher Befehl) → Expected: `Testing complete. Ran 6 tests: passed: 6`. Gegenprobe: einen Erwartungswert verfälschen → rot, zurück, `touch` (Gedächtnis `kunit-gegenprobe-mtime`) → grün.
- [ ] **Step 5: Commit + Export** (Patch 0037) – `"media: gs101-csis: Registerwerte und DC-PHY-Ablauf als Daten + KUnit (Kamera K.2 Task 2)"`.

### Task 3: Streamen – Sensorbindung, PHY/CSIS ein, Interrupts zählen, Link-Suche

**Files:**
- Create: `linux/drivers/media/platform/samsung/gs101-csis/gs101_csis_stream.c`
- Modify: `gs101_csis_drv.c` (Notifier, Media-Gerät, debugfs), `gs101_csis.h`

**Interfaces:**
- Consumes: Task 1 (`gs101_csis_power`, Mappings), Task 2 (alle `gs101_csis_*`-Wertfunktionen, `gs101_csis_dcphy_seq`).
- Produces: `int gs101_csis_stream(struct gs101_csis *c, bool on)`; Zähler in `struct gs101_csis`: `u64 fs, fe; u64 src0_bits[32], src1_bits[32]; u64 irqs;`.
- Produces: debugfs `stream` (schreiben `1`/`0`), `counters` (lesen; FS, FE, IRQs, je gesetztem Bit von `INT_SRC0/1` die Anzahl, `FRM_CNT_CH0`, `PHY_STATUS`), `reset_counters`; Modulparameter `link`, `settle`, `lanes` (Vorgabe 4).

- [ ] **Step 1: Sensorbindung** – V4L2-Async-Notifier über den DT-Graph (`v4l2_async_nf_add_fwnode_remote`), `v4l2_device` + `media_device` registrieren, eigenes Subdev mit Sink-Pad, Link Sensor→CSIS, `v4l2_device_register_subdev_nodes`. Bitrate je Lane = 2 × `V4L2_CID_LINK_FREQ`-Wert des Sensors / 10⁶; Auflösung aus `get_fmt` (Pad 0, `ACTIVE`).

- [ ] **Step 2: Startablauf `gs101_csis_stream(c, true)`** in dieser Reihenfolge: Domäne an → PMU 0x3EBC Bit 0 setzen (Bypass) → SYSREG +0x500 Bit `link` freigeben (Polarität laut Task-1-Messung) → DC-PHY-Liste anwenden (Fenster S`link`, für Links 2/4/6 im 4-Lane-Betrieb die Paar-Hälfte n+1 mit) → `CMN_CTRL` `SW_RESET` und auf Rückfall warten (≤ 100 µs, wie `csi_hw_reset`) → `ISP_CONFIG_CH0`/`ISP_RESOL_CH0` → Interrupts frei (`INT_MSK0`/`INT_MSK1` = alle Bits an) → `PHY_CMN_CTRL` an → `CMN_CTRL` mit `enable=true` (+ zusätzlich `UPD_SDW` 0xC = 0xF, falls `UPDATE_SHADOW` keine Wirkung zeigt – Befund ins Ledger) → IRQ des Links anfordern → Sensor `v4l2_subdev_enable_streams` (bzw. `s_stream(1)`). Stopp in umgekehrter Reihenfolge, zuletzt Isolation an und Domäne aus. Ohne gebundenen Sensor: `-ENODEV`.

- [ ] **Step 3: Interrupt-Handler** – liest `INT_SRC0/1`, schreibt sie zurück (W1C wie v5.2), zählt je Bit, erhöht `fs`/`fe` anhand der v5.2-Bits `FRAMESTART`[27:24]/`FRAMEEND`[23:20] (gs101-Lage im Ledger gegen die Bit-Statistik prüfen); ab 10 000 IRQs/s Fehlermasken (`INT_MSK1`, Fehlerbits in `INT_MSK0`) abschalten und einmal `dev_warn_ratelimited` (Review Focus 2).

- [ ] **Step 4: Bauen, RAM-Boot, Link-Suche am Gerät** – für `link` in 0, 1, 2, 4, 6: `echo $link > /sys/module/gs101_csis/parameters/link; echo 1 > …/stream; sleep 2; cat …/counters; echo 0 > …/stream`. Expected: genau ein Link zeigt FS/FE ≈ 60 (30 fps × 2 s) und `PHY_STATUS` ≠ Stop-State; die anderen 0. Bleibt alles 0: `settle` in Schritten 5…45 durchprobieren; danach Spec-Rückfall REA (eigene Aufgabe, Nutzer informieren). Ergebnisse je Versuch ins Ledger/Logbuch.

- [ ] **Step 5: Robustheit (Review Focus 3, 5)** – während des Streamens `rmmod gs101_csis` → kein Oops, `csis off-0`; `echo 0-001a > /sys/bus/i2c/drivers/imx355/unbind`, dann `echo 1 > stream` → `-ENODEV` (`echo: write error: No such device`), danach `bind` → Streamen geht wieder.

- [ ] **Step 6: Commit + Export** (Patch 0038) – `"media: gs101-csis: Streamen, Interrupt-Zähler, Link-Suche (Kamera K.2 Task 3)"`.

### Task 4: Link fest im DT, Abnahme, Rückschritte, Doku

**Files:**
- Modify: `gs101-oriole-camera.dtsi` (`google,csis-link = <N>;`), `gs101_csis_drv.c` (Suspend-Behandlung)
- Modify: `docs/kamera/2026-10-20-k2-ledger.md`, `docs/offene-tests.md`, `logbuch.md`, `CLAUDE.md` (Status), `docs/superpowers/specs/…k2…` (Befunde Abschnitt 7 ergänzen)

**Interfaces:**
- Consumes: Task 3 (`gs101_csis_stream`, Zähler, debugfs).
- Produces: System-Sleep-Callback `gs101_csis_suspend`: stoppt einen laufenden Stream (`gs101_csis_stream(c, false)`), merkt nichts vor (kein automatisches Wiederaufnehmen in K.2).

- [ ] **Step 1: Link-Nummer aus Task 3 in den DT, Suspend-Callback einbauen, bauen, RAM-Boot.**
- [ ] **Step 2: Abnahme (Spec 6)** – (1) 20× `power` an/aus ohne Hänger; (2) Link bestätigt; (3) `reset_counters; stream 1; sleep 10; counters; stream 0` → FS = FE = Bildrate × 10 ± 1, Fehlerbits 0, `FRM_CNT_CH0` ≈ FS; (4) 10× Start/Stopp → danach `csis off-0`; (5) Streamen starten, `rtcwake -m freeze -s 20` (Review Focus 4) → nach dem Aufwachen kein Hänger, Stream gestoppt, erneut startbar; Rückschritte Display/WLAN/BT/Audio/Neustart; Leerlaufstrom wie r113 (`scripts/s2-mess.sh` am Kabel mit Lader aus).
- [ ] **Step 3: Doku** – Ledger (alle Messwerte, gs101-Abweichungen von v5.2, Settle, Link), `offene-tests.md` (neuer Abschnitt K.2), `logbuch.md`, `CLAUDE.md`-Status; Repo committen und pushen.
- [ ] **Step 4: Commit + Export** (Patch 0039, pkgrel+1), Abbilder nach `stock/k2-rNNN/`; **Flashen nur nach Freigabe des Nutzers**.
