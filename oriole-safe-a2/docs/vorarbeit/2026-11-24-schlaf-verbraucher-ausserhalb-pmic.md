# Schlafstrom-Rest: Bausteine außerhalb der PMIC-Messer (Quellenanalyse, 2026-11-24 23:10)

Reine Quellen-/DT-Analyse am Rechner, nichts am Handy ausgeführt. Ausgangslage: `docs/suspend/2026-11-24-odpm-deep-zerlegung.md`
(deep ≈ 43 mA ≈ 190 mW, belastbar an PMIC-Bucks ~71 mW, Rest ~110 mW an BB_HLDO/VSYS).

## Kurzfassung

- **Kein Fund erklärt die ~110 mW belegt.** Drei echte Abweichungen von Android und mehrere Bausteine im reinen Bootloader-Zustand.
- **Kamera-PMIC SLG51000:** bei uns bleiben Chip und zwei externe Wandler (Freigaben `bb`, `buck` über S2MPG11-GPIO) dauernd an;
  Android schaltet alles 1 s nach dem letzten Zugriff ab. Liegt außerhalb der PMIC-Messer. **Einzige belegte Abweichung dieser Art.**
- **Touch:** unser fts-Treiber schaltet den IC nie in „Sense off“ (auch nicht bei Display aus/Schlaf). Liegt an L25M/L26M, also in den Messern (je < 2 mW).
- **NFC (ST21NFCD im ST54J):** kein Treiber, kein DT-Knoten; Reset-Pegel und Referenztakt-Pad (PMU `CLKOUT0` 0x3e80) sind Bootloader-Zustand.
- **UWB:** auf Oriole nicht bestückt (belegt: kein `decawave,dw3000` in dtbo-Einträgen 0–5 = `board_id 0x2030x`, nur in 6–11 = `0x2020x`).
- **Messaufbau:** alle Bezugswerte (43/44 mA) mit gestecktem Kabel und `CHG_CNFG_00.MODE = 0` (`tools/lader/lader.py:55`, `scripts/hsi0-strom.sh:19`). Ein Lauf ohne Kabel fehlt.

## Quellenlage

- Oriole-Board-DT liegt nicht unter `quellen/`; ausgewertet wurde das Stock-`dtbo.img`, Eintrag 0 (`board_id 0x20304`, `board_rev 0x10000`, „Oriole DVT“).
  Zeilenangaben „e0:NNNN“ beziehen sich auf die mit `dtc -I dtb -O dts` erzeugte Datei dieses Eintrags (flüchtig, im Scratchpad; neu erzeugbar mit `mkdtboimg`-Zerlegung + `dtc`).
- In `quellen/` fehlen: `st21nfc`, `st54spi`/`st33spi`, Goodix-Fingerabdruck, Googles `fts`, Googles `cs35l41`/`cs40l2x`, `nitrous`. Aussagen zu deren Suspend-Verhalten sind „unbelegt“.
- Welche Bausteine direkt an BB_HLDO/VSYS hängen, steht in keinem DT. Belegt ist nur `VP-supply = <&V_SYS_dummy>` beim CS35L41 (e0:4430).

## Tabelle je Baustein

Spalte (d): liegt dort plausibel > 1 mW Unterschied zu Android?

| Baustein | (a) Versorgung laut Android-DT | (b) Android im Schlaf/Leerlauf | (c) linux-k4 | (d) > 1 mW? | (e) Nur lesend prüfen |
|---|---|---|---|---|---|
| **Kamera-PMIC SLG51000 + externe Wandler** | Freigaben über S2MPG11-GPIO: `cs` 0, `bb` 1, `buck` 3, `pu` 4 (e0:2442–2448); dass `bb`/`buck` externe Wandler an VSYS schalten, ist aus den Namen geschlossen | Jeder Registerzugriff schaltet ein und startet 1-s-Timer (`quellen/soc/gs/drivers/mfd/slg51000-core.c:20`, `:428–450`), danach `slg51000_power_off()`: wenn `MATRIX_CONF_A == 0` → pu, cs, buck, bb auf 0 (`:342–412`). In Ruhe alles aus | Probe setzt pu/bb/buck/cs HIGH und lässt sie so (`linux-k4/drivers/regulator/slg51000-regulator.c:505–535`), kein Timer, keine PM-Callbacks; DT `gs101-oriole-camera.dtsi:61–64`; Lücke schon in `docs/status.md:79` | **Ja, plausibel**; Größe unbekannt (Sparbetrieb < 1 mW, Zwangs-PWM mehrere mW – aus dem Gedächtnis, unbelegt) | S2MPG11-GPIO-Ausgänge im regmap-debugfs `firmware:power-management:pmic-2-pmic` (`S2MPG11_PMIC_GPIO_CTRL2`, `drivers/gpio/gpio-s2mpg11.c:36–37`); `regulator_summary` `cam_ldo*` `use_count 0` |
| **NFC ST21NFCD (im ST54J)** | kein `*-supply` (e0:3851–3866); Reset gpp24-2, IRQ gpa8-0, CLKREQ gpp26-4, PIDLE gpp26-2 (aktiv low), Takt `<&clock 0x60f>` mit `pmu_clk_pad = 0x3e80` = PMU `CLKOUT0`, Bit 0 Freigabe (`quellen/soc/gs/drivers/soc/google/cal-if/gs101/clkout_gs101.c:3–8`); L31M ist auf Oriole `DISP_VDDI` | Treiberquelle fehlt; unbelegt: Reset high, Chip ruht initialisiert, meldet PIDLE, Takt nur bei CLKREQ. PDN: PIDLE vorheriger Zustand + Pull-up, Reset nur `pud-pdn` Pull-up (e0:3817–3828) | kein Knoten, kein Treiber; gpp24-2/gpp26-4 nie angefasst; nur PDN gpp26-2 (`gs101-pixel-common.dtsi:1158–1162`), `pud-pdn` gpp24-2 fehlt; `CLKOUT0` schreibt niemand | **Möglich, offen**: Reset high ohne Init → Chip evtl. dauernd aktiv, mA-Bereich (unbelegt); `CLKOUT0` dauernd an = zweiter kleiner Posten | `gpioget -a` (ohne Richtungswechsel) gpp24-2, gpp26-2 (0 = Ruhe), gpp26-4 (PERIC1); PMU 0x3e80 gezielt per `dd` aus `17460000.system-controller-pmu_regs/registers` |
| eSE ST54 (SPI14), ST33 (SPI6) | Reset gpp26-3 bzw. gph0-4, CS gpp18-3 bzw. gpp12-3 (e0:2638–2690) | Bus „off“: Ausgang low + Pull-down (DT) | nicht aktiviert, PDN wie Stock (`gs101-pixel-common.dtsi:1061–1071`, `:1152–1156`) | Nein | `gpioget -a` gpp26-3, gpp12-0…3; **nicht gph0/gph1 (HSI1)** |
| UWB DW3000 | auf Oriole kein Knoten | – | L4S/L14S Freigabe 0; PDN `pdn_dw3xxx_ap_rst` gpp11-0 Pull-up stammt aus Raven-Eintrag | Nein (nicht bestückt) | – |
| Fingerabdruck Goodix | L27M always-on; Reset gpp4-3, IRQ gpa9-2 (e0:2691–2699) | Schiene bleibt an | kein Knoten, L27M aus | Nein (wir darunter) | Meter L27M |
| Titan M2 / GSC | Kind von GSA, IRQ gpa9-5, gpa9-1 (e0:2946–2952) | `gsa_gsc.c` nur Mailbox; Chip schläft selbst (vermutet) | kein Treiber | Nein (vermutet) | – |
| Panel S6E3FC3 | VCI L22M, VDDI L31M (always-on), Reset gpp24-1 (e0:3786–3793, 4824) | `0x28`, `0x10`, 120 ms (`quellen/display/samsung/panel/panel-samsung-s6e3fc3.c:51–53`), Reset low, VCI/VDDI-Verbraucher aus (`panel-samsung-drv.c:520–563`) | gleiche Folge (`linux-k4/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c:251–256`, `:273–275`); `vddi-supply = <&s2mpg11_bucka>` statt L31M (beide dauernd an) | Nein | Meter L22M (0,18 mW) |
| **Touch (fts)** | VDD L25M, AVDD L26M (e0:4962–4963), an Panel gekoppelt (`st,panel_map`, e0:4971), Schlafzustand `pmx_ts_suspend` (SPI-Pins Eingang) | Treiberquelle fehlt; DT-belegt: Panel-Kopplung + Schlaf-Pinzustand; unbelegt: Sense off bei Display aus, Regler an | Regler an; `fts_pm_suspend` setzt nur Flag (`linux-k4/drivers/input/touchscreen/fts_spi/fts.c:4439–4468`); `fts_suspend_work` (Sense off, `:3707–3744`) nur aus debugfs `tpdbg_suspend` (`:4490–4495`); keine Display-Kopplung; `pinctrl-1` = `pinctrl-0` (`gs101-pixel-common.dtsi:1365–1368`) | **Ja, klein, in den Messern** (L25M 1,9 + L26M 1,7 mW im deep; 1–3 mW Gewinn) | Meter L25M/L26M Display an gegen Schlaf |
| Laser-AF VL53L1 | XSHUT gpp15-0, PWREN gpp22-1, VIO = SLG `ldo1` (e0:2730–2740) | Probe: XSHUT 0, PWREN 0 (`quellen/soc/gs/drivers/input/misc/vl53l1/stmvl53l1_module-i2c.c:171`, `:218`) | kein Knoten, Bootloader-Zustand | Nein, sofern PWREN low | `gpioget -a` gpp22-1, gpp15-0 |
| Blitz LM3644 | HWEN gpp23-6, gpp27-0 | Freigabe mit dem Gerät | `enable-gpios` (`gs101-oriole-camera.dtsi:127–129`), geprüft in `scripts/lampe-led-test.sh:10` | Nein | – |
| AoC-Sensoren | L7S, L6S, `sensor_power_list` (e0:1978–1980) | dauernd an | gleich (`gs101-pixel-common.dtsi:1388–1390`) | Nein | Meter L6S/L7S |
| GPS BCM4775 | L9S/L10S/L11S always-on, nSTANDBY gpp0-2 | GPS-Dienst steuert nSTANDBY | Probe nSTANDBY 0 (`linux-k4/drivers/misc/bcm47765/bcm_gps_spi.c:1434`), danach Chroot-Kette | Nein | sysfs `nstandby` (`bcm_gps_spi.c:118–127`) bei laufendem/gestopptem Dienst |
| WLAN BCM4389 | nur WL_REG_ON gpp14-2 (e0:396–401), Versorgung vermutlich VSYS/BB (unbelegt) | versorgt, verbunden, `SETSUSPENDMODE 1` | gleich (Hook, Runtime-PM, L1ss) | Kein Unterschied; absolut vermutlich größter Einzelposten außerhalb der Messer | nur Test mit dem Nutzer am Handy |
| CS35L41 ×2 | VA BUCKA, **VP VSYS** (e0:4429–4430), `cirrus,hibernate-enable` | Hibernate im Leerlauf | Hibernate nur bei vorgeladener, laufender DSP-Firmware (`linux-k4/sound/soc/codecs/cs35l41.c:1398–1408`) → hängt an `oriole-audio` | Nur wenn Vorladen fehlt | `amixer cget` `L/R DSP1 Preload Switch`; `runtime_status` spi13.0/13.1 |
| Haptik CS40L25A | `cirrus,hiber-enable` (e0:4359–4392) | Hibernate | gleich (`gs101-pixel-common.dtsi:732–766`) | Nein | `runtime_status` |
| Lader/TCPC/Gauge MAX77759 | am Akku; externer Boost `bst-on`, `bst-sel`, `extbst-ctl`, `extbst-mode` (e0:2404–2407) | Standby, Boost 0 (`quellen/gm-bms/gs101_usecase.c:668–687`, `:219–245`) | Modus aus beim Probe (`linux-k4/drivers/power/supply/max77759_charger.c:552`); externer Boost nie angefasst | Nein, sofern Boost aus (sonst 5 V an VBUS – aufgefallen) | `lader.py status`; S2MPG10-GPIO-Ausgänge regmap `pmic-1-pmic` |
| MAX20339 (OVP) | I²C 0x35 (e0:218–228, 2408–2414) | Schwelle 14,5 V, Eingangsschalter an (`quellen/gm-bms/max20339.c:129–175`) | kein Treiber | Nein (vermutet) | – |
| Drahtlos-Lader P9412 | QI_EN gpp27-3, Boost gpp1-3 (e0:5054–5080) | versorgt nur mit Spulenfeld; Boost 0 außer Rückwärtsladen (`quellen/gm-bms/p9221_charger.c:806`, `:6310–6315`) | kein Treiber; gpp1-3 unberührt | Nein, sofern gpp1-3 low | `gpioget -a` gpp1-3, gpp27-3 |
| PCA9468, Mikrofone (L20M 0,27 mW), Hall, Codec, SIM | – | – | – | Nein | – |

## PDN-Pins

Abgleich aller Overlay-Pinknoten mit PDN-Feldern gegen unser DT: gleich bis auf
- NFC-Reset gpp24-2: `pud-pdn` Pull-up fehlt bei uns,
- Touch-SPI gpp23-0…3: Schlafzustand (Eingang) fehlt, weil der Treiber `pmx_ts_suspend` nie wählt,
- HSI1 (gph0/gph1), ALIVE: bewusst nicht angefasst bzw. ohne PDN-Register.

## Lohnendste Kandidaten (erwarteter Gewinn)

1. **WLAN-Chip im Schlaf** – kein Unterschied zu Android, vermutlich größter Posten; klärt nur der Test „Modul entladen + deep“ mit dem Nutzer.
2. **SLG51000 samt externer Wandler** – belegte Abweichung; Androids Logik `slg51000-core.c:297–450` als Ganzes übernehmen. Vorher nur lesen: S2MPG11-GPIO-Ausgänge.
3. **NFC** – drei Lesungen (gpp24-2, gpp26-2, PMU 0x3e80 Bit 0) entscheiden: Reset / ruht / läuft uninitialisiert. Portierung bräuchte die Android-Treiberquelle.
4. **Touch Sense-off bei Display aus** – 1–3 mW (auch wach mit Display aus); Panel-Kopplung und Schlaf-Pinzustand belegt, Googles Befehlsfolge fehlt.
5. **Bootloader-Zustände einmal lesen**: S2MPG10-GPIOs 0–4, gpp1-3, gpp22-1 – Erwartung alle 0.
6. **Bezugsmessung ohne Kabel** – Voraussetzung für jeden Vergleich mit Android.

## Hinweise zu den Prüfwegen
- `gpioget -a` nur auf PERIC0/PERIC1/ALIVE-Leitungen ohne Kernel-Verbraucher, nie gph0/gph1 (HSI1).
- PMU-regmap nur gezielte Zeilen per `dd`; debugfs-Pinctrl nur `pinmux-pins`; kein `/dev/mem`.
