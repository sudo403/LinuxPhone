# Kamera – Machbarkeits-Spike (Pixel 6 / gs101, oriole)

Stand 2026-10-19. Ziel des Spikes: den kleinsten gangbaren Weg zu **einem Rohbild aus der
Frontkamera (Sony IMX355)** festnageln und Go/No-Go-Stufen definieren. Entscheidung Nutzer:
**Frontkamera IMX355 zuerst** (einziger Sensor mit Mainline-Treiber).

## Ausgangslage (aus E-Spike 2026-10-18, `docs/e/2026-10-18-e-spike.md`)
- Sensoren: **GN1** (Haupt, 50 MP), **IMX386** (Ultraweit), **IMX355** (Front).
- CSIS/ISP-Programmierung steckt nur in der **geschlossenen HAL**; `lwis` ist reine
  Registerdurchreiche. Kein Hardware-ISP für uns nutzbar → **libcamera-SoftISP** fürs Entbayern.
- Kamera-PMIC **SLG51000 @0x75** an `hsi2c_7`; CSIS/ISP-Adressraum **0x1A4xxxxx**.
- **Achtung:** CSIS/ISP (0x1A4xxxxx), AoC-Raum nie blind per `/dev/mem` (hängt das Gerät auf).
- **5d.1 hat 9 Kamera-Energiedomänen ABGESCHALTET** – für Kamera müssen die wieder an.

## Vorhandenes Material
- **Mainline-Sensortreiber:** `linux/drivers/media/i2c/imx355.c` ✓ (Frontsensor machbar).
- **Kein** gs101-CSIS-Empfänger in Mainline (die harte Lücke). Vorlagen: `nxp/imx-mipi-csis.c`,
  `synopsys/dw-mipi-csi2rx.c`, `samsung/exynos4-is`, `renesas/rcar-isp/csisp.c`.
- **Google LWIS**: `quellen/gm-lwis/` (CSIS/PHY/DMA-Sequenzen = REA-Material).
- **Oriole-Kamera-DTs**: `quellen/devices-raviole-a16/dts/gs101-oriole-camera*.dtsi`,
  `gs101-camera-slider*.dtsi`, `gs101-oriole-camera-pmic.dtsi`.

## Go/No-Go-Stufen (Frontkamera IMX355)
1. **IMX355 antwortet per I²C** (Chip-ID lesen). Setzt voraus: Kamera-Energiedomäne an,
   SLG51000-Regler an, MCLK an, I2C-Bus erreichbar. Billigster erster Test.
2. **CSIS bekommt Frames** (Link/Lane up, Frame-Start-Interrupts).
3. **Ein RAW-Frame per DMA** im Speicher (CSIS→DRAM, ggf. über SysMMU).
4. **Entbayern** zu sichtbarem Bild (libcamera SoftISP / schneller Debayer-Check).

## Recherche-Agenten (gestartet 2026-10-19)
- **Agent A – Hardware-Karte** aus den Oriole-Kamera-DTs (IMX355: I2C/Adresse, MCLK, GPIOs,
  SLG51000-LDO-Zuordnung, CSI-Port/Lanes/link-freq, CSIS-Instanz+reg-Basis; Kurzüberblick
  GN1/IMX386). → *Ergebnis folgt.*
- **Agent B – CSIS/DMA-Weg** aus LWIS + Mainline-Vorlage (CSIS-IP-Identität Samsung vs.
  DesignWare, Bring-up-Sequenz, Capture-DMA, Sensor-MCLK-Pfad, Vorlagenempfehlung, Risiken).
  → *Ergebnis folgt.*

## Befunde

### A – Hardware-Karte (aus Oriole-Kamera-DTs)
**Zentraler Befund:** Die Kamera ist im Android-DT **ausschließlich über Google LWIS**
modelliert (`google,lwis-i2c-device` für Sensoren, `google,lwis-ioreg-device` für CSIS/ISP).
→ **Keine** Mainline-V4L2-/media-graph-Knoten: keine `port`/`endpoint`, **keine `data-lanes`,
keine `link-frequencies`**, keine CSIS-Port-Zuordnung, kein Bayer-`mbus`-Format. Diese Werte
macht die HAL/Firmware und **fehlen damit komplett** – zentrale Lücke für einen Mainline-Treiber
(müssen aus LWIS/Sensor-Datenblatt rekonstruiert werden).

**IMX355 (Front)** – `gs101-oriole-camera.dtsi:202-273`:
- I²C: **`hsi2c_2`** (USI2/PERIC0, Basis **0x10910000**, 400 kHz, Pins gpp4-0/1), Sensor-**Adresse 0x1A**, addr16/value8.
- Reset-GPIO: **gpp4-2** aktiv-high.
- MCLK: **CIS_CLK1, 24 MHz**, physischer Pin **gpp5-0** (FUNC_2, „mclk2"); Provider gs101-CMU.
- Versorgung: **`slg51000_ldo1`** + `slg51000_ldo_dummy` (kein getrenntes DVDD/IOVDD benannt; Zielspannungen fehlen).
- Power-up-Reihenfolge laut DT: ldo1 → ldo_dummy → mclk an → reset.

**Alle Sensoren (Kurz):** GN1 (Haupt) hsi2c_1@0x10900000 addr 0x3D, Reset gpp2-2, CIS_CLK3, ldo1/2/3; **IMX355 (Front)** hsi2c_2 0x1A (s.o.); IMX386 (Ultraweit) hsi2c_3@0x10920000 addr 0x1A, Reset gpp6-3, CIS_CLK0, ldo1/4. Alle 24 MHz.

**Kamera-PMIC SLG51000:** `dlg,slg51000` an **`hsi2c_7`** (0x10960000) **@0x75**; Steuer-GPIOs über `s2mpg11_gpio`; Oriole `op-mode=4`, reg-init. ldo1 = gemeinsame Sensor-Versorgung (≈2,8 V); IMX355 nur ldo1 + Dummy. Blitz **LM3644 @0x63** am selben Bus (enable gpp23-6, strobe gpp27-0).

**CSIS/ISP-Adressraum (`gs101-isp.dtsi`), IP = Samsung:**
- CSIS-Reset-Syscon @**0x1A420500** `samsung,exynos-csis`; CSI-D-PHY `samsung,mipi-phy-m0s4s4s4s4s4` je Link (csis0 @0x1A4F1300 … csis7 @0x1A4F3600).
- `lwis_csi` @**0x1A440000**: CSIS0 0x1A440000 … CSIS7 0x1A4B0000 (je 0x1000); CSIS-EBUF 0x1A4C0000; **CSIS-DMA 0x1A4D0000**; CSIS-PHY 0x1A4F0000; SYSREG-CSIS 0x1A420000; Takt `UMUX_CLKCMU_CSIS_BUS`; IRQs `IRQ_CSIS0_CSIS`…
- Nachgelagerte ISP-Blöcke (PDP/G3AA/IPP/ITP/DNS/MCSC/GDC/TNR, VOTF @0x1A4E0000) = die in 5d.1 abgeschalteten Kamera-Domänen.
- **Welche CSIS-Instanz der Frontpfad nutzt, steht nicht im DT** (LWIS).

**Lücken (DT→Mainline):** kein CSI-2-Graph (Lanes/Link-Freq/Format), CSIS-Instanz+D-PHY-Bindung unbekannt, Versorgungs-Mapping/Spannungen unvollständig, MCLK als `clocks`-Provider fehlt, kein Mainline-CSIS/ISP-Treiber.

### B – CSIS/DMA-Weg + Mainline-Vorlage
**LWIS liefert KEINE Registerkarte** – es ist ein generisches ioreg/phy/clock-Durchreiche-
Framework; die konkreten CSIS/DMA-Schreibwerte kommen zur Laufzeit als Listen aus Googles
HAL (ioctls) und stehen in **keiner** Quelle. Nutzbar: DT-Basen/Clocks/IRQs, die Interrupt-
Bit-Layouts (`csi.h`), der offene D-PHY-Treiber, die Mainline-CSIS-Register als IP-Beleg.

**CSIS-IP = Samsung MIPI-CSIS (neue Generation), NICHT DesignWare.** Belege: D-PHY
`samsung,mipi-phy-m0s4s4s4s4s4` mit offenem Treiber `quellen/soc-gs/drivers/phy/samsung/phy-exynos-mipi.c`;
Reset-Syscon `samsung,exynos-csis`; Interrupt-Semantik in `.../dt-bindings/lwis/platform/gs101/csi.h`.
Neue Multi-Context-Generation (CTX0-7, VC 0-31) – nicht die alte S5PCSIS-Gen aus `exynos4-is`.

**Bring-up-Sequenz (RAW):** ① pd_csis an (SMC, CMU_CSIS 0x1A400000) + Clocks `UMUX_CLKCMU_CSIS_BUS`
+ `CIS_CLKn` → ② PHY-Isolation per PMU lösen → ③ D-PHY-Reset über Reset-Syscon (0x1A420500) →
④ `phy_configure` (LANES/SPEED/SETTLE) → ⑤ CSIS-Core: SW-Reset, Lane-Zahl, VC/Datatype,
Auflösung, Shadow-Update (**Registerwerte nicht in Quelle**, Referenz imx) → ⑥ Interrupts
(INT0 Fehler, INT1 FRAME_START/END) → ⑦ CSI_EN.

**Capture-DMA: direkter CSIS→DRAM-Pfad existiert** (EBUF 0x1A4C0000 → **CSIS-DMA 0x1A4D0000** →
Bayer-Frame in DRAM, Done-IRQ `IRQ_CSIS_DMA0..3`). **Kein HW-ISP nötig** für RAW (IPP/ITP/MCSC
umgehen; PDP/VOTF nicht nötig). **ABER: die CSIS-DMA-Registerprogrammierung** (Pufferadresse/
Format/Stride/Done) **steht in keiner offenen Quelle → muss reverse-engineered werden** (zentraler
Blocker) – aus LWIS-Laufzeit-ioctl-Listen des Android-HAL bzw. mmio-Trace.

**Vorlage:** Empfänger-Core aus `linux/drivers/media/platform/nxp/imx-mipi-csis.c` (ist explizit
„Samsung CSIS IP", gleiche CMN_CTRL/Lane/SW-Reset/CSI_EN-Semantik); D-PHY `phy-exynos-mipi.c`
wiederverwenden (nach `drivers/phy/samsung/` portieren); **CSIS-DMA-Einheit ohne Vorlage selbst
schreiben** (vb2-DMA-Capture).

**Härteste Unbekannte:** (1) CSIS-DMA-Registerkarte (RE nötig); (2) Energiedomänen pd_csis/pd_pdp
über SMC (wie Phase 5d – pmdomain-gs101 + CMU_CSIS-Takte, Zugriff bei Domäne-aus hängt auf);
(3) **SysMMU_csis** für die DMA (mainline samsung-sysmmu für gs101 nicht garantiert → eigener
Baustein); (4) D-PHY-SETTLE-Kalibrierung pro Sensor; (5) fehlende Taktraten `CIS_CLKn`/
`UMUX_CLKCMU_CSIS_BUS` im clk-gs101 (wie die APM-Mux-Lücke bei BT); (6) Reset/Secure-Syscon.

## Verdikt & Stufenplan
**Machbar, aber die schwerste Phase** (Wochen–Monate). Günstig: direkter RAW-Pfad ohne HW-ISP,
Samsung-CSIS mit Mainline-naher Vorlage (imx-mipi-csis) und offenem D-PHY-Treiber. Teuer: die
**CSIS-DMA-Register müssen per REA rekonstruiert** werden, dazu SysMMU + SMC-Energiedomänen + Takte.

- **K.1 – Sensor-Lebenszeichen (erster ausführbarer Schritt):** pd_csis an, SLG51000 `ldo1` an
  (Mainline `slg51000-regulator` an hsi2c_7), MCLK `CIS_CLK1` 24 MHz, Reset gpp4-2, dann **IMX355-
  Chip-ID per `hsi2c_2`@0x1A lesen** (Mainline `imx355`-Treiber + DT). Prüft Energie/Takt/I²C.
  Risiken: CIS_CLK1 im clk-gs101 modelliert? pd_csis-Knoten (war in 5d.1 aus).
- **K.2 – CSIS+D-PHY-Empfänger:** imx-mipi-csis portieren + phy-exynos-mipi; Link hoch, FRAME_START/
  END-Interrupts (noch keine DMA). Prüft die MIPI-Strecke.
- **K.3 – CSIS-DMA-Capture (Hauptblocker):** CSIS-DMA-Register (0x1A4D0000) + EBUF + SysMMU_csis
  per REA rekonstruieren; **einen RAW-Frame in den Speicher**. 
- **K.4 – Entbayern/Anzeige:** libcamera-SoftISP bzw. schneller Debayer → sichtbares Bild.

**Arbeitsweise:** Code Laptop, Kernel-Build Baurechner, Handy am Laptop. pd_csis/CMU-Zugriffe
nur mit eingeschalteter Domäne (gs101-Muster).

## Vorläufige Einordnung
Schwerste Phase bisher (vergleichbar/härter als Display Phase 5), realistisch Wochen–Monate.
Flaschenhals = CSIS-Empfänger + Capture-DMA (Eigenentwicklung aus LWIS + Mainline-Vorlage),
nicht der Sensor.
