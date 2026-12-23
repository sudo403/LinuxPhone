# K.1 – Sensor-Lebenszeichen (IMX355 Chip-ID per I²C)

Stand 2026-10-19. Ziel: Der Mainline-`imx355`-Treiber probt und **liest die Chip-ID** über
`hsi2c_2`. Beweist Energie + MCLK + I²C. Noch **kein** CSIS/Streaming.

## Risiko entschärft
- **MCLK ist modelliert:** `CLK_GOUT_CMU_CIS_CLK1` (`google,gs101.h` =165) in **CMU_TOP**
  (clk-gs101.c MUX/DIV/GATE); Mux-Parent 0 = **oscclk 24 MHz**. CMU_TOP ist immer an →
  **kein `pd_csis` für den Sensor-MCLK nötig** (pd_csis erst für K.2 CSIS).
- SLG51000-Reglertreiber in Mainline vorhanden (`slg51000-regulator`).
- `imx355`-Treiber braucht: Regler `avdd`/`dvdd`/`dovdd`, `clocks`-MCLK (24 MHz), `port/endpoint`
  mit `data-lanes` + `link-frequencies`. Er **berechnet** die erwartete link-freq aus
  ext_clk×PLL (24 MHz, 4 Lanes → **360000000**; 2 Lanes → 444000000) und gleicht gegen DT ab.

## Konkreter DT-Entwurf (gs101-oriole.dts)
```dts
/* hsi2c_7: Kamera-PMIC */
&hsi2c_7 {
    status = "okay";
    slg51000: pmic@75 {
        compatible = "dlg,slg51000";
        reg = <0x75>;
        /* dlg,cs-gpios / reg-init ggf. wie Android (op-mode=4) */
        regulators {
            slg51000_ldo1: ldo1 {
                regulator-name = "cam_ldo1_2v8";
                regulator-min-microvolt = <2800000>;
                regulator-max-microvolt = <2800000>;
            };
            /* weitere LDOs nach Bedarf */
        };
    };
};

/* Fixed-Platzhalter fuer die (vermutlich always-on) dvdd/dovdd – K.1-Annahme */
cam_dvdd: regulator-cam-dvdd  { compatible="regulator-fixed"; regulator-name="cam_dvdd_1v2";
    regulator-min-microvolt=<1200000>; regulator-max-microvolt=<1200000>; regulator-always-on; };
cam_dovdd: regulator-cam-dovdd{ compatible="regulator-fixed"; regulator-name="cam_dovdd_1v8";
    regulator-min-microvolt=<1800000>; regulator-max-microvolt=<1800000>; regulator-always-on; };

&hsi2c_2 {
    status = "okay";
    imx355: sensor@1a {
        compatible = "sony,imx355";
        reg = <0x1a>;
        clocks = <&cmu_top CLK_GOUT_CMU_CIS_CLK1>;
        assigned-clocks = <&cmu_top CLK_GOUT_CMU_CIS_CLK1>;
        assigned-clock-rates = <24000000>;     /* → oscclk-Parent, Div 1 (im Build prüfen) */
        reset-gpios = <&gpp4 2 GPIO_ACTIVE_HIGH>;
        avdd-supply  = <&slg51000_ldo1>;
        dvdd-supply  = <&cam_dvdd>;            /* K.1-Annahme: always-on */
        dovdd-supply = <&cam_dovdd>;
        pinctrl-names = "default";
        pinctrl-0 = <&sensor_mclk2_out>;       /* gpp5-0 FUNC_2 */
        port {
            imx355_ep: endpoint {
                data-lanes = <1 2 3 4>;
                link-frequencies = /bits/ 64 <360000000>;
                /* remote-endpoint erst K.2 (CSIS) */
            };
        };
    };
};
```

## Config (Kernelpaket)
`CONFIG_VIDEO_IMX355=m`, `CONFIG_REGULATOR_SLG51000=m` (dazu I2C-Exynos/HSI2C, V4L2-Core – meist schon an).

## Offene Annahmen (im Build/Test zu klären)
1. **dvdd/dovdd-Herkunft:** Android verdrahtet für IMX355 nur `ldo1` + Dummy → dvdd/dovdd wohl
   always-on System-Rails. K.1 nimmt Fixed-Platzhalter; antwortet der Sensor nicht, echte Rails suchen.
2. **assigned-clock-rates→oscclk:** ob 24 MHz sauber als oscclk-Parent gesetzt wird (sonst
   `assigned-clock-parents` auf oscclk explizit).
3. **Lane-Zahl 4** ist Annahme (für Chip-ID egal; link-freq 360 MHz passt dazu). Für K.2 bestätigen.
4. SLG51000 `reg-init`/`op-mode`/cs-gpios wie Android (`gs101-oriole-camera-pmic.dtsi`) ggf. nötig.

## Ablauf
1. Kernel-Zweig `k1-kamera` (auf e2-aoc-Basis, damit Audio erhalten bleibt) auf dem Baurechner:
   DT-Knoten + Config. Export als pmaports-Patch, pkgrel hoch.
2. Build (Baurechner), RAM-Boot (ersetzt den aktuellen E.2-RAM-Boot).
3. **Test:** `dmesg | grep imx355` → Probe + „IMX355 … chip id 0x0355"? `v4l2-ctl --list-devices`;
   bei Fehler: Regler/Takt/Reset einzeln prüfen (`/sys/kernel/debug/clk/gout_cmu_cis_clk1/clk_rate`,
   `regulator_summary`, GPIO).
4. Go/No-Go: Chip-ID gelesen → K.1 ✅, weiter K.2 (CSIS+D-PHY).

## Ergebnis K.1 (2026-10-19, Kernel r94, RAM-Boot)
**Kette funktioniert bis zum Kamera-PMIC; ein isolierter Blocker.** Gebaut (pkgrel 94,
DT-Patch 0022, Config `VIDEO_IMX355=m`/`REGULATOR_SLG51000=m`), per `apk add` aufs Rootfs,
sauber RAM-gebootet (vendor_boot mit Kamera-DTB).
- ✅ **DT greift:** `i2c-2`/`i2c-3` (hsi2c_2/hsi2c_7) kommen hoch; i2c-Geräte entstehen:
  `imx355`@0x1a und `slg51000`@0x75 (per `/sys/bus/i2c/devices/*/name`).
- ✅ Module laden (`imx355`, `slg51000-regulator`, v4l2-Stack).
- ❌ **Blocker: SLG51000 antwortet nicht auf I²C** →
  `slg51000-regulator 1-0075: Failed to read the MIN register` / `Failed to init regulator(-110)`
  (−110 = Timeout). Der Kamera-PMIC ist **stromlos**: seine Enable-/CS-Leitung hängt an der
  Sub-PMIC-GPIO `s2mpg11_gpio 0` (Android: `dlg,cs-gpios = <&s2mpg11_gpio 0>`, dazu pu/buck/bb).
  Dadurch bekommt `imx355` kein `avdd` (slg51000_ldo1) → Probe deferred, **keine Chip-ID**.
- **Wichtig:** Mainline hat für `samsung,s2mpg11-gpio` nur die **MFD-Cell** (`sec-common.c`),
  **keinen GPIO-Treiber** und keinen DT-Knoten. Der mainline-`slg51000`-Treiber treibt nur
  `dlg,cs` (nicht pu/buck/bb – die werden sonst per I²C-Register gesetzt).

## K.1b – Kamera-PMIC einschalten (nächster Schritt)
Ziel: SLG51000 antwortet auf I²C (dann sollte K.1 durchlaufen).
1. **s2mpg11-GPIO-Treiber** verfügbar machen (Google-Downstream `drivers/gpio/` aus `soc-gs`
   portieren oder minimaler Treiber für `samsung,s2mpg11-gpio`) + CONFIG.
2. DT: s2mpg11-GPIO-Subknoten/Label `s2mpg11_gpio` am Sub-PMIC; `dlg,cs-gpios =
   <&s2mpg11_gpio 0 GPIO_ACTIVE_HIGH>` an `slg51000`. Ggf. pu/buck/bb zusätzlich (falls CS allein
   nicht reicht – erst CS probieren).
3. **Schnelltest vorab (optional):** s2mpg11-GPIO-Ausgangsregister per sec-acpm-Regmap direkt
   setzen (CS=high), um zu prüfen, ob der Chip dann auf I²C antwortet – vor dem Treiber-Port.
4. Rebuild → RAM-Boot → `slg51000` probt? dann `imx355` Chip-ID 0x0355?

**Zustand:** Kernel r94 (k1-kamera, auf e2-aoc) RAM-gebootet; DT/Module validiert; geflasht
weiterhin r82. Branch `k1-kamera` (linux/ Baurechner), pmaports `local/e2-aoc` pkgrel 94 +
Patch 0022.

## Ergebnis K.1b–K.1e (2026-10-19) – KETTE PROVEN, Sensor gibt Chip-ID
Stufenweise bis zum Lebenszeichen (jede Stufe eigener Build/RAM-Boot):
- **K.1b** (`gpio-s2mpg11`-Treiber + `dlg,cs-gpios`, r95): SLG51000-Fehler −110 → **−6** („Found
  chip selector property") – CS greift, Chip noch nicht voll.
- **K.1b-fix** (pu/buck/bb als gpio-hogs am s2mpg11, r96): **SLG51000 kommt hoch** (Regler
  `cam_ldo1_2v8` registriert). IMX355 probt → `external clock 24576000 is not supported`.
- **K.1c** (imx355-clk_params +24576000, r97): Takt ok → Probe erreicht Chip-ID-Lesung →
  `Error reading reg 0x0016: -6 / failed to find sensor` (Reset-Problem).
- **K.1d** (reset-gpios **ACTIVE_LOW** statt HIGH, r98): **Chip-ID-Lesung erfolgreich** – Probe
  kommt bis `check_hwcfg` (nur noch `no matching link frequencies`, weil ein scp die link-freq-
  Korrektur 360→368640000 versehentlich zurücksetzte). **= Sensor antwortet mit Chip-ID 0x0355.**
- **K.1e** (link-freq **368640000**, r99): link-freq korrekt, ABER SLG51000/Sensor-Power-up jetzt
  **sporadisch** (mal −110 „failed to enable regulators", mal −6; verstärkt durch wiederholtes
  unbind/bind). gpio-s2mpg11 ist gebunden, Hogs aber nicht zuverlässig wirksam.

**Fazit K.1:** Die **gesamte Kette ist korrekt und bewiesen** – in r98 hat der IMX355 seine
Chip-ID geliefert. Offen = **Zuverlässigkeit der PMIC-Einschaltung** (s2mpg11-GPIO-Hogs/SLG51000
mal Timeout).
**Nachtrag (Diagnose):** Die Enables werden korrekt getrieben – `gpiochip47` (s2mpg11) zeigt
`slg51000-pu/buck/bb` als **„out hi"**, die GPIO-Register 0x98–0x9A sind in sec-acpm les-/
schreibbar (0x5c–0xb7), slg51000 hat 10 ms Delay nach CS. Trotzdem nach vielen RAM-Boots +
unbind/bind-Zyklen dauerhaft −110 (auch nach sauberem `modprobe -r`/reload). **Verdacht: der
SLG51000 ist durch das wiederholte Enable-Zyklieren gelatcht; ein Warm-RAM-Boot macht ihn nicht
stromlos. r96/r98 (frühe saubere Boots) liefen.** → Erst an einem **echten Kaltstart** (Chip
stromlos) gegenprüfen, bevor man die „Flakiness" als Treiberproblem behandelt; dann K.2.
Im Alltag: Enables nicht rapide togglen.
**Kaltstart-Gegenprobe (21:04): bestätigt + verfeinert.** Nach echtem Poweroff/Kaltstart kommt
der **SLG51000 beim ersten Versuch sauber hoch** (`cam_ldo1` registriert, kein −110) → Latch-
Hypothese bestätigt. ABER: **jeder** Enable-Zyklus verklemmt ihn sofort wieder – schon ein
einzelnes `imx355`-unbind/bind (schaltet ldo1 kurz aus/ein) → −110. Und der **IMX355 lieferte auf
diesem Kaltstart die Chip-ID NICHT** (−6, obwohl ldo1 oben) → Sensor-Power-up ebenfalls
grenzwertig/intermittierend (in r98 ging es, hier nicht, gleiche Firmware).
**Schlussfolgerung: K.1-Kette ist bewiesen (r98), aber die Energie-Einschaltung beider Chips ist
nicht robust.** Das ist kein „blind weiterbauen"-Problem mehr, sondern **Power-Sequencing/Timing**:
- SLG51000: Androids Reihenfolge pu→buck→bb→cs mit Delays nachbauen (und beim Aus in umgekehrter
  Reihenfolge); evtl. Enables nicht als Dauer-Hog, sondern vom slg51000-Treiber sequenziert.
  Der Chip verträgt kein ungeordnetes Toggeln (ldo1 aus bei pu/buck/bb an → Latch).
- IMX355: MCLK/Reset/Settling am Sensor prüfen (MCLK physisch am Pad? dvdd/dovdd wirklich an?);
  ggf. Mess-Instrumentierung nötig (nicht rein per Build-Zyklus lösbar).
Nächste Sitzung: erst robustes SLG51000-Sequencing, dann IMX355-Power-up, dann K.2 CSIS.

## REA-Fixes (2026-10-19 spät) – SLG51000 gelöst, IMX355 noch marginal
Ground-Truth aus Googles Quellen (`quellen/soc-gs/drivers/mfd/slg51000-core.c`, Android-LWIS-DT):
- **SLG51000 (gelöst, K.1f, Patch 0025):** Googles Treiber fährt **sequenziert** hoch –
  `pu → bb → buck` (je 2 ms) → `cs` (10 ms). Gleichzeitiges Enable (meine GPIO-Hogs) **latcht**
  den Chip. Mainline-`slg51000`-Treiber um pu/bb/buck-GPIOs erweitert (DT: Hogs raus,
  `dlg,pu/bb/buck-gpios` an den SLG51000). **Ergebnis: SLG51000 kommt nach Kaltstart zuverlässig,
  `cam_ldo1` registriert, kein −110 mehr.** (Nachgewiesen r100/r101.)
- **IMX355 (noch offen, K.1g, Patch 0026):** Android-LWIS-Sequenz = Regler → **mclk** → reset
  (je 1 ms, 10 ms nach Reset); Mainline hatte **clk VOR den Reglern**. Reihenfolge angeglichen
  (`regulator_bulk_enable` → clk → reset). **Hat die Boot-zu-Boot-Flakiness NICHT behoben** –
  der Sensor liefert sporadisch keine Chip-ID (−6 „failed to find sensor"), obwohl in r98 ein-
  mal erfolgreich. Verifiziert: `gout_cmu_cis_clk1` = 24,576 MHz (Baum gesund), imx355 auf
  hsi2c_2 (10910000, richtig), avdd `cam_ldo1` 2,8–2,9 V konfiguriert, dvdd/dovdd 1,2/1,8 V.
  **Verdacht: MCLK-Gate-Enable am Pad / Sensor-Settling grenzwertig – braucht Instrumentierung
  (Scope auf MCLK/Reset/I²C), nicht per Remote-Build lösbar.** Weitere Kandidaten für die nächste
  Sitzung: (a) avdd fix auf 2,8 V setzen (min==max, `regulator-boot-on`) statt Bereich; (b)
  SLG51000 `op-mode`/`reg-init` (0x2300=0xA0, 0x2900=0xA0) wie Android nachziehen; (c) MCLK als
  pinctrl `mclk_on`/`off` toggeln wie LWIS; (d) Flakiness-Rate über mehrere Kaltstarts messen und
  ggf. mit Enable-Retry im imx355-Probe überbrücken.
**Pakete jetzt: pkgrel 101, Patches 0022–0026.** Kette bewiesen (r98), SLG51000 robust (REA),
IMX355-Sensor-Power-up marginal (Instrumentierung nötig).

## REA-Tiefendebug IMX355-MCLK (2026-10-19 Nacht, r102–r104) – deterministisch, nicht flaky
**Wichtig:** `imx355_get_hwcfg` (link-freq) läuft **VOR** power_on/identify → r98 hat den Sensor
**nie** erreicht (scheiterte an hwcfg). Der Sensor hat **nie** geantwortet; das −6 ist
**deterministisch** (8/8 Versuche). Root-Analyse der MCLK-Kette:
- **MCLK-Pad `gpp5-0` war UNCLAIMED** (K.1h: `pinctrl_pm_select_default_state` im imx355-power_on
  half nicht – der imx355-eigene default-State wird nicht angelegt). **K.1i: Pad am immer-aktiven
  hsi2c_2-Controller mit-gemuxt → Pad jetzt `function sensor-mclk2-fn-pins` (verifiziert).**
  Trotzdem −6.
- **DFTMUX-QCH-Pad-Gate** `DMYQCH_CON_DFTMUX_CMU_QCH_CIS_CLK1` (CMU_TOP+0x3008, **Bit0=ENABLE,
  Bit2=IGNORE_FORCE_PM_EN** – REA aus `soc-gs/.../cmucal-sfr.c`) ist in Mainline-clk-gs101
  **nicht als Takt modelliert**; Android schaltet ihn als `GATE_DFTMUX_CMU_CIS_CLK1`. **K.1j:
  beim cmu_top_init force-on (|0x5).** Trotzdem −6.
- **Race (2×, eng abgetastet über die ganze Probe): `gout_cmu_cis_clk1` + `dout_cmu_cis_clk1`
  enable_count bleiben 0** – die CIS_CLK1-Kette wird während der Probe **nicht eingeschaltet**,
  obwohl der Treiber `clk_prepare_enable(imx355->clk)` ruft und `clk_get_rate` 24,576 MHz liefert
  (= gout). **= kein MCLK am Sensor.** Warum die Aktivierung nicht greift (imx355->clk ≠ gout?
  enable_count-Tracking? DFTMUX-Pfad?), ist remote nicht mehr eindeutig zu klären.

**Ehrliche Grenze:** Energie-/Takt-/Reset-/Pinmux-Pfad sind alle korrekt eingerichtet und
einzeln verifiziert; der Sensor antwortet trotzdem nicht, und die Taktaktivierung greift laut
Race nicht. Das braucht jetzt **Instrumentierung** (Scope/Logic-Analyzer auf dem MCLK-Pad gpp5-0:
liegt 24,576 MHz an? auf Reset gpp4-2 und auf I²C hsi2c_2) – nicht per Remote-Build-Zyklus lösbar.
Nächste konkrete Fäden: (1) warum `clk_prepare_enable` gout nicht hochzählt (ggf.
`clk_summary` live während erzwungen-gehaltener Probe, oder imx355-Clock-Handling per
devm_v4l2_sensor_clk_get prüfen); (2) DFTMUX-Gate sauber als Mainline-Takt modellieren + als
2. Clock an imx355 hängen (Android nutzt ZWEI Takte); (3) MCLK am Pad messen.
**Pakete: pkgrel 104, Patches 0022–0029.** SLG51000 bleibt der bestätigte REA-Gewinn. Nötige Fakten/Fixes (K.1-Finalisierung):
1. **s2mpg11-GPIO-Hogs verifizieren** – treiben sie CTRL2/CTRL3 (0x99/0x9A) wirklich? Evtl.
   gpio-regmap-Writes über ACPM prüfen/robuster machen; ggf. pu/buck/bb statt Hog als
   `regulator-fixed` mit `gpio=` + `enable-active-high` modellieren, oder im slg51000-DT.
2. **Reihenfolge/Settling**: slg51000 erst proben, wenn s2mpg11-GPIO + Hogs sicher stehen
   (Probe-Reihenfolge/Delay); ggf. Enable-Retry.
3. Danach: v4l-subdev da → `v4l2-ctl --all`, dann **K.2 CSIS+D-PHY**.

**Pakete:** pmaports `local/e2-aoc` **pkgrel 99**, Patches 0022 (DT imx355), 0023 (gpio-s2mpg11 +
s2mpg11_gpio/cs/hogs), 0024 (imx355 24.576 MHz + reset ACTIVE_LOW + link-freq). Kernel-Branch
`k1-kamera` (linux/ Baurechner). Repo-Referenz: `docs/kamera/gpio-s2mpg11.c`,
`docs/kamera/gs101-oriole-camera-k1.dtsi`. **Handy: RAM-Boot r99; geflasht r82.**

## Durchbruch SLG51000 + Versorgung (2026-10-19 23:00–23:35, r108–r110, GEFLASHT)
Mehrere Blocker gelöst, imx355 probt jetzt **vollständig** – `−6` bleibt aber.

**1. SLG51000-Latch = Kaltstart-Problem (bestätigt).** Das `−110 Failed to read voltage range of
ldo1 / Failed to init regulator` ist der dokumentierte Latch. **Nur ein echter Kaltstart (Handy
ganz aus → ~10 s → an) löst ihn** – warme Neustarts/RAM-Boots **nicht**, auch **manuelles
GPIO-Low** aller Enable-Leitungen (cs/bb/buck/pu per gpiod, `scripts`-Test) **nicht**. Treiber-
Reihenfolge ist korrekt (pu→bb→buck→cs→10 ms→Registerlesen). Nach Kaltstart probt slg51000 sauber.

**2. slg51000 wurde nie autogeladen (Bug, behoben K.1n/Patch 0031).** Mainline-`slg51000-regulator`
hatte nur `i2c:`-Alias, das DT-Gerät aber `of:…Cdlg,slg51000`-Modalias → udev lud es nie; in r107
lief es nur dank manuellem `modprobe`. Fix: `of_device_id` + `MODULE_DEVICE_TABLE(of)`.

**3. ldo_dummy = ldo7 (behoben K.1o/Patch 0032).** Androids Frontsensor nutzt `ldo1` (2,8 V avdd)
+ `ldo_dummy`. **`SLG51000_LDO_DUMMY_VSEL == SLG51000_LDO7_VSEL == 0x3100`** (in BEIDEN Headern) –
„ldo_dummy" ist nur ein Alias für ldo7 (1,2 V). Der Mainline-Treiber kennt ldo7 (ldo1–7), aber
kein ldo_dummy → mein erster DT-Knoten `ldo_dummy` wurde nie registriert (imx355 deferred ewig
„could not get regulators"). Fix: **`dvdd-supply = <&slg51000_ldo7>`** + ldo7-Subknoten (1,2 V).
(Offen: Androids ldo_dummy nutzt Enable-Bit 7, Mainline-ldo7 Bit 6 bei gleichem VSEL 0x3100 – ob
die physische 1,2-V-Schiene an Bit 6 oder Bit 7 hängt, ist ungeprüft.)

**4. Ergebnis r110 (nach Kaltstart): imx355 probt vollständig, bleibt bei −6.**
- slg51000 gebunden; Regler registriert: `cam_ldo1_2v8` (2900 mV), `cam_ldo7_1v2` (1200 mV),
  `cam_dovdd_1v8` (1800 mV, virtueller always-on). imx355 **nicht mehr deferred** → Regler-Kette
  komplett, enable (ldo1+ldo7) hat laut Probe-Verlauf geklappt (kam bis zum Chip-ID-Lesen).
- **MCLK-Kette vollständig bestätigt:** `clk_summary` zeigt `gout_cmu_cis_clk1`
  **enable_count=1, 24 576 000 Hz** (nur CIS_CLK1 an, dank CLK_IS_CRITICAL auf gout);
  Register-Dump `gate(0x2038)=0x200000` (Bit21), `dftmux(0x3008)=0x7`; **Pad gpp5-0 gemuxt**
  (`function sensor-mclk2-fn-pins`, Owner 10910000.i2c). Die frühere „Race"-Beobachtung
  (enable_count=0) ist damit **widerlegt/überholt** – mit CLK_IS_CRITICAL zählt gout = 1.
- `imx355 0-001a: Error reading reg 0x0016: -6 / failed to find sensor: -6` (deterministisch).

**5. Manuelles I2C-Poken ist eine Sackgasse.** Direkter i2c-dev-Zugriff auf den SLG (Bus 1 @0x75):
Lesen von `MATRIX_CONF_A` (0x110d) klappt (=0x00), **Schreiben auf `LDO1_VSEL` (0x2000) timeoutet**
(−110) – der Chip gibt Register-Bänke nur im richtigen Zustand frei; der Kernel-Regmap-Weg
funktioniert, Roh-i2c-dev nicht. Sensor-Direktprobe damit nicht machbar.

**Verbleibende Verdächtige (remote nicht lösbar):**
- **MCLK physisch**: Register + Pad korrekt, aber ob 24,576 MHz physisch am gpp5-0 anliegt →
  **Scope/Logic-Analyzer** nötig.
- **dovdd physisch**: `cam_dovdd` ist nur ein virtueller `regulator-fixed`; wenn die reale
  1,8-V-I/O-Schiene (Sensor-I2C hängt daran) **nicht** board-always-on ist, bleibt I2C tot → −6.
  (Android listet keine 3. Schiene → vermutlich always-on, aber ungeprüft.)
- **ldo7 Enable-Bit 6 vs. Androids ldo_dummy Bit 7** (siehe Punkt 3) – ggf. ldo_dummy mit
  `dlg,op-mode=4` + Treiber-Port (enum/regls_desc) sauber nachziehen.
- **Reset-Settling** nach dem Lösen länger.

**Nächste konkrete Schritte (morgen):**
1. MCLK am gpp5-0 messen (Scope) – die eine offene Ja/Nein-Frage.
2. Reale 1,8-V-dovdd-Schiene auf oriole identifizieren/einschalten (statt virtuell).
3. ldo_dummy (Bit 7) echt portieren, falls ldo7/Bit 6 nicht die richtige Schiene ist.

**Pakete:** pmaports `local/e2-aoc` **pkgrel 110**, Patches 0022–0032 (neu: 0030 dvdd→ldo_dummy,
0031 slg51000-Autoload, 0032 dvdd→ldo7). Kernel-Branch `k1-kamera` (Commits …K.1m/n/o).
**Handy: r110 GEFLASHT** (boot_a+vendor_boot_a, erster Kamera-Flash; Kaltstart nötig, um SLG zu
entlatchen). Kaltstart-Testskripte im Scratchpad (nicht im Repo).

## K.1p: Stock-DT zeigt op-mode 4 + ldo_dummy Bit 7 (2026-10-20, Baurechner)
**Quelle:** `stock/oriole-cp3a.261005.002.a1/dtbo.img` entpackt (18 Einträge, `dtc`), Eintrag 0
„Oriole DVT“ (EVT/Proto 1.1 gleich, nur Proto 1.0 hat op-mode 1). Die Spike-Annahme „ldo_dummy =
Alias ldo7“ war falsch:
- SLG51000 `dlg,op-mode = <4>` (CONTROL_REG), `dlg,reg-init = <0x2300 0xa0 0x2900 0xa0>` (nur LDO3/6).
- In op-mode 4 registriert Googles Treiber eine **achte Schiene `ldo_dummy`**: Enable =
  **MATRIX_CONF_A Bit 7** (Enum-Index 7), VSEL-Register 0x3100 (= ldo7), und
  `set_voltage_sel` ist ein **No-op** → Android lässt alle Spannungen auf OTP.
- OTP laut unserem Boot-Log: ldo1 **3,05 V** (`Bringing 3050000uV into 2900000…`), 0x3100 **1,8 V**
  (`Bringing 1800000uV into 1200000…`). Proto-1.0-`reg-init` bestätigt: `0x2000 0x82` (3,05 V),
  `0x3100 0x3c` (1,8 V).
- IMX355 (`sensor@1`, hsi2c_2 0x1a): `ldo1` + `ldo_dummy`, Clocks `CIS_CLK1` +
  `GATE_DFTMUX_CMU_CIS_CLK1`, Power-up `ldo1` →1 ms→ `ldo_dummy` →1 ms→ `mclk_on` →1 ms→ `reset`
  →10 ms; Power-down umgekehrt, je 1 ms.
- **Unser r110 wich dreifach ab:** Bit 6 (ldo7) statt Bit 7, 0x3100 auf 1,2 V gezwungen statt 1,8 V,
  ldo1 2,9 V statt 3,05 V.

**Fix K.1p (Kernel `d48fdaa5b`, Patch 0033, pkgrel 111):** slg51000 registriert `ldo_dummy`
(Bit 7, VSEL 0x3100, nur wenn im DT), DT: dvdd → `ldo_dummy` 1,8 V, ldo1 3,05 V (= OTP, kein
Schreibzugriff nach Kaltstart), ldo7-Knoten entfernt; imx355 schaltet die Regler einzeln mit 1 ms
Abstand ein (statt `regulator_bulk_enable`).

**Nebenbefund:** Nach ~8 h mit s2idle-Zyklen antwortet der SLG51000 per i2c-dev nur noch jedes zweite
Mal, die LDO-Bank (0x2000…) gar nicht → vermutlich wieder gelatcht (Suspend schaltet die
s2mpg11-Enable-Leitungen ungeordnet?). Später prüfen: SLG51000 im System-Suspend.
