# Touch (STM FTS) – Schlafpfad, DT und SPI-Systemschlaf gegen Android (2026-11-24)

Nur gelesen (Agent, Fable), nichts gebaut, kein Gerätezugriff. Ergänzt `docs/suspend/2026-11-24-touch-spi-quellenanalyse.md` um die dort fehlende Touch-Seite; die SPI-Controller-Befunde von dort werden nicht wiederholt.

## Quellen und Kürzel

| Kürzel | Ort | Stand |
|---|---|---|
| `K` | `linux-k4/` (Zweig haupt-r193, mit r255–r258) | lokal |
| `KF` | `linux-k4/drivers/input/touchscreen/fts_spi/` | lokal |
| `A` | `quellen/soc/gs/drivers/spi/spi-s3c64xx.c` | lokal |
| `D` | `quellen/devices-gs101/dts/` | lokal, Zweig `android-gs-raviole-6.1-android16` |
| `T` | AOSP `kernel/google-modules/touch/fts_touch`, Ordner `ftm5_legacy/` | Commit `2a0089b3c7b9`, Zweig `android-gs-raviole-6.1-android16` |
| `TC` | AOSP `kernel/google-modules/touch/common` (`touch_bus_negotiator.c`) | Commit `340d76ec988f`, gleicher Zweig |
| `R` | AOSP `kernel/devices/google/raviole` (`dts/gs101-oriole-touch.dtsi`, `raviole_defconfig`) | Commit `81506b991a53`, gleicher Zweig |

**Wichtig:** `T`, `TC` und `R` lagen **nicht** in `quellen/`. Ich habe sie für diese Analyse flach von `https://android.googlesource.com/…` geklont; die Klone liegen jetzt dauerhaft unter `quellen/gm-touch/` (`fts_touch`, `touch-common`, `raviole`). Der Zweig ist derselbe wie bei `quellen/soc/gs` und `quellen/devices-gs101`; das Handy trägt Stock-Android 17 – ob dessen dtbo beim Touch abweicht, ist nicht geprüft.

Welcher Android-Treiber gilt, ist belegt: `R/raviole_defconfig` setzt `CONFIG_TOUCHSCREEN_FTS=m` aus `touch/fts/ftm5_legacy/Kconfig` (`R/Kconfig.ext.raviole`), dazu `CONFIG_TOUCHSCREEN_TBN=m`, `CONFIG_TOUCHSCREEN_OFFLOAD=m`; `init.insmod.oriole.cfg` lädt `ftm5.ko`. Also `ftm5_legacy/`, nicht `ftm5/`.

## Ergebnis in Kürze

- **Belegt:** Unser Treiber ist nicht Googles `ftm5`, sondern ein anderer Abkömmling des ST-Treibers (Version 5.2.4.1, Xiaomi-Zusätze `tp_pm_suspend`/`pm_resume_completion`/`tpdbg`), unverändert aus dem pmOS-`tensor-master` (`061a007bf`). Ihm fehlt der komplette Schlafablauf Androids: kein Sense-off, keine IRQ-Sperre, keine Bus-Referenzen, kein Pin-Schlafzustand, keine Bus-Übergabe an den AoC. `fts_suspend_work`/`fts_resume_work` existieren, werden aber nur über debugfs (`tpdbg`) ausgelöst.
- **Belegt:** Deshalb überträgt bei uns der Touch **unmittelbar im Resume-Pfad** (Journal 23.11.: IRQ-Thread lief während des Resume, `fts_ts_sleep_work` las sofort nach `fts_pm_resume`). Android überträgt in diesem Fenster nie – der Bus ist seit „Display aus“ abgegeben, der IRQ gesperrt, und `fts_pm_suspend` bricht den Systemschlaf mit `-EBUSY` ab, solange der Bus noch benutzt wird.
- **Belegt (Mechanismus), als Ursache des „dauerhaft“ vermutet:** Der Pegel-IRQ bleibt nach einem Lesefehler aktiv; der Handler läuft alle ~80 ms neu. Bei 2000 ms Autosuspend (Android: 0 ms) wird der SPI-Controller dadurch nie runtime-suspendiert – die mit r256 eingebaute USI-Neueinrichtung im Runtime-Resume kommt in einer solchen Störung also nie zum Zug. Android richtet USI und Controller vor praktisch jeder Nachricht neu ein.
- **Keine der Abweichungen auf der Touch-Seite erklärt für sich, warum der Controller kein Bit mehr schob.** Sie erklären, warum das kritische Fenster getroffen wird und warum sich die Störung nicht von selbst erholt.
- **Korrektur zur vorhandenen Analyse:** Der Umweg „SW_CONF erst auf I2C“ gilt bei Android nur für Controller mit `power-domains` (`A:1969-1973`). `spi_11` hat keine (`D/gs101-usi.dtsi:606-624`) – für den Touch macht Android nur `USI_CON = 0`, SW_CONF = SPI, `hwinit` (`A:1974-1977`).

## 1. Touch-Treiber: Ablaufvergleich

### 1.1 Welcher Treiber

| | Wir | Android (Oriole) |
|---|---|---|
| Datei | `KF/fts.c` (5228 Zeilen), `KF/fts_lib/` | `T/ftm5_legacy/fts.c` (7216 Zeilen), `fts_lib/` |
| Version | 5.2.4.1 (`KF/fts.h:54`) | Googles Fork |
| Kconfig | `TOUCHSCREEN_ST_FTS_V521_SPI` (`KF/Kconfig`) | `TOUCHSCREEN_FTS` |
| `compatible` | `"st,spi"` (`KF/fts.c:5153`) | `"st,fts"` (`D/gs101-fts-touch.dtsi:19`) |
| DT-Eigenschaften | `fts,…` (`KF/fts.c:3983-4046`) | `st,…` (`T/fts.c:6417-6425`) |
| Mainline `stmfts.c` | liegt daneben, ungenutzt | – |

### 1.2 Probe

| Schritt | Wir | Android |
|---|---|---|
| SPI-Einstellung | Modus 0, 4-Draht, **12 MHz fest** (`SPI_CLOCK_FREQ`, `KF/fts_lib/ftsHardware.h:58`; `KF/fts.c:4681-4687`) – überschreibt `spi-max-frequency = 10 MHz` aus dem DT | kein Modus/Takt im Treiber, nur `client->rt = true` + `spi_setup` (`T/fts.c:6577-6584`); Takt 10 MHz aus dem DT |
| Regler L25M/L26M | `regulator_enable` vdd, dann avdd (`KF/fts.c:3815-3824`), bleiben an | gleich (`T/fts.c:6134-6144`), bleiben an |
| Bus-Verhandlung mit AoC | fehlt | `register_tbn` (`T/fts.c:6634`); TBN zieht `ap2aoc` beim Probe auf low = AP (`TC:469-472`, `GPIOF_OUT_INIT_LOW`) |
| Pinctrl | `pmx_ts_active` gewählt (`KF/fts.c:4734-4738`); `pmx_ts_suspend` wird nachgeschlagen, **nie gewählt** | `fts_pinctrl_get` + `fts_pinctrl_setup(true)` (`T/fts.c:6651-6653`) |
| Weckquelle | `device_init_wakeup` (`KF/fts.c:4976`) | eigene `wakeup_source` „fts_tp“ (`T/fts.c:6657`) |
| Ausgangszustand | – | `bus_refmask = FTS_BUS_REF_SCREEN_ON` (`T/fts.c:6777`), `resume_bit = 1` |
| IRQ | Thread-IRQ ohne Top-Half, Flags aus dem DT 0x2008 = ONESHOT + LOW (`KF/fts.c:3340-3347`) | Top-Half `fts_isr` + Thread, ONESHOT + LOW (`T/fts.c:5303-5305`) |
| Display-Kopplung | fehlt | `register_panel_bridge` (`T/fts.c:5447`, `6030-6040`) |

### 1.3 Display aus (Laufzeit, vor jedem Systemschlaf)

| Schritt | Wir | Android |
|---|---|---|
| Auslöser | **keiner** – `suspend_work` nur über debugfs `tp-suspend-en` (`KF/fts.c:4490-4495`) | `panel_bridge_disable` → `fts_set_bus_ref(SCREEN_ON, false)` (`T/fts.c:5978-5992`); auch bei Panel-LP-Modus (`5994-6009`) |
| Entscheidung | – | `fts_aggregate_bus_state`: bei `bus_refmask == 0` → `suspend_work` (`T/fts.c:5877-5899`) |
| Ablauf `fts_suspend_work` | (falls ausgelöst) IRQ sperren, Sense off, Berührungen lösen (`KF/fts.c:3740-3743`) | `T/fts.c:5837-5873`: `__pm_stay_awake` → `resume_bit = 0` → `fts_mode_handler` (Sense off: `setScanMode(SCAN_MODE_ACTIVE, 0x00)`, `5506`) → Berührungen lösen → IRQ sperren → `fts_system_reset` (Reset-GPIO 10 ms low, `T/fts_lib/ftsCore.c:89-91`) + `flushFIFO` → **Pins in `pmx_ts_suspend`** → Schalter-GPIO (bei Oriole nicht gesetzt) → **`tbn_release_bus`** (Bus an den AoC) → `sensor_sleep = true` → `__pm_relax` |
| Zustand danach | Chip scannt weiter, IRQ scharf, Pins in SPI-Funktion | Chip im Sense-off bzw. beim AoC, IRQ gesperrt, SPI-Pins Eingang, CS Eingang mit Pull-up |

Gesten-Modus mit `enable_irq_wake` ist bei Android abgeschaltet (`#undef GESTURE_MODE`, `T/fts.h:161`) – der Touch-IRQ ist auch dort keine Weckquelle.

### 1.4 System-Suspend

| | Wir | Android |
|---|---|---|
| `fts_pm_suspend` | setzt `tp_pm_suspend = true`, `reinit_completion`, gibt immer 0 zurück (`KF/fts.c:4439-4453`) | prüft nur: ist `resume_bit == 1` oder `sensor_sleep == false`, dann **`-EBUSY`** – der Systemschlaf wird abgebrochen (`T/fts.c:7116-7134`) |
| SPI-Zugriffe | keine | keine |
| Regler, Reset-GPIO | unverändert | unverändert |
| IRQ | bleibt freigegeben, kein `enable_irq_wake` | war schon bei Display aus gesperrt |

### 1.5 System-Resume

| | Wir | Android |
|---|---|---|
| `fts_pm_resume` | `tp_pm_suspend = false`, `complete_all` (`KF/fts.c:4455-4464`) | `return 0` (`T/fts.c:7136-7139`) |
| IRQ während des Schlafs angefallen | Thread läuft, sobald die IRQs wieder an sind: „device in suspend, schedue to work“, sperrt den IRQ, reiht `sleep_work` ein (`KF/fts.c:2940-2950`) | kann nicht vorkommen (IRQ gesperrt); käme er doch, lehnt `fts_set_bus_ref(IRQ)` bei `bus_refmask == 0` ab, der Handler kehrt ohne Buszugriff zurück (`T/fts.c:4536-4539`, `5919-5920`) |
| Erster SPI-Zugriff | `fts_ts_sleep_work` wartet bis 500 ms auf `pm_resume_completion` und liest dann **sofort** den Ereignis-FIFO (`KF/fts.c:2843-2863`) – ohne Reset, ohne Latenz-QoS | erst bei Display an (1.6) |
| Fehlerfall | Meldung, `fts_enableInterrupt`, Ende (`KF/fts.c:2875-2907`); Pegel-IRQ liegt weiter an → Handler sofort wieder | – |

Im Journal vom 23.11. genau so zu sehen: `fts_event_handler debug for sleep` / `device in suspend, schedue to work` mitten im Resume, `fts_pm_resume`, `pm_resume_completion be completed, handling irq`, danach die Fehler im Abstand von ~80 ms (je Lesung 3 Versuche, `I2C_RETRY 3`, `KF/fts_lib/ftsIO.h:25`).

### 1.6 Display an

| Schritt | Wir | Android |
|---|---|---|
| Auslöser | keiner (nur debugfs) | `panel_bridge_enable`/`mode_set` → `fts_set_bus_ref(SCREEN_ON, true)` → `resume_work` (`T/fts.c:5968-5976`) |
| Ablauf | (falls ausgelöst) IRQ sperren, `fts_system_reset`, Sense on, 12 ms, IRQ frei (`KF/fts.c:3686-3699`) | `T/fts.c:5774-5831`: **`tbn_request_bus`** → Schalter-GPIO → **Pins `pmx_ts_active`** → `__pm_wakeup_event` 1 s → `resume_bit = 1` → `fts_system_reset` (Reset-GPIO, dann `pollForEvent` CONTROLLER_READY = erster SPI-Zugriff) → Berührungen lösen → `fts_mode_handler` (Sense on) → `sensor_sleep = false` → Heatmap/Offload → IRQ frei → `complete_all(bus_resumed)` |
| Warten anderer Nutzer | – | sysfs/Firmware-Update warten bis 1 s auf `bus_resumed` (`T/fts.c:5929-5939`) |

### 1.7 IRQ-Handler im Betrieb

| | Wir | Android |
|---|---|---|
| Schutz vor tiefem Leerlauf | `cpu_latency_qos_add_request(…, 0)` nur im direkten Handler (`KF/fts.c:2958`, `3003`); **im `sleep_work`-Pfad keiner** | `cpu_latency_qos_update_request(&pm_qos_req, 100)` „prevent CPU from entering deep sleep“ um jede Lesung (`T/fts.c:4541-4542`, `4629`) |
| Bus-Referenz | keine | `FTS_BUS_REF_IRQ` für die Dauer des Handlers (`T/fts.c:4536`, `4630`) |
| IRQ-Zähler | `disable_irq_count` mit Schleife in `fts_enableInterrupt` (`KF/fts_lib/ftsCore.c:781-857`) | ein Bit `irq_enabled` unter Spinlock (`T/fts_lib/ftsCore.c:883-910`) |
| Reset | `mdelay(10)` (`KF/fts_lib/ftsCore.c:112-114`) | `msleep(10)` (`T/fts_lib/ftsCore.c:89-91`) |
| Erholung nach Busfehler | keine | keine im Handler; aber jeder Display-Zyklus setzt den Chip zurück, und der Controller wird je Nachricht neu eingerichtet (3.) |

### 1.8 `fts_system_reset`, Regler, Powercycle

Reset über GPIO gpp26-0 auf beiden Seiten, bis zu 3 Versuche, dann `pollForEvent`. Regler werden auf beiden Seiten nur in `fts_chip_powercycle` geschaltet (`KF/fts.c:3515-3575`, `T/fts.c:5371-5434`), nie im Schlafpfad. Androids PMIC-DT: L25M/L26M `regulator-initial-mode = <SEC_OPMODE_ON>` (`D/gs101-pmic.dtsi:534-552`) – also auch im Schlaf an, wie bei uns. Hier **keine Abweichung**.

## 2. Devicetree: Abweichungen

Android: `D/gs101-common-touch.dtsi`, `D/gs101-fts-touch.dtsi`, `D/gs101-usi.dtsi:606-624`, `D/gs101-pinctrl.dtsi:1025-1042`, `R/dts/gs101-oriole-touch.dtsi`. Wir: `K/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi:1024-1035, 1176-1187, 1336-1384`, `gs101.dtsi:1930-1987`, `gs101-pinctrl.dtsi:1124-1143`.

| Punkt | Android | Wir | Bewertung |
|---|---|---|---|
| `spi-max-frequency` | 10 MHz (`gs101-fts-touch.dtsi:20`) | 10 MHz im DT (`:1363`), **Treiber setzt 12 MHz** | Abweichung (im Treiber) |
| `controller-data` | `samsung,spi-feedback-delay = <1>`, `samsung,spi-chip-select-mode = <0>` (manuell), `cs-clock-delay = <2>` (`:33-37`) | gleich abgeschrieben (`:1378-1382`), aber unser SPI-Treiber liest **nur** `samsung,spi-feedback-delay` (`K/drivers/spi/spi-s3c64xx.c:1012`); CS-Modus und 2 µs CS-Verzögerung wirken nicht | Abweichung (im SPI-Treiber) |
| `cs-gpios` | `<&gpp23 3 GPIO_ACTIVE_LOW>`, `num-cs = <1>` (`common-touch:112-113`) | gleich (`:1358-1359`) | gleich |
| CS-Pin aktiv | gpp23-3 als **Ausgang** (`gs101-fts-touch.dtsi:10-15` überschreibt `ts_spi_cs_active`) | `spi11_cs` = Ausgang (`gs101-pinctrl.dtsi:1131-1136`) | gleich |
| Bus-Pins aktiv | gpp23-0..2 Funktion 2, kein Pull, 2,5 mA (`ts_spi_bus_active`) | `spi11_bus`, gleich | gleich |
| Pins am Controller | `pinctrl-0 = <>` (`common-touch:111`) – der Touch-Knoten besitzt die Pins | gleich (`:1357`) | gleich |
| **Schlafzustand der Pins** | `pmx_ts_suspend` = CLK/MOSI Eingang ohne Pull, MISO Eingang ohne Pull, CS Eingang **Pull-up**; je mit PDN Eingang (`common-touch:79-104`, `121`) | `pmx_ts_suspend` = **identisch mit aktiv** (`:1368-1369`), wird zudem nie gewählt; keine PDN-Angaben für gpp23-0..3 | **Abweichung** |
| `ts_reset` (gpp26-0), `ap2aoc` (gpp26-1) | kein Pull, PDN PREV | gleich (`:1176-1187`) | gleich |
| `ts_irq` (gpa9-0), `aoc2ap_irq` (gpa8-6, Pull-down) | so | gleich, zusätzlich Funktion EINT (`:1024-1035`) | gleich |
| **Touch-Bus-Verhandler** | Knoten `tbn` (`touch_bus_negotiator`), `tbn,ap2aoc_gpio = gpp26-1`, `tbn,aoc2ap_gpio = gpa8-6`, „Low: AP, High: AOC“ (`common-touch:21-34`) | **fehlt**; gpp26-1 wird von niemandem getrieben (Raven hat im selben Baum einen Hog `ts-spi-sel` auf low, `gs101-raven.dts:51-59` – Oriole nicht) | **Abweichung** |
| DMA | `dma-mode`/`dmas` auskommentiert (`gs101-usi.dtsi:612-613`) → CPU-Modus | keine `dmas` → `polling` (`K/…/spi-s3c64xx.c:1220`) | gleich (kein DMA) |
| `swap-mode` | leere Eigenschaft; der Treiber wertet sie per `of_property_read_u32` aus, das scheitert → `NO_SWAP_MODE` (`A:1500-1504`) | fehlt | gleich in der Wirkung |
| FIFO | `samsung,spi-fifosize = <64>` | `fifo_depth = 64` (`K/…:1645-1646`) | gleich |
| `spi-clkoff-time` | fehlt → Autosuspend **0 ms** (`A:1763-1766`, `1824-1826`) | fest 2000 ms (`K/…:26`, `1385`) | **Abweichung** (3.) |
| `power-domains` an spi_11 | keine | keine | gleich |
| Regler | `vdd` = L25M, `avdd` = L26M | gleich (`:1376-1377`) | gleich |
| Panel-Zuordnung | `st,panel_map = <&samsung_s6e3fc3 0>`, Display-Knoten `touch = <&spitouch>` (`R/dts/gs101-oriole-display.dtsi:14`) | fehlt | Abweichung (Display-Kopplung) |
| Firmware | `ftm5_fw_o6.ftb` (`R/dts/gs101-oriole-touch.dtsi:26`) | `FW_UPDATE_ON_PROBE` gesetzt (`KF/fts.h:72`), welche Datei geladen wird, nicht geprüft | offen |

## 3. SPI-Treiber: Systemschlaf, CS, DMA (nur Neues)

| Punkt | Android (`A`) | Wir (`K/drivers/spi/spi-s3c64xx.c`) |
|---|---|---|
| System-Suspend | `spi_master_suspend` → `pm_runtime_force_suspend` → `cur_speed = 0` (`A:1984-2016`) | gleich (`:1448-1465`) |
| System-Resume | `pm_runtime_force_resume`; für Controller **ohne** Energiedomäne zusätzlich immer: Takte an, `exynos_usi_init`, `hwinit`, Takte aus (`A:2025-2055`); dann `spi_master_resume` | `pm_runtime_force_resume`, `spi_controller_resume` (`:1467-1482`); Neueinrichtung nur, wenn der Runtime-Resume-Rückruf läuft (ab r256, `:1523-1527`) |
| Runtime-Resume | Pins `default`, Takte, `USI_CON = 0`, SW_CONF = SPI, `hwinit` (`A:1949-1980`) | Takte, `exynos_usi_reconfigure`, `hwinit`, INT_EN (`:1496-1533`) |
| **Autosuspend** | 0 ms → nach jeder Nachricht (`unprepare` → `pm_runtime_put_autosuspend`, `A:488`) wird suspendiert; die nächste Nachricht richtet USI und Controller neu ein | 2000 ms – solange alle < 2 s übertragen wird, läuft der Runtime-Resume nie |
| Pinctrl am Controller | `default`/`idle` je Runtime-Wechsel, nur wenn `idle` existiert (`A:1890-1906`); für spi_11 leer (`pinctrl-0 = <>`) | keine; für spi_11 gleichwertig |
| CS | GPIO über `gpiod_set_value` im Treiber **und** CS-Register manuell: 0 beim Start, `SIG_INACT` am Ende (`A:657-676`, `764-772`); `cs-clock-delay` 2 µs nach dem GPIO (`A:660-661`); `cs_init_state` | GPIO über den SPI-Kern; CS-Register im Auto-Modus (`S3C64XX_SPI_QUIRK_CS_AUTO`, `:1655`, `:364-378`); keine CS-Verzögerung |
| Warten im PIO-Modus | reine Abfrageschleife ohne Schlafen (`A:697-700`) | erst `usleep_range(t/2, t)`, über 32 Byte IRQ + `wait_for_completion`, dann Abfrageschleife (`:636-649`) – die CPU kann während der Übertragung ruhen |
| DMA beim Touch | nein (`CPU_MODE`, `A:1495-1498`) | nein |
| Nachrichtenpumpe | Echtzeit-Priorität (`client->rt`, vom Touch-Treiber gesetzt) | normale Priorität |

## 4. Unterschiede, die die dauerhafte Störung erklären können

Vorweg, **belegt**: Der Fehler `-EIO` bei 1 Byte heißt, der Controller selbst erzeugte keinen Takt. Was der Touch-Chip tut, wie die Pins am Chip stehen oder wem der Bus-Schalter den Bus gibt, ändert den RX-Füllstand des Controllers nicht. Die Touch-Seite kann also nur Auslöser und Dauer erklären.

### U1 – Übertragung mitten im Resume (Auslöser) – Einschätzung: hoch

- **Belegt:** Chip scannt bei uns durch den Schlaf, IRQ bleibt scharf, `sleep_work` liest sofort nach `fts_pm_resume` (1.4/1.5, Journal). Bei Android ist das ausgeschlossen (1.3–1.6).
- **Vermutet:** Genau dieses frühe Fenster (andere Geräte noch im Resume, vor r257 noch SICD möglich) ist das, in dem der USI-Block wieder im Reset landete.
- **Übernehmen:** Androids Bus-Referenzen als Ganzes – `fts_set_bus_ref`, `fts_aggregate_bus_state`, `fts_suspend_work`, `fts_resume_work` (`T/fts.c:5774-5942`), die Kopplung ans Display (`panel_bridge_*`, `T/fts.c:5968-6040`; bei uns an `gs101-drm`/Panel S6E3FC3) und `fts_pm_suspend` mit `-EBUSY` (`T/fts.c:7116-7134`). Nebenwirkung: Sense-off im Schlaf spart Strom (L25M 1,9 mW + L26M 1,7 mW laut `docs/suspend/2026-11-24-odpm-deep-zerlegung.md`).

### U2 – Dauerzustand durch IRQ-Sturm + 2 s Autosuspend – Einschätzung: hoch für „dauerhaft“

- **Belegt:** Nach einem Lesefehler gibt der Treiber den IRQ wieder frei, der Pegel liegt weiter an, der Handler läuft im ~80-ms-Takt (Journal). Der Controller bleibt damit runtime-aktiv; `s3c64xx_spi_runtime_resume` läuft nicht mehr.
- **Folge (belegt aus dem Code):** r256 heilt eine Störung nur, wenn sie vor einem Runtime-Resume entsteht. Entsteht sie bei aktivem Controller, bleibt sie bis zum nächsten Systemschlaf oder Neustart.
- **Übernehmen:** Autosuspend 0 ms für Controller ohne Energiedomäne (`A:1824-1826`, `spi-clkoff-time` `A:1763-1770`), dazu die unbedingte Neueinrichtung im System-Resume (`A:2029-2045`).

### U3 – Leerlauf während der Übertragung – Einschätzung: mittel vor r257, jetzt gering

- **Belegt:** Der Pfad, der am 23.11. scheiterte (`fts_ts_sleep_work`), hat keine Latenz-QoS; unser SPI-Treiber schläft vor der Abfrage (`usleep_range`). Android hält 100 µs QoS und fragt ohne Schlafen ab.
- **Vermutet:** Ruhende Kerne während der Übertragung ließen CPD/SICD zu. Mit r257 außerhalb der s2idle-Schleife nicht mehr möglich.
- **Übernehmen:** QoS-Anforderung wie `T/fts.c:4541-4542`/`4629` (eine Anforderung, beim Probe angelegt `T/fts.c:6840`, je Lesung auf 100 und zurück).

### U4 – 12 MHz statt 10 MHz – Einschätzung: gering

- **Belegt:** `KF/fts.c:4685`. Der SPI-Treiber verlangt damit 48 MHz statt 40 MHz vom USI-Teiler.
- **Vermutet:** Je nach Elterntakt nicht genau teilbar; ob 11,1 oder 12,5 MHz herauskommt, zeigt nur `clk_summary`.
- **Übernehmen:** Takt aus dem DT, kein Überschreiben im Probe (`T/fts.c:6577-6584`).

### U5 – CS-Modus und CS-Verzögerung – Einschätzung: gering

- **Belegt:** Android manuell + 2 µs, wir Auto-CS im Register ohne Verzögerung (3.). Der Pin ist GPIO, das interne Signal erreicht ihn nicht.
- **Übernehmen:** `enable_cs`/`disable_cs` und `s3c64xx_get_slave_ctrldata` (`A:638-677`, `756-773`, `1191-1241`).

### U6 – Pins ohne Schlafzustand – Einschätzung: gering für den 23.11. (s2idle), offen für deep

- **Belegt:** 2. Tabelle. Bei uns bleibt CS im Schlaf getriebener Ausgang, die Bus-Pins in SPI-Funktion; für gpp23-0..3 keine PDN-Angaben.
- **Vermutet:** Im echten SLEEP nehmen die Pads den zufälligen PDN-Registerinhalt an (CS evtl. low = Chip dauernd gewählt).
- **Übernehmen:** `ts_spi_bus_sleep`, `ts_spi_miso_sleep`, `ts_spi_cs_sleep` (`D/gs101-common-touch.dtsi:79-104`) und `fts_pinctrl_setup` (`T/fts.c:6266-6287`).

### U7 – Bus-Schalter AP/AoC ungetrieben – Einschätzung: gering für diesen Fehler, eigenes Risiko

- **Belegt:** Android handelt den Bus über `ap2aoc`/`aoc2ap` aus (GPIO-Modus, `TC:242-267`); bei uns treibt niemand gpp26-1, der AoC läuft aber (Androids AoC-Treiber portiert).
- **Vermutet:** Steht die Leitung zufällig high, greift der AoC auf den Chip zu – das gäbe verfälschte Daten, kein `-EIO`.
- **Übernehmen:** `touch_bus_negotiator` (`TC`) samt DT-Knoten; als Sofortmaßnahme der Hog wie bei Raven.

## 5. Diagnosedaten beim nächsten Auftreten (nur lesend)

Zusätzlich zur Liste in der vorhandenen Analyse; kein `/dev/mem`, debugfs-Pinctrl nur `pinmux-pins`.

| Daten | Befehl | belegt |
|---|---|---|
| Lief der Runtime-Resume seit Störungsbeginn? | `cat /sys/bus/platform/devices/10d40000.spi/power/{runtime_status,runtime_active_time,runtime_suspended_time}` zweimal im Abstand von 5 s | U2: `active` und `suspended_time` steht still → Controller wird nie neu eingerichtet |
| Sturm-Takt | `grep -i fts /proc/interrupts` zweimal im Abstand von 10 s | U2: ~12 IRQs/s |
| Reihenfolge im Resume | `journalctl -k -b` um das Aufwachen: `device in suspend, schedue to work`, `fts_pm_resume`, erste Fehlerzeile; dazu die r255-Registerzeile | U1: Übertragung vor „PM: suspend exit“ |
| Heilt ein erzwungener Runtime-Zyklus? | nicht lesend, daher nur mit dem Nutzer: IRQ über debugfs `tpdbg` sperren (`irq-disable`), 3 s warten, `irq-enable` | U2: läuft der Bus danach, war es der fehlende Runtime-Resume |
| SPI-Takt | `grep -E "ipclk_4|pclk_4" /sys/kernel/debug/clk/clk_summary` | U4: 48 MHz verlangt, tatsächliche Rate |
| Pin-Besitz | `cat /sys/kernel/debug/pinctrl/10c40000.pinctrl/pinmux-pins | grep -E "gpp23-[0-3]|gpp26-[01]"` | U6/U7: Funktion und Besitzer, gpp26-1 ohne Besitzer |
| GPIO-Zustände | `grep -E "gpp23|gpp26|gpa8|gpa9" -A8 /sys/kernel/debug/gpio` (nur angeforderte Leitungen: CS, Reset, IRQ) | CS-Ruhepegel, Reset high, IRQ-Pegel low = Ereignis steht an |
| Leerlauf-Zähler | `/sys/module/exynos_pmu/parameters/gs101_sicd_zahl`, `gs101_s2idle_zahl` vor/nach | U3: SICD zwischen Aufwachen und erstem Fehler |
| Treiberzustand | `dmesg | grep "FTS"` auf `sensor_sleep`/`debug for sleep` | U1: Chip war im Schlaf aktiv |

Den Pegel von gpp26-1 (`ap2aoc`) und gpa8-6 (`aoc2ap`) kann man lesend nicht sicher bestimmen, solange keine Leitung angefordert ist (`pins`/`pinconf-pins` sind tabu); das ginge erst mit dem Hog bzw. dem TBN-Treiber.

## 6. Nicht geprüft

- Stock-dtbo des Handys (Android 17) gegen `D`/`R` (Android 16, 6.1) beim Touch-Knoten.
- Was die AoC-Firmware mit dem Touch-Bus tut, wenn `ap2aoc` high ist (kein Quelltext).
- Welche Chip-Firmware unser Treiber beim Probe lädt bzw. flasht (`FW_UPDATE_ON_PROBE`) gegenüber `ftm5_fw_o6.ftb`.
- Elterntakt und Teiler von `peric1_top0_ipclk_4` (nur am Gerät).
- Ob SICD/CPD auf gs101 die PDN-Pad-Einstellungen anwendet.
