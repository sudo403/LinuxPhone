# K.6 REA: Rückkamera-Sensoren in Googles HAL (GN1 „nagual“, IMX386 „sandworm“)

Stand 2026-10-25. Quelle: `liblyric_hwl.so` (Android 17 CP3A.261005.002.A1, SHA-256 `e4a430a4…6213`),
Ghidra-Projekt `lyric` auf dem Baurechner (nur lesend), Android-DT `quellen/devices-raviole-a16/dts/gs101-oriole-camera.dtsi`.
Adressen: **Ghidra = VA + 0x100000** (VA = Dateioffset). **[belegt]** = im Dekompilat/Disassembly/Daten gesehen,
**[Vermutung]** = abgeleitet, nicht direkt belegt.

Extraktion: `tools/lyric-tuning/k6_sensor_tabellen.py` (statische Tabellen direkt gelesen, zur Laufzeit gebaute
Tabellen per Unicorn-Sandbox nachgerechnet). Ergebnis (Google-proprietär, nicht im Repo):
`/mnt/daten/pixel6/rea/k6-tabellen/{gn1,imx386,imx355,index}.json`. Jede Datei enthält `tabellen`
(Name + `regs` = Liste `[adresse, wert]`), `modussaetze` (Modi mit Parametern und eigener `regs`-Liste),
`steuerregister`, `eigenschaften`, `gain_analog/digital`. IMX355 (Front, läuft schon) ist als Abgleich dabei.

## 0. Architektur der HAL-Sensortreiber [belegt]

- Gerätefabrik `FUN_00d20600`: statische Moduldeskriptoren (je 0x250 Byte) `NAGUAL` @0x14a6670, `NAGUALRM`
  (Remosaic-Variante des GN1, virtuelle Kamera) @0x14a68c0, `SANDWORM` @0x14a6b10, `MEDUSA` (IMX355) @0x14a6d60;
  Fabriken `FUN_00d22a30` → GN1-Konstruktor `FUN_00da9120` (vtable 0x1486a48), `FUN_00d22b10` → IMX386-Konstruktor
  `FUN_00daf940` (vtable 0x1486da0), `FUN_00d22bf0` → IMX355 (`FUN_00db54e0`, vtable 0x14870f8).
  Gemeinsame Basis `sensor_generic_driver.cc` (`FUN_00d42ee0` u. a.); sensorspezifisch sind nur vtable-Einträge:
  +0xd8 Eigenschaften, +0x278 Modusliste, +0x290 Init-Tabelle, +0x2a0 erwartete Chip-ID, +0x2a8 Steuerregister,
  +0x1a8 „setting version“ (GN1 2.4, IMX386 1.2 als float).
- Deskriptor-Felder (für alle drei verglichen): +0x0 Name, +0x10/+0x18 **Varianten-String** (bei allen leer:
  zeigt auf "" bei 0x160e96), +0xb8 **Lane-Zahl**, +0xbc **use_cphy** [belegt: Log „use_cphy in ModuleDescriptor“ in
  `FUN_00ecaa30` liest +0xbc; SetMode `FUN_00d55510` liest Lanes von Treiber+0x17f0 = Deskriptor(+0x1738)+0xb8 und
  C-PHY-Merker von +0x17f4 = +0xbc], +0xb4 **CSIS-Link** [Vermutung, s. 3.3].

  | Deskriptor | +0xb4 (Link?) | +0xb8 Lanes | +0xbc C-PHY |
  |---|---|---|---|
  | NAGUAL (GN1) | 0 | **3** | **1** |
  | SANDWORM (IMX386) | 1 | 4 | 0 |
  | MEDUSA (IMX355) | 4 (Linux: Link 4 ✓) | 4 (✓) | 0 (✓) |

- `ro.revision` wird nur in `FUN_00d20600` gelesen und wählt das **EEPROM-Layout** (PROTO/EVT/sonst → Tabellen
  0x14a84f0/0x14a8510/0x14a8530), **nicht** die Sensoreinstellungen [belegt]. `lyric::kChipRevision` (extern) fließt
  in die IMX386-Modusliste ein, ändert aber bei 0 vs. 3 nichts an den Daten [belegt per Emulation].

## 1. Tabellenzuordnung

### 1.1 GN1 – Init-Tabellen (vtable +0x290 = `FUN_00da9810`, Zeigertabelle 0x14a7b28) [belegt]

Auswahl nach Merkern im Treiber (gesetzt in `FUN_00da9120`), Reihenfolge der Prüfung: v6 → v2+ → v5 → v4 → v2/v2++ → v1.

| Name (Log) | Ghidra | VA | Einträge | Auswahl |
|---|---|---|---|---|
| **v1 (Standard, Oriole)** | 0x223cc0 | 0x123cc0 | 1565 (1122× 0x6F12) | kein Merker |
| v2 | 0x22c010 | 0x12c010 | 1840 | Prop `enable_gn1_settings_v2` **oder** Deskriptor-Variante `"c10p10"` |
| v2++ | 0x233310 | 0x133310 | 1849 | v2 und Datei `/mnt/vendor/persist/camera/nagual_need_higher_gate_voltage.reg` = "1" (nur wenn Deskriptor+0x20f; bei NAGUAL 0) |
| v6 | 0x241cd0 | 0x141cd0 | 1840 | Prop `enable_gn1_settings_v6` **oder** Variante `"hk3s3b"` |
| v2+ | 0x24d6e0 | 0x14d6e0 | 8694 (7988× 0x6F12) | Prop `enable_nagual_settings_v2plus` |
| v5 | 0x273ee0 | 0x173ee0 | 2742 | Prop `enable_nagual_settings_hres` |
| v4 | 0x27fe40 | 0x17fe40 | 2742 | Prop `enable_nagual_settings_hfr` |

Für Oriole gilt **v1** [belegt für den statischen Weg: Deskriptor-Variante leer, im Fabrikcode keine Änderung
gefunden; Debug-Properties sind auf Serienhandys nicht gesetzt – Vermutung]. Alle Tabellen beginnen mit
`6004=0001 F480=0030 F48C=0000 0A02=03F4`, dann Firmware-Patch per `6028=2001 602A=BBB8 6F12=…`
(v2+: `602A=90B4`), danach Seitenregister `FCFC=2000/2001/2002/4000` und Analogeinstellungen; Ende v1:
`… F400=0001 … 6000=0085 6028=2000 602A=142E … 6028=4000 0A70=0001 0A72=0100`.
Format: Adresse 16 bit, Wert **16 bit** (Steuerregister `wertbreite_bit` = 16), Schreibweise „burst“: aufeinanderfolgende
Schreibzugriffe auf **0x6F12** werden zu einem I²C-Burst zusammengefasst (Steuerregister +0x5b0 = 0x6F12, +0x5b8 = 1,
`FUN_00d462d0`) [belegt].

PLL/Schnittstelle in v1-Init [belegt, Bedeutung nach MIPI-CCS: Vermutung]: `0136=1894` (EXTCLK 24,58 MHz),
`0114=0201` (Lane-Modus 2 → 3 Lanes/Trios), `0300=000A 0302=0001 0304=0004` (VT-Teiler), `0308=0008 030A=0002`,
`030E=0004 0310=01BA` (OP-PLL 442), Modus setzt `0306=010A` (VT-PLL 266) und `030C=0000`.

### 1.2 GN1 – weitere Tabellen [belegt]

| Tabelle | Inhalt | Quelle |
|---|---|---|
| Boot-Sequenz | `6028=4000 0000=0025 0000=08E1 6018=0001 7002=0008 6004=0002 7004=1770 70CA=0CCC 6014=0001`, danach **48 ms** | Steuerregister +0x480 (Flag +0x4a8, Wartezeit +0x4a0), geschrieben in `FUN_00d445a0` (vtable +0x48) |
| Stream an | `0100=0103` (16 bit → 0x0100=01 mode_select, 0x0101=03 Orientierung H+V [Vermutung]) | Steuerregister +0x10/+0x18, `FUN_00d4b7d0` |
| Stream aus | `0100=0000` | `FUN_00d4e8e0` (+0x30 = 0 → Wert 0) |
| Group hold an/aus | `0104=0101` / `0104=0001` | Steuerregister +0x40/+0x58 |
| OTP lesen | `FCFC=4000 0A02=00DC 0A00=0100`, 8 ms, lesen 0x0A04…0x0A42 (16 bit); 2. Seite `0A02=012B`, ab 0x0A2A | `FUN_00dab2c0` (vtable +0xf8, „calibration data readout“) |
| Boost | `F400=0001` an / `F400=0000` aus | `FUN_00daae10` |
| Temperatur | Register 0x0020 | Steuerregister +0x448, `FUN_00d68c90` |

### 1.3 GN1 – Modussätze (vtable +0x278 = `FUN_00da9d80`) [belegt]

Je Modus ein 0x590-Byte-Datensatz (Feldnamen aus dem „dpm:“-Log in `FUN_00d55510`) plus Registerliste.
Zuordnung Merker → globaler Vektor → statischer Initialisierer:

| Satz | Merker | Global | Initialisierer | Modi | Register/Modus |
|---|---|---|---|---|---|
| **v1 (Oriole)** | keiner | 0x156cb50 | `_INIT_190` @0x00dad940 | 4 | 134 (Ghidra 0x229e90/0x22a6f0/0x22af50/0x22b7b0) |
| v2 | v2 | 0x156cb30 | `FUN_00dac730(gate)` | 5 | 1137 + 4×252 |
| v6 | v6 | 0x156cb58 | `_INIT_191` @0x00dae170 | 5 | 1137 (0x248fd0) + 4×252 (0x23a6a0/0x23c620/0x23b660/0x23c620) |
| v2+ | v2plus | 0x156cb60 | `_INIT_192` @0x00daece0 | 2 | 581 (0x26f640, 0x271a90) |
| v5 | hres | 0x156cb68 | `_INIT_193` @0x00daf1d0 | 1 (7680×4320) | 320 (0x27ea40) |
| v4 | hfr | 0x156cb70 | `_INIT_194` @0x00daf440 | 1 (1280×720@480) | 320 (0x28a9a0) |
| v3 | full50mp | 0x156cb78 | `_INIT_195` @0x00daf6b0 | 1 (8160×6144@24) | 418 (0x28bda0) |

(Die Verweise 0x23d5e0/0x23f8d0/0x240740/0x241cd0 aus `FUN_00dac730` gehören zum v2-Satz. Der vermeintliche
Tabellenverweis 0x22914c ist eine Konstante: IMX386 „max. Belichtung mit lshift“ 2265420.)

### 1.4 IMX386 [belegt]

| Tabelle | Einträge | Quelle |
|---|---|---|
| **Init ohne PD (Standard)** | 139 | `FUN_00db09f0` (Code baut Vektor, keine statische Tabelle) |
| Init mit PD (Variante `"pd"`) | 212 | `FUN_00db1020` |
| Stream an / aus | `0100=01` / `0100=00` | Steuerregister +0x10/+0x18 |
| Group hold | `0104=01` / `0104=00` | +0x40/+0x58 |
| Temperatursensor | `0138=01` (Vektor +0x408) / `0138=00` vor Stream aus (+0x428, Flag +0x440) | Ausgabe 0x013A |
| Modi | Variante 0 (Standard): `FUN_00db19c0`, „pd“: `FUN_00db2cd0`, „wifi6“: `FUN_00db3e60` | Auswahl `FUN_00daffe0(Treiber+0x2384)` |

Varianten-String im Deskriptor: `"pd"` → 1, `"wifi6"` → 2, sonst 0 (`FUN_00daf940`); bei SANDWORM leer → **0**.
Werte 8 bit (Adresse 16 bit). Init beginnt `0136=18 0137=93` (EXTCLK 24,574 MHz).
**Die 55-Einträge-Tabelle bei VA 0x18d810 ist IMX355-Init (MEDUSA, `FUN_00db5910`), nicht IMX386** [belegt].

## 2. Modi und Parameter

Gemeinsam [belegt]: CSI-Datentyp **0x2B = RAW10** (+0x14; `CsiDataTypeToBitDepth`), Weißwert 1023,
Schwarzwert 64 (alle Kanäle). Bildrate = pixel_rate_vt / (line_length_pck × frame_length_lines) – für alle Modi
nachgerechnet. Die HAL schreibt FLL je Bild neu (Belichtung), der Wert in der Modustabelle ist nur der Startwert.

### 2.1 GN1, Satz v1 (Oriole) [belegt]

| # | Ausgabe | Binning | fps | LLP (0x0342) | FLL (Datensatz) | pixel_rate_vt | Margin | PD (VC?) |
|---|---|---|---|---|---|---|---|---|
| 0 | 4080×3072 | 1×1 laut HAL (`0900=2222`; vermutlich 2×2-Tetra-Binning im Sensor) | 7,5–30 | 5776 | 7546 | 1 307,66 MP/s | 32 | 4064×768 |
| 1 | 4080×2288 | 1×1 | 15–60 | 5776 | 3773 | 1 307,66 | 32 | 4064×572 |
| 2 | 2016×1136 | 2×2 (`0900=3344`) | 120–240 | 3000 | 1816 (Tabelle schreibt 3632) | 1 307,66 | 14 | 2016×284 |
| 3 | 2032×1536 | 2×2 | 15–60 | 3000 | 7264 | 1 307,66 | 14 | 2016×384 |

- pixel_rate_op (Ausgang) **1 862,46 MP/s** in allen v1-Modi → 18,62 Gbit/s gesamt.
- Ausschnitt in Sensorkoordinaten (0x0344–0x034A) im Halbpixel-Raster: Modus 0 x 16…16334, y 0…6174
  (= 8160×6144 Pixelfeld ×2) [Vermutung zur Einheit].
- Eigenschaften (`FUN_00da95a0`): aktives Feld 4080×3072 (bei full50mp 8160×6144, hres 7680×4320), Sensor
  9,792×7,373 mm (1,2 µm), Analog 1–16×, Digital 1–16×.
- Weitere Sätze (Auszug): v5/hres 7680×4320@30 (LLP 8608, FLL 5040), v4/hfr 1280×720@480 (LLP 2840, FLL 976,
  vt 1 332,24), v3/full50mp 8160×6144@24 (LLP 8608, FLL 6330, Quad-Bayer → Remosaic nötig [Vermutung]).

### 2.2 IMX386, Variante 0 (Standard) [belegt]

| # | Ausgabe | Binning | fps | LLP | FLL | pixel_rate_vt | pixel_rate_op | Bit/s je Lane |
|---|---|---|---|---|---|---|---|---|
| 0 | 4032×3016 | 1×1 | 7,5–30 | 4296 | 3098 | 399,36 M | 619,32 M | 1548,3 Mbit/s |
| 1 | 4032×2272 | 1×1 | 15–60 | 4296 | 2394 | 617,47 M | 635,70 M | 1589,2 Mbit/s |
| 2 | 2016×1508 | 2×2 (`0900=01 0901=22`) | 15–60 | 4296 | 1799 | 463,87 M | 619,32 M | 1548,3 |
| 3 | 2016×1136 | 2×2 | 15–60 | 4296 | 1273 | 328,70 M | 619,32 M | 1548,3 |

Modus 0 hat zusätzlich einen **Alternativsatz** (+0x1f8…+0x240, 12 Register: andere PLL, FLL 3599,
vt 463,87 M, op 615,10 M) für `vendor.camera.debug.alternative_sensor_{clock,mipi_clock}` [belegt].
PLL-Nachrechnung (EXTCLK 24,576 MHz, Sony-Register): VT `0305=4 0307=C3(195) 0301=6 0303=2` →
24,576/4×195/12×4 = **399,36 MP/s** ✓; OP `030D=0C 030E/F=02F4(756) 0309=0A 030B=1` → 1548,29 Mbit/s je Lane
(Link-Frequenz **774,144 MHz**; Modus 1: ×776 → 794,624 MHz). `0114=03` (4 Lanes), `0112=0A0A` (RAW10).
Eigenschaften (`FUN_00dafaa0`): 4032×3016, 5,04×3,77 mm, Analog 1–16×, Digital 1–13,3×.

### 2.3 PHY, Lanes, Linkrate

- **GN1: C-PHY, 3 Trios** [belegt: Deskriptor +0xb8 = 3, +0xbc = 1; Init `0114=02xx`]. Die HAL rechnet
  Symbolrate = Bittiefe × pixel_rate_op / Lanes × 0,4375 (7/16 Symbol je Bit) in „Ksps/Msps“
  (`FUN_00d55510`, Log „requested MIPI rate … Ksps“) [belegt] → 10 × 1 862,46 M / 3 × 0,4375 ≈ **2 716 Msps je Trio**
  (≈ 6,21 Gbit/s je Trio). Gegenprobe aus PLL: 24,576 MHz / 4 × 442 = 2 715,6 MHz ✓.
- **IMX386: D-PHY, 4 Lanes, 1548,3 Mbit/s je Lane** (Modus 1: 1589,2) [belegt].
- Abgleich IMX355 (Front, läuft): HAL 4 Lanes D-PHY, pixel_rate_op 282,62 M → 706,6 Mbit/s je Lane (Linux misst 737).
- Feld +0x198 im Modus (GN1 603 700 / 629 200+873 000, IMX386 1 117 200 …) geht an `FUN_00d7a4c0`
  (Takt-/Bandbreitenanforderung) – **keine** MIPI-Rate [Vermutung].

### 2.4 Bayer-Ordnung

**Offen.** Die HAL meldet die CFA nicht im Sensortreiber (kein eindeutiges Feld gefunden). Belegt ist nur die
Orientierung: GN1 streamt mit `0100=0103` → 0x0101 = 0x03 (H- und V-Spiegelung) [belegt Wert, Bedeutung Vermutung];
IMX386 schreibt 0x0101 nirgends (Sensor-Grundorientierung); IMX355 setzt in seiner Init `0101=03` (zum Vergleich:
Linux-imx355 ohne Spiegelung = RGGB, mit H+V = BGGR). → Auf dem Gerät mit Testbild/Farbfeld bestimmen.

### 2.5 Belichtung, Verstärkung, Bildlänge [belegt]

Gain-Modell (SMIA, `FUN_00d51740`): gain = (m0·x + c0)/(m1·x + c1) + c2, Konstanten an den Basis-Konstruktor
(`FUN_00d42ee0`, 3./4. Argument):

| | GN1 | IMX386 | IMX355 |
|---|---|---|---|
| Chip-ID | 0x0000 (16 bit) = **0x08E1** | 0x0016/0x0017 (8 bit hi/lo) = **0x0386** | 0x0016/17 = 0x0355 |
| Coarse integration | 0x0202 (16 bit), min 6, **Schritt 2**, max FLL−32 (Binning-Modi −14) | 0x0202/0x0203, min 1, Schritt 1, max FLL−20 | 0x0202/03, Margin 10 |
| CIT-lshift / FLL-lshift | 0x0704 / 0x0702 | 0x3004 / – | 0x3060 / – |
| Reg.-Maximum Belichtung | 65535 (mit lshift bis 3 622 368 Zeilen) | 65535 (bis 2 265 420) | 65535 |
| Analog-Gain | 0x0204, **code = 32·gain** (1–16× → 0x20–0x200) | 0x0204/05, **code = 512 − 512/gain** (1–16× → 0–480) | wie IMX386 |
| Digital-Gain | 0x020E, code = 256·gain (1–16×) | 0x020E/0F, 256·gain (1–13,3×) | 256·gain (1–8×) |
| Frame length | 0x0340 (16 bit) | 0x0340/0x0341 | 0x0340/41 |
| Testmuster | 0x0600, Farben 0x0602–0x0608 | 0x0601 | 0x0601 |

Werte belegt; die Feldbedeutungen „min/Schritt/max mit lshift“ sind aus der Verwendung in `FUN_00d5d020`
abgeleitet (Schritt: Belichtung wird auf Vielfache von +0x98 gerundet, min: Untergrenze +0xc0) – Teil-[Vermutung].
Quellen: Steuerregister `FUN_00daa2e0` (GN1), `FUN_00db0010` (IMX386), `FUN_00db66d0` (IMX355); Eigenschaften
+0x98 Schritt, +0xc0 min, +0xc4 max mit lshift, +0xdc Registermax; Margin = Modus +0x138; Belichtungsaufbau
`FUN_00d5d020`/`FUN_00d5b770` (Schritt-Rundung, lshift). GN1 hat weitere Belichtungsregister (0x0226, 0x022C,
0x0230, 0x0240, 0x0705) – vermutlich HDR-Kurz/Mittel-Belichtung [Vermutung].

## 3. Einschalten und Start

### 3.1 Strom/Takt/Reset (Android-DT, LWIS führt aus) [belegt im DT]

| | GN1 (`sensor-gn1`) | IMX386 (`sensor-imx386`) |
|---|---|---|
| I²C | `hsi2c_1`, 0x3D, 1 MHz, 16/16 bit | `hsi2c_3`, 0x1A, 950 kHz, 16/8 bit |
| Reset | gpp2-2 (ACTIVE_HIGH; „an“ = high) | gpp6-3 |
| MCLK | CIS_CLK3, Pin `sensor_mclk4_fn`, 24 MHz (real 24,576) | CIS_CLK0, `sensor_mclk1_fn` |
| Ein | ldo1 →1 ms→ ldo2 →1 ms→ ldo3 →1 ms→ **reset** →1 ms→ **mclk** →9 ms | ldo1 →3 ms→ ldo4 →1 ms→ mclk →1 ms→ reset →10 ms |
| Aus | mclk_off, reset, ldo3 (2 ms), ldo2, ldo1 | reset, mclk_off, ldo4 (3 ms), ldo1 |

Regler: gemeinsamer SLG51000 (ldo1 teilen sich alle Sensoren); laut K.1 setzt Android keine Spannungen
(OTP-Werte) – ldo2/3/4 noch per VSEL auslesen (offen). Achtung: beim GN1 Reset **vor** MCLK.

### 3.2 HAL-Ablauf [belegt]

1. `DeviceEnable` (LWIS-Sequenz oben), Thread `SensorEnable` (`FUN_00d75380`).
2. `ReadSensorId` (`FUN_00d68370`) gegen vtable+0x2a0 (GN1 0x08E1, IMX386 0x0386); bei Fehler bis zu 5 Versuche
   im 20-ms-Abstand (wenn Treiber+0x1974), sonst einmal.
3. `Initialize` (`FUN_00d445a0`, vtable+0x48): optionale Vor-Sequenz (+0x4b0, bei beiden leer), dann
   **Boot-Sequenz + 48 ms (nur GN1)**.
4. `LoadInitSettings` (`FUN_00d45360`, +0x50): optional `defer_init_delay` (+0x298), Init-Tabelle (+0x290) –
   GN1 im Burst-Verfahren; optional Fast-Standby.
5. `SetMode` (`FUN_00d55510`): Modustabelle + Belichtung/Gain/FLL (Group hold 0x0104).
6. `StreamOn` (`FUN_00d4b7d0`): GN1 `0100=0103`, IMX386 `0100=01`; `StreamOff` (`FUN_00d4e8e0`): ggf. Vor-Vektor
   (IMX386 `0138=00`), dann `0100=0`.

### 3.3 CSIS-Link / Lanes

Nicht direkt belegt (csi_context `FUN_01034f90` liest `csi_link_info_.csis_link`, Herkunft nicht verfolgt).
**[Vermutung, gestützt]:** Deskriptor +0xb4 ist der CSIS-Link – bei MEDUSA = 4 (auf Linux bestätigt) → **GN1 Link 0,
IMX386 Link 1**. Auf dem Gerät per `gs101-csis`-Parameter `link` bestätigen. Lane-Zuordnung (Swap/Polarität)
in der HAL nicht gefunden.

### 3.4 Datenströme im Bild [Vermutung]

GN1-Modus: Bild (+0x10 = 0, DT 0x2B), PD-Daten (+0x48…+0x58: 4064×768, +0x54 = 1, DT 0x2B, aktiv) – vermutlich
VC 0 Bild / VC 1 PD; Embedded-Zeilen nur in v6/v2-Sätzen (8). IMX386 Standard ohne PD.

## 4. Chip-ID [belegt]

`FUN_00d68370`: Wertbreite 16 bit (Steuerregister +0x5a4) → ein 16-bit-Lesezugriff auf Register [+0x0];
sonst zwei 8-bit-Lesezugriffe auf [+0x0] (high) und [+0x8] (low). GN1: **0x0000 → 0x08E1**;
IMX386: **0x0016/0x0017 → 0x0386**. Log „ReadSensorId success: {:#x} setting version: {} …“.

## 5. Offene Punkte

- Bayer-Ordnung GN1/IMX386 (auf dem Gerät bestimmen; GN1 streamt H+V-gespiegelt).
- CSIS-Link 0/1 und Lane-Zuordnung auf dem Gerät prüfen; C-PHY-Ablauf für den DC-PHY (bisher nur D-PHY in
  `gs101-csis`) – Googles CAL/HAL nach C-PHY-Sequenz durchsuchen (2,7 Gsps, 3 Trios).
- SLG51000 ldo2/3/4-Spannungen (OTP-VSEL lesen), ob ldo_dummy-artige Sonderfälle wie bei der Front.
- Semantik der GN1-Boot-Register (0x6018/0x7002/0x6004/0x7004/0x70CA/0x6014) und der Init-Präambel – nur
  nachgebildet, nicht verstanden; Wartezeit 48 ms einhalten.
- Bedeutung Modus-Feld +0x198 (Takt-/DVFS-Wunsch) und Deskriptor +0xa8/+0xb0/+0xc0/+0xc4.
- Ob auf Serien-Oriole wirklich v1 läuft (Logcat „using v1 init settings“ wäre der Beleg; Varianten-String könnte
  theoretisch später aus dem EEPROM kommen – im Fabrikcode nicht gefunden).
