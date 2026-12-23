# Pixel 6 (google-oriole) – Phase C.3: Bluetooth (Design)

Stand 2026-10-14 · Roadmap C (WLAN/BT) · unabhängig von PCIe (C.1/C.2), Chip BCM4389 C1 (Kombichip mit dem WLAN aus C.2).
**Umsetzung (2026-10-14):** Kernel r52 geflasht, Gerät r11 – Bluetooth nutzbar. Abweichungen von dieser Spec: Die Annahme „APM-Takt = Oszillator“ (2.2/3.3) war falsch – clk-gs101 las die APM-Mux-Felder falsch, die Hardware läuft schon auf 393,216 MHz (Korrektur in Patch 0010); „keine Treiberänderung“ (3.2) hielt nicht – der BCM4389C1-ROM nutzt Fast Download (Patch 0012). Details im Ledger.
Entscheidungen des Nutzers (2026-10-14): **zuerst 1,5 Mbaud** (UART-Takt aus dem Oszillator, kein Eingriff in den APM-Takt; 4 Mbaud später als eigener Schritt), Testgeräte: Kopfhörer/Lautsprecher, Tastatur/Maus, anderes Handy/Laptop, BLE-Band/Uhr.

## 1. Ziel und Rahmen

**Ziel:** Bluetooth im Alltag über BlueZ/Phosh: Scan, Koppeln, Tastatur/Maus (HID), Audio (A2DP über PipeWire), BLE-Geräte; Ein/Aus über die Phosh-Schnellschalter.

**Umfang:** Mainline-Treiber `samsung_tty` + `exynos-usi` + `hci_uart_bcm`/`btbcm` (serdev), nur Gerätebaum und eine Compatible-Zeile neu. Firmware `BCM.hcd` aus dem Stock-Image in ein lokales Paket.

**Nicht Teil:** > 1,5 Mbaud (APM-Funktionstakt), BT-Audio-Offload/SCO über PCM (Telefonie gibt es nicht), LE Audio, Suspend/Wecken per BT (Host-Wake nur für Runtime-PM).

## 2. Befunde (2026-10-14, nur lesend bzw. Quellen)

### 2.1 Hardware (Android-DT `gs101-common-bluetooth.dtsi`, `gs101-usi.dtsi`)
- UART `serial_16` = **APM_USI1_UART** im ALIVE-Block, Register 0x175B0000 (USI-Teil +0xC0: `USI_CON` 0xC4, `USI_OPTION` 0xC8), IRQ `IRQ_APM_USI1_UART_ALIVE` = **GIC SPI 69**, FIFO 256, Pins `uart16_bus` gpa3-0..3 (TX/RX/RTS/CTS, Funktion 2).
- USI-Modus: Android schreibt `SW_CONF` (Maske 0x7, UART = BIT(0)) in `sysreg_apm` bei 0x174204E0 + 4 = **0x174204E4** (Mainline-Syscon `sysreg_apm` @0x17420000 → Offset **0x4e4**).
- Takte (Android): `MUX_APM_FUNC` + `DOUT_CLK_APM_USI1_UART`. Mainline-CMU_APM hat `CLK_DOUT_APM_USI1_UART`, `CLK_GOUT_APM_APM_USI1_UART_{PCLK,IPCLK}` und das RSTNSYNC-Gate `CLK_GOUT_APM_CLK_APM_USI1_UART_CLK`.
- GPIOs (Treiber `goog,nitrous`): `shutdown` (BT_REG_ON) **gpp16-2** Ausgang, `device-wakeup` **gpp14-3** Ausgang, `host-wakeup` **gpa6-6** EINT (Pull-down), alle aktiv-high.
- Android-HAL `bcmbtlinux`: `/dev/ttySAC16`, schaltet **vor dem Firmware-Download auf 4 Mbaud** (kennt 3M/4M/9,6M); Firmware `/vendor/firmware/brcm/BCM.hcd`.
- Firmware: `BCM.hcd` (474 858 B, „BCM4389C1 ES1PX_GG_06 … Baseline 0395“), `BTFW_B.hcd` (Baseline 0391), `BTFW_D.hcd` (Entwickler-Build) – alle für BCM4389C1. Gewählt: **`BCM.hcd`**.

### 2.2 Gerät (r49, nur lesend)
- `dout_apm_usi1_uart` = 12,288 MHz (`mout_apm_func` = Oszillator 24,576 MHz ÷ 2), alle drei USI1-Gates **aus** (unbenutzt abgeschaltet). `mout_apm_funcsrc` (393,216 MHz) ist nicht gewählt.
- An `gout_apm_func` hängt der **ganze APM-Block** (Mailbox AP↔APM, speedy/PMIC, APBIF GPIO/PMU/RTC, UASC, XIU …) → Umschalten auf 393 MHz verstellt alles → ausgeschlossen (Nutzerentscheidung).
- Pins gpp16-2/gpp14-3/gpa6-6/gpa3-x unbeansprucht. BlueZ, WirePlumber, PipeWire, gnome-bluetooth installiert; `bluetooth.service` aktiviert (inaktiv mangels Adapter); **`pipewire-spa-bluez` fehlt**.
- **Warnung:** Komplett-Dump der `sysreg_apm`-Regmap (debugfs) → External Abort bei Offset 0x14 (Oops, `docs/bt/2026-10-14-oops-sysreg-apm-regmap.log`). Nur 0x4e4 wird angefasst – genau das Register, das Android schreibt.

### 2.3 Mainline 7.3
- Config vorhanden: `BT=m`, `BT_HCIUART=m`, `BT_HCIUART_SERDEV`, `BT_HCIUART_BCM`, `BT_BCM=m`, `SERIAL_DEV_BUS`, `SERIAL_SAMSUNG`, `EXYNOS_USI`.
- `samsung_tty`: `UART_NR` = 18 auf ARM64 → Alias `serial16` → `/dev/ttySAC16` (wie Android). Kein DT-Knoten für APM USI1 (nur PERIC0/1-USIs).
- `exynos-usi` (`google,gs101-usi`, v2): `SW_CONF` per `samsung,sysreg = <&syscon offset>`, `USI_CON`-Reset bei reg+4, optional `samsung,clkreq-on` (Android setzt CLKREQ_ON=1/CLKSTOP_ON=0 für UART).
- `hci_bcm`: kein 4389-Compatible; Eigenschaften `shutdown-gpios`, `device-wakeup-gpios`, `host-wakeup-gpios`, `max-speed`, optional `brcm,requires-autobaud-mode`, Takte `txco`/`extclk`/`lpo`, Regler `vbat`/`vddio` (optional). `btbcm` sucht `brcm/BCM<…>.<board>.hcd` → mit Board-Namen aus der Wurzel-Compatible `google,gs101-oriole`: **`brcm/BCM.google,gs101-oriole.hcd`** (kollisionsfrei, Rückfall `brcm/BCM.hcd`). Firmware per `request_firmware` zur Laufzeit → das Firmwarepaket genügt, kein Neubau des Kernels nötig.

## 3. Design

### 3.1 Gerätebaum (in `0008-dts-gs101-display.patch`, Export wie bisher)
- **gs101.dtsi:** neuer Knoten `usi16: usi@175b00c0` (`google,gs101-usi`, `samsung,exynos850-usi`), `reg = <0x175b00c0 0x20>`, Takte `pclk`/`ipclk` = `CLK_GOUT_APM_APM_USI1_UART_PCLK`/`_IPCLK`, `samsung,sysreg = <&sysreg_apm 0x4e4>`, `samsung,mode = <USI_MODE_UART>`, `samsung,clkreq-on`, `status = "disabled"`; Kind `serial_16: serial@175b0000` (`google,gs101-uart`, `reg = <0x175b0000 0xc0>`, Takte `uart`/`clk_uart_baud0` wie oben, `interrupts = <GIC_SPI 69 IRQ_TYPE_LEVEL_HIGH 0>`, `pinctrl-0 = <&uart16_bus>`, `samsung,uart-fifosize = <256>`, `assigned-clocks = <&cmu_apm CLK_DOUT_APM_USI1_UART>`, `assigned-clock-rates = <24576000>`).
- **gs101-oriole.dts:** Alias `serial16 = &serial_16`; Pinctrl-Gruppen `bt_reg_on` (gpp16-2 Ausgang), `bt_dev_wake` (gpp14-3 Ausgang), `bt_host_wake` (gpa6-6 EINT, Pull-down); `&usi16`/`&serial_16` `okay`; Kind `bluetooth { compatible = "brcm,bcm4389-bt"; shutdown-/device-wakeup-/host-wakeup-gpios; pinctrl; max-speed = <1500000>; }` (Wert wird in den Tests festgelegt, siehe 3.3).

### 3.2 Treiber: keine Änderung (Fallback-Compatible)
- `bluetooth`-Knoten mit `compatible = "brcm,bcm4389-bt", "brcm,bcm4345c5"` – `hci_bcm` kennt 4389 nicht und bindet über den zweiten Eintrag (`bcm4345c5`, ohne Gerätedaten = Standard: Start 115200, kein Autobaud). Damit ändert C.3 **nur den Gerätebaum**; kein Treiber-Patch, keine Config.
- Folge für die Tests: Die erste Erprobung läuft mit dem **geflashten r49-Kernel und nur neuer DTB** im `vendor_boot.img` (Neu-Packen mit `mkbootimg` nachgewiesen bitgleich, 2026-10-14). Module/Rootfs bleiben unverändert → schlägt etwas fehl, startet r49 normal.

### 3.3 Baudrate
- Host-UART: Samsung-Teiler `clk/(16·(UBRDIV+1+UFRACVAL/16))` aus 24,576 MHz → 1 536 000 exakt (Teiler 1), 1 500 000 mit 2,4 % Fehler, 921 600 mit ~1,2 %. **Erster Versuch `max-speed = 1536000`** (Host exakt; BCM-Seite meldet Erfolg/Fehler auf den Vendor-Befehl 0xFC18), Rückfall 1 000 000 → 921 600 → 115 200 (dann nur Grundfunktion).
- Firmware-Download läuft in `btbcm` nach dem Umschalten auf `max-speed` (wie Android, nur langsamer).

### 3.4 Pakete
- **Kernel** `linux-postmarketos-gs101` pkgrel **50** (nur DT in Patch 0008), erst nach erfolgreicher DTB-Erprobung.
- **Neu** `firmware-google-oriole-bt` (lokal, privat, wie `firmware-google-oriole-wlan`): `BCM.hcd` → `/lib/firmware/brcm/BCM.google,gs101-oriole.hcd`.
- **Gerät** `device-google-oriole` pkgrel **11**: `depends` + `firmware-google-oriole-bt`, `pipewire-spa-bluez`.

### 3.5 Energie
- `hci_bcm` nutzt Runtime-PM mit `device-wakeup` (Gerät schlafen lassen) und `host-wakeup`-IRQ (Gerät weckt Host). Bei Problemen Rückfall: `host-wakeup-gpios` weglassen (dann ohne Runtime-PM, BT_REG_ON bleibt an, solange hci0 an ist).
- Bluetooth aus (Phosh/rfkill) → `hci0` down → BT_REG_ON aus.

## 4. Abnahmekriterien
1. Start: `175b0000.serial: ttySAC16` gebunden, `hci_uart_bcm` bindet, `hci0` erscheint; Log `BCM: … BCM4389C1` o. ä., Firmware `BCM.google,gs101-oriole.hcd` geladen, Umschalten auf `max-speed` ohne Fehler; keine Oops/Warnungen.
2. `bluetoothctl show`: Powered yes, Adresse ≠ 00:00…; Scan findet die Testgeräte.
3. Tastatur/Maus koppeln und benutzen; Kopfhörer: A2DP-Wiedergabe 5 min ohne Abbrüche (PipeWire-Sink sichtbar); anderes Handy/Laptop koppeln; BLE-Gerät per Scan sichtbar und verbindbar.
4. Bluetooth aus/an über Phosh/rfkill 10×, jedes Mal wieder nutzbar; WLAN bleibt währenddessen verbunden.
5. Koexistenz: Audio läuft während eines WLAN-Downloads weiter (hörbare Aussetzer notieren).
6. Rückschritte: Neustart (landet in pmOS), Ausschalten, Display aus/an, WLAN unverändert.
7. Strom: BT an (verbunden/leerlaufend) vs. aus, Display aus, je 10 min – Werte ins Logbuch.

## 5. Risiken und Rückfallebenen
- **`sysreg_apm` 0x4e4** (Lese-Schreib-Zugriff im USI-Probe): Android nutzt genau dieses Register; trotzdem erst RAM-Boot. Oops → USI-Knoten aus, Neustart.
- **RSTNSYNC-Gate** `gout_apm_clk_apm_usi1_uart_clk` bleibt aus (am Konsolen-UART ist das PERIC0-Pendant auch aus): kommt kein Empfang, Gate zusätzlich halten (Ruling: dritter Takt am UART-Knoten bzw. `CLK_IGNORE_UNUSED`/kritisch im CMU_APM).
- **ROM braucht Autobaud** (wie CYW55572): Ruling `brcm,requires-autobaud-mode`.
- **Baudrate passt nicht** → Rückfallkette 3.3.
- **Host-Wake/Runtime-PM** hängt oder verliert Daten → Rückfall 3.5.
- **UART-Zugriff ohne Takt** hängt das Gerät: nie `/dev/mem` auf 0x175B0000; nur über den Treiber.
- Notschalter: `/etc/modprobe.d/bt-aus.conf` mit `blacklist hci_uart` (+ Neustart); im schlimmsten Fall RAM-Boot r49.

## 6. Umsetzung
Plan `docs/superpowers/plans/2026-10-14-pixel6-c3-bluetooth.md`, Ledger `docs/bt/2026-10-14-c3-ledger.md`. Code im Kernel-Arbeitsbaum des Baurechners (Zweig `c3-bt` ab `c2-bcmdhd`), Bauen dort, Gerät am Laptop.
