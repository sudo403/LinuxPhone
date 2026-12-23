# ISP-Spike, Teil 1: Hardware-Inventar gs101 (2026-10-20)

Agentenbericht, nur gelesen (Android-DT `quellen/devices-gs101/dts/gs101-isp.dtsi` = ISP, `gs101-sysmmu.dtsi` = SYS,
`gs101-s2mpu.dtsi` = S2M; Android-CAL `quellen/soc/…/cal-if/gs101/`; unser Kernel `linux-k4`).

**Kurzfazit:** Für jeden ISP-Block gibt es im Android-DT Adressen, Interrupts, Takte und SysMMU. Die Energiedomänen stehen
alle schon in unserem DT. Es fehlen drei Dinge: die blockeigenen CMUs, eine SysMMU-Anbindung und vor allem jede
Registerdokumentation der Rechenblöcke. Eine ISP-Firmware gibt es nicht. Programmiert wird alles von der HAL
`liblyric_hwl.so` über LWIS-Registerzugriffe.

„TOP ✓“ = clk-gs101 kennt den Takt aus CMU_TOP (`gout_cmu_*`/`dout_cmu_*`, clk-gs101.c:1147–1223, 1326ff.).
„CMU ✗“ = blockeigene CMU fehlt in clk-gs101 (registriert sind nur apm, dpu, hsi0, hsi2, peric0, peric1, top, misc);
Basisadressen in `cal-if/gs101/cmucal-sfr.c:22–39`.

| Block (ISP-Zeilen) | Register | IRQs (SPI) | Takte | Domäne (Android → unser DT gs101.dtsi) | SysMMU / S2MPU |
|---|---|---|---|---|---|
| CSIS (137–382) | Link0–7 0x1A440000…0x1A4B0000, EBUF 0x1A4C0000, DMA 0x1A4D0000, PHY 0x1A4F0000, SYSREG 0x1A420000 | 46 Einträge auf 22 SPIs: Link0–7 294–301 (src0/src1/fs/fe), CSIS-DMA0–3 302–305, EBUF0–3 306–309, STRP0–2 322–324, ZSL0–2 331–333 | UMUX_CLKCMU_CSIS_BUS, CIS_CLK0–7; TOP ✓, CMU_CSIS 0x1A400000 ✗ (unser Treiber schreibt direkt) | Knoten: pd_pdp (ISP:378), SysMMU: pd_csis → ✓ :1949 | csis0 0x1A510000 (SYS:83), csis1 0x1A540000 / S2M 0x1A520000, 0x1A550000 |
| PDP (384–452) | Core0–2 0x1AA40000/50000/60000, SYSREG_PDP 0x1AA20000 (bildet auch IPP-Cores, G3AA, CMU_G3AA ab) | 6: 616–621 | PDP_BUS, PDP_VRA; TOP ✓, CMU_PDP 0x1AA00000 ✗ | pd_pdp ✓ :1957 | keine eigene; nutzt csis1, ipp, g3aa |
| IPP (454–540) | IPP0–2 0x1AC40000/50000/60000, 10 SSMT 0x1AD54400…0x1ADE4400 | 12 Einträge auf 6 SPIs: 533–538 | IPP_BUS; TOP ✓, CMU_IPP 0x1AC00000 ✗ | pd_ipp (Kind von pd_pdp) ✓ :1982 | ipp 0x1AD00000 (SYS:409) / S2M 0x1AD20000 |
| G3AA (640–679) | 0x1A840000 (128 KiB), SYSREG 0x1A820000, Zeilenpuffer 0x1A860000 | 3 Kontexte auf 1 SPI: 412 | G3AA_G3AA; TOP ✓, CMU_G3AA 0x1A800000 ✗ | pd_g3aa ✓ :1974 | g3aa 0x1A880000 (SYS:291) / S2M 0x1A8A0000 |
| ITP/DNS (681–743) | ITP 0x1B450000, DNS 0x1B040000, ITSC 0x1B740000, SYSREG_DNS 0x1B020000, SSMT 0x1B894000/0x1B8A4000 | 5 auf 3 SPIs: DNS 347/348, ITSC 552 (ITP ohne eigenen IRQ) | ITP_BUS, DNS_BUS, MCSC_ITSC; TOP ✓, CMU_ITP 0x1B400000 / CMU_DNS 0x1B000000 ✗ | pd_itp ✓ :1991, pd_dns (Kind) ✓ :1965; ITSC in pd_mcsc | dns 0x1B080000, mcsc0 („ITSC“) 0x1B780000 / S2M 0x1B0A0000, 0x1B7A0000 |
| MCSC (745–776) | 0x1B760000, SSMT 0x1B8C4000/0x1B8D4000 | 1: 554 (C2COM 549/C2R 550 nutzt Android nicht) | MCSC_MCSC; TOP ✓, CMU_MCSC 0x1B700000 ✗ | pd_mcsc ✓ :1999 | mcsc1 0x1B7B0000, mcsc2 0x1B7E0000 / S2M 0x1B7D0000, 0x1B800000 |
| SCSC (778–805) | 0x1BA80000, SSMT 0x1BB54000 | 1: 436 | GDC_SCSC; TOP ✓, CMU_GDC 0x1BA00000 ✗ | pd_gdc ✓ :2007 | gdc2 („SCSC“) 0x1BB00000 / S2M 0x1BB20000 |
| GDC0/GDC1 (807–863) | 0x1BA40000 / 0x1BA60000, SSMT 0x1BB34000 / 0x1BB44000 | 429 / 431 | GDC_GDC0/1; TOP ✓, CMU_GDC ✗ | pd_gdc ✓ | gdc0 0x1BAA0000, gdc1 0x1BAD0000 / S2M 0x1BAC0000, 0x1BAF0000 |
| GTNR-Align (542–583) | 0x1AC80000, TNR_A_CLOCK 0x1AC03100 (in CMU_IPP), SSMT 0x1AEB4400/0x1AEC4400 | 548, Mute 539 | IPP_BUS + DNS_BUS; TOP ✓, CMU_IPP ✗ | pd_ipp ✓ | ipp + dns |
| GTNR-Merge (585–638) | 0x1BC40000, SSMT D0–D7 0x1BE84000…0x1BEF4000, QCH 0x1BC030E4 | 680, Mute 681 | TNR_BUS; TOP ✓, CMU_TNR 0x1BC00000 ✗ | pd_tnr ✓ :2015 | tnr0–4 0x1BC70000…0x1BD30000 / S2M 0x1BC90000…0x1BD50000 |
| VOTF (865–940) | 9× C2SERV: CSIS 0x1A4E0000, PDP 0x1AA70000, DNS 0x1B050000, TNR 0x1BC50000, ITSC 0x1B750000, MCSC 0x1B770000, GDC0 0x1BA50000, GDC1 0x1BA70000, SCSC 0x1BA90000 | keine eigenen | 9 Bus-Takte | pdp, csis, gdc, itp, mcsc, tnr ✓ | alle 15 ISP-SysMMUs |

**Gemeinsam:** Alle ISP-SysMMUs `samsung,sysmmu-v8` (SYS:84 ff.), `sysmmu,secure-irq` + `secure_base`, gemeinsame
`iommu_group_isp` (SYS:17). Android schaltet die Domänen von G3AA, IPP, DNS, GDC, MCSC, TNR über die SysMMU-Knoten
(`power-domains` dort) und Gerätelinks mit `DL_FLAG_PM_RUNTIME` (samsung-iommu.c:950–952). Android-DT-Fehler:
`lwis_itp` hat 7 reg-names für 6 reg-Einträge (ISP:695–702).

## Datenpfad
- **OTF-Leitungen ohne Speicher** (AST-Takt-Gates `cal-if/gs101/cmucal-node.c`, z. B. :2008 `LHS_AST_OTF0_CSISPDP`,
  :2088 `OTF0_DNSMCSC`, :2841 `OTF_TNRMCSC`): CSIS→PDP (3 Kanäle), PDP→G3AA (OTF0–2, YOTF0–1), PDP→IPP, IPP→DNS,
  DNS↔ITP (Daten + CTL), DNS→MCSC (3), DNS→GDC, TNR→MCSC/GDC, MCSC→TNR, GDC0→GDC1→SCSC; Rückwege IPP→CSIS (ZOTF/SOTF),
  PDP→CSIS.
- **VO-Verbindungen** CSIS→PDP→IPP→DNS→TNR→GDC→MCSC→CSIS (:2041, :2723, :2260); „VO“ = vOTF-Tokenkanal ist aus dem
  Namen geschlossen, nicht belegt.
- **VOTF läuft über Speicher:** Erzeuger-WDMA schreibt zeilenweise in einen Ring, das Token-Werk (Samsung C2SYNC/C2COM,
  gs101 „C2SERV“) gibt dem Lese-DMA des Abnehmers jeweils N Zeilen frei. Belege: Samsung fimc-is `VOTF_TOKEN_LINE 8`,
  `v_otf_*` (`samsung-d2s/.../fimc-is-v6_10_0/fimc-is-param.h:27, 818–821`), LINES_IN_TOKEN/LIMIT
  (`fimc-is-v6_0_0/fimc-is-hw-chain.c:1930–1957`), CSIS-WDMA `VOTF_M0_EN` (`fimc-is-hw-csi-v5_2.h:1125–1131`);
  gs101-Ereignisse `*_C2COM_SLOW_RING`, `ITP_VOTF_WDMA_SLOW_RING`, `MCSC_VOTF_RDMA_SLOW_RING`
  (`gs101-isp-event-info.dtsi:1820, 3480, 3615`); Ring ggf. im SLC (`lwis_slc`, ISP:942–961).
- **Folge:** VOTF-Abschnitte brauchen DMA in den Speicher → SysMMU oder Durchlass. OTF-Abschnitte nicht. Statistik und
  Endausgabe (G3AA/PDP, MCSC) gehen ohnehin per DMA in den Speicher.

## SysMMU
- **Version v8** laut DT (nicht v9; `samsung-iommu-v9.c:1760` ist für spätere SoCs). Registerversion am Gerät nicht gelesen.
- **Mainline:** Linaro-RFC 2022 „iommu/samsung: sysmmu-v8“ (Exynos850/GS101) vom Maintainer abgelehnt. Mainline
  `exynos-iommu.c` hat eine v7-VM-Variante (:408–421), deren Offsets Androids v8-VM-Satz entsprechen
  (`samsung-iommu.c:56–69`: FLPT 0x800C, Invalidierung 0x8010…, Fehleradresse 0x1000/0x1004). Unterschiede: 4096
  Einträge erste Stufe (32-Bit-IOVA, exynos-iommu.c:107) gegen 65536 (36 Bit, samsung-iommu.h:143); TLB-Eigenschaften
  (`tlb_property`, Leistung) fehlen. **Vermutung, ungetestet:** Mainline-`exynos-iommu` könnte mit IOVA < 4 GiB gehen.
  In unserem Kernel gibt es weder SysMMU- noch S2MPU-Knoten.
- **Secure-Welt:** Den nichtsicheren Teil programmiert Android direkt aus EL1 (FLPT/CTRL, samsung-iommu.c:197–233);
  SMC nur zum Lesen sicherer Fehlerinfos (samsung-iommu-fault.c:47–74) und für TZMP (sichere Kamera).
- **Durchlass:** Am Gerät (K.3) SysMMU_CSIS0 MMU_CTRL = 0x24 (Bit 0 aus), S2MPU CTRL0 = 0 – Durchlass, auch nach
  Aus/An von pd_csis. S2MPUs verwaltet unter Android pKVM (`pkvm_s2mpu.c:399`); ohne CTRL0_ENABLE „all traffic would
  be allowed through“ (`pkvm-s2mpu/common/hyp/s2mpu.c:193`), bei uns kein pKVM. Widerspruch: dort „must reset to a
  state where all DMA traffic is blocked“ (:187–189) – für CSIS0 am Gerät nicht so; die übrigen 14 Paare ungeprüft
  (CTRL nur bei Domäne an lesen, S2MPU +0x68 nie). Im Durchlass brauchen Puffer CMA; DMA-Adressbreite der ISP-Blöcke
  unbekannt.

## Was für einen Linux-Treiber fehlt
1. **Takte:** neun Block-CMUs fehlen in clk-gs101; nach jedem Domänen-An fallen die User-Muxe auf OSCCLK (wie CSIS in
   K.3). Android sichert/stellt je Domäne Register her (User-Mux, BUSP-Teiler, QCH_CON, CONTROLLER_OPTION, SYSREG
   DRCG/MEMCLK; `cal-if/gs101/flexpmu_cal_local_gs101.h`): csis :927 (56), pdp :1053 (40), ipp :1284 (54), g3aa :1228
   (21), itp :1406 (17), dns :1146 (34), mcsc :1454 (50), gdc :1567 (43), tnr :1665 (53). Unser exynos-pd macht das nur
   für CMU_DISP. CMU_TOP-Takte der ISP gehören unter Android zur ACPM-DVFS VDD_INT (`cmucal-vclk.c:7ff.`); LWIS stellt
   sie über PM-QoS CAM/INTCAM/TNR (`gm-lwis/platform/anchorage/lwis_platform_anchorage.c:222–230`). Für den Einstieg
   reichen feste Raten per `assigned-clock-rates` wie in K.3.
2. **Domänen:** alle vorhanden, schalten nach sync_state ab, wenn kein Verbraucher sie nennt; Registerzugriff bei Domäne
   aus hängt das Gerät auf. Knoten über mehrere Domänen: ITP (itp, dns, mcsc), GTNR-Align (ipp, dns).
3. **IOMMU:** exynos-iommu für v8 erproben (DT-Knoten, 32-Bit-IOVA) oder Durchlass mit CMA.
4. **Verkettung:** SYSREG-Pfadwahl (wie CSIS 0x430/0x414), C2SERV-Token für VOTF, QCH der AST-Leitungen – keine offene Doku.
5. **Hauptlücke Registerbeschreibung:** für PDP, IPP, G3AA, DNS, ITP, MCSC, GDC, TNR nichts Offenes. LWIS ist nur
   Durchreicher (`lwis_commands.h:741, 748`). Wissen in `liblyric_hwl.so` (21 MB, ohne Symbole), Abstimmung in
   `libg3a.so` (10,7 MB), `libgoog_catpipe.so` (37 MB) u. a. Samsungs fimc-is hat offene Registerbeschreibungen nur für
   MCSC und VRA (`samsung-d2s/.../hardware/api/fimc-is-hw-api-mcscaler-v*.c`), 3AA/ISP lief dort über eine Binärbibliothek
   (`fimc-is-hw-3aa.c:42`); MCSC-Version von gs101 unbekannt.
6. **Firmware: keine.** `/firmware` der Stock-`vendor.img` hat an Multimedia nur `mfc_fw.bin`; die Kamera-APEX
   `com.google.pixel.camera.hal.apex` hat kein Firmware-Verzeichnis, in `/etc/camera` nur
   `csis_phy_link_phy_settings.binarypb` und ghawb-LUTs; gm-lwis ruft nie `request_firmware` auf.

Quellen (Mainline-SysMMU): [RFC 0/3 iommu/samsung: Exynos sysmmu-v8](https://patchew.org/linux/20220120201958.2649-1-semen.protsenko@linaro.org/),
[LKML-Thread](https://lkml.rescloud.iu.edu/hypermail/linux/kernel/2201.2/05372.html),
[Folgediskussion 2022-07](https://lists.infradead.org/pipermail/linux-arm-kernel/2022-July/757044.html).
