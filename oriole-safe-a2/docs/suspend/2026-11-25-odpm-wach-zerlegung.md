# Wachstrom bei Display aus nach PMIC-Schienen (ODPM) – 2026-11-25

Kernel r272, Gerät r36. CPD und SICD im Betrieb sind an, das Display ist aus, WLAN verbunden und im Suspend-Modus. Gemessen wurde mit `tools/odpm/odpm.py`, je Satz 60 s. Werte sind die Ausgangsleistung der Schiene in mW. Kanäle unter 1 mW sind weggelassen. Die Messer haben Offsets von etwa 1–3 mW; BB_HLDO ist nicht belastbar (Zerlegung vom 24.11.).

## Größte Posten

| Schiene | wach | deep (24.11.) | Bemerkung |
|---|---|---|---|
| S9M_LLDO3 (Buck, speist LDOs) | **220** | 4 | Eingang u. a. für L3M/L4M (vermutet) |
| **L3M** („IO“, 0,725–1,3 V, Android `always-on`, `SEC_OPMODE_SUSPEND`) | **120–123** | 0,6 | unabhängig von USB (HSI0 aus: 120,5) |
| **L4M** („IO“, 1,6–1,95 V, wie L3M) | **65** | 0,3 | unabhängig von USB |
| S7S_MLDO (Buck, speist LDOs) | 135 (USB ab), 217 (USB an) | 16 | mit USB +80 mW für L8M/L9M/L7M |
| S6S_LLDO4 | 39–48 | 16 | |
| S8M_LLDO2 | 18–43 | 12 | |
| L2M_ALIVE (DDR, 1,8 V) | 37,5 | 9,0 | |
| S3S_LLDO1 | 17–29 | 7 | |
| L15M_VDD_SLC_M | 18 | – | |
| S1M_VDD_MIF / S5M_VDD_INT | 15–18 / 15–19 | 3,6 / – | |
| L8S_UFS_VCCQ | 7–13 | 3,6 | |
| L12M_VDD_CPUCL0_M | 8 | – | |

Nur mit USB: L8M_USB 57, L9M_USB 62, L7M_VDD_HSI 17, L10M_USB 7 mW. Bei Kabel ab sind sie aus (HSI0).

## Folgerung und nächste Schritte

- **L3M und L4M (zusammen ~185 mW Ausgang, ~220 mW an LLDO3) sind der größte Einzelposten im Wachzustand.** Das sind laut Android-DT die IO-Versorgungen des SoC. Androids Bezugswert für den wachen Leerlauf (`cpu.idle` 28,6 mA ≈ 110 mW am Akku) liegt unter diesem einen Posten. Entweder zieht Android hier deutlich weniger, oder `cpu.idle` meint etwas anderes. Zuerst klären, was an L3M/L4M hängt:
  - REA der Versorgungszuordnung, Schaltplan-Namen im Android-DT, `subsys-name = "IO"`.
  - Messen, ob L3M mit CPU-Last, UFS-Zugriffen, WLAN-Verkehr oder MIF-Stufe skaliert.
  - Androids Schienenwerte (`dumpsys powerstats` bzw. ODPM-iio unter Stock) zum Vergleich, falls je ein Android-Lauf möglich ist.
- Messhilfe: `scripts/odpm-ab.sh <Satz>` (USB nachgestellt ab, 60 s, Protokoll `/var/tmp/odpm-ab.log`).

## Nachtrag 19:00 – woran L3M/L4M hängen

- **WLAN an/aus:** keine Änderung (L3M 124,4 gegen 124,7 mW, L4M 65,3 gegen 65,2 mW). Weder WLAN-PCIe noch USB (siehe oben) hängen daran.
- **UFS-Lesen** (`dd` von `/dev/sda`, 20 s): L3M 124 → **192 mW**, L4M 65 → 76 mW, L8S_UFS_VCCQ 11 → 495 mW, S9M_LLDO3 221 → 305 mW. Die UFS-PHY hängt also (auch) an L3M.
- **UFS im Leerlauf:**
  - Der Port nutzt Clock-Gating mit Hibern8 (150 ms, `UFSHCD_CAP_HIBERN8_WITH_CLK_GATING`). Auto-Hibern8 meldet er als „Not supported“.
  - Die SCSI-LUs stehen auf `power/control=on`, eine UFS-Runtime-PM gibt es also nicht.
  - ~~Android nutzt Auto-Hibern8~~ **falsch, korrigiert 2026-11-27:** Androids Treiber kann Auto-Hibern8 (`ah8_ahit`), schaltet es aber nur mit der DT-Eigenschaft `samsung,support-ah8` ein. Die fehlt im Stock-Gerätebaum (`vendor_boot.img` aus CP3A.261005.002.A1) und in allen 18 Overlays der `dtbo.img`. Auf dem Pixel 6 gilt deshalb wie im Port: `UFSHCD_CAP_CLK_GATING | UFSHCD_CAP_HIBERN8_WITH_CLK_GATING`, 150 ms. Einstellungen zur Runtime-PM fehlen dort; der Suspend-Rückruf zieht wie im Port die Reset-Leitung und schaltet die PHY ab.
  - Der Ruhewert von L3M dürfte bei Android deshalb ähnlich liegen. Belegt ist das nicht.
- **Offen:**
  - Was den Ruhewert von L3M (124 mW) ausmacht, wenn UFS ruht.
  - ~~Ob Auto-Hibern8 wie bei Android messbar spart~~ entfällt (Android nutzt es auf gs101 nicht, siehe Nachtrag 2026-11-27).
  - Androids Werte je Schiene zum Vergleich (Stock-ODPM).


## Nachtrag 2026-11-27 – UFS ist wie bei Android, L3M hängt nicht am UFS-Leerlauf

- **Androids UFS-Einstellungen auf dem Pixel 6 (aus dem Factory-Image CP3A.261005.002.A1):**
  - Kein Auto-Hibern8: `samsung,support-ah8` fehlt im Gerätebaum und in allen Overlays, also `ah8_ahit = 0` und `UFSHCD_CAP_HIBERN8_WITH_CLK_GATING`.
  - `init.storage.rc`: `clkgate_enable 0` beim Start, `1` ab `default_storage_mode` (nach `sys.boot_completed`), `wb_on 0`. Keine Runtime-PM der LUs (`UFSHCD_CAP_RPM_AUTOSUSPEND` fehlt, die SCSI-Geräte bleiben `forbid`).
  - Beim Hibern8-Eintritt schreibt die CAL die Tabelle `post_h8_enter` in die PHY und stoppt die HCI-Takte (`HCI_CLKSTOP_CTRL`). Mainline macht dasselbe: `phy-gs101-ufs.c` enthält `tensor_gs101_post_h8_enter`/`pre_h8_exit` mit denselben Registern und Werten (Wortadressen ×4 = Androids Byte-Offsets), `exynos_ufs_post_hibern8` stoppt die Takte.
  - Der Regler L3M ist bei Android gleich eingestellt (`regulator-always-on`, `regulator-initial-mode = 1`, `subsys-name = "IO"`).
  - **Ergebnis: Die UFS-Energieverwaltung des Ports entspricht Android.**
- **UFS im Leerlauf (r272, Display aus, Tracepoints `ufshcd_clk_gating`/`ufshcd_command`):**
  - In 30 s 152 Befehle (WRITE_10 und SYNC über Kernel-Worker).
  - In 60 s nur 5–6 Weckungen aus dem Gating: Journal, Zeitsync, Writeback, 2 jbd2-Commits. Danach jeweils nach ~150 ms wieder Hibern8.
  - UFS ist damit unter 2 % der Zeit wach. Selbst mit den +68 mW beim Dauerlesen erklärt das nur 1–2 mW, **nicht den Ruhewert von L3M (124 mW)**.
- **Speichertakt (`scripts/mif-l3m.sh 60 2`, USB ab):** Ohne SSH-Last steht MIF 59–60 von 60 s auf 421 MHz, mit und ohne CPU-Kopplung (`gs101_mif.cpu`). L3M 117–120 mW in allen vier Fenstern. **L3M hängt nicht am Speichertakt.** MIF 16 mW, INT 16 mW, VDD2H/VDDQ/VDD2L zusammen ~19 mW, SLC 15 mW. Die 3172 MHz beim Ablesen per SSH löst die SSH-Sitzung selbst aus.
- **s2idle gegen wach (`scripts/odpm-s2idle.sh`, Lader aus, USB ab):** Im s2idle sind alle Treiber suspendiert (UFS-Link und -PHY aus, WLAN-Link aus), MIF bleibt an, SICD läuft in der Schlafschleife.

| Schiene | wach 60 s | s2idle 72 s | s2idle 247 s |
|---|---|---|---|
| L3M | 118,1 | 112,8 | 113,8 |
| L4M | 64,9 | 61,1 | 62,8 |
| S9M_LLDO3 | 139,1 | 133,6 | 134,5 |
| S7S_MLDO | 135,5 | 130,7 | 132,4 |
| S6S_LLDO4 | 37,4 | 33,9 | 32,8 |
| S8M_LLDO2 | 20,4 | 19,9 | 19,8 |
| S3S_LLDO1 | 18,5 | 18,2 | 18,1 |

  Akku im s2idle: 8 mAh in 247 s ≈ 117 mA. **Die IO-Schienen fallen im s2idle nur um 4–5 mW.** Ihre Last hängt also an keinem Treiber-Gerät, sondern am SoC selbst, und verschwindet erst in SLEEP (deep).
- **SICD an gegen aus (`scripts/sicd-strom.sh 60 2 1`):** L3M 119,2/118,0 mW gegen 120,2/120,2 mW, L4M unverändert (SICD 87 % der Zeit). Der SoC-Teil von SICD (`sicd_soc` zählt) erreicht die IO-Schienen nicht.
- **Verbraucher laut Mainline-Gerätebaum** (`gs101-pixel-common.dtsi`): L3M = Analogversorgung MIPI CSI/DSI und PLLs von CPUCL, SHARED, TPU, UFS; L4M = Analogteile von MIPI CSI/DSI, UFS, OTP, Temperatursensoren (TS_SUB, TS_TOP), XOTP. S9M_LLDO3 (~1,0 V) speist L3M (139 mA).
- **Signalwahl als möglicher Unterschied zu Android:** Mainline legt L3M, L4M und L6M per `samsung,ext-control` auf `PWREN_MIF` (fällt nur mit MIF ab, also nur in SLEEP). Android schreibt PCTRLSEL nie; es gilt der Bootloader-Wert. Folgt L3M dort einem Signal, das schon im SICD abfällt, wäre das der Unterschied. Kernel r273 protokolliert die vorgefundenen PCTRLSEL-Werte aller ext-control-Schienen (RAM-Test).

## Nachtrag 2026-11-30 – Strom bei eingeschaltetem Display, PHY-Isolation, PCTRLSEL offen

- **Display an, ruhend** (`scripts/display-strom.sh`, r281 + Gerät r41, USB nachgestellt ab, Lader aus, dunkler
  Sperrbildschirm, je 30 Proben `current_now` 1×/s, zwei Runden): Helligkeit 10/400/2047 ohne Hibernation
  239–261 / 227–250 / 248–265 mA, mit Hibernation (`pd_keep=0`) 196–213 / 239–266 / 246–252 mA. Mittel ohne
  248 mA, mit 236 mA – der Unterschied liegt im Rauschen (Streuung je Abschnitt ±35–150 mA). Die Helligkeit
  wirkt bei dunklem Bild kaum (OLED).
- **Androids Modell** (`power_profile`): `cpu.suspend` 10 + `cpu.idle` 28,6 + `screen.on` 98 mA ≈ **137 mA** bei
  kleinster Helligkeit (IdlePowerCalculator rechnet `cpu.idle` zusätzlich zu `cpu.suspend`). Abstand ≈ 100 mA –
  derselbe Abstand wie im wachen Leerlauf bei Display aus; er liegt also am SoC-Grundverbrauch, nicht an der Anzeige.
- **PHY-Isolation in der PMU** (nur lesend, `scripts/pmu-reg-lesen.sh`, Display aus, Kabel steckt): Offsets aus
  Androids Gerätebaum – 0x3eb0 USB = 3, 0x3eb4 USB-DP = 1 (Kabel steckt), 0x3eb8 DSI = 0, 0x3ebc CSI = 0, 0x3ec0
  PCIe0 (Modem) = 0, 0x3ec4 PCIe1 (WLAN, Link gerade aus) = 0, 0x3ec8 UFS = 1, 0x3e80 Taktausgang NFC = 0. **Keine
  unbenutzte PHY ist offen** – als Ursache des L3M/L4M-Grundwerts ausgeschlossen.
- **PCTRLSEL bleibt der Hauptverdacht:** Mainline legt L3M/L4M/L6M auf `PWREN_MIF` (Commit 862529843fb0 ohne
  Begründung). Androids ABL schreibt PCTRLSEL nicht (Dekompilat: Lesezugriffe auf PMIC-Register 0x10e/0x10f/0x203…,
  keiner auf 0x1b3–0x1c6), Android selbst auch nicht – es gelten die OTP-Werte des PMIC. Wählt die OTP für L3M/L4M
  ein Signal, das schon im SICD abfällt (`AP_ACTIVE_N` oder `PWREN`), spart Android dort die ~180 mW der IO-Schienen
  (SICD 87 % der Zeit ⇒ ~40 mA). Belegbar nur mit einem echten Kaltstart (Aus/An): r273+ protokolliert die
  vorgefundenen Werte vor dem Schreiben (`dmesg | grep PCTRLSEL`); bisher gab es nur Warmstarts (PMIC behält die vom
  Port geschriebenen Werte).

## Nachtrag 2026-11-30 14:20 – fällt im SICD ein PMIC-Signal? PLLs, DVFS bei Display an

- **SICD an gegen aus mit eigener Kanalwahl** (`sicd-strom.sh 40 2 "m:B4,L12,L15,L3,L4,B9,L2,L6 s:B3,B7,B6,B4,B10,L2,L8,BB"`,
  USB ab, Display aus, SICD 80 %; das Skript stellt die Schalter jetzt auf den Ausgangsstand zurück statt auf 0):

  | Schiene | Steuersignal (Port) | SICD an | SICD aus |
  |---|---|---|---|
  | S4M_VDD_CPUCL0 | Freigabe PWREN | 12,3 / 11,4 | 18,1 / 18,5 |
  | L12M_VDD_CPUCL0_M | Freigabe PWREN | 5,9 / 5,7 | 7,2 / 7,1 |
  | L15M_VDD_SLC_M | Spannungswahl AP_ACTIVE_N (DCTRLSEL7 = 0x50) | 15,1 / 14,7 | 14,8 / 14,7 |
  | S3S_LLDO1 | Spannungswahl AP_ACTIVE_N (DCTRLSEL2 = 0x05) | 14,9 / 14,4 | 14,5 / 14,6 |
  | L3M / L4M | Freigabe PWREN_MIF | 118,9 / 65,1 | 119,6 / 65,2 |
  | S9M_LLDO3 / S7S_MLDO | – | 146 / 117 | 149 / 118 |

  PMIC-Register (regmap-debugfs, nur lesend): BUCK3S `OUT1` 0x6c (≈ 0,98 V) ≠ `OUT2` 0x56 (≈ 0,84 V), LDO15M
  `CTRL1` 0x24 ≠ `CTRL2` 0x1b – die Spannungswahl hätte also sichtbar gewirkt. **Weder PWREN noch AP_ACTIVE_N fällt in
  unserem SICD ab** (PWREN-Schienen sinken nur um die Last der abgeschalteten Kerne, nicht auf ~20 %). Ein Signal, an dem
  L3M/L4M im Leerlauf abfallen könnten, ist damit nicht in Sicht; die PCTRLSEL-Erklärung des Abstands wird
  unwahrscheinlich (der Kaltstart-Test bleibt als Gegenprobe sinnvoll, ist aber kein starker Hebel mehr).
  Offen bleibt, ob Androids SICD AP_ACTIVE_N senkt (Android schaltet die SLC-Spannungswahl im Betrieb auf
  AP_ACTIVE_N – das spräche dafür; dann fehlte unserem SICD ein Teil, der nicht in den CAL-Tabellen steht, sondern in
  der APM-Firmware `SOC_SICD_DOWN`).
- **PLLs in CMU_TOP** (`scripts/pll-top.py`, nur lesend; Steuerregister ist bei gs101 PLL_CON3, CON0 nur MUX_SEL):
  SHARED0–3 an und eingerastet (2132/1860/799/664 MHz), **SPARE an, nicht eingerastet** (2396 MHz). Mainline kennt
  PLL_SPARE nicht (Bootloader-Zustand); bei Android gehört sie zu `cmucal_vclk_blk_top` und bleibt ebenso stehen –
  kein Unterschied.
- **DVFS bei Display an** (`dvfs-stand.sh`, Firmware-Buchführung): MIF 421 MHz (tiefste Stufe), INT 200 MHz, DISP 400 MHz.
  DISP stellt im Port niemand ein (Bootloader-Stufe); Android rechnet sie per BTS aus der Pixelrate. Wirkt nur auf
  VDD_INT (~16 mW) – kleiner Posten, als „wie Android“-Punkt vorgemerkt.
- **Leerlauf-Aktivität** (Display aus, Kabel, SSH offen): ~220 IRQ/s, davon `mct_tick0` 73/s, IPIs 43/s (überwiegend
  entfernte Weckungen `ttwu_queue_wakelist`, 12/s `generic_exec_single`), I²C 10d50000 5/s. SICD dennoch 80–87 %;
  mehr Ruhe brächte nur wenige mW (SICD spart insgesamt ~21 mW).
- **Stand der Einordnung:** Die Anzeige selbst kostet etwa so viel wie bei Android (Display an minus aus ≈ 90–100 mA,
  Android `screen.on` 98 mA). Der Abstand liegt im wachen Grundverbrauch (Port ~150 mA, Androids Modell
  `cpu.suspend + cpu.idle` = 38,6 mA); größter Posten bleiben die IO-Schienen (L3M/L4M ≈ 185 mW, an den Bucks
  ≈ 265 mW), deren Last am SoC hängt. Ohne Stock-Messung lässt sich nicht klären, ob Android dort weniger zieht oder ob
  `cpu.idle` den Zustand anders erfasst.
- **DISP-DVFS gemessen (14:30, `scripts/disp-dvfs-strom.sh`, Display an, Hibernation aus, USB ab, Lader aus, je 35 s,
  zwei Runden):** DISP 400 → 200 MHz (über `tools/dvfsrate`, Weg über die ACPM-Firmware, DECON-Timeouts 0):
  S5M_VDD_INT 18,1/17,9 gegen 18,0/18,1 mW, S7M_VDD_INT_M 10,5 mW unverändert, MIF 34–38 mW ohne Zusammenhang;
  Akku 304/278 mA (400) gegen 281/250 mA (200) – fällt mit der Zeit, nicht mit der Stufe. **Keine messbare Wirkung**
  (bei stehendem Bild ruht der DPU-Takt ohnehin, die Spannung von VDD_INT ändert sich nicht). Androids BTS
  (`dfs_lv` 664…134 MHz, für 1080×2400@60 mit einem Fenster ≈ 90 MHz → 134 MHz) bleibt deshalb **bewusst nicht
  nachgebaut**: kein Stromgewinn, nur Unterlaufrisiko bei Mehrfensterlast. Nebenbei: Display an hebt L3M
  119 → 131 mW und L4M 65 → 72 mW (DSI-PHY).

## Nachtrag 2026-11-30 21:15 – Android-Messwert, woran L3M nicht hängt, vollständige Bilanz wach

- **Gemessener Android-Bezugswert** (Notebookcheck-Test des Pixel 6, Android 12, Akkulaufzeit „Idle ohne WLAN,
  minimale Helligkeit“): 33 h 40 min mit 4614 mAh ⇒ **Ø ≈ 137 mA bei eingeschaltetem Display**. Energieaufnahme am
  Netzteil Idle 0,68 / 1,0 / 1,02 W (min/mittel/max), Standby 0,06 W. Das deckt sich mit Androids Modell
  (`cpu.suspend` 10 + `cpu.idle` 28,6 + `screen.on` 98 = 136,6 mA). Der Abstand bei Display an (Port ~240 mA) ist damit
  gemessen, nicht nur aus dem Modell geschätzt. Androids Wert bei Display aus und wachem Gerät (Modell 38,6 mA) ist nicht
  gemessen und wirkt zu niedrig: Allein MIF/INT/SLC/DRAM auf der tiefsten Stufe (421/200 MHz) kosten bei uns ~75 mW an den
  Bucks, und diese Stufen sind bei Android dieselben.
- **Spannungen** (sysfs): L3M 0,85 V (120 mW ⇒ ~141 mA), L4M 1,80 V (65 mW ⇒ 36 mA), L6M 1,20 V.
- **L3M hängt nicht am Speichertakt und nicht am CPU-Takt** (`scripts/l3m-last.sh`, USB ab, Display aus, je 30 s, zwei
  Runden): 119–124 mW in allen Abschnitten – ohne Last bei MIF 421 MHz, mit einem Kern unter Dauerlast und MIF 421 MHz
  (S4M_VDD_CPUCL0 15 → 303 mW) und mit derselben Last und MIF 3172 MHz (S1M 17 → 75 mW, VDD2H 8 → 36 mW, VDDQ 6 → 28 mW,
  L6M_PLL 0,6 → 3,4 mW). L4M bleibt bei 65 mW. Die SoC-seitige DDR-PHY und die CPU-PLLs scheiden als Ursache aus.
- **Die CSI-PHYs hängen nicht dauerhaft an** (`scripts/l3m-kamera.sh`, USB am Kabel): Ruhewert L3M 126,2 → 126,1 → 126,3 mW
  vor und nach je drei Bildern der Front- (IMX355) und Hauptkamera (GN1), L4M 65,3 → 65,5 mW. Während des Streams steigt L3M
  (+34 mW gemittelt über das Fenster). Damit sind alle schaltbaren Verbraucher auf L3M/L4M laut Gerätebaum geprüft (DSI,
  CSI, UFS, Speicher, CPU-PLLs); keiner erklärt den Ruhewert. Übrig bleiben die PLLs in CMU_TOP und die TMU/OTP-Analogteile
  (L4M) – deren Zustand gleicht Android (PLL-Prüfung 14:20).
- **Vollständige Bilanz wach, Display aus** (`scripts/odpm-wach-alle.sh`, USB ab, Lader aus, je 40 s; Akku 109–119 mA
  bei 99 % ≈ 4,35 V ≈ 480 mW): Buck-Ausgänge zusammen ≈ **444 mW** (BB_HLDO ausgenommen, Messer mit ~180 mW Offset) – mit
  Wandlerverlusten deckt das den Akkustrom fast vollständig, außerhalb der PMICs bleibt wenig.

  | Buck | mW | wesentliche Lasten |
  |---|---|---|
  | S9M_LLDO3 | 145 | L3M 120 (Mainline-DT nennt `vinl3m` = buck8m; nach den Messwerten speist S9M L3M) |
  | S7S_MLDO | 118 | L4M 65, L2M_ALIVE 22,5, L8S_UFS_VCCQ 7–13 |
  | S6S_LLDO4 | 35 | L15M_SLC 15,6, L2S_AOC_RET 8,7, L12M_CPUCL0_M 4,5, L1S_G3D_M 1,8 |
  | S8M_LLDO2 | 21–25 | L1M_ALIVE 5, PCIe-LDOs ~2, Rest offen |
  | S3S_LLDO1 | 14–18 | |
  | S1M_VDD_MIF / S5M_VDD_INT / S7M_VDD_INT_M | 15–17 / 14–15 / 7–9 | |
  | S9S_VDD_AOC | 15 | AoC (+ L2S_AOC_RET 8,7) |
  | S4M/S3M/S2M/S6M (CPU) | 10 / 7,3 / 4 / 4,8 | |
  | S4S_VDD2H / S5S_VDDQ / S10S_VDD2L | 7 / 4,5 / 6,7 | |
  | übrige (S10M, S1S, S2S, SA, SD) | ~9 | |

  L3M und L4M kosten samt Speiser und Wandlerverlusten am Akku ≈ 250 mW ≈ 65 mA (bei 3,85 V) – der größte Einzelposten,
  aber ihre Last hängt an nichts, was wir schalten können.
- **Display an, nach Schienen** (`scripts/odpm-display-an.sh`, Helligkeit 10, Hibernation aus, USB ab, Lader aus, vor jedem
  Satz Display aus/an): Akku 214–275 mA. Zuwachs gegen Display aus an den Bucks nur ≈ +190 mW: SA (Panel-VDDI) +58,
  S1M_VDD_MIF +20 und S4S_VDD2H +17 (MIF 5–8 von 40 s über 421 MHz), S4M_CPUCL0 +19, S9M +20 (L3M +11 = DSI), S7S +17
  (L4M +7), S6S +14, L22M_DISP_VCI +13, S2S_G3D +7, S5M_INT +6, S1S_CAM +5, PCIe1-LDOs +6 mW.
- **Externe Messkanäle wie Android** (`tools/odpm/odpm.py`, Kanäle `m:VC1–VC3`, `s:VC4–VC6`; Androids `external_rail` mit
  Shunt, Auflösung nach `odpm-whi.c` 83,718/Shunt[µΩ] mW/LSB, Abtastung 30,5 Hz): **VSYS_PWR_DISPLAY** (Display-PMIC,
  OLED-Versorgung) 0,03 mW bei Display aus, **188 mW** bei Display an; **VSEN_C5** – in Androids Gerätebaum „NC“, aber
  kommentiert „WLAN-BT on O6“ – 3,1 mW (Display aus, WLAN im Suspend-Modus) bzw. 14,5 mW (Display an);
  VSYS_PWR_MODEM/RFFE/MMWAVE 0 (Modem stromlos). Das Display kostet also samt Panel-VDDI und VCI ≈ 260 mW ≈ 68 mA, mit
  der SoC-Mehrlast ≈ 100 mA – so viel wie Androids `screen.on` (98 mA). **Der Abstand zu Android liegt vollständig im
  wachen Grundverbrauch bei Display aus** (Port ≈ 111 mA bei 4,35 V); dessen größter Posten bleiben L3M/L4M.

## Nachtrag 2026-11-30 22:10 – AoC-Schienen: Startzustand bis zum ersten Schlaf (Messhinweis)

- Nach einem frischen Start ziehen die AoC-Schienen bis zum ersten Systemschlaf deutlich weniger: S9S_VDD_AOC ~4,5 mW
  (3–5 mA), L2S_VDD_AOC_RET 4,9 mW bei **0,6375 V** (LDO2S CTRL2 0x1b). Ab dem ersten deep und dann dauerhaft: S9S
  ~18,4 mW (22–24 mA), L2S 9,5 mW bei **0,75 V** (CTRL1 0x24) – zusammen ≈ +18 mW (≈ 5 mA am Akku).
- Die Registerbänke beider PMICs sind vor und nach dem Schlaf identisch (`scripts/pmic-schlaf-diff.sh`); es wechselt das
  externe Wahlsignal zwischen den beiden Spannungsregistern. AP_ACTIVE_N ist es nicht (S3S/L15M schon vor dem ersten
  Schlaf auf der „aktiv“-Spannung). Die AoC-Firmware sieht sich vorher wie nachher auf V_UD (wach) bzw. V_UUD (Schlaf);
  erst nach dem ersten Schlafzyklus liefert der PMIC die zu V_UD passende Spannung. Android schläft kurz nach dem Start,
  sein Dauerzustand entspricht also „nach dem ersten Schlaf“ – **kein Fehler, kein Hebel**.
- **Für Messungen:** Werte direkt nach einem Neustart liegen beim AoC ~18 mW zu niedrig. Vergleichsmessungen erst nach
  mindestens einem Schlafzyklus (z. B. `rtcwake -m no -s 30; systemctl suspend`).

## Nachtrag 2026-11-30 22:40 – Rechnung zum Abstand, offene Hypothesen zu L3M

- **Rechnung** (Akkuleistung; Port bei 4,35 V, Android bei ~3,85 V Mittelspannung):
  - Android Display an, minimale Helligkeit (Notebookcheck): 137 mA ≈ 527 mW. Port: ≈ 1040 mW, davon Panel ≈ 260 mW
    (VSYS 188 + VDDI 60 + VCI 13). Selbst mit gleich viel Panel bleiben für Android ≈ 270 mW „Rest“ gegen ≈ 780 mW im Port.
  - Port Display aus: Bucks ≈ 444 mW, davon S9M (→ L3M) 145 und S7S (→ L4M, L2M) 118. Ohne diese beiden bleiben
    ≈ 181 mW an den Bucks (≈ 205 mW am Akku) – das ist schon mehr als Androids ganzes Modell für wach/Display aus
    (`cpu.suspend` + `cpu.idle` = 38,6 mA ≈ 150 mW). Der Abstand liegt also **nicht nur** an L3M/L4M; MIF/INT/SLC/DRAM
    (~75 mW auf der tiefsten Stufe), CPU (~30 mW), AoC (~24 mW nach dem ersten Schlaf), L2M (22 mW) wären bei Android
    zusammen schon so groß wie sein ganzes Modell. Entweder unterschätzt Androids Modell den Wachzustand, oder Android
    verbringt den wachen Leerlauf in einem Zustand, den der Port nicht erreicht (MIF bleibt bei uns im SICD an; laut
    ACPM-REA gibt der AP seine MIF-Anforderung im SICD in dieser Firmware nie ab).
- **Geprüft und ausgeschlossen als Ursache der L3M-Last:** MIF-Takt (421/3172 MHz), CPU-Takt/-Last, CSI-PHYs, DSI
  (isoliert), UFS (s2idle −5 mW), USB, WLAN, TPU/G3D/Multimedia-Domänen (aus, Androids `tpu_off` ist nur der
  Schaltbefehl), PLL_SPARE (bei Android ebenso an, nicht im Takt-Framework), Temperatur (+3 % bei Last ⇒ keine
  Leckstrom-dominierte Last). Last ab dem ersten Messpunkt nach dem Start.
- **Offene Hypothesen (nur noch per Quellen/REA):** (a) statische Analogteile der Speicher-PHY (DLL, Empfänger, Vref) –
  passt zu „konstant, fällt nur mit PWREN_MIF“, wäre aber bei Android gleich, solange BL2/ACPM die DMC-Stromsparmodi
  gleich setzen; (b) Androids devfreq schickt der ACPM-Firmware beim Start eine FVP-Tabelle (`DATA_INIT`/`SET_CONST`,
  Firmware-Plugin `fvp`) – Wirkung auf statische Lasten unwahrscheinlich, ungeprüft; (c) ein vom Bootloader
  eingeschalteter Analogblock, den Androids Kernel abschaltet und Mainline nicht kennt.
- **Nachtrag 23:00 – Hypothese „Android schläft im wachen Leerlauf tiefer“ widerlegt** (REA der AoC- und ACPM-Firmware,
  `2026-11-30-sicd-aoc-mif-rea.md`): Die ACPM-Firmware meldet dem AoC einen SICD-Eintritt absichtlich nicht (SLC-Plugin
  `slcslp(1)` setzt nur das SICD-Bit und überspringt die Meldung), und MIF kann im SICD nicht abschalten, weil die
  AP-Anforderung nur ab Modus 4 (SLEEP) abgegeben wird. Das hängt am Modus, nicht am Kernel – Android läuft auf
  derselben Firmware. `sicd_mif = 0` und AoC „SICD Counter 0“ sind also auch der Android-Zustand. Der Abstand zu
  Androids Wachstrom bleibt damit unerklärt (Rechnung oben); ein Vergleich je Schiene ginge nur mit einem Stock-Gerät.

## Nachtrag 2026-12-02 – L3M/L4M-Last gefunden: UFS-PHY in Hibern8 (Kernel r284)

- **Eingrenzung ohne Nutzer:**
  - Fastboot-Fenster (`scripts/odpm-fastboot.sh`): Die PMIC-Messer laufen über den Warmstart weiter. Im Bootloader zieht L3M ≈ 30 mW und L4M ≈ 12 mW, mit Display.
  - Ausschlüsse:
    - alle ladbaren Module (`scripts/l3m-sperre.sh`, drei Runden)
    - CPU-Hotplug
    - `clk_ignore_unused` und `gs101_lpm_init=0` (RAM-Start mit geänderter Befehlszeile, `scripts/bootimg-cmdline.py`)
    - 13 ungenutzte Energiedomänen im Bootloader-Zustand (`scripts/vendorboot-dtb.py`)
    - TRNG
    - CSIS-Domäne
  - Kernel ohne Module und Userspace (`rdinit=/l3m-init panic=10`, `scripts/vendorboot-zusatz.py`, `scripts/l3m-rdinit-test.sh`): volle Last. Dasselbe mit `initcall_blacklist=exynos_ufs_pltform_init,samsung_ufs_phy_driver_init`: Bootloader-Wert.
- **Ursache:** Mainline `exynos_ufs_post_hibern8()` stoppte beim Eintritt in Hibern8 zuerst die Takte (REFCLK_STOP nimmt der PHY den Referenztakt) und schrieb danach die PHY-Hibern8-Werte (`phy_notify_state`). Die Werte schalten PLL und Treiber ab (PMA_COMN 0x00/0x04/0x20, TRSV 0x888/0x918). Bei gestopptem Takt wirkten sie nicht, und die PHY lief in Hibern8 mit 70 % ihrer Aktivleistung weiter. Die PMU-Isolation (0x3ec8) schaltet den Analogteil nicht ab, deshalb blieb die Last auch im s2idle. Android schreibt erst die PHY-Werte (`ufs_cal_post_h8_enter`) und stoppt danach die Takte.
- **Kernel r284** (Patch 0163) nimmt Androids Reihenfolge. Die Tabellen selbst waren schon gleich.

  | | r281 | r284 |
  |---|---|---|
  | L3M / L4M in Hibern8 | 125 / 65 mW | 22 / 4 mW |
  | L3M / L4M im s2idle | 122 / 64 mW | 16 / 1,5 mW |
  | S9M / S7S (USB ab) | 145 / 118 mW | 28 / 58 mW |
  | Akku wach, Display aus (USB ab, Lader aus) | 109–119 mA | 67 mA (+ ≈ 4 mA AoC nach dem ersten Schlaf) |

- **Nebenwirkung:** Nach einem Schlaf ohne Stromlosigkeit (s2idle, vorzeitig abgebrochenes deep) meldet Mainline beim Neuaufbau `samsung-ufs-phy: failed to get phy cal done -110`, die Verbindung kommt aber normal auf (G4, 2 Lanes, keine Fehler unter Last). Androids Kalibrier-Warteschritt (`ufs30_cal_done_wait`) übergeht denselben Zustand still. Harmlos.
- **Rest zum Android-Modell** (`cpu.suspend` + `cpu.idle` = 38,6 mA): etwa 30 mA. Nächste Posten laut Bilanz: S7S_MLDO 58 mW (L2M_ALIVE, UFS-VCCQ, Rest von L4M), S6S_LLDO4 37 mW, S3S 19 mW, MIF/INT/CPU je 13–17 mW, S8M 15 mW.
- **Weitere bekannte Abweichungen im UFS-Treiber** (nicht umgesetzt, kein Stromhebel erkennbar):
  - HCI_MISC: Android setzt zusätzlich `REFCLKOUT_STOP_EN` (Referenztakt zum UFS-Chip in Hibern8 aus), `MPHY_APBCLK_STOP_EN` und `UFSP_DRCG_EN`.
  - Android-Suspend setzt HCI_GPIO_OUT = 0.
  - Das UFS-WLUN geht nie in den Runtime-Suspend.
- **Display an unter r284** (Helligkeit 10, dunkler Sperrbildschirm, USB ab, Lader aus, `scripts/display-strom.sh`): mit Hibernation 143–151 mA (r281: 196–213), ohne 162–214 mA (r281: 239–261). Androids Messwert (Notebookcheck, ohne WLAN) ≈ 137 mA – mit Hibernation fast erreicht. Die Hibernation ist noch Vorgabe aus (`gs101_drm.hibernation`), bis der Nutzer Bild und Touch geprüft hat; danach als Vorgabe wie Android.
- **Bilanz unter r284** (14:00–14:04, `scripts/odpm-wach-alle.sh`, Display aus, USB ab, Lader aus, AoC im Dauerzustand): Akku 63–73 mA (Ø ≈ 68 mA ≈ 290 mW bei 4,25 V); Buck-Ausgänge ≈ 246 mW (ohne BB_HLDO, Messer mit ~180 mW Offset).

  | Buck | mW | wesentliche Lasten |
  |---|---|---|
  | S7S_MLDO | 58–61 | **L2M_ALIVE 37,7** (DRAM-VDD1 1,8 V; r281-Bilanz 22,5), L8S_UFS_VCCQ 9–13, L4M 2,4 |
  | S6S_LLDO4 | 32–36 | L15M_SLC 15,9, L2S_AOC_RET 8,2, L12M 5,2, L1S 1,7 |
  | S9M_LLDO3 | 20–26 | L3M 11,7 |
  | S8M_LLDO2 | 15–21 | L1M_ALIVE 5 |
  | S3S_LLDO1 | 14–18 | |
  | S1M_MIF / S5M_INT / S7M_INT_M | 15–17 / 14–15 / 7–9 | |
  | S9S_VDD_AOC | 12 | |
  | CPU (S4M/S3M/S2M/S6M) | 8 / 7,7 / 3,6 / 4,7 | |
  | S4S_VDD2H / S5S_VDDQ / S10S_VDD2L | 7–9 / 4–5 / 5–7 | |

  Nächster Kandidat ist der DRAM im wachen Leerlauf: L2M + VDD2H/VDDQ/VDD2L ≈ 56 mW. Im deep zieht L2M 7,2 mW (Selbstauffrischung). Zu prüfen: ob BL2/ACPM im Wachzustand die dynamische Selbstauffrischung bzw. Power-Down des DMC nutzen wie bei Android; Bootloader-Wert per Fastboot-Fenster (`odpm-fastboot.sh` mit L2M/S4S/S5S/S10S).
- **DRAM/L2M** (14:08–14:25): Im Fastboot-Fenster sind VDD2H/VDDQ/VDD2L/MIF höher als unter Linux (CPU pollt), L2M_ALIVE aber niedriger (Bootloader ≈ 25, Linux heute 40, am 30.11. 22,5 mW). L2M hängt weder an der UFS-Verbindung noch an BT/WLAN und ist über Minuten stabil. Androids Kernel steuert keine DRAM-Stromsparmodi (das machen BL2/ACPM). Offener Rest ≈ 15 mW (≈ 4 mA); bei Bedarf mit dem rdinit-Verfahren eingrenzen. Nebenbefund: UFS-VCCQ (Chipseite) aktiv 298 mW, in Hibern8 10–14 mW.

## Nachtrag 2026-12-02 16:15 – L2M-Zuschlag ist ein Kaltstart-Zustand; Wachstrom nach dem ersten Schlaf

- **L2M_ALIVE** (DDR, 1,8 V, im Android-DT `subsys-name = "DDR"`, always-on) hängt im wachen Leerlauf weder an SICD (an/aus 39,4/39,5 mW, `scripts/sicd-strom.sh` mit eigener Belegung) noch am Speichertakt (421 MHz 39,4, 3172 MHz 39,7 mW, `scripts/l2m-mif.sh`).
- **Ein deep-Zyklus senkt ihn auf den Bootloader-Wert** (`scripts/l2m-deep.sh`, Start ohne bisherigen Schlaf): vorher 39,4 mW, danach 25,0/25,0 mW; S7S_MLDO 57 → 38 mW. Die übrigen DRAM-Schienen bleiben gleich.
  - Der Zuschlag entsteht also nach dem Kaltstart (BL2 + ABL + Kernel; schon im Kernel ohne Module, rdinit ≈ 36 mW) und verschwindet mit dem BL2-Warmstart beim Aufwachen aus SYS_SLEEP, der den DRAM-Controller neu einrichtet.
  - Androids Kernel fasst den DRAM-Controller nicht an (BTS-Treiber: alle DREX-Operationen leer; `gs_tmu_v3.c` liest über mcinfo nur die Auffrischrate fürs Protokoll). Android schläft kurz nach dem Start; sein Dauerzustand entspricht „nach dem ersten Schlaf“.
  - **Kein Verbrauchsfehler, sondern ein Messhinweis** wie beim AoC (dort umgekehrt: nach dem ersten Schlaf +18 mW). Der niedrige Wert vom 30.11. 21:03 (22,5 mW) stammt aus einem Start mit vorherigen deep-Zyklen.
- **Wachstrom im Dauerzustand nach dem ersten Schlaf** (16:08, `KANAELE=… scripts/akku-wach.sh 90`, Display aus, USB ab, Lader aus, Akku 99 %): **Ø 58 mA** bei 4,26 V. L2M 25,0, L3M 11,3, L4M 2,1, S9M 22,7, MIF 15,0, INT 16,3, CPUCL0 13,2, S8M 17,5, S7S 37,1, S6S 34,1, S3S 26,7, AoC 16,5 + 8,3, VDD2L 13,3 mW.
- **Display an im selben Zustand** (16:10, `scripts/display-strom.sh 10 35`, Helligkeit 10, USB ab, Lader aus): ohne Hibernation 160,6 (±45) / 144,3 (±34) mA, mit Hibernation 196,0 (±131) / **141,6** (±53) mA. Die Fenster streuen stark (Einzelwerte aus `current_now` 1×/s, Aktivität am Sperrbildschirm); in ruhigen Fenstern liegt der Port mit Hibernation 5–10 mA über Androids ≈ 137 mA (Notebookcheck, ohne WLAN).
- **Messregel ab jetzt:** Wachmessungen erst nach mindestens einem deep-Zyklus seit dem Start (`rtcwake -m no -s 30; systemctl suspend -i` aus einem root-Dienst, `suspend_stats/success` ≥ 1), sonst liegen L2M ≈ 14 mW zu hoch und der AoC ≈ 18 mW zu niedrig.

## Nachtrag 2026-12-02 17:00 – UFS-Takt-Stopp-Freigaben (Kernel r285)

- Von den drei „weiteren Abweichungen im UFS-Treiber“ (Nachtrag 2026-12-02): **HCI_MISC-Freigaben** `REFCLKOUT_STOP_EN` und `UFSP_DRCG_EN` übernimmt r285 wie Android (Patch 0164); `MPHY_APBCLK_STOP_EN` bewusst nicht (Android nimmt es um jeden CAL-Zugriff auf die PHY zurück, der Mainline-PHY-Treiber greift ohne dieses Wissen zu). **HCI_GPIO_OUT = 0 im Suspend** macht Mainline für gs101 schon (`gs101_ufs_suspend`) – keine Abweichung. **WLUN ohne Runtime-Suspend** ist bei Android ebenso (keine Runtime-PM der LUs).
- Strom (nach einem deep-Zyklus, Display aus, USB ab, Lader aus, je 90 s): r284 Akku 64 mA, L8S_UFS_VCCQ 14,6, L3M 13,0, L4M 2,8 mW; r285 54 mA, 12,4 / 12,0 / 2,4 mW – im Rahmen der Streuung (UFS-Zugriffe im Fenster), kein belegbarer Gewinn.

## Nachtrag 2026-12-13 23:05 – Rang 10 (DVFS-Leerlaufstufen) ohne Gewinn

- **INT 100 gegen 200 MHz** (`scripts/int-dvfs-strom.sh "200000 100000" 30 3`, Display aus, Hibernation an, gs101_mif-Kopplung für den Lauf aus, MIF fest 421 MHz, Protokoll `2026-12-13-int-dvfs-strom.log`): S5M_VDD_INT 20,4/21,0/21,0 mW bei 200 MHz gegen 20,8/20,9/20,6 mW bei 100 MHz, S7M_VDD_INT_M 10,5 mW gleich, MIF 17–18 mW gleich. **Keine messbare Wirkung** – beide Stufen liegen auf derselben Spannung. Androids Leerlaufstufe 100 MHz (`gs101-b0.dts`, `mif_int_map` ≤ 546 MHz) bleibt deshalb im Port bewusst bei 200 MHz (`INT_BASIS_KHZ`), was zugleich die Kamera-Untergrenze von LWIS abdeckt.
- Zusammen mit DISP (Nachtrag 2026-11-30: 400 gegen 200 MHz ohne Wirkung) ist Rang 10 der Bestandsaufnahme damit abgearbeitet: Die übrigen Domänen (INTCAM, CAM, TNR 67 MHz, MFC 100 MHz, BO 95 MHz) stehen bereits auf Androids Mindeststufe (`freq_info`).
- Nebenbei: CPUCL2 lag im Lauf bei 37–99 mW, weil vom Sichttest noch Firefox lief – Wachmessungen nur ohne offene Anwendungen.

## Nachtrag 2026-12-14 19:10 – Wachstrom auf r299: Weckquellen statt Schienen

- **Stand** (r299, Gerät r47, Hibernation/90 Hz/SysMMU an; nach 4 deep-Zyklen; Display aus, USB nachgestellt ab, Lader aus): `akku-wach.sh 120` **Ø 54 mA**, Schienen wie am 02.12. (S7S 35,6, S6S 30,2, S9M 23,3, S8M 18,0, S3S 16,4, INT 16,2, AoC 15,6 + 8,4, MIF 14,5, CPUCL0 13,3 mW). Volle LDO-Bilanz (`odpm-wach-alle.sh`): keine neue Last; L3S/L5S/L12S/L15S („UNUSED“) und L4S/L14S (UWB, nur Pro) zeigen 1–3 mW, sind laut Regler-Framework aber aus (`disabled`, 0 Nutzer) – Messer-Offset.
- **Aktivität im Fenster** (neu: `akku-wach.sh` schreibt Abzüge, Auswertung `scripts/wach-aktivitaet.py`): 258 Interrupts/s, davon mct_tick0 71, arch_timer 57, IPI Funktionsaufruf 37, IRQ-Work 14; Kerne 97–98 % in C2 (cpu0 88 %, 77 Eintritte/s), SICD 71 % der Zeit.
- **Weckquellen** (ftrace, 20 s): `psi_avgs_work` 10/s (PSI je Cgroup + psimon für systemd-oomd), **`thermal_zone_device_check` 7,8/s** – BIG/MID/LITTLE/G3D pollen im DT mit `polling-delay = 500` (jede Abfrage ein ACPM-Aufruf); **Android: `polling-delay = 0`, `polling-delay-passive = 0`** für alle TMU-Zonen, gs_tmu pollt erst über der Einschaltschwelle (`polling_delay_on = 50`, `polling_delay_off = 0`, `gs_tmu_v3.c:1480`) – **`mif_abtasten` 6/s** (gs101_mif, Ruhefenster 250 ms; Androids memlat ist tick-getrieben, `CONFIG_TICK_DRIVEN_LATGOV`, tastet im Leerlauf nicht), vmstat; Userspace je ~1/s: tuned (`sleep_interval = 1`), tuned-ppd, upowerd, gvfs-afc-volume-monitor, avahi; oriole-einschlafen alle 2 s (am Kabel liest `am_kabel()` dabei das Laderregister – im Akkubetrieb nicht).
- **A/B** (`scripts/wach-ab.sh 90 2`; B = vier Zonen ohne Polling (Zone kurz `disabled`), tuned, tuned-ppd und gvfs-afc gestoppt): Schienensumme 212,4/214,9 → 210,6/208,0 mW, Interrupts 257/269 → 228/230 /s, Akku 52/60 → 51/54 mA. **Gewinn ≈ 4 mW ≈ 1–1,5 mA** – echt, aber klein.
- **Folgerung:** Der wache Grundverbrauch bei Display aus ist bis auf diese Weckquellen statisch und entspricht nach den REA-Befunden (MIF im SICD, AoC, DRAM) dem Android-Zustand; Androids 38,6 mA sind ein Modellwert. Umsetzen wie Android: (1) DT `polling-delay = <0>` für BIG/MID/LITTLE/G3D (passive 50 bleibt: oberhalb der Einschaltschwelle pollt der Kern über den Interrupt-Weg), (2) gs101_mif: Ruhefenster als aufschiebbarer Zeitgeber (weckt keinen ruhenden Kern; Anstieg kommt weiter über den cpufreq-Notifier), (3) Gerätepaket: tuned `sleep_interval` bzw. tuned weg, gvfs-afc maskieren, PSI je Cgroup prüfen. Kernelbau offen (Baurechner 19:10 nicht erreichbar).

## Nachtrag 2026-12-17 – Weckquellen im Userspace

- (1) und (2) stecken seit r300 im Kernel. (3) in Gerät r64: `tuned` und `tuned-ppd` ohne Sekundentakt (`tuned-ruhig`; 64 Aufwachvorgänge in 20 s → 0),
  `gvfs-afc-volume-monitor` maskiert. systemd-oomd und PSI bleiben: Android hat mit `lmkd` denselben Schutz vor vollem Speicher. Strom nicht neu gemessen.
