# Bluetooth BCM4389: Stromsparen und offene Punkte wie Android (Vorarbeit)

Stand 2026-11-24. Reine Quellen- und Binäranalyse am Rechner, **nichts am Handy gemessen, nichts gebaut**.
Kennzeichnung: **[B]** = belegt (Quelle/Disassemblat mit Fundstelle), **[V]** = vermutet (Schluss, am Gerät zu prüfen).

> Schritt E (Ton beim Freisprechen) ist überholt: [Telefonieren über Bluetooth](../bt/2026-12-17-telefonieren-bluetooth.md).

## 0. Ergebnis in Kürze

1. **Android steuert den Chip-Schlaf strenger als unser `hci_bcm`:** Dev-Wake fällt etwa 0,9–1,7 s nach dem letzten Senden, bei uns erst nach 5 s; die Schlafparameter (0xfc27) weichen in drei Bytes ab (`idle_host`/`idle_dev` 0x18 statt 2, `pulsed_host_wake` 0 statt 1). Polaritäten und Pins stimmen überein.
2. **„BT aus“ ist bei Android ein echtes Abschalten:** rfkill → Dev-Wake low → BT_REG_ON low, UART zu (Takte aus). Bei uns bleibt der Chip eingeschaltet und die UART offen, weil `hci_bcm` weder `hdev->shutdown` noch `HCI_QUIRK_NON_PERSISTENT_SETUP` nutzt. Das ist der größte und am einfachsten zu schließende Unterschied.
3. **System-Schlaf:** In beiden Welten bleibt der Chip an, Weckquelle ist HOST_WAKE (gpa6-6). Android hält zusätzlich RTS während des UART-Suspends (und im SICD) als GPIO auf „high“; das fehlt in `samsung_tty`.
4. **Baudrate:** Android fährt **4 Mbaud** (nur 0xfc18, kein 0xfc45). Angleichung ist klein (eine Grenze in `samsung_tty`, DT, ein Flag), Nutzen gering (Firmware-Download ~0,4 s schneller).
5. **APM-Mux-Eltern:** Nur noch ein Elternteil fehlt wirklich (`pll_alv_div8_apm`), dazu ist `pad_clk_apm` nicht registriert. Kosmetik mit kleinem Risiko.
6. **Konfiguration nach dem Patch-RAM:** Der HAL schickt keine PCM-/I2S-/SCO-Routing-Befehle. Android führt SCO und A2DP-Offload über den AoC (`BT_RX`/`BT_TX`). Ob HFP-Ton über BlueZ (SCO über HCI) geht, hängt von der Routing-Vorgabe in der Firmware ab – **am Gerät auslesen** (ein HCI-Befehl).

## 1. Quellenlage

| Was | Wo | Bemerkung |
|---|---|---|
| Android-DT BT | `quellen/devices-gs101/dts/gs101-common-bluetooth.dtsi` | vollständig |
| Android-DT UART | `quellen/devices-gs101/dts/gs101-usi.dtsi:955–977`, `gs101-pinctrl.dtsi:121–142` | |
| Android-UART-Treiber | `quellen/soc/gs/drivers/tty/serial/exynos_tty.c` | |
| Treiber `nitrous.c` | **nicht in `quellen/`**. Gelesen: öffentliche GPL-Quelle `https://android.googlesource.com/kernel/google-modules/bluetooth/broadcom` Zweig `android-gs-raviole-6.1-android16`, Datei `nitrous.c` (938 Zeilen). | Das Stock-Modul (`vendor_dlkm.img:/lib/modules/nitrous.ko`, `scmversion=g741598c61ccb`, 6.1.162) ist neuer: zusätzlich eine Netlink-Meldung an den HAL. Alle übrigen Zeichenketten des Stock-Moduls finden sich in der gelesenen Quelle wieder [B]; der Stock-Commit selbst ist nicht öffentlich abrufbar. Zeilenangaben unten beziehen sich auf die gelesene Quelle. **Empfehlung:** Quelle nach `quellen/gm-bluetooth/` legen. |
| BT-HAL | `stock/vendor-extrakt/vendor.img:/bin/hw/android.hardware.bluetooth-service.bcmbtlinux` (2,5 MB, stripped, BuildID md5 `eb7f6c17…`) | mit `llvm-objdump` disassembliert; Adressen unten sind virtuelle Adressen dieser Datei |
| HAL-Konfiguration | `vendor.img:/etc/bluetooth/bt_vendor.conf`, `bt_vendor_overlay.conf` | |
| Firmware | `stock/fw-wlan-bt/BCM.hcd` | 3038× Write RAM (0xfc4c) + 1× Launch RAM (0xfc4e), sonst nichts [B] |
| Audio-Konfiguration | `vendor.img:/etc/mixer_paths.xml`, `audio_platform_configuration.xml`, `audio_policy_configuration.xml`, `build.prop` | |
| Stock-DTB | `vendor_boot.img`/`dtbo.img` aus dem Factory-Image | nur Zeichenketten geprüft: `goog,nitrous`, `timesync-gpios` (Overlay), `samsung,rts-gpio-control`; **kein** `goog,wakelock-ctrl`, `wake-polarity`, `off-mode-latch`, `rts-alive-control` [B] |
| Unser Kernel | `linux-k4/drivers/bluetooth/hci_bcm.c`, `hci_serdev.c`, `btbcm.c`, `drivers/tty/serial/samsung_tty.c`, `arch/arm64/boot/dts/exynos/google/gs101{,-pixel-common}.dtsi`, `drivers/clk/samsung/clk-gs101.c` | Zweig `haupt-r193` |

`bt_vendor.conf` (vollständig, [B]): `UserialTypePriority = 1` (SerialUartPort), `UartPort = /dev/ttySAC16`, `AocPowerPinCtrlCheckEnable = false`, `FastDownloadDisable = false`, `AccelBtDisable = false`, `BigHammerBtRegOnDelay = 100`, `BtOffloadCap = NONE`, `BtOffloadTrunkGroup = Disabled`. Overlay: `BtA2dpOffloadCap = sbc-aac-aptx-aptxhd-ldac-opus`, `BqrEventMaskValueUpdate = 262238`, `BtOpusEnabled = true`. **Es gibt keine LPM-, Baud- oder PCM-Parameter in der Konfiguration** – diese Werte stehen fest im HAL.

## 2. Low-Power-Mode

### 2.1 Android [B]

**Aufteilung:** Der Kernel-Treiber `nitrous` besitzt die drei GPIOs und bietet rfkill sowie `/proc/bluetooth/sleep/{lpm,btwrite,btwake,wakelock_ctrl}`. Der HAL öffnet `/dev/ttySAC16` selbst (kein `hci_uart` im Datenpfad) und entscheidet, wann gesendet wird.

- **Pins/Polarität:** BT_REG_ON gpp16-2, Dev-Wake gpp14-3, Host-Wake gpa6-6, alle `GPIO_ACTIVE_HIGH` (`gs101-common-bluetooth.dtsi:52–54`). `wake-polarity` fehlt im DT → Vorgabe 1 = aktiv-high (`nitrous.c:710–713`). Host-Wake mit Pull-down, Dev-Wake im Schlaf `PDN_PREV` + Pull-down, REG_ON `PDN_PREV` ohne Pull (`:13–41`).
- **Schlafparameter 0xfc27** (HAL, Funktion um `0x1109d4`, Meldungskennung `lpm_setup`): zwei 12-Byte-Sätze bei `0x2a564` und `0x2a570`, Auswahl über die UART-Art (globale Variable `0x25a138`; Wert 2 = `SerialAocUartPort` → erster Satz). Pixel 6 hat Art 1 → **zweiter Satz:**
  `01 18 18 01 01 01 01 00 00 00 00 00`
  = `sleep_mode` 1 (UART), `idle_host` 0x18, `idle_dev` 0x18, `bt_wake_active` 1, `host_wake_active` 1, `allow_host_sleep` 1, `combine_modes` 1, `tristate_control` 0, USB-Felder 0, `pulsed_host_wake` 0.
  (Der AoC-UART-Satz wäre `01 01 01 01 01 01 01 00 00 00 00 00`.)
  [V] Einheit der Schwellen: bei neueren Broadcom-Chips 12,5 ms je Zähler → 0x18 = 300 ms. Der Mainline-Kommentar „in 300 ms“ (`hci_bcm.c:380–381`) gilt für alte Chips.
- **Senden (HAL → Kernel):** vor jedem Senden `LpmWakeUp` = „1“ nach `/proc/bluetooth/sleep/btwrite` → `nitrous_prepare_uart_tx_locked(true)` → `pm_runtime_get_sync` → `nitrous_resume_device`: Dev-Wake high, idle-ip `bluetooth-tx` beschäftigt (`nitrous.c:105–135, 340–359, 840–854`).
- **Zeitgrenze im HAL:** `lpm_wake_timer`, periodisch **800 ms** (`timer_settime` bei `0x1115ec`, Wert `0x2faf0800` ns für `it_value` und `it_interval`); Rückruf `LpmWakeUpTimeout` (`0x110d10`) prüft ein Aktivitätsmerkmal und schreibt ohne neue Sendeaktivität „0“ nach `btwrite` (`LpmSuspend`). [V] Wegen des periodischen Timers fällt die Freigabe 0,8–1,6 s nach dem letzten Senden.
- **Zeitgrenze im Kernel:** Autosuspend **100 ms** nach der Freigabe (`NITROUS_TX_AUTOSUSPEND_DELAY`, `nitrous.c:28, 217`) → `nitrous_suspend_device`: Dev-Wake low, `bluetooth-tx` ruhend (`:824–838`).
- **Empfang:** Host-Wake-IRQ auf **beide Flanken** (`:206–207`). High → `pm_stay_awake` + idle-ip `bluetooth-rx` beschäftigt; low → idle-ip ruhend + `pm_wakeup_dev_event(…, wakelock_ctrl)` mit Vorgabe **1000 ms** (`NITROUS_RX_AUTOSUSPEND_DELAY`, `:29, 144–174, 753–760`). Der Empfang weckt Dev-Wake **nicht**; die UART bleibt durchgehend empfangsbereit. Der HAL kann die 1000 ms über `wakelock_ctrl` ändern (`KernelRxWakelockTimeInMilliseconds`; in der Pixel-6-Konfiguration nicht gesetzt).
- **UART im Leerlauf:** `exynos_serial_pm` schaltet die Takte nur mit Öffnen/Schließen der Schnittstelle (`exynos_tty.c:1726–1759`); eine Laufzeit-Abschaltung im Leerlauf gibt es nicht. Solange BT an ist, hält der HAL die Schnittstelle offen → UART-Takte an. Stattdessen sorgt das idle-ip-Paar `bluetooth-tx`/`bluetooth-rx` dafür, dass SICD nur bei ruhendem BT betreten wird, und der SICD-Notifier hält dann RTS per GPIO hoch (`exynos_tty.c:2560–2610`, DT `samsung,rts-gpio-control`, `gs101-usi.dtsi:962–969`).
- **Einschalten von LPM:** HAL schreibt nach dem Firmware-Start („Setting up LPM for FirmwareReady state“) „1“ nach `/proc/bluetooth/sleep/lpm` → `nitrous_lpm_runtime_enable`: IRQ anfordern, `device_init_wakeup`, Runtime-PM an (`nitrous.c:187–231`); danach 0xfc27.
- **Regler:** `nitrous.c` kennt keine Regler und keine Takte – nur die drei GPIOs (plus Timesync/DBO, beim Pixel 6 nur Timesync im Overlay).

### 2.2 Unser Kernel [B]

- Schlafparameter `default_sleep_params` (`hci_bcm.c:378–392`): `01 02 02 01 xx 01 01 00 00 00 00 01`, `host_wake_active` = `!irq_active_low` (`:400`). Unser DT hat keine `interrupts`-Eigenschaft → IRQ aus `host-wakeup-gpios`, `irq_active_low` = false → `host_wake_active` = 1, IRQ nur steigende Flanke (`:353–356, 1325–1327, 1233–1241`).
- Gesendet wird 0xfc27 einmal am Ende von `bcm_setup` (`:742–743`), nur wenn der IRQ angefordert werden konnte.
- Autosuspend `BCM_AUTOSUSPEND_DELAY` = **5000 ms** (`:48, 366–368`); verlängert bei jedem Senden (`bcm_dequeue`, `:837–844`), jedem vollständig empfangenen Paket (`bcm_recv`, `:802–808`) und jedem Host-Wake-IRQ (`:325–335`).
- Runtime-Suspend `bcm_suspend_device` (`:852–880`): RTS wegnehmen (`hci_uart_set_flow_control(true)`), Dev-Wake low, 15 ms warten. Resume umgekehrt (`:882–906`).
- System-Schlaf `bcm_suspend`/`bcm_resume` (`:911–980`): falls noch aktiv, wie Runtime-Suspend; `enable_irq_wake(host_wake)`.
- UART: `hci_serdev` hält die Schnittstelle offen, solange das Gerät registriert ist (`hci_serdev.c:139–161` schließt nur mit `HCI_QUIRK_NON_PERSISTENT_SETUP`). Takte in `samsung_tty` nur über `s3c24xx_serial_pm` beim Öffnen/Schließen und im System-Suspend (`samsung_tty.c:1293–1320`).

### 2.3 Abweichungen

| # | Punkt | Android | Port | Fundstellen | Wirkung |
|---|---|---|---|---|---|
| L1 | Dev-Wake fällt nach dem letzten Senden | HAL 800 ms (periodisch) + Kernel 100 ms | 5000 ms, auch durch Empfang und Host-Wake verlängert | HAL `0x1115c8–0x1115ec`, `nitrous.c:28`; `hci_bcm.c:48, 802–808` | Chip bleibt nach jedem Paket ~3–4 s länger wach [V: Strom je nach Verkehr, im Leerlauf mit BLE-Scan/Verbindung spürbar] |
| L2 | `idle_host`/`idle_dev` | 0x18 / 0x18 | 2 / 2 | HAL `0x2a570`; `hci_bcm.c:380–381` | Chip-seitige Leerlaufschwelle 12× kürzer als bei Android [V: häufigeres Ein-/Ausschlafen, mögliche Zeichenverluste am Schlafrand] |
| L3 | `pulsed_host_wake` | 0 (Pegel) | 1 (Puls) | HAL `0x2a570` Byte 11; `hci_bcm.c:391` | Host-Wake ist bei uns ein Puls; passt zur reinen Flankenauswertung, weicht aber von Android ab |
| L4 | Host-Wake-Auswertung | beide Flanken, Wachhalten solange high, 1000 ms Nachlauf | nur steigende Flanke, 5 s Autosuspend | `nitrous.c:144–174, 206`; `hci_bcm.c:325–356` | funktional gleichwertig; nach L1/L3 anpassen |
| L5 | RTS im Runtime-Suspend | UART bleibt empfangsbereit, RTS unverändert | RTS wird weggenommen, Chip muss über Host-Wake wecken, 15 ms Wartezeit | `nitrous.c:824–854`; `hci_bcm.c:859–877` | Mainline-Entwurf; etwas mehr Latenz beim ersten Empfang, kein Fehler |
| L6 | Polaritäten Dev-Wake/Host-Wake, Pins, Pull/PDN | aktiv-high | aktiv-high, Pin-Konfiguration identisch | `gs101-common-bluetooth.dtsi:13–41`; `gs101-pixel-common.dtsi:955–960, 1117–1133` | **keine Abweichung** |
| L7 | UART-Takt bei „BT an, Leerlauf“ | an | an | `exynos_tty.c:1726–1759`; `samsung_tty.c:1293–1320` | **keine Abweichung** |
| L8 | SICD-Schutz (idle-ip `bluetooth-tx/rx`, RTS-GPIO) | vorhanden | fehlt | `nitrous.c:165–169, 785–789`; `exynos_tty.c:2560–2610` | heute ohne Folge (SICD nur in der s2idle-Schleife, r257); **Voraussetzung, bevor SICD im Betrieb kommt** (siehe `docs/suspend/2026-11-24-cpd-sicd-leerlauf-plan.md` Zeilen 65, 153) |

## 3. `bluetoothctl power off` lässt BT_REG_ON an

**Android [B]:** „BT aus“ = HAL schreibt den rfkill-Zustand (`/sys/class/rfkill/rfkillN/state`, Typ `bluetooth`) → `nitrous_rfkill_set_power(blocked=true)` (`nitrous.c:580–649`): LPM abschalten (IRQ frei, Runtime-PM aus, `:233–261`), **Dev-Wake low, BT_REG_ON low**, idle-ip beide ruhend, 10–20 ms warten. Der HAL schließt die UART → `UART_PM_STATE_OFF`: Auto-Flusskontrolle aus, RTS inaktiv, Takte aus (`exynos_tty.c:1733–1746`). „BT an“: REG_ON low → 30 ms → REG_ON high → Dev-Wake high → 10–20 ms (`:615–629`), danach Firmware-Download bei jedem Einschalten. Beim Probe ist der Chip aus (`:673–680`). Keine Regler.

**Port [B]:** `power off` → `hci_dev_close_sync` ruft `hdev->shutdown`, falls gesetzt (`net/bluetooth/hci_sync.c:5534–5535`), dann `hdev->close` = `hci_uart_close` (`hci_serdev.c:139–161`). `hci_bcm` setzt kein `shutdown`, und ohne `HCI_QUIRK_NON_PERSISTENT_SETUP` bleibt die Schnittstelle offen. `bcm_close` (mit `bcm_gpio_set_power(false)`, `hci_bcm.c:529–571`) läuft nur beim Abmelden des Treibers. Folge: BT_REG_ON bleibt high, UART-Takte bleiben an; der Chip schläft nur über Dev-Wake.
[V] Zusätzlich: Beim Wiedereinschalten läuft `bcm_setup` nicht erneut (Setup ist einmalig), der Kern schickt aber HCI_Reset. Ob der Chip danach seine Schlafparameter behält, ist ungeprüft – möglicherweise schläft er nach dem ersten Aus/An gar nicht mehr.

**Abbildung mit BlueZ/`hci_bcm` (Vorbild `hci_qca.c:2557–2558`, `qca_power_off`, `hci_serdev.c:121–130, 151–158`):**
- Gerätedaten-Flag für `brcm,bcm4389-bt` (z. B. `power_off_on_close`), in `bcm_serdev_probe` → nach `hci_uart_register_device`: `hci_set_quirk(hdev, HCI_QUIRK_NON_PERSISTENT_SETUP)` und `hdev->shutdown = bcm_hci_shutdown`.
- `bcm_hci_shutdown`: wie der Geräteteil von `bcm_close` – IRQ freigeben, `device_init_wakeup(false)`, Runtime-PM aus, `bcm_gpio_set_power(bdev, false)` (REG_ON und Dev-Wake low), `pm_runtime_set_suspended`. Reihenfolge wie Android: erst Dev-Wake low, dann REG_ON low (in `bcm_gpio_set_power` ist es umgekehrt, `hci_bcm.c:283–287` – für das 4389-Flag tauschen oder begründet lassen).
- Danach schließt `hci_uart_close` wegen des Quirks die serdev-Schnittstelle → `s3c24xx_serial_pm(3)` → UART-Takte aus – genau Androids Zustand.
- Wiedereinschalten: `hci_uart_open` öffnet die Schnittstelle, der Kern ruft Setup erneut. **Stolperstein:** `hci_uart_setup` schickt die Baudraten-Umschaltung (0xfc18) schon **vor** `proto->setup` (`hci_serdev.c:198–211`), der Chip ist dann noch aus. Deshalb für dieses Flag `hu->oper_speed` nicht vorbelegen (wie `no_early_set_baudrate`, `hci_bcm.c:503–504`) und am Anfang von `bcm_setup`: falls `!res_enabled` → RTS-Ablauf wie in `bcm_open` (`:492–509`), `bcm_gpio_set_power(true)`, Init-Baudrate setzen, dann die Umschaltung auf `oper_speed` von Hand (`bcm_set_baudrate` + `host_set_baudrate`) **vor** `btbcm_initialize`, damit der Download weiter schnell läuft. `bcm_request_irq`/`bcm_setup_sleep` laufen am Ende von `bcm_setup` dann bei jedem Einschalten neu – das beantwortet auch die offene Frage zu den Schlafparametern.
- rfkill: Der HCI-Kern legt je Controller selbst einen rfkill an; Phosh/`rfkill block bluetooth` führt über `hci_dev_do_close` in denselben Pfad. Ein eigener rfkill wie bei `nitrous` ist nicht nötig.

## 4. Verhalten im System-Schlaf

**Android [B]:**
- `nitrous_suspend` (`nitrous.c:856–877`): bei gesperrtem rfkill nichts; sonst `pm_runtime_force_suspend` (Dev-Wake low) und `enable_irq_wake(host_wake)`. **Der Chip bleibt an**, gekoppelte Geräte wecken über HOST_WAKE (gpa6-6, ALIVE-EINT). `nitrous_resume` (`:879–900`): `disable_irq_wake`, `pm_runtime_force_resume` (Dev-Wake high).
- Nach dem Wecken hält der ISR das System wach, solange HOST_WAKE high ist, und 1000 ms danach (`:161–171`).
- UART `exynos_serial_suspend` (`exynos_tty.c:2903–2953`): **RTS-Pin per Pinctrl-Zustand „rts“ als GPIO-Ausgang high** (gpa3-2; davor TX über „tx_dat“ auf 1, `gs101-pinctrl.dtsi:127–142`, `change_uart_gpio` `:396–443`), 200–300 µs, Empfangs-FIFO leeren (bis 1 s), `uart_suspend_port`, RX/TX-Modus aus, USI stoppen, Takte aus. `exynos_serial_resume` (`:2982–3024`): USI-Modus neu in SYSREG, `uart_resume_port` (Termios und damit Baudrate/Flusskontrolle werden neu geschrieben), Pins zurück auf „default“. `samsung,rts-alive-control` ist nirgends gesetzt.

**Port [B]:**
- `bcm_suspend` (`hci_bcm.c:911–942`): RTS weg, Dev-Wake low, `enable_irq_wake` – Chip bleibt an, Weckquelle dieselbe. `bcm_resume` (`:945–980`) setzt Dev-Wake high und RTS wieder.
- `s3c24xx_serial_suspend` → `uart_suspend_port` (`samsung_tty.c:2063–2071`, `serial_core.c:2345–2420`): Schnittstelle herunterfahren, `set_mctrl(0)`, Takte aus. Resume: Port zurücksetzen, `uart_resume_port` schreibt Termios (Baudrate, CRTSCTS) neu (`samsung_tty.c:2073–2091`).
- **Es fehlt:** der Pinctrl-Zustand „rts“/„tx_dat“. Während des Schlafs treibt bei uns weiter der (ungetaktete, gestoppte) UART-Block die Leitungen. [V] Ob RTS dabei sicher „nicht senden“ signalisiert, ist ungeprüft; Android verlässt sich ausdrücklich nicht darauf. Mögliches Fehlerbild: verlorenes erstes Paket nach dem Wecken durch BT, HCI-Zeitüberschreitung.
- BlueZ selbst räumt vor dem Schlaf auf (`hci_suspend_sync`: Scans/Advertising aus, nur als Weckquelle erlaubte Geräte bleiben verbunden); Androids Stack lässt Verbindungen bestehen. Das ist Userspace-Verhalten, kein Treiberthema.
- Offener Test „unklarer Weckgrund S5, Kandidat `host_wake`“ (`docs/offene-tests.md:41`): mit `pulsed_host_wake` = 1 und Schwelle 2 ist ein Puls kurz vor dem Einschlafen plausibel [V]; nach Schritt A neu bewerten.

## 5. Baudrate

- **Android: 4 000 000** [B]. Funktion `0x13e340` liefert 4 M, außer bei AoC-UART (Art 2). Umschaltung `UpdateChipBaudRate` (`0x10c010`) mit **0xfc18** (`00 00` + Baud little-endian, `0x10c354–0x10c380`) – einmal vor und einmal nach dem Firmware-Download („Unable to change to 4M baud rate before/after …“); beim Schließen zurück auf 115 200. **Der Opcode 0xfc45 (UART-Takt) kommt im HAL nicht vor** (Konstantensuche über das ganze Disassemblat). Androids UART-Treiber erlaubt bis 4 M (`exynos_tty.c:273`).
- Teiler bei 196,608 MHz: Android rundet auf den näheren 1/16-Teiler (`exynos_tty.c:1906–1928`): 4 M → Teiler 49 → 4 012 408 Bd (+0,31 %). `samsung_tty` schneidet ab (`:1509–1514`): 4 M → ebenfalls 49. (3 M: Android 66 → −0,70 %, wir 65 → +0,82 %.)
- **Port: 3 M**, weil `samsung_tty.c:1486` die Rate auf 3 000 000 begrenzt.
- **Lohnt es?** Funktional nein (A2DP höchstens ~1 Mbit/s). Gewinn: Firmware-Download 475 kB in ~1,2 s statt ~1,6 s – relevant erst, wenn nach Schritt B bei jedem Einschalten geladen wird. Der Regel „wie Android“ wegen trotzdem sinnvoll, aber zuletzt.
- **Nötig:** (1) lokaler Patch `samsung_tty.c:1486` Grenze 4 000 000; (2) DT `max-speed = <4000000>` (`gs101-pixel-common.dtsi:1226`), UART-Takt bleibt 196,608 MHz; (3) `bcm4389_device_data.no_uart_clock_set = true` (`hci_bcm.c:1677–1680`), sonst schickt `bcm_set_baudrate` oberhalb 3 M zusätzlich 0xfc45 (`:188–207`), was Android nicht tut.

## 6. „APM-Mux-Eltern“ (Ledger K6)

Ledger `docs/bt/2026-10-14-c3-ledger.md` (letzter Task-6-Eintrag): „fehlende Mux-Eltern `pad_clk_apm`, `pll_alv_div8_apm` bewusst offen“. Stand heute [B]:
- `mout_apm_func`: Eltern im Port `oscclk, mout_apm_funcsrc, pad_clk_apm, oscclk` (`clk-gs101.c:1656–1657`) = Googles CAL (`quellen/soc/gs/drivers/soc/google/cal-if/gs101/cmucal-node.c:122–127`). Der Name `pad_clk_apm` steht also drin, **ein Takt dieses Namens ist aber nicht registriert** → bei Wahl 2 Waise, Rate 0.
- `mout_apm_funcsrc`: Port hat drei Eltern (`:1658–1659`), CAL vier – Index 3 = `PLL_ALV_DIV8_APM` (`cmucal-node.c:128–133`) fehlt; das Feld ist 2 Bit breit.
- Einordnung: betrifft nur die Anzeige/Ratenrechnung, falls Bootloader oder APM-Firmware den Mux je umstellt (heute Index 0 = 393,216 MHz). Dann hätte die BT-UART Rate 0 und `samsung_tty` fände keinen Teiler. Behebung: `FRATE(…, "pll_alv_div8_apm", NULL, 0, 98304000)` und als vierten Elternteil eintragen; `pad_clk_apm` als festen Takt nur, wenn seine Frequenz belegt ist (in `quellen/` nicht gefunden → sonst weiter Waise lassen und im Kommentar begründen). Klein, kein Strombezug.

## 7. Firmware- und Konfigurationsunterschiede

**Was der HAL nach dem Patch-RAM schickt [B]** (alle im Code vorkommenden Opcode-Konstanten): 0xfc18 (Baud), 0xfc01 (BD_ADDR), 0xfc27 (Schlafparameter), 0xfc2e/0xfc4e (Download Minidriver/Launch RAM), 0xfc32, 0xfc79 (je 1–2×, vermutlich Lese-/Diagnosebefehle [V]) sowie Android-/Pixel-Erweiterungen 0xfd4f, 0xfd53, 0xfd59, 0xfd5b, 0xfd5d (A2DP-Offload), 0xfd5e (BQR), 0xfd62–0xfd64. **Nicht vorhanden:** 0xfc1c (Write_SCO_PCM_Int_Param), 0xfc1e (PCM-Datenformat), 0xfc6d (I2S/PCM-Schnittstelle), 0xfc7e (WBS), 0xfc45. Die `.hcd` enthält nur Write/Launch RAM; Vorgaben für PCM/Sendeleistung stecken im Konfigurationsteil des RAM-Abbilds („CFG:e0eb07b9ce“) und sind nicht als HCI-Befehle lesbar.

| Thema | Android | Port | Bewertung |
|---|---|---|---|
| **SCO-Ton (HFP)** | über den AoC: Mixer `BT_RX Mixer …`/`… TX Mixer BT_TX`, Pfade `voice-callP bt`, `bt-mic` (`mixer_paths.xml:141–198, 538–563, 800–806`), `IN_BTSCO_MIC*` und `audio_bt_aoc.so` (`audio_platform_configuration.xml:235–290`) [B]. Der Chip gibt SCO also über seine PCM-Leitungen an den AoC [V: folgt aus dem Audio-Pfad; die Routing-Vorgabe selbst liegt in der Firmware]. Der HAL kann SCO auch über HCI durchreichen (`sendScoData`/`scoDataReceived`). | BlueZ/PulseAudio erwarten SCO **über HCI**. `hci_bcm` schreibt PCM-Parameter nur mit DT-Eigenschaft `brcm,bt-pcm-int-params` (`hci_bcm.c:718–726, 1323–1324`) – bei uns nicht gesetzt. Die AoC-Backends `BT_RX`/`BT_TX` (16 kHz, mono, S16) sind im portierten `aoc-alsa` vorhanden (`drivers/soc/google/aoc-alsa/aoc_alsa_card.c:257–258, 978–979`), aber unbenutzt. | **Funktionsrisiko:** Steht die Firmware-Vorgabe auf PCM, bleibt HFP über BlueZ stumm. **Zuerst auslesen** (Schritt E). |
| **A2DP-Offload** | `ro.bluetooth.a2dp_offload.supported=true`, Codecs im AoC/Controller (`build.prop`, Overlay) | A2DP in Software über HCI-ACL | funktioniert; kostet bei Musik AP-Wachzeit. Portierung groß (AoC-Pfad + 0xfd5d), nicht jetzt. |
| **Sendeleistung/SAR** | `bluetooth_power_limits*.csv` + `setBluetoothTxPowerCap` (szenarioabhängige Obergrenzen: Kopf, Hotspot, WLAN 5 GHz, Mobilfunk) | keine Begrenzung, Firmware-Vorgabe | keine Funktions- oder Stromwirkung im Leerlauf; regulatorische Lücke, dokumentieren. Befehlsformat nicht ermittelt [V]. |
| **BD_ADDR** | 0xfc01 | aus `/chosen/config/bt_addr` (C.3) | gleichwertig |
| **Fast Download** | `FastDownloadDisable = false` | Patch 0012 | gleich |
| **Timesync-GPIO, BQR, LE-Audio-/CHRE-Offload** | vorhanden | fehlt | nicht nötig |

## 8. Angleichungsplan

Reihenfolge nach Nutzen/Risiko. Jeder Schritt ein Kernel-Commit, RAM-Abnahme mit Rettungsmarke, Notschalter bleibt `/etc/modprobe.d/bt-aus.conf`.

| Schritt | Inhalt | Vorbild | Zielstelle | Risiko | Abnahme |
|---|---|---|---|---|---|
| **A** Schlafparameter und Zeitgrenze wie Android | Für `brcm,bcm4389-bt` eigene Schlafparameter `01 18 18 01 01 01 01 00 00 00 00 00` und eigene Autosuspend-Zeit über die Gerätedaten. Zeit: Android hat zwei Stufen (HAL 800 ms periodisch + Kernel 100 ms); `hci_bcm` hat eine → **1000 ms** als begründete Abbildung (im Ledger als Abweichung vermerken). Host-Wake wegen Pegel-Betrieb auf beide Flanken umstellen ist nicht nötig, solange `bcm_recv` den Timer verlängert. | HAL `0x2a570`, `0x1115c8`; `nitrous.c:28–29` | `hci_bcm.c:48, 54–66, 366–368, 378–414, 1677–1680` | klein. Bei zu kurzer Zeit HCI-Zeitüberschreitungen/Zeichenverlust beim Aufwachen des Chips; Rückweg = alte Werte. | `btmon`: 0xfc27 mit den 12 Bytes, Status 0. `cat /sys/bus/serial/devices/serial0-0/power/runtime_status` wird ~1 s nach dem letzten Verkehr `suspended`; Dev-Wake-Pegel über `/sys/kernel/debug/gpio`. Scan, Koppeln, A2DP 10 min, HID ohne Aussetzer; 20× Aufwecken aus dem Chip-Schlaf durch eingehende Daten (BLE-Benachrichtigung) ohne `tx timeout`. Strom: Display aus, BT an ungekoppelt, 10 min gegen vorher (`tools/odpm/odpm.py`). |
| **B** „BT aus“ schaltet den Chip ab | `hdev->shutdown` + `HCI_QUIRK_NON_PERSISTENT_SETUP` für das 4389-Flag, Einschalten und frühe Baudrate in `bcm_setup` (Abschnitt 3); Reihenfolge Dev-Wake vor REG_ON wie Android. | `nitrous.c:580–649`; `hci_qca.c:2557–2558`; `hci_serdev.c:121–158`; `hci_sync.c:5534` | `hci_bcm.c:252–322, 443–571, 667–746, 1599–1652, 1677–1680` | mittel: doppeltes Anfordern/Freigeben des IRQ, Runtime-PM-Zähler, Ablauf „Setup bei jedem Einschalten“ (Firmware-Download ~2 s je Einschalten, wie Android). Fehlerbild: `hci0` kommt nach Aus/An nicht hoch → `echo serial0-0 > …/hci_uart_bcm/unbind; …/bind`. | `bluetoothctl power off`: BT_REG_ON (gpp16-2) und Dev-Wake low in `/sys/kernel/debug/gpio`; `clk_summary`: `gout_apm_apm_usi1_uart_ipclk/pclk` enable 0. 20× `power off/on` (auch über den Phosh-Schalter und `rfkill`), jedes Mal Firmware geladen, BD_ADDR richtig, Scan findet Geräte, gekoppeltes Gerät verbindet. Aus/An über einen s2idle- und einen deep-Zyklus. Strom „BT aus“ gegen „BT an ungekoppelt“ (offener Test `docs/offene-tests.md:36`). |
| **C** RTS im UART-Suspend wie Android | Pinctrl-Zustände „rts“ (gpa3-2 Ausgang 1, gpa3-1 Funktion 1) und „tx_dat“ (gpa3-1 Wert 1) für `serial_16`; in `s3c24xx_serial_suspend` vor `uart_suspend_port`: „tx_dat“, 10 µs, „rts“, 200–300 µs, Empfangs-FIFO leeren; in `…_resume` nach `uart_resume_port` zurück auf „default“. Eigenschaft `samsung,rts-gpio-control`. Gleicher Code dient später dem SICD-Notifier (Schritt 7 im CPD/SICD-Plan) – dort nicht doppelt bauen. | `exynos_tty.c:396–443, 2724–2750, 2903–3024`; `gs101-pinctrl.dtsi:127–142`; `gs101-usi.dtsi:962–969` | `samsung_tty.c:2063–2091` (+ Probe), `gs101-pinctrl.dtsi:124–128`, `gs101.dtsi:2625–2640` | klein–mittel: Pinctrl-Zustand im falschen Moment → UART stumm nach dem Aufwachen (dann BT-Treiber neu binden). Wert-Eigenschaft `samsung,pin-val` muss der Mainline-Pinctrl-Treiber können – vorher prüfen [V]. | 30 Schlafzyklen (s2idle und deep, über den Einschlafdienst, nie `rtcwake -m freeze`) mit verbundenem BT-Gerät: danach HCI ohne Zeitüberschreitung, `btmon` ohne Hardware-Fehler; Wecken durch das gekoppelte Gerät (Tastendruck HID) 10/10. |
| **D** idle-ip `bluetooth-tx`/`bluetooth-rx` | erst zusammen mit dem idle-ip-Verzeichnis des CPD/SICD-Plans: `tx` beschäftigt, solange der BT-Teil Runtime-aktiv ist; `rx` beschäftigt, solange HOST_WAKE high. Mit `pulsed_host_wake` = 0 (Schritt A) und beiden Flanken. | `nitrous.c:165–169, 622–641, 785–789, 834, 849` | `hci_bcm.c:325–335, 852–906` | keines, solange SICD nur in der s2idle-Schleife läuft; ohne diesen Schritt darf SICD im Betrieb nicht kommen. | im CPD/SICD-Plan |
| **E** SCO-Routing klären (HFP-Ton) | **Nur lesen:** `hcitool cmd 0x3f 0x1d` (Read_SCO_PCM_Int_Param) bzw. `btmgmt`-Äquivalent, Ergebnis ins Ledger. Routing 0 = PCM: dann entweder (a) DT `brcm,bt-pcm-int-params = [01 02 00 01 01]` (SCO über HCI; bewusste Abweichung, klein) oder (b) wie Android über AoC `BT_RX`/`BT_TX` mit SCO-Hardware-Offload im Soundserver (groß, erst mit Telefonie sinnvoll). Empfehlung: (a) jetzt, (b) mit der Telefonie-Phase. | `mixer_paths.xml`, `audio_platform_configuration.xml`; `hci_bcm.c:718–726` | `gs101-pixel-common.dtsi:1218–1227` | (a) klein; mSBC über HCI bei 3 M unkritisch | HFP-Headset koppeln, Sprachaufnahme und -wiedergabe (CVSD und mSBC) hörbar; `btmon` zeigt SCO-Daten über HCI. |
| **F** 4 Mbaud | Abschnitt 5: Grenze in `samsung_tty`, `max-speed`, `no_uart_clock_set`. | HAL `0x13e340`, `0x10c354`; `exynos_tty.c:273` | `samsung_tty.c:1486`; `gs101-pixel-common.dtsi:1225–1226`; `hci_bcm.c:1677–1680` | klein; Fehlerbild HCI-Zeitüberschreitung nach der Umschaltung → zurück auf 3 M per DTB. | `btmon`: 0xfc18 mit `00 09 3d 00`, Status 0, **kein** 0xfc45; Firmware-Download fehlerfrei 10×; A2DP 10 min; `docs/bt/baud-sweep-diagnose.py` bei 4 M. |
| **G** APM-Mux-Eltern | Abschnitt 6: `pll_alv_div8_apm` (98,304 MHz) ergänzen. | `cmucal-node.c:122–133` | `clk-gs101.c:1656–1665` | sehr klein | `clk_summary`: `mout_apm_funcsrc`/`dout_apm_usi1_uart` unverändert 393,216/196,608 MHz; BT und Konsole laufen. |

**Nicht geplant (begründet):** eigener rfkill/`/proc/bluetooth/sleep` wie `nitrous` (der HCI-Kern deckt das ab, es gibt keinen HAL); A2DP-/LE-Audio-/CHRE-Offload; Timesync-GPIO; SAR-Leistungsgrenzen (erst mit Mobilfunk relevant, dann per REA des Befehlsformats).

## 9. Offene Fragen / am Gerät zu prüfen

1. [V] Einheit der Schwellen `idle_host`/`idle_dev` beim BCM4389 (12,5 ms oder 300 ms) – für die Angleichung unerheblich (Werte werden übernommen).
2. [V] Behält der Chip die Schlafparameter über HCI_Reset (heutiges `power off/on` ohne neues Setup)? Entfällt mit Schritt B.
3. [V] Genaue Logik des periodischen 800-ms-Timers im HAL (Aktivitätsmerkmal bei `0x25c628`): bestimmt, ob die Freigabe 0,8 s oder bis 1,6 s nach dem letzten Senden kommt.
4. SCO-Routing-Vorgabe der Firmware (Schritt E) – ein Lesebefehl.
5. Kann der Mainline-Samsung-Pinctrl-Treiber einen Ausgangswert im Pinctrl-Zustand setzen (`samsung,pin-val`)? Sonst RTS in Schritt C über ein GPIO-Handle treiben.
6. Strom: Es gibt bisher keine belastbare Zahl für „BT an“ gegen „BT aus“ (Messung 2026-10-17: 209 gegen 219/219/209 mA, Auflösung ±10 mA). Vor und nach Schritt A/B mit den PMIC-Messern messen.
7. Der Stock-`nitrous` (g741598c61ccb) meldet etwas per Netlink an den HAL; Inhalt nicht untersucht (für den Port ohne HAL belanglos [V]).
