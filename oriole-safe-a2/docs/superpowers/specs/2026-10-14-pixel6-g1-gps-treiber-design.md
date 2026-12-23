# Pixel 6 – Phase G.1: GPS-Kerneltreiber (Design)

**Umsetzung: erledigt (2026-10-14), Kernel r58 geflasht – Treiber, DT mit GPIO-CS, lhd lädt den Patch (ESW:READY).**
Stand 2026-10-14 · Roadmap G (GPS) · nach Spike G.0 (`docs/gps/2026-10-14-gps-spike.md`): Userspace (`lhd`/`gpsd`) läuft in der bionic-Chroot, es fehlt der Treiber.

## 1. Ziel
Googles `bcm47765`-Treiber (Zweig `android-gs-raviole-6.1-android16` @`f0c16ad`, `quellen/gps-bcm47765`) im Kernel 7.3, Gerätebaum für BCM4775x an SPI5, damit `lhd` den `SensorHub.patch` laden kann. **Abnahme G.1:** `/dev/ttyBCM`, `/dev/bbd_control` u. a., sysfs `nstandby` vorhanden; `lhd` lädt den Patch ohne Fehler (Chip antwortet über SSP).
**Nicht Teil:** Ortung/NMEA, Session-Start, systemd-Units, Paketierung der Android-Laufzeit (G.2/G.3).

## 2. Befunde
- Hardware wie Spike: SPI5 (`spi@10940000`, im Mainline-DT als `spi_5`, `google,gs101-spi`, deaktiviert), 26 MHz, CPOL/CPHA; GPIOs host-req gpa6-4 (EINT), mcu-req gpp1-1 (Ausgang), mcu-resp gpp0-0 (Eingang, Pull-down), nstandby gpp0-2 (Ausgang, aktiv-low); PPS gpp17-1; keine Pinkonflikte im Mainline-DT.
- **Regler** `vdd_gnss` (LDO9S, 1,2 V), `vdd_gnss_rf` (LDO10S, 1,8 V), `vdd_gnss_aux` (LDO11S, 1,8 V): bei Android `regulator-always-on`, im Mainline-DT ohne → zur Zeit **aus** (`disabled`, 0 Nutzer). Der Treiber kennt keine Regler.
- Android-SPI-Knoten: Pinctrl `spi5_bus` + `spi5_cs_func`, `controller-data { samsung,spi-feedback-delay = <1>; samsung,spi-chip-select-mode = <0>; }`, DMA. Mainline-s3c64xx kennt `samsung,spi-feedback-delay` im `controller-data`; CS hardwareseitig (Pinctrl `spi5_cs_func` vorhanden).
- Treiber: ~3 500 Zeilen (`bcm_gps_spi.c`, `bbd.c`, `bcm_gps_regs.c`, `bbd_pps_gpio.c`); Legacy-GPIO-API (`of_get_named_gpio` existiert in 7.3 noch), `del_timer_sync` (in 7.3 `timer_delete_sync`); Misc-Gerät `ttyBCM`, Zeichengeräte `bbd_*`, sysfs `nstandby`.

## 3. Design
- **Treiber in-tree** unter `drivers/misc/bcm47765/` (Kconfig `BCM_GPS_SPI_DRIVER`, `BCM_GPS_PPS_DRIVER`, beide `=m`), minimal angepasst an 7.3; neuer pmaports-Patch `0013-gps-bcm47765.patch` (Export-Skript-Zeile).
- **DT** (`gs101-pixel-common.dtsi`): LDO9S/10S/11S `regulator-always-on` (wie Android); `&usi5 { samsung,mode = <USI_MODE_SPI>; status = "okay"; }`; `&spi_5 { pinctrl-0 = <&spi5_bus &spi5_cs_func>; status = "okay"; gps@0 { compatible = "ssp-spi,bcm4775"; reg = <0>; spi-max-frequency = <26000000>; spi-cpol; spi-cpha; host-req-/mcu-req-/mcu-resp-/nstandby-gpios; pinctrl; controller-data { samsung,spi-feedback-delay = <1>; }; }; }`; Pinctrl-Gruppen für die vier GPIOs; `bbd_pps { compatible = "bbd-pps-gpio"; gpios = <&gpp17 1 GPIO_ACTIVE_HIGH>; }`.
- **Config:** Differenz per olddefconfig ermitteln (wie SELinux in r55).
- Kein DMA im ersten Schritt (PIO; Android-USI-Knoten hat DMA auskommentiert).

## 4. Abnahme / Tests
1. Boot ohne Oops, Treiber bindet an `spi5.0`, Geräte `/dev/ttyBCM`, `/dev/bbd_control`, `/dev/bbd_sensor`, `/dev/bbd_patch`; `nstandby` unter `/sys/devices/platform/10940000.spi/spi_master/spi5/spi5.0/` (Pfad aus `lhd.conf`/`gps.xml`; ggf. Symlink-Lösung in G.2).
2. Regler an (`state=enabled`), Strom mit Chip in Standby notieren.
3. `lhd` in der Chroot (Dummy-Richtlinie geladen): Patch-Download über `/dev/bbd_patch`/`ttyBCM` ohne Fehler; Kernel-Log des Treibers sauber.
4. Rückschritte: Display, WLAN (PCIe), BT unverändert.

## 5. Risiken
- SPI-CS/Modus passt nicht → keine Antwort (Fallback: `cs-gpios`, Feedback-Delay, langsamere Frequenz).
- `host-req` als EINT auf gpa6 (gleiche Bank wie BT-Host-Wake gpa6-6) – getrennte Pins, sollte gehen.
- Pfad des sysfs `nstandby` hängt vom Gerätenamen ab (`10940000.spi`) – Mainline-Name identisch prüfen.
- Treiber nutzt Wakelocks/Suspend-Notifier – Suspend ist gesperrt, unkritisch.
