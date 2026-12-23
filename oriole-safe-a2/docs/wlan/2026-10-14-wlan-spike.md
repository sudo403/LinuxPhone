# WLAN/Bluetooth (Roadmap C) – Machbarkeits-Spike

Stand: 2026-10-14. Nur lesend (Quellen, Stock-Firmware, Gerät ohne root). Kein Code behalten.

## Ergebnis
**Machbar.** WLAN auf gs101 läuft nachweislich: pmaports-MR **!9368** (Jay Harris, 11.08.2026, vom Autor geschlossen, KI-gestützte Portierung) brachte WLAN auf einem **Pixel 6a** (gleicher SoC, gleicher BCM4389) in den Alltag – mit dem portierten Android-PCIe-Treiber (`pcie-exynos-rc.c` + gs101-CAL, ~300 KB Patch mit Stub-Headern), Googles `bcmdhd4389` als externem Modul und der Android-Firmware; nur WPA2. Patch-Kopie: `quellen/mr9368/` (gitignored). Upstream gibt es für gs101 **nichts**: kein PCIe-Controller/-PHY (Linaro führt PCIe nur unter „coming next“, LPC 12/2025), brcmfmac kennt 4389 nicht (4388-Serie von Asahi-Code v1, 25.09.2026, nicht gemergt), `hci_bcm`-Bindung für 4389 nie gemergt.

## Hardware (Android-DT `kernel/devices/google/gs101`, Zweig android-gs-raviole-6.1-android16)
- **WLAN:** BCM4389 **Rev. C1** (NVRAM `bcm94389c1GGmodUSI`, `devid=0x4441`, Board 0x0984/0x1109) an **PCIe1** (`pcie@14520000`, HSI2, „GEN4_1“), 2 Lanes Gen3 laut DT, MR !9368 nutzt 1 Lane Gen2. Register: ELBI 0x14520000, PHY 0x14550000, PHY-PCS 0x14540000, SYSREG_HSI2 0x14420000, DBI 0x14800000 (+iATU), Config 0x60FFE000, Fenster 0x60000000 (16 MB). IRQ `IRQ_PCIE_GEN4A_1_HSI2` (INTx per `interrupt-map`, kein MSI), PERST gph2-0, CLKREQ, PMU-Offset **0x3ec4** (PHY-Isolation, per SMC), S2MPU `s2mpu_hsi2` (0x14480000, SSMT 0x144F0000).
- **GPIOs WLAN:** `WL_REG_ON` gpp14-2, host-wake gpa7-0 (EINT), dev-wake gph2-5.
- **Bluetooth:** UART `serial_16` = APM_USI1_UART im ALIVE-Block (0x175B0000, `samsung,usi-offset 4` in sysreg_apm), Treiber bei Android `goog,nitrous`; shutdown gpp16-2, device-wakeup gpp14-3, host-wakeup gpa6-6 (Namen passen zur `hci_bcm`-Bindung). Android nutzt `/dev/ttySAC16`.
- **Chip-Eigenschaften (bcmdhd4389):** ARM **CA7**, RAM-Basis 0x200000 (wie 4388), PCIe-Slave-Wrapper wie 4387; Host nutzt **PCIe-Shared-Rev 7** (= Maximum von brcmfmac); Firmware wird **unsigniert** in den RAM geladen (`FW_SIGNATURE` aus), Host schreibt Zufalls-Seed in den TCM (brcmfmac kann das für 4387).

## Mainline-Kernel 7.3 (unser Baum)
- Vorhanden: CMU_HSI2 inkl. aller `CLK_GOUT_HSI2_PCIE_GEN4_1_*`-Gates (wegen UFS), SYSREG_HSI2, HSI2-Domäne an (UFS), PMU-Regmap per SMC (aus 5b), Pinctrl `pcie1_clkreq/perst`, Regler `vdd085_pcie1`/`vdd18_pcie1` (zur Zeit **aus**), DesignWare-Host (`PCIE_DW_HOST=y`), `PCI=y`, `BT_HCIUART_BCM=y`, `BT_BCM=m`, `CFG80211`/`MAC80211=m`, Exynos-UART `google,gs101-uart`, APM-USI1-UART-Takte.
- Fehlt: gs101-PCIe-Glue + PHY-Init (Android-CAL: ~180 PHY-Schreibzugriffe als Tabelle, ELBI-Resets, LTSSM), DT-Knoten pcie_1 + WLAN-GPIOs, `serial_16`-Knoten + USI, `WLAN_VENDOR_BROADCOM`, 4389 in brcmfmac/btbcm.
- Wichtig ohne `clk_ignore_unused`/`regulator_ignore_unused` (seit r12): Takte und Regler muss der Treiber selbst halten (MR !9368 verließ sich auf den Bootloader).

## Firmware (Stock `CP3A.261005.002.A1`, `vendor.img` ext4)
- WLAN: `/vendor/firmware/fw_bcmdhd.bin` (1,7 MB, `4389c1-roml/config_pcie_release2 Version=20.101.91`, 2026-04-01), NVRAM `bcmdhd.cal` (+ `_ROW`, `_JPN`, `_MMW`, `_EVT1.0`, `_PROTO1.x`), CLM `bcmdhd_clm.blob` (+ Länder).
- BT: `/vendor/firmware/brcm/BCM.hcd` (+ `BTFW_B.hcd`, `BTFW_D.hcd`), `bt_vendor.conf`: `UartPort = /dev/ttySAC16`.
- Entpackt nach `stock/fw-wlan-bt/` (gitignored).

## Vorschlag Phasenschnitt
1. **C.1 PCIe-Link:** eigener schlanker gs101-PCIe-Treiber (DWC-Glue, PHY-Init als Daten mit KUnit wie `gs101_seq`, Takte/Regler/Isolation selbst gehalten) + DT; Ziel `lspci` zeigt `14e4:4441`, Link stabil, Aus/An über `WL_REG_ON`/PERST. Referenz: Android-Treiber + MR !9368. Vorab-Test: S2MPU HSI2 lesen (MR lief ohne S2MPU-Behandlung → vermutlich durchlässig).
2. **C.2 WLAN-Treiber:** zuerst `bcmdhd4389` extern (bewährt mit genau dieser Firmware) → WLAN im Alltag; brcmfmac + 4389 wäre ein eigenes, größeres Projekt (Firmware-API 20.x, versionierte Scan-/Join-Strukturen wie bei 4388).
3. **C.3 Bluetooth:** unabhängig von PCIe – `serial_16` (APM USI1) + `hci_bcm` mit drei GPIOs + `BCM.hcd`; klein, könnte auch zuerst kommen.

## Risiken
S2MPU HSI2 (DMA-Sperre), Hänger beim Zugriff auf ungetaktete PCIe-Blöcke (Lehre aus 5a/5d: nur bei gehaltenen Takten/Domäne lesen), Link-Training (Android/MR mit bis zu 10 Wiederholungen), bcmdhd-Eigenheiten (Android-Kbuild-Flags, nur WPA2 im MR), Strom (L1SS, WLAN-Energiesparen) und Suspend (Host-Wake) erst später.
