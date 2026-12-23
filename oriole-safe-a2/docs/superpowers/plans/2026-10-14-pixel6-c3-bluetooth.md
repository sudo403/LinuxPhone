# C.3 Bluetooth – Implementierungsplan

**Goal:** Bluetooth (BCM4389 C1 über APM-USI1-UART) mit Mainline-Treibern: Scan, Koppeln, HID, A2DP, BLE; Ein/Aus über Phosh.

**Architecture:** Nur Gerätebaum: USI16/`serial_16` (gs101.dtsi) + BT-Pins, Alias und `bluetooth`-Knoten mit Fallback-Compatible `brcm,bcm4345c5` (gs101-pixel-common.dtsi). `hci_uart_bcm`/`btbcm` laden `BCM.hcd` (Firmwarepaket). Erprobung zuerst mit geflashtem r49-Kernel + neuer DTB im RAM.

**Spec:** `docs/superpowers/specs/2026-10-14-pixel6-c3-bluetooth-design.md` · **Ledger:** `docs/bt/2026-10-14-c3-ledger.md`

## Global Constraints
- NICHTS upstream; im pmaports-Klon nie `git push`.
- Bauen auf dem Baurechner (`ssh -i ~/.ssh/baurechner user@192.0.2.1`, Repo `~/Projekte/Pixel6`), pmbootstrap-Bauten in tmux `pixel6-build` Bereich 0.0 (`--lax --force`); Handy am Laptop (`ssh -i ~/.ssh/pixel6 user@172.16.42.1`).
- Schreibende fastboot-Befehle nur nach ausdrücklicher Freigabe; RAM-Boot ist frei. Jeder Geräteversuch ins `logbuch.md`. Handy-PIN nie in Dateien.
- **Nie** `/dev/mem` auf 0x175B0000 (UART ungetaktet) oder Komplett-Dumps der `sysreg_apm`-Regmap.
- Kernel-Arbeitsbaum Baurechner: Zweig `c3-bt` ab `c2-bcmdhd`; pmaports `local/x1-akku`. Kernel-pkgrel 50, Gerät 11, Firmware `firmware-google-oriole-bt` neu.
- DTB-Tausch nur per `unpack_bootimg --format mkbootimg` + `mkbootimg` (Neu-Packen nachweislich bitgleich); nie den Kernel tauschen.

## Review Focus
1. DT: Takte/sysreg-Offset 0x4e4/IRQ 69 exakt wie Spec 2.1; Pins nicht doppelt beansprucht (gpp14-2 = WLAN, gpp14-3 = BT).
2. Aus/An über rfkill: BT_REG_ON wirklich aus, keine hängenden Runtime-PM-Zustände.
3. Koexistenz mit WLAN (gemeinsamer Chip): kein Einfluss auf C.2.

---

### Task 0: Vorbereitung
- [ ] Zweig `c3-bt` ab `c2-bcmdhd` im Kernelbaum des Baurechners; Ledger anlegen (erste Zeile `# SDD ledger — plan: docs/superpowers/plans/2026-10-14-pixel6-c3-bluetooth.md`).

### Task 1: Gerätebaum
**Files:** `arch/arm64/boot/dts/exynos/google/gs101.dtsi`, `…/gs101-pixel-common.dtsi`
- [ ] **gs101.dtsi:** nach `sysreg_apm`/vor dem nächsthöheren Knoten (Adressreihenfolge) `usi16: usi@175b00c0` mit Kind `serial_16: serial@175b0000` gemäß Spec 3.1 (`status = "disabled"`).
- [ ] **gs101-pixel-common.dtsi:** Alias `serial16 = &serial_16`; `&pinctrl_peric0`: `bt_reg_on` (gpp16-2, Ausgang, kein Pull, 2,5 mA, PDN_PREV), `bt_dev_wake` (gpp14-3, Ausgang, PDN_PREV, Pull-down im PDN); `&pinctrl_far_alive`: `bt_host_wake` (gpa6-6, EINT, Pull-down, 2,5 mA); `&usi16 { samsung,clkreq-on; status = "okay"; }`; `&serial_16 { status = "okay"; bluetooth { compatible = "brcm,bcm4389-bt", "brcm,bcm4345c5"; shutdown-gpios = <&gpp16 2 GPIO_ACTIVE_HIGH>; device-wakeup-gpios = <&gpp14 3 GPIO_ACTIVE_HIGH>; host-wakeup-gpios = <&gpa6 6 GPIO_ACTIVE_HIGH>; pinctrl-names = "default"; pinctrl-0 = <&bt_reg_on &bt_dev_wake &bt_host_wake>; max-speed = <1536000>; }; }`.
- [ ] Bauen: `make ARCH=arm64 LLVM=1 O=../linux-out W=1 exynos/google/gs101-oriole.dtb` → 0 Warnungen neu (Vergleich mit `c2-bcmdhd`); `dtc -I dtb -O dts` prüfen: Knoten, Takte, IRQ, `samsung,sysreg = <… 0x4e4>`.
- [ ] Kernel-Commit „arm64: dts: gs101: Bluetooth über APM-USI1-UART (C.3)“.

### Task 2: Firmwarepaket und BlueZ-Audio
- [ ] `pmaports/device/testing/firmware-google-oriole-bt/` nach Vorlage `firmware-google-oriole-wlan`: Quelle `BCM.hcd` (aus `stock/fw-wlan-bt/`), Installation nach `/usr/lib/firmware/brcm/BCM.google,gs101-oriole.hcd`; `pkgver=0395` (Baseline), `pkgrel=0`; `pmbootstrap checksum` + `build --lax`; pmaports-Commit.
- [ ] Gerät: Firmwarepaket per apk; `pipewire-spa-bluez` per apk aus dem Netz (WLAN). Logbuch.

### Task 3: Erprobung r49 + neue DTB (RAM)
- [ ] DTB auf den Laptop holen; `vendor_boot` r49 entpacken, `dtb` ersetzen, neu packen (`vendor_boot-c3.img`); Logbuch „Vorhaben“.
- [ ] Neustart in den Bootloader, `fastboot stage vendor_boot-c3.img` + `fastboot boot` r49-`boot.img`.
- [ ] Prüfen: `dmesg | grep -iE "175b0000|ttySAC16|hci|bcm|bluetooth"`, `ls /sys/class/bluetooth`, `bluetoothctl show`, `clk_summary` (USI1-Gates an). Expected: Firmware geladen, `hci0` Powered.
- [ ] **Wenn kein Empfang / Zeitüberschreitung beim ersten HCI-Befehl:** Reihenfolge der Rulings: (a) RSTNSYNC-Gate (Spec 5), (b) `brcm,requires-autobaud-mode`, (c) `max-speed` Rückfallkette (Spec 3.3) – je neue DTB, nur RAM.
- [ ] Logs nach `docs/bt/2026-10-14-c3-geraet/`, Ledger, Commit.

### Task 4: Funktion mit den Testgeräten (Nutzer)
- [ ] Scan (`bluetoothctl scan on`), Tastatur/Maus koppeln + tippen/bewegen; Kopfhörer koppeln, A2DP-Wiedergabe 5 min (PipeWire-Sink, `pw-play`/Firefox); anderes Handy/Laptop koppeln; BLE-Gerät sichtbar/verbinden. Ergebnisse je Gerät ins Logbuch.

### Task 5: Robustheit und Strom
- [ ] Phosh-Schalter/`rfkill block bluetooth` 10× aus/an, jedes Mal wieder verbunden; BT_REG_ON-Zustand per `/sys/kernel/debug/gpio` (gpp16-2) bei aus.
- [ ] Koexistenz: Audio + WLAN-Download (100 MB) gleichzeitig.
- [ ] Strom: BT an (Kopfhörer verbunden, Leerlauf) vs. aus, Display aus, je 10 min (`~/stromlog5d.sh`).

### Task 6: Pakete, Flashen, Doku
- [ ] Export (`scripts/export-gs101-display.sh` → 0008), Kernel pkgrel 50, Gerät pkgrel 11 (`depends` + `firmware-google-oriole-bt`, `pipewire-spa-bluez`), bauen, Patches exportieren, installieren, RAM-Boot r50 (Kurzprüfung BT+WLAN).
- [ ] Flashen r50 nach Freigabe; Neustart, BT + WLAN automatisch.
- [ ] Doku: CLAUDE.md (Status/Fakten BT, Notschalter), Roadmap (C.3), Spec-Status, Ledger-Abschluss, Push.
