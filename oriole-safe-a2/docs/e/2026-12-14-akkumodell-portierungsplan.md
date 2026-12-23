# Akku-Messchip: Akkumodell wie Android – Portierungsplan

Stand 2026-12-14, nur aus dem Quelltext, dem Bootloader-Dekompilat und den vorhandenen Protokollen erarbeitet (kein Gerätezugriff, nichts gebaut).
Kernel-Bezug: `linux-k4`, Zweig `haupt-r193`, HEAD `59664c0b1` (r296 geflasht, nächste freie Kernelnummer r297).

Kennzeichnung: **[B]** = aus Quelltext/Protokoll belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen.

Pfade: `G/` = `quellen/gm-bms/`, `D/` = `quellen/devices-gs101/dts/`, `R/` = `quellen/gm-touch/raviole/dts/`, `K/` = `linux-k4/`, `ABL` = `quellen/abl-rea/abl-dekomp.c`.

## 0. Kurzfassung

- **Befund:** Der Messchip (MAX77759-FG, „M5“-Kern, I²C 0x36) läuft bei uns **ohne Androids Akkumodell** auf seinen Einschaltwerten. Belege: STATUS = 0x0002 (POR), `TALRT` = 0x7F80 – Android legt im oberen Byte dieses Registers die Modellversion ab (für oriole 7, also 0x07xx; `G/max_m5.c:37–39, 381–399`), 0x7F ist der Einschaltwert; `DesignCap` steht nach **jedem** Start wieder auf 3000 (`logbuch.md:203, 213`), die Taktperiode auf 175 ms statt Androids 351 ms (folgt aus „3000 -> 4524“ im Boot-Log, siehe 2.2); `cycle_count` zeigte beim ersten Start 9 = 0,09 Zyklen (`logbuch.md:128`).
- **Was Android tut:** Bei POR (oder abweichender Modellversion) lädt `max1720x_model_work` das Modell der erkannten Zelle: 48 Wörter Kennlinie nach 0x80–0xAF (entsperrt über 0x62/0x63), 27 Parameter (Config, Config2, LearnCfg, RelaxCfg, FullSOCThr, Kapazitäten, QRTable, RCOMP0, TempCo, TaskPeriod, …), stößt mit `Config2.LdMdl` die Übernahme an, prüft, schreibt die Modellversion, löscht POR und stellt den Zyklenzähler wieder her. **Gelernte Werte** (RCOMP0, TempCo, FullCapRep/Nom, QRTable, Zyklen, CV-Werte) liegen im **EEPROM des Akkupacks** (`GMSR`, 23 Byte mit CRC8) und werden beim Laden statt der DT-Startwerte eingesetzt.
- **Welche Zelle:** Das Pixel 6 hat zwei Zellhersteller: **COS (Coslight, ID 2)** und **LSN (Lishen, ID 3)**, je ein eigenes Modell (Version 7, „RC2“), dazu ein generisches Modell für ID 0. Android liest die ID aus **Byte 0x17 des Pack-EEPROMs** (24c08 @ 0x50 an `hsi2c_8`), nicht über einen ADC. Der EEPROM-Knoten steht schon im Port-DT (`K/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi:721`), der Treiber `at24` ist als Modul gebaut – die ID lässt sich also rein lesend über den Kerneltreiber bestimmen. Welche Zelle im Handy steckt, ist offen (Schritt 1).
- **Empfehlung: Option B** – Androids Ladeweg (`max_m5_load_gauge_model` samt Zustandsdaten) als MAX77759-Zweig in den vorhandenen Mainline-Treiber `max17042_battery.c` portieren, Daten im DT in Androids Format. Die Mainline-Mechanik (`config_data`) passt nicht: nur über Plattformdaten, anderer Ablauf (kein `LdMdl`), und ihre Sperrprüfung erwartet Nullen, wo der M5 0xFFFF liefert (Abschnitt 4).
- **Erster Schritt nur lesend** (ohne neuen Kernel): Registerabzug des Messchips mit `I2C_RDWR` je Register, EEPROM-Abzug über `at24`; daraus Zelle, gespeicherte Lernwerte, Zyklenstand und die Antwort auf „wer setzt POR“.
- **9 Schritte (0–8).** Bis einschließlich Schritt 2 schreibt nichts in den Messchip. Schritt 3 lädt das Modell einmal von Hand im RAM-Kernel, Schritt 4 automatisch, Schritt 5 liest Lernwerte aus dem EEPROM, erst Schritt 6 schreibt ins EEPROM.
- **Größte Risiken:** Sprung der Prozentanzeige beim ersten Laden des Modells (bis hin zum Abschalten durch upower, wenn der neue Wert unter ~5 % liegt), falsche Zelle, Schreiben ins Pack-EEPROM (Schritt 6), Seriennummern-/Paarungsdaten dort.
- **Umfang:** etwa 1300–1500 Zeilen (Treiber ~700, DT ~140, KUnit ~200, Werkzeuge ~200, Doku Rest).

## 1. Hardware und Gerätebaum

### 1.1 Chip und Busse

- [B] Android: `max77759_fg` @ 0x36 an `hsi2c_12`, `compatible = "maxim,max77759"`, `maxim,gauge-type = <2>` (= `MAX_M5_GAUGE_TYPE`, `G/max1720x_battery.h:27`), `maxim,rsense-default = <500>` (5 mΩ), IRQ gpa9-3 Pegel-low (`D/gs101-raviole-battery.dtsi:182–206`).
- [B] Port: `fuel-gauge@36`, `compatible = "maxim,max77759-fg"`, `shunt-resistor-micro-ohms = <5000>`, IRQ gpa9-3, `monitored-battery` → `simple-battery` 4524 mAh (`K/…/gs101-pixel-common.dtsi:864–873`, `gs101-oriole.dts:20–29`). Auf dem Handy Bus 5 (`/dev/i2c-5`).
- [B] Pack-EEPROM: Android `pack_bee: m24c08@50` an `hsi2c_8` (`D/gs101-raviole-battery.dtsi:142–147`), als nvmem `5-00500` an `google_bms` gebunden (`R/gs101-oriole-battery.dtsi:59–63`). Port: `eeprom@50`, `atmel,24c08` an `hsi2c_8` (`K/…/gs101-pixel-common.dtsi:721–724`), `CONFIG_EEPROM_AT24=m`. Derselbe Bus trägt die Haptik (0x43).
- [B] Registerbereiche, die Android beim M5 für gültig hält: 0x00–0x4F, 0xB0–0xBF, 0xD0, 0xDC–0xDF, 0xFB, 0xFF; dazu 0x60, 0x62, 0x63 (Sperren), 0x80–0xAF (Modell), 0xEB (`G/max_m5.c:1557–1578`). Mainline erlaubt 0x00–0x4F, 0x60, 0x62–0x63, 0x80–0xBE, 0xD0, 0xDC–0xDF, 0xFB, 0xFF; nur lesbar FSTAT, 0xFB, 0xFF (`K/drivers/power/supply/max17042_battery.c:1390–1405`). Alle für das Modell nötigen Register sind in Mainline schreibbar.

### 1.2 Modelldaten für oriole

[B] `R/gs101-oriole-battery-data.dtsi`, eingebunden unter `&max77759_fg { maxim,fg-data { … } }` (`R/gs101-oriole-battery.dtsi:13–17`); `maxim,batt-id-range-pct = <0>` = ID muss genau passen (`D/gs101-raviole-battery.dtsi:196`, `G/max1720x_battery.c:3262–3263`).

| Knoten | `batt-id-kohm` | Version | Herkunft | FullCapRep/Nom | dQacc | RelaxCfg | QRTable00/10/20/30 | RCOMP0 | TempCo | IChgTerm |
|---|---|---|---|---|---|---|---|---|---|---|
| `maxim,default-a1-0k` | 0 | 1 | generisch (`06_p1_gen.ini`) | 0x08D6 | 0x008D | 0x2038 | 0x1100/0x0800/0x0301/0x0302 | 0x0700 | 0x223E | 0x02D3 |
| `maxim,cos-a1-2k` | 2 | 7 | Coslight, RC2 revB | 0x0940 | 0x0094 | 0x0839 | 0x2F80/0x1400/0x0680/0x0580 | 0x07A0 | 0x0C02 | 0x05A0 |
| `maxim,lsn-a1-3k` | 3 | 7 | Lishen, RC2 revB | 0x0921 | 0x0092 | 0x0839 | 0x2D00/0x1400/0x0780/0x0680 | 0x0760 | 0x0C02 | 0x05A0 |

Für alle drei gleich: IAvgEmpty 0xF060, LearnCfg 0x260E, **Config 0x4217**, **Config2 0x0090**, FullSOCThr 0x5F00, **DesignCap 0x08D6**, dPacc 0x0C80, V_empty 0xA561, TGain 0xED51, TOff 0x1EBA, Curve 0x0014, MiscCfg 0x3870, AtRate 0, ConvgCfg 0x2241, **FilterCfg 0xC623**, **TaskPeriod 0x2D00** (351 ms). Dazu je Knoten 48 Wörter `maxim,fg-model` (Zeilen 16–21, 67–72, 118–123) und die Tabelle `maxim,fg-aafv` (wird von `google_battery` benutzt, nicht vom Messchip).

- Reihenfolge der 27 Werte in `maxim,fg-params` = Felder von `struct max_m5_custom_parameters` (`G/max_m5.h:65–95`); das 28. Feld `cgain` fehlt im DT und wird 0x0400 (`G/max_m5.c:1455–1472`).
- Kapazitätseinheit: bei TaskPeriod 0x2D00 zählt ein Schritt doppelt (`G/max_m5.c:448–458`). 0x08D6 = 2262 → **4524 mAh** bei 5 mΩ; deckt sich mit Patch 0005 und `google,chg-battery-capacity = <4520>`. FullCapNom-Startwert COS 0x0940 = 4736 mAh, LSN 0x0921 = 4674 mAh.
- Bedeutung von Config 0x4217: SS (SOC-Alarm bleibt stehen), TEN, ETHRM, AEN, BEI, BER (`G/max_m5_reg.h:395–412`). Config2 0x0090: **DSOCEN** (Meldung je 1 % über dSOCi) + OCVQEN (`:1482–1500`).
- Dazu am Chipknoten: `maxim,filtercfg-temp = <100>`, `-hysteresis = <30>`, `-default = 0xC623`, `-adjust = 0xC615` (`D/gs101-raviole-battery.dtsi:199–202`): unter 10 °C schreibt der Treiber 0xC615, darüber (mit 3 K Hysterese) 0xC623 (`G/max1720x_battery.c:1467–1499`, nicht solange POR steht).
- Nicht gesetzt für oriole: `maxim,rc-enable` (RC1/RC2-Umschaltung), `maxim,capacity-*` (Drift-Korrektur), `maxim,force-batt-id`.
- Schritt 0 prüft, ob die Stock-dtbo (Board 0x20304) dieselben Daten trägt wie die Quellen.

### 1.3 Zustand am Gerät (2026-12-13) gegen Androids Sollwerte

| Register | gelesen | Android nach dem Laden | Deutung |
|---|---|---|---|
| STATUS 0x00 | 0x0002 | POR gelöscht | nie ein Modell geladen seit dem letzten Chip-Reset |
| TALRT 0x02 | 0x7F80 | 0x07xx (Version 7 im oberen Byte) | Einschaltwert |
| VALRT 0x01, IALRT 0xB4 | 0xFF00, 0x7F80 | unverändert (Android schreibt sie nicht) | Einschaltwerte |
| SALRT 0x03 | ±1 % um RepSOC | Android schreibt SALRT nicht; es nutzt dSOCi | von Mainline gesetzt (`K/…max17042_battery.c:1099–1116`) |
| CONFIG 0x1D | 0x2354 = TS, TEN, **TEX**, I2CSH, ETHRM, AEN | 0x4217 | Einschaltwert + AEN von Mainline (`:1601–1603`) |
| CONFIG2 0xBB | 0x0054 = TALRTEN, OCVQEN, ISysNCurr 4 | 0x0090 | dSOCi aus |
| DesignCap 0x18 | 3000 bei jedem Start, von Patch 0005 auf 4524 | 0x08D6 (bei 351 ms) | Einschaltwert 0x0BB8 [V] |
| TaskPeriod 0x3C | 0x1680 [V, aus dem Log erschlossen] | 0x2D00 | Einschaltwert |

- [V] `CONFIG.TEX = 1` heißt beim MAX1720x-Kern „Temperatur schreibt der Host“. Stimmt das für den M5, misst der Chip die Akkutemperatur zurzeit nicht selbst (erste Lesung 22,0 °C = Einschaltwert, `logbuch.md:128`). In Schritt 1 prüfen, ob `Temp` (0x08) sich bewegt.

## 2. Was Android tut

### 2.1 Start (`max1720x_init_work` → `max1720x_init_chip`)

[B] `G/max1720x_battery.c`:

1. `:5127–5130` STATUS lesen, `chip->por` merken. (Der NVRAM-Rückruf `:5131–5184` betrifft nur MAX1720x/1730x mit eigenem NVRAM, der M5 hat keinen.)
2. `:5196–5209` **Akku-ID** über `gbms_storage_read(GBMS_TAG_BRID)` = ein Byte bei EEPROM-Adresse 0x17 (`G/google_eeprom.c:25, 198–211`). Solange der Speicher fehlt: bis zu 5 Wiederholungen, danach `DEFAULT_BATTERY_ID` 0 (`:115–116, 5197–5205`).
3. `:5211–5215` Bei ID 0 oder 170 (Attrappe) wird `Config2 = 0` geschrieben.
4. `:5231` → `max1720x_init_model` (`:3768–3823`): Kindknoten von `maxim,config` mit passender `maxim,batt-id-kohm` suchen (`:3226–3270`), `max_m5_init_data` liest Modell, Version, Parameter und die aktuelle TaskPeriod (`G/max_m5.c:1493–1555`). Ohne passenden Knoten: `model_reload = DISABLED`, es wird nie geladen.
5. `:5279–5289` STATUS-Bits BR/BI löschen.
6. `:5291` Zyklenzähler wiederherstellen (2.4).
7. `:5296–5299` **Ohne POR**: `max1720x_init_max_m5` (`:5035–5115`):
   - Modellversion im Chip ≠ DT (`max_m5_fg_model_check_version`, `G/max_m5.h:197–205`) → `max1720x_full_reset` = Befehl 0x000F nach Register 0x60, 150 ms warten (`:2945–2965`) → der Chip meldet POR → Modell wird geladen. Bei RC2 → RC1 vorher `GMSR` löschen (`G/max_m5.c:427–445`; für oriole nicht einschlägig).
   - Sonst Zustand aus dem Chip lesen (`max_m5_model_read_state`, `G/max_m5.c:858–898`) und prüfen (`:833–852`); verdorben oder `Config.TEN = 0` → Reset wie oben. In Ordnung → `max1720x_set_next_update`, „FG Model OK“.
8. **Mit POR**: nichts weiter; `init_work` ruft am Ende den IRQ-Handler von Hand (`:6018`), der bei POR `max1720x_model_reload` auslöst (`:3079–3098`). POR wird im Handler **nicht** gelöscht, erst nach erfolgreichem Laden.

### 2.2 Modell laden (`max1720x_model_work` → `max1720x_model_load` → `max_m5_load_gauge_model`)

[B] Unter `chip->model_lock`; dieselbe Sperre nimmt `get_property` (`G/max1720x_battery.c:2339–2344`), Leser sehen also keine Zwischenwerte.

1. `G/max1720x_battery.c:4619–4633` Nur beim ersten Laden seit dem Start: `max_m5_load_state_data` (2.3). Scheitert es, gelten die DT-Startwerte („Load Model Using Default State“).
2. `G/max_m5.c:589–595` Warten, bis `FStat.DNR` (0x3D Bit 0) gelöscht ist (20 × 50 ms).
3. `:598–603` Läuft schon eine Übernahme (`Config2.LdMdl`, Bit 5) → Abbruch `-EINVAL`.
4. `:175–258` **Kennlinie:** bis zu 3 Versuche: entsperren (0x62 = 0x0059, 0x63 = 0x00C4 in einer Übertragung, `:151–162`), 48 Wörter ab 0x80 in einer Übertragung schreiben, zurücklesen, vergleichen. Danach sperren (0x62 = 0x63 = 0) und lesend prüfen: gesperrt liefert der M5 0xFFFF (`:250–253`; Misserfolg der Sperrprüfung ist kein Fehler).
5. `:611–625` Bis zu 3 Durchläufe: 500 ms warten, dann
   - `max_m5_update_custom_parameters` (`:261–367`): `RepCap = 0`, `RelaxCfg`; **0x60 = 0x0080** (Zusatzkonfiguration frei); `VFSOC0 (0x48) = VFSOC (0xFF)`; `LearnCfg`, `Config`, `Config2`, `FullSOCThr`, `FullCapRep`, `DesignCap`, `dPacc`, `dQacc`, `FullCapNom`, `V_empty`, `QRTable00/10/20/30`, `RCOMP0`, `TempCo`, `TaskPeriod`, `IChgTerm`, `TGain`, `TOff`, `MiscCfg`; nochmals 0x60 = 0x0080; `AtRate`, `CV_MixCap (0xB6) = FullCapNom · 75 %`, `CV_HalfTime (0xB7) = 0x0600`, `ConvgCfg`; **0x60 = 0** (sperren, auch im Fehlerfall). Mit Rücklesen geschrieben: alle mit „WV“ markierten (`G/max_m5.h:65–95`). `IAvgEmpty` steht im DT, wird aber nicht geschrieben.
   - `:475–503` `TCurve (0xB9)`, `FilterCfg`, `CGain`; Modellversion ins obere Byte von `TALRT` (`:381–399`).
   - `:506–541` **`Config2 |= LdMdl`**, dann bis 20 × 50 ms warten, bis `LdMdl` gelöscht und `RepCap ≠ 0` ist; Version gegenprüfen.
   - `:545–574` Plausibilität: |FullCapNom − FullCapRep| im Chip darf höchstens um `DesignCap/100` über dem geschriebenen Abstand liegen, sonst Wiederholung.
6. `G/max1720x_battery.c:4670–4692` Erfolg: **POR löschen** (`:4556–4572`), Zyklenzähler wiederherstellen, `model_next_update = Cycles − 1`. Fehler: nach 60 s erneut (`:4705–4709`); bei einem Fehler ungleich `-EAGAIN` endgültig aus.
7. Auslöser außer dem Start: IRQ mit POR (`:3079–3098`), Abfrage `PRESENT` mit POR (`:2456–2465`), debugfs.

Folgen für den Port, aus dem Ablauf abgelesen:
- Der Ladestand wird beim Laden **neu aus der Spannung** gebildet (`VFSOC0 = VFSOC`, `RepCap = 0`, `LdMdl`). Die Anzeige springt auf den Wert des richtigen Modells.
- Nach dem Laden gilt TaskPeriod 0x2D00. Mainline liest die Periode einmal im Probe (`K/…max17042_battery.c:1563–1570`) und rechnet damit alle Kapazitäten – der Wert muss nach dem Laden neu gelesen werden, sonst sind `charge_*` um den Faktor 2 falsch.

### 2.3 Lernwerte im Pack-EEPROM (`GMSR`)

- [B] Ablage: EEPROM-Adresse 0x42, 23 Byte (`G/google_eeprom.c:35–36`, `G/gbms_storage.h:41`) = `struct model_state_save` (`G/max_m5.h:98–111`): RCOMP0, TempCo, FullCapRep, Cycles, FullCapNom, QRTable00/10/20/30, CV_MixCap, CV_HalfTime (je 16 Bit, Little Endian), CRC8 (Polynom 0x07, über die ersten 22 Byte, `G/max_m5.c:44, 690–712`).
- [B] Laden (`G/max_m5.c:718–765`): ganz 0xFF = leer; unplausibel (RCOMP0 = 0xFF, TempCo = 0xFFFF, alle QRTable = 0xFFFF, FullCapRep/Nom > 110 % DesignCap) oder CRC falsch → verwerfen. Sonst ersetzen RCOMP0, TempCo, FullCapRep, FullCapNom, QRTable die DT-Werte; `dQacc = FullCapNom >> 4` (bei TaskPeriod 0x2D00 und dPacc 0x0C80).
- [B] Sichern (`G/max1720x_battery.c:4575–4612`, `G/max_m5.c:768–830`): nicht bei ID 0, nicht im RC1-Stand; alle 64 Schritte des Zyklenregisters (= 0,64 Zyklen) Zustand aus dem Chip lesen, prüfen, mit CRC schreiben und zurücklesen. Angestoßen aus `model_work`, das beim An-/Abstecken des Laders läuft (`:2713–2716`).

### 2.4 Zyklenzähler (`CNHS`)

- [B] Chipregister `Cycles` (0x17), beim M5 1 Schritt = 1 % eines Zyklus (`G/max1720x_battery.c:538–547`). EEPROM-Adresse 0x5A, 2 Byte, enthält den **halben** Registerwert, Bit 15 = Überlauf (+655 Zyklen) (`:1501–1502, 1557–1589`).
- [B] Wiederherstellen (`:1503–1555`): EEPROM 0xFFFF = leer → nichts. Ist `EEPROM · 2` größer als das Register, wird es ins Register geschrieben. Sichern bei jedem dSOCi (`:3169` → `:1648–1696`), nicht solange POR steht.
- Mainline gibt `cycle_count` als rohen Registerwert aus (`K/…max17042_battery.c:295–300`), also in Hundertstel-Zyklen.

### 2.5 Betrieb

- [B] IRQ-Handler (`:2999–3189`): STATUS lesen; POR → Neuladen; dSOCi → Drift-Prüfung, Zyklen sichern; gelöscht werden alle gesetzten Bits außer POR, dSOCi und den laut Config stehenbleibenden Alarmen; am Ende 500 ms warten (schon in r288).
- [B] Temperaturabhängiges FilterCfg (1.2). Die Drift-Korrektur (`max1720x_outliers.c`) und die RC-Umschaltung sind für oriole im DT nicht eingeschaltet [V: `algo_ver` bleibt `NONE`, in Schritt 0 nachlesen].
- Oberhalb des Messchips rechnet `google_battery.c` den angezeigten Ladestand (Glättung, Skalierung, AACR/AAFV, Ladeprofil). Das ist nicht Teil dieses Plans (Abschnitt 5).

## 3. Wer hat POR gesetzt, und was steht im Chip?

### 3.1 Belege

- [B] `DesignCap` = 3000 nach jedem Start, auch einen Tag nach dem letzten Android-Lauf (`logbuch.md:203–213`). 3000 = 0x0BB8 ist der Einschaltwert des MAX17055-Kerns [V für den M5]; Androids Modell hätte 0x08D6 hinterlassen.
- [B] Das Boot-Log meldet „Kapazität 3000 -> 4524 (Register)“. Patch 0005 rechnet den Sollwert als `4524 · 0x1680 / TaskPeriod` (`K/…max17042_battery.c:1472–1476`); 4524 kommt nur bei TaskPeriod 0x1680 heraus, bei Androids 0x2D00 wären es 2262.
- [B] `TALRT` = 0x7F80: keine Android-Modellversion im Chip.
- [B] Erste Lesung unter pmOS: `cycle_count` 9 (roh = 0,09 Zyklen), `charge_full` 3,14 Ah (`logbuch.md:128`) – ein Jahre altes Handy hätte mit Androids wiederhergestelltem Zähler mehrere Hundert Zyklen.
- [B] Der Bootloader kennt den Messchip: Geräteknoten `max77759fg` (ABL:285), Abfrage „battery fg por“ mit Meldung `boot to OS in POR status` (ABL:3775–3812), Fastboot-Befehl „reset fuel gauge“ mit Option `clear_por` (ABL:126295–126315), und ein Reset des Messchips in der Lader-Einrichtung, abhängig von einem Board-Merkmal (Bit 13, ABL:3381–3398; gesetzt in der Tabelle für die Kennung 0x102010002, ABL:2045–2047 – ob das oriole MP ist, ist nicht aufgelöst).

### 3.2 Deutung

- **H1 [V, am wahrscheinlichsten]:** Der Messchip wird bei **jedem Start** zurückgesetzt (durch den Bootloader oder durch den Neustart selbst), POR steht danach immer. Unter Android ist das folgenlos, weil der Treiber das Modell samt Lernwerten aus dem EEPROM neu lädt – genau dafür gibt es `GMSR`/`CNHS`. Unter pmOS lädt niemand: der Chip rechnet seit dem ersten pmOS-Start (2026-10-12) mit dem Einschaltmodell.
- **H2 [V]:** Der Bootloader schreibt bei jedem Start nur einzelne Register (u. a. DesignCap), POR stammt von einem einzelnen früheren Reset.
- **H3 [V]:** POR durch leeren Akku. Erklärt nicht, dass 3000 nach jedem Start wiederkommt; verworfen, solange Schritt 1 nichts anderes zeigt.
- Unterscheidung in Schritt 1: Register `Timer` (0x3E) und `TimerH` (0xBE) zählen die Zeit seit dem letzten Reset; `Cycles` (0x17) direkt nach dem Start nahe 0 oder nicht.

### 3.3 Was das für die Anzeige heißt

- Der Chip rechnet mit einer **fremden Kennlinie** und fremden Ausgleichswerten (RCOMP0, TempCo, QRTable, IChgTerm, FullSOCThr, RelaxCfg, LearnCfg); nur die Kapazität wird von Patch 0005 bei jedem Start auf 4524 mAh gestellt, mit `RepCap`/`MixCap` neu aus `VFSOC` (`K/…max17042_battery.c:1486–1494`).
- Die Strommessung (Coulomb-Zähler) hängt nicht am Modell und stimmt (`logbuch.md:203`); die mA-Werte der Schlafmessungen bleiben gültig.
- [V] Der Spannungsanteil (`VFSOC`) liegt mit der Standardkennlinie neben der Wahrheit, besonders oben (die Zelle lädt bis 4,45 V, `google,chg-cv-limits`, `D/gs101-raviole-battery.dtsi:23`) und unten (Abschaltpunkt). Folgen: Ladestand nach jedem Neustart neu aus der falschen Kennlinie, „100 %“ und „leer“ zum falschen Zeitpunkt, gelernte Kapazität (`charge_full`) wandert und geht bei jedem Start verloren.
- [V] Mit `TEX = 1` fehlt möglicherweise die Temperaturkompensation ganz (1.3).
- Der Zyklenzähler zählt bei H1 nur seit dem letzten Start.

## 4. Mainline gegen Android, Wahl des Wegs

### 4.1 Was der Mainline-Treiber kann

[B] `K/drivers/power/supply/max17042_battery.c`:

| Thema | Mainline | Android (M5) |
|---|---|---|
| Daten | `struct max17042_config_data` nur über Plattformdaten; aus dem DT entsteht sie nur für MAX17055 und nur für DesignCap/IChgTerm/VChg (`:1287–1374`) | je Zelle 48 + 27 Wörter im DT |
| Auslöser | POR beim Probe **und** `enable_por_init && config_data` (`:1200–1224, 1621–1629`); beim MAX77759 nie erfüllt, POR bleibt | POR beim Start, im IRQ, bei `PRESENT`; Versionswechsel |
| Kennlinie schreiben | einzeln je Register, Vergleich, sperren (`:664–690`) | eine Blockübertragung, 3 Versuche |
| Sperrprüfung | verlangt **Nullen** beim Lesen, sonst `-EIO` (`:692–711`) | gesperrt = 0xFFFF, kein Fehler |
| Ablauf danach | 17042/17047-Schema: 350 ms warten, VFSOC0, `RemCap`/`RepCap` rechnen und schreiben, dQacc = FullCap/16, dPacc 200 % (`:1046–1097`) | `RepCap = 0`, Parameter, `LdMdl`, warten |
| `LdMdl`, TaskPeriod, TCurve, ConvgCfg, CV_MixCap/HalfTime, Version | fehlen (ModelCfg-Refresh nur MAX17055, `:1026–1034`) | vorhanden |
| 0x60 | nur für VFSOC0 (`:767–776`) | um alle Parameter, zweimal geöffnet |
| Lernwerte, Zyklen | nichts | EEPROM `GMSR`, `CNHS` |
| 1-%-Meldung | SALRT ±1 % um den Stand (`:1099–1144`); dSOCi nur MAX17055 | dSOCi (`Config2.DSOCEN`) |
| POR im Betrieb | Handler lässt POR stehen (`:1189–1190`), kein Neuladen | Neuladen |
| Kapazität | Patch 0005 (`:1452–1498`) | aus dem Modell |

### 4.2 Option A – Mainline-Mechanik mit Androids Daten

`config_data` aus dem DT füllen und `max17042_init_chip` laufen lassen. Dagegen:
- Die Sperrprüfung scheitert am M5 [V, aus Androids Kommentar `G/max_m5.c:250`], der Ablauf endet mit `-EIO`.
- Der Ablauf danach ist der des MAX17042/47 ohne `LdMdl`; ob der M5 das Modell so übernimmt, ist nirgends belegt – das wäre Ausprobieren am Akku-Messchip.
- TaskPeriod, TCurve, ConvgCfg, CV-Werte, Version, Lernwerte, Zyklen, Neuladen bei POR fehlen und müssten ohnehin ergänzt werden.
- Am Ende bliebe von der Mainline-Mechanik fast nichts, das Ergebnis wäre weder Mainline noch Android.

### 4.3 Option B – Androids Ladeweg portieren (**Empfehlung**)

- Androids Ablauf aus 2.1–2.4 wörtlich (Reihenfolge, Werte, Wartezeiten, Wiederholungen, Prüfungen) als eigener MAX77759-Zweig; Regmap, power_supply, IRQ und Systemschlaf bleiben vom Mainline-Treiber.
- Neue Datei `K/drivers/power/supply/max77759_fg_model.c` + Kopf, vom Treiber nur bei `MAXIM_DEVICE_TYPE_MAX77759` aufgerufen. Keine Änderung am Verhalten der anderen Chiptypen.
- DT in Androids Format unter `fuel-gauge@36`: `maxim,fg-data { maxim,config { maxim,cos-a1-2k { maxim,batt-id-kohm, maxim,model-version, maxim,fg-model, maxim,fg-params }; … } }`, Daten 1:1 aus `R/gs101-oriole-battery-data.dtsi`, dazu `maxim,filtercfg-*`. So lässt sich jeder Wert gegen die Quelle vergleichen.
- EEPROM über nvmem: `nvmem-cells` am Messchip-Knoten mit drei Zellen im `eeprom@50` (`brid` 0x17/1, `gmsr` 0x42/23, `cnhs` 0x5A/2). Ersetzt Androids `gbms_storage`; der Treiber kann nur diese drei Bereiche erreichen. `at24` muss dafür vor dem Messchip da sein: `EEPROM_AT24=y` oder Probe-Aufschub wie Android (bis 5 Versuche, dann ID 0).

### 4.4 Bewusste Abweichungen von Android (ins Ledger)

- Kein `google_battery`/`google_bms`/`gbms_storage`: angezeigt wird weiter `RepSOC` des Chips. Androids Oberflächen-Ladestand (Glättung, AACR/AAFV, Ladeprofil nach Temperatur, Ladezeitschätzung) ist ein eigenes Vorhaben.
- Keine Neukalibrierung (`max_m5_recalibration`), kein BHI, keine Lern-Protokolle (`maxfg_logging`), kein `cap_estimate`, keine History-Einträge im EEPROM (0x5E ff.), keine Ereigniszähler `SELC`/`CELC`.
- `mdelay(50)` in der `LdMdl`-Warteschleife wird `msleep(50)`.
- `cycle_count` in ganzen Zyklen wie Android (Register/100 + Überlauf) statt roh – ändert einen sichtbaren Wert, getrennt committen.

## 5. Risiken und Notschalter

| Risiko | Wirkung | Vorkehrung |
|---|---|---|
| Sprung der Anzeige beim ersten Laden | upower fährt unter ~5 % herunter; Nutzer sieht anderen Stand | erstes Laden nur bei 40–80 % am Kabel; vorher VFSOC und Spannung notieren; Leser sperren wie Android (`init_complete = false` bzw. gemeinsamer Mutex während des Ladens, damit `RepCap = 0` nie sichtbar wird) |
| Falsche Zelle | falsche Kennlinie, falsches „leer“ | ID nur aus dem EEPROM, genaue Übereinstimmung wie Android; unbekannte ID → **nicht laden** in Schritt 3–4 (Android nähme ID 0/generisch + `Config2 = 0`; erst nach Entscheidung übernehmen) |
| Schreiben neben dem Treiber | fremde Register, halbe Folgen | alle Schreibzugriffe nur im Treiber unter einem Mutex; Werkzeuge nur lesend, je Register eine `I2C_RDWR`-Transaktion; nie `i2cset`/`i2cdump` (liest in zwei Schritten) |
| Tippfehler bei 0x60 | 0x000F = Chip-Reset, 0x0080 = Freigabe | Konstanten aus `G/max_m5.h:33–46`, KUnit prüft die Schreibfolge gegen eine Attrappe |
| Abbruch mitten im Laden (Absturz, Schlaf) | halb geschriebene Parameter, POR steht noch | POR wird erst am Ende gelöscht → nächster Start lädt neu (wie Android); während des Ladens Schlaf sperren (`pm_stay_awake`) |
| Lernwerte gehen verloren | Kapazität beginnt bei den Startwerten | vor Schritt 3 Chipzustand und EEPROM abziehen und im Repo ablegen; ab Schritt 5 kommen die Werte aus `GMSR` |
| Zyklenzähler | Register springt auf den EEPROM-Stand | so gewollt (Android); vorher beide Werte protokollieren |
| EEPROM beschreiben (Schritt 6) | Pack-Daten (Seriennummer, Paarung, History) beschädigt; Android könnte den Akku nach einer Rückkehr als fremd melden | Vollabzug (1024 Byte) vorher, Schreibzugriff nur auf die Zellen `gmsr`/`cnhs`, Rücklesen wie Android, eigener Schalter, zuletzt |
| Bus `hsi2c_8` geteilt mit der Haptik | Zeitüberschreitungen | EEPROM-Zugriffe selten (Start, alle 0,64 Zyklen); Haptik-Probe in der Abnahme |
| Rückkehr zu Android | Android findet Version 7 und gültigen Zustand | günstiger als heute; kein Sonderformat einführen |
| Weckungen | dSOCi statt SALRT | gleiche Häufigkeit (1 %), 500 ms Wartezeit bleibt |
| Laden mit Lader an | `LdMdl` unter Strom | wie Android zulässig; erste Probe trotzdem mit `lader.py aus` und ruhendem Gerät, damit VFSOC nahe der Ruhespannung liegt |

Notschalter (alle neu, Vorgabe bis zur Abnahme „aus“):
- Kernel-Zeile `max17042_battery.gs101_modell=0` → Verhalten wie r296 (kein Laden, Patch 0005 aktiv, SALRT-Alarme).
- `max17042_battery.gs101_speichern=0` → nie ins EEPROM schreiben (Vorgabe bis Schritt 6).
- `max17042_battery.gs101_batt_id=N` → ID erzwingen (Androids `maxim,force-batt-id`), nur für Tests.
- Notfalls `nvmem-cells` aus dem DT nehmen (Neubau) → ID unbekannt → kein Laden.
- Ein geladenes Modell bleibt im Chip, bis er zurückgesetzt wird; „zurück“ heißt bei H1: Schalter auf 0 und neu starten.

## 6. Schritte

### Schritt 0 – Vorarbeit ohne Gerät
- Stock-dtbo (Overlay Board 0x20304) dekompilieren, `maxim,fg-data` gegen `R/gs101-oriole-battery-data.dtsi` vergleichen (Version, 48 + 27 Wörter je Zelle). Bei Abweichung gilt die dtbo.
- REA Bootloader: Funktionstabelle des Messchips (`_DAT_ffff0000f8b07598`, Einträge +0x28 „POR lesen“, +0x30 „Reset“; ABL:125760–125900) auflösen: Welche Register schreibt der Reset, wird er für oriole bei jedem Start gerufen, schreibt der Bootloader DesignCap?
- `G/max1720x_outliers.c` und `max17201_init_fix_capacity` (`G/max1720x_battery.c:4876–4992`) lesen: bleibt die Drift-Korrektur für oriole wirklich aus?
- Datenblatt-Abgleich Einschaltwerte (DesignCap 0x0BB8, TaskPeriod 0x1680, Config, `TEX`).
- **Abnahme:** Notiz im Ledger, DT-Daten bestätigt.

### Schritt 1 – Abzug nur lesend (kein neuer Kernel)
- `tools/fg/fg-lesen.py` um `--abzug` erweitern: alle Register aus 1.1, die Android liest (0x00–0x4F, 0xB0–0xBF, 0xD0, 0xDC–0xDF, 0xFB, 0xFF), je Register eine `I2C_RDWR`-Transaktion. **Nicht** 0x60–0x63 und 0x80–0xAF (gesperrt, liefern nur 0xFFFF; Entsperren wäre ein Schreibzugriff).
- EEPROM: `modprobe at24`, dann `/sys/bus/i2c/devices/*-0050/eeprom` einmal ganz lesen (1024 Byte, Datei nach `docs/e/`, nicht ins öffentliche Repo – enthält die Pack-Seriennummer). Auswerten mit neuem `tools/fg/eeprom-lesen.py`: `BRID` (0x17), `GMSR` (0x42, mit CRC und Androids Plausibilitätsprüfung), `CNHS` (0x5A), Herstellerfelder.
- Dreimal: direkt nach einem Kaltstart, nach einem Neustart, nach einigen Stunden Betrieb. Vergleich `Timer`/`TimerH`, `Cycles`, `DesignCap`, `TaskPeriod`, `Temp` (bewegt sie sich?), `FullCapRep/Nom`, `RCOMP0`, `TempCo`, `QRTable`.
- **Abnahme:** Zelle bekannt (2 oder 3), H1/H2 entschieden, `GMSR` gültig oder nicht, Tabelle „Chip jetzt / Android-Startwert / `GMSR`“ im Ledger.
- Fragen an diesen Schritt: Ist `at24` geladen und antwortet das EEPROM? Stimmen `GMSR`-Werte noch (letzter Android-Lauf Oktober)? Wie groß ist `CNHS · 2`?

### Schritt 2 – Kernel r297 (RAM): Daten und Erkennung, ohne Schreiben
- DT: `maxim,fg-data` (drei Zellen), `maxim,filtercfg-*`, `nvmem-cells`; `at24` fest eingebaut oder Aufschub.
- Treiber: DT einlesen (Längen 48 und 27/28 prüfen wie `G/max_m5.c:1456–1555`), ID lesen, Knoten wählen, `GMSR`/`CNHS` lesen und prüfen. Meldung „Zelle …, Version Chip 0x7f / Soll 7, würde laden“. debugfs (root) `max77759-fg/`: `register` (Abzug im Treiber), `modell` (DT-Daten), `zustand` (Chip gegen `GMSR` gegen DT), `gmsr`.
- KUnit: Parameter-Zuordnung, CRC8 gegen einen echten `GMSR`-Abzug aus Schritt 1, Plausibilitätsprüfungen, Zellwahl.
- **Abnahme:** RAM-Start mit Rettungsmarke, „USB eingerichtet“, Meldungen stimmen mit Schritt 1, Registerabzug vor/nach dem Start unverändert bis auf laufende Werte, Laden/Entladen/Schlaf wie r296.

### Schritt 3 – Modell einmal von Hand laden (RAM)
- Ladeweg 2.2 vollständig, ausgelöst nur über debugfs `max77759-fg/laden` (Androids `sync_model`), Schalter `gs101_modell` bleibt 0. Lernwerte noch nicht aus `GMSR` (DT-Startwerte), kein EEPROM-Schreiben. Nach dem Laden TaskPeriod neu lesen, Patch 0005 für diesen Chip stilllegen.
- Vorher: Akku 40–80 %, Lader aus, 10 min Ruhe, Abzug sichern.
- **Abnahme:** Rücklesen der Kennlinie gleich; `TALRT` oberes Byte 7; POR gelöscht; `TaskPeriod` 0x2D00; `Config` 0x4217, `Config2` 0x0090 (ohne LdMdl); `charge_full_design` 4524 mAh; `RepSOC` höchstens wenige Prozent neben `VFSOC`; `Temp` plausibel und beweglich; kein I²C-Fehler; 30 min Entladen und Laden: Strom wie vorher, `charge_now` folgt dem Coulomb-Zähler, 1-%-Schritte.
- Fragen: Liefert der gesperrte Modellbereich 0xFFFF? Wie lange dauert `LdMdl`? Wie weit springt die Anzeige?

### Schritt 4 – Selbsttätig wie Android (RAM, dann Entscheidung)
- Beim Probe: POR → laden; kein POR, Version falsch → Chip-Reset (0x60 = 0x000F, 150 ms) und laden; Version richtig → Zustand prüfen wie `max1720x_init_max_m5`.
- IRQ: POR → neu laden, POR erst danach löschen; 1-%-Meldung über dSOCi statt SALRT; Löschen der STATUS-Bits wie `G/max1720x_battery.c:3077–3151`.
- FilterCfg nach Temperatur (10 °C, 3 K).
- Wiederholung nach 60 s bei Fehler.
- **Abnahme:** drei Neustarts (bei H1 lädt jeder), Meldung „Modell geladen, Version 7“ je Start; `deep-zyklen.sh` und `alltag-kabel.sh` unverändert; Weckungen je 1 % wie r288 (eine Unterbrechung je Schritt); Notschalter `gs101_modell=0` geprüft.

### Schritt 5 – Lernwerte und Zyklen aus dem EEPROM (nur lesen)
- Beim ersten Laden seit dem Start `GMSR` einsetzen (2.3), `CV_MixCap`/`HalfTime` wie Android; Zyklen aus `CNHS` wiederherstellen (2.4); `cycle_count` in ganzen Zyklen.
- **Abnahme:** nach dem Start `FullCapRep/Nom`, `RCOMP0`, `TempCo`, `QRTable` = `GMSR`; `Cycles` ≥ `CNHS · 2`; `charge_full` plausibel (unter 4524 mAh · 110 %); mit absichtlich verworfenem `GMSR` (KUnit) greifen die DT-Werte.

### Schritt 6 – Lernwerte und Zyklen sichern (EEPROM schreiben)
- `GMSR` alle 64 Registerschritte, `CNHS` bei dSOCi, mit Rücklesen (2.3/2.4); Schalter `gs101_speichern`, Vorgabe erst nach der Abnahme 1.
- Vorher EEPROM-Vollabzug, Vergleich danach: nur 0x42–0x58 und 0x5A–0x5B dürfen sich ändern.
- **Abnahme:** ein erzwungener Sicherungslauf (debugfs), CRC stimmt, Neustart lädt die frisch gesicherten Werte; Haptik funktioniert (gleicher Bus).
- Ohne diesen Schritt beginnt bei H1 jedes Lernen nach jedem Start beim alten Android-Stand.

### Schritt 7 – Flashen und Kaltstart
- Kernel-Zeile `max17042_battery.gs101_modell=1` (Gerätepaket), Kaltstart-Rettung, erster Kaltstart mit dem Nutzer.
- **Abnahme:** Kaltstart lädt das Modell, Anzeige plausibel, upower-Verlauf ohne Sprung nach dem Start.

### Schritt 8 – Alltagsabnahme
- Protokoll (alle 60 s: Spannung, Strom, `RepSOC`, `VFSOC`, `charge_now`, `charge_full`, Temperatur) über einen vollen Zyklus: Laden bis „Full“, Entladen bis zur Abschaltung.
- Erwartet: „100 %“ fällt mit dem Ladeende des Laders zusammen (IChgTerm 0x05A0, FullSOCThr 95 %); zwischen 100 % und Abschaltung fließen `charge_full` ± 3 % laut Coulomb-Zähler; Abschaltung nahe 3,3 V unter Last (V_empty 0xA561), nicht bei zweistelligem Ladestand; kein Sprung über einen Neustart (± 1 %); `charge_full` zwischen 80 und 105 % von 4524 mAh und über mehrere Zyklen stabil; Schlafbilanz (`schlafbilanz.sh`) unverändert.
- Vergleich mit Android: Startwerte und Grenzen aus dem DT, gelernte Werte aus dem `GMSR`-Abzug von Schritt 1 (letzter Android-Stand). Ein Android-Gegenlauf wäre nur über `flash-all.sh` möglich und ist nicht vorgesehen.

## 7. Offene Fragen am Gerät

1. Zelle: `BRID` 2 (COS) oder 3 (LSN)? Sonstiger Wert → Rückfrage vor jedem Laden.
2. Reset bei jedem Start (H1)? `Timer`/`TimerH`, `Cycles` direkt nach dem Start.
3. `GMSR` gültig (CRC, Plausibilität)? `CNHS`-Stand?
4. `Temp` bei `TEX = 1`: bewegt sie sich?
5. Antwortet das EEPROM neben der Haptik zuverlässig (400 kHz)?
6. Verhalten des gesperrten Modellbereichs (0xFFFF?), Dauer von `LdMdl`.
7. Größe des Sprungs der Anzeige beim ersten Laden.
8. Schreibt der Bootloader nach einem geladenen Modell weiter DesignCap (H2), d. h. steht nach einem Neustart ohne Reset wieder 3000 im Register? Bei H1 erledigt.

## 8. Umfang

| Teil | Zeilen (geschätzt) |
|---|---|
| `max77759_fg_model.c/.h` (DT, Laden, Zustand, EEPROM, debugfs) | 600–700 |
| Änderungen `max17042_battery.c` (Aufrufe, dSOCi, POR im IRQ, TaskPeriod, FilterCfg, Zyklen, Schalter, Patch 0005 abgrenzen) | 120–160 |
| DT (Modelldaten dreier Zellen, nvmem-Zellen, FilterCfg) | 130–150 |
| KUnit | 180–220 |
| Werkzeuge (`fg-lesen.py --abzug`, `eeprom-lesen.py`, Abnahme-Protokollskript) | 180–220 |
| Doku (Ledger, Status, offene Tests) | Rest |

Kernelpakete: r297 (Schritt 2), r298 (3), r299 (4), r300 (5), r301 (6); Gerätepaket r47 für die Kernel-Zeile (Schritt 7). Schritte 1–3 brauchen den Nutzer nicht; Schritt 7 (Kaltstart) und die Entladung bis zur Abschaltung in Schritt 8 schon.

## Nachtrag 2026-12-14 09:35 – Schritt 1 am Gerät (nur lesend, r296)

- `tools/fg/fg-lesen.py --abzug --nur-android` und `--eeprom` (Fable; je Register eine `I2C_RDWR`-Transaktion, Sperrbereiche 0x60–0x63/0x80–0xAF ausgelassen; EEPROM über at24, Abzug auf dem Handy `/var/tmp/pack-eeprom.bin`, enthält die Seriennummer – nicht im Repo).
- **Zelle: BRID = 3 → Lishen (`maxim,lsn-a1-3k`).**
- **EEPROM GMSR (Androids gesicherte Lernwerte) gültig, CRC 0xCA stimmt:** RComp0 0x0757, TempCo 0x1002, FullCapRep 4226 mAh, FullCapNom 4172 mAh, QRTable 0x2D00/0x1400/0x0780/0x0680, CV_MixCap 3128 mAh, CV_HalfTime 0x0600; Zyklen 478,4 (CNHS 478,7). Der Akku hat ~478 Zyklen und ~93 % Restkapazität.
- **Chip jetzt (Akku voll am Kabel):** Status 0x0082 (POR, dSOCi), TAlrtTh 0x7F80 (Modellversion 127 = Einschaltwert, kein Android-Modell), Cycles 1,08, DesignCap 4524 (Patch 0005), TaskPeriod 0x1680 (175 ms), Config 0x2354 (Tex, Ten, TS …), Config2 0x0054, FilterCfg 0xCEA4, LearnCfg 0x2633, RComp0 0x0700, TempCo 0x263D (Standard statt gelernt), FullCapRep 4048, FullCapNom 4314 mAh; **RepSOC 99,98 % gegen VFSOC 95,5 %**, VCell 4253 mV.
- Bestätigt: Im Chip läuft die Standardkennlinie mit zurückgesetzten Lernwerten; Androids Daten (Lishen-Modell aus dem DT + GMSR aus dem EEPROM) liegen vor. Weiter mit Schritt 2 (r297: DT-Daten, Zellerkennung, debugfs, ohne Schreiben).

## Nachtrag 2026-12-14 09:22 (Uhr des Baurechners) – Schritt 2 gebaut: Kernel r297 (nicht am Gerät geprüft)

- **Stand:** Kernel `linux-k4` `haupt-r193`: `865d2d6ab` (DT, Patch 0177) und `485574d0b` (Treiber, Patch 0178); pmaports `local/e2-aoc` `14436bef49` (r297, `CONFIG_BATTERY_MAX77759_FG_MODEL=y`); Paket `~/kt-akku/linux-postmarketos-gs101-7.3-r297.apk` (Baurechner); pmaports-Patch 0260. KUnit 8/8 (`kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir ../linux-kunit-akku --kunitconfig drivers/power/supply`, Gegenprobe mit falschem Polynom/Versionsschieber schlägt fehl), W=1 ohne Warnung, checkpatch 0 Fehler.
- **Schreibt nichts:** `max77759_fg_model.c` enthält keinen Schreibzugriff auf Regmap oder nvmem; das EEPROM steht im DT zusätzlich auf `read-only` (bis Schritt 6). Der gesperrte Kennlinienbereich 0x80–0xAF wird nicht gelesen.
- **DT:** `gs101-oriole-battery-data.dtsi` unverändert aus den Android-Quellen (drei Zellen, je 48 + 27 Wörter, Version, auch `maxim,fg-aafv`, das der Messchip nicht nutzt) unter `fuel-gauge@36 { maxim,fg-data { … } }`, dazu `maxim,batt-id-range-pct = <0>` und `maxim,filtercfg-*`. EEPROM: `nvmem-layout` (`fixed-layout`) mit `brid@17` (1), `gmsr@42` (23), `cnhs@5a` (2). **Schritt 0 (Abgleich mit der Stock-dtbo) steht noch aus** – die Daten stammen aus den Quellen.
- **Treiber:** Zellen aus dem DT (Längenprüfung wie `max_m5_init_data`), Akku-ID aus `brid`, Zellwahl wie `max1720x_find_batt_node`, GMSR mit CRC8 und Prüfung wie `max_m5_check_state_data`, CNHS; Meldung, was Android beim Start täte. Das EEPROM wird aus einer Arbeit gelesen (`at24` bleibt Modul; bis 60 Versuche im Sekundenabstand).
- **debugfs `/sys/kernel/debug/max77759-fg/`** (root): `modell` (Schalter, Akku-ID, Quelle, Zelle, Version Chip gegen DT, Status, TaskPeriod, Urteil, alle Zellen, Kennlinie und Parameter der gewählten), `gmsr` (EEPROM bei jedem Lesen neu: BRID, GMSR roh und dekodiert, CRC, Androids Prüfung, CNHS), `vergleich` (27 Parameter + CGain: Chip / Modell / GMSR, dazu CV_MixCap, CV_HalfTime, Cycles, Version, Kapazitäten in mAh je nach TaskPeriod, RepSOC/VFSOC), `laden` (Schreiben gibt `-EPERM`).
- **Schalter:** `max17042_battery.gs101_modell` 0 = aus (wie r296, kein debugfs, kein EEPROM-Zugriff), **1 = nur lesen (Vorgabe r297)**, 2 = für das selbsttätige Laden vorgesehen (in r297 wie 1); `max17042_battery.gs101_batt_id=N` erzwingt die Akku-ID.

### Erwartete Ausgabe am Gerät (Lishen, Werte aus dem Nachtrag 09:35)

- `dmesg`: `Akkumodell: Zelle maxim,lsn-a1-3k (ID 3, EEPROM (BRID)), Version Chip 127 / Soll 7, Status 0x0082: Android würde das Modell laden (POR); GMSR gültig; nur lesend (Schritt 2)` (Status je nach dSOCi 0x0002 oder 0x0082).
- `modell`: `Akku-ID: 3, Quelle: EEPROM (BRID)`, `Zelle: maxim,lsn-a1-3k`, `Modellversion: Chip 127 (TAlrtTh 0x7f80) / DT 7 -> weicht ab`, `TaskPeriod: Chip 0x1680 / Modell 0x2d00`, `Urteil: Android würde das Modell laden (POR)`, drei Zellen mit `*` vor Lishen, Kennlinie beginnt `a500 b750 b840 b9a0 …`.
- `gmsr`: `BRID 0x17 = 3`; `GMSR 0x42, 23 Byte: 57 07 02 10 41 08 e2 ba 26 08 00 2d 00 14 80 07 80 06 1c 06 00 06 ca` (aus den Feldwerten und der CRC rekonstruiert; Cycles 0xbae2 = 478,42); RCOMP0 0x0757, TempCo 0x1002, FullCapRep 0x0841 = 4226 mAh, FullCapNom 0x0826 = 4172 mAh, CV_MixCap 0x061c = 3128 mAh, CV_HalfTime 0x0600; `CRC8 = 0xca, gerechnet 0xca -> stimmt`; `Androids Prüfung (DesignCap 0x08d6): gültig`; `Android setzte ein: …, dQacc = 0x0082`; `CNHS 0x5a = 0x5d7f -> 478,70 Zyklen` (± wenige Hundertstel).
- `vergleich` (Chip / Modell / GMSR): Config 0x2354 / 0x4217, Config2 0x0054 / 0x0090, LearnCfg 0x2633 / 0x260e, FilterCfg 0xcea4 / 0xc623, TaskPeriod 0x1680 / 0x2d00, RCOMP0 0x0700 / 0x0760 / 0x0757, TempCo 0x263d / 0x0c02 / 0x1002 – alles „weicht ab“. DesignCap roh 0x11ac gegen 0x08d6 („weicht ab“), in mAh aber 4524 gegen 4524 (Taktperiode). FullCapRep Chip 4048, Modell 4674, GMSR 4226 mAh; FullCapNom 4314 / 4674 / 4172 mAh. `Zyklen: Chip 1,08 …, CNHS 478,70 … -> Android schriebe den CNHS-Stand ins Register`.

### Abnahme (RAM, mit Rettungsmarke)

1. Akkustand prüfen, Abzug vorher: `tools/fg/fg-lesen.py --abzug --nur-android > vor.txt`. Paket r297 aufs Handy und installieren, `sudo touch /var/lib/oriole-testboot; sync`, RAM-Start r297 wie üblich, „USB eingerichtet“ abwarten.
2. `dmesg | grep -i akkumodell`; `cat /sys/module/max17042_battery/parameters/gs101_modell` → 1.
3. `sudo cat /sys/kernel/debug/max77759-fg/modell`, `…/gmsr`, `…/vergleich` – gegen die Erwartung oben und gegen `fg-lesen.py --eeprom`.
4. `echo 1 | sudo tee /sys/kernel/debug/max77759-fg/laden` → „Operation not permitted“.
5. `ls -l /sys/bus/i2c/devices/4-0050/eeprom` → ohne Schreibrecht; `fg-lesen.py --eeprom` liest weiter.
6. Abzug nachher (`--abzug --nur-android`), `diff` gegen vorher: nur laufende Werte; `gmsr` zweimal lesen, GMSR/CNHS unverändert.
7. Haptik (gleicher Bus), Laden/Entladen, ein deep-Zyklus wie r296; `upower -i` wie vorher.
8. Notschalter: RAM-Start mit `max17042_battery.gs101_modell=0` (`scripts/bootimg-cmdline.py`) → kein Verzeichnis `max77759-fg`, keine Meldung; mit `gs101_batt_id=2` → Zelle `maxim,cos-a1-2k`, Quelle „erzwungen“.
9. Danach Paket r296 zurückspielen (r297 nicht flashen, solange Schritt 3 folgt).

### Was Schritt 3 braucht

- Ladeweg 2.2 in `max77759_fg_model.c`; `laden` freigeben. Die Datei bekommt dafür Schreibzugriffe: Kennlinie als eine Blockübertragung (48 Wörter ab 0x80) und 0x62/0x63 in einer Übertragung (`regmap_bulk_write`, Regmap ist „native endian“ – Bytefolge am Bus mit KUnit-Attrappe prüfen), 0x60 nur mit den Konstanten 0x0080/0x0000 (0x000F = Reset erst in Schritt 4).
- **TaskPeriod:** `chip->task_period` (`max17042_battery.c`) wird nur im Probe gelesen. Nach dem Laden (0x1680 → 0x2D00) neu lesen, sonst sind `charge_full_design`, `charge_full`, `charge_now`, `charge_counter` um den Faktor 2 zu klein. Dafür braucht das Modell einen Rückweg in den Treiber (Rückruf oder gemeinsamer Zustand).
- **Patch 0005 (`max17042_apply_battery_capacity`):** läuft im Probe vor jedem Laden und schreibt bei H1 nach jedem Start DesignCap/FullCap*/dQacc/dPacc/RepCap/MixCap. Für den MAX77759 stilllegen, sobald das Modell geladen wird (Schritt 3: nach dem Laden von Hand ist er wirkungslos, weil 4524 · 0x1680 / 0x2D00 = 2262 = DesignCap des Modells; ab Schritt 4 darf er vor dem Laden nicht mehr schreiben).
- **Leser sperren:** gemeinsamer Mutex mit `max17042_get_property` (Androids `model_lock`), damit `RepCap = 0` nie nach außen kommt; `pm_stay_awake` während des Ladens.
- **Alarme:** Nach dem Laden gilt Config 0x4217/Config2 0x0090 (dSOCi an). Mainline setzt weiter SALRT ±1 % und lässt POR stehen; für Schritt 3 prüfen, dass der IRQ-Handler mit dSOCi neben SALRT nicht doppelt weckt (endgültig in Schritt 4), und POR nach dem Laden löschen wie Android.
- Lernwerte in Schritt 3 noch nicht aus der GMSR (DT-Startwerte), kein EEPROM-Schreiben; `read-only` am EEPROM bleibt bis Schritt 6.
- Vorbedingungen am Gerät: 40–80 %, Lader aus, 10 min Ruhe, Abzug sichern.

### Abweichungen von Android (r297)

- **EEPROM fehlt:** Android nimmt nach 5 Aufschüben die Akku-ID 0 (generisches Modell, `Config2 = 0`); hier bleibt die Zelle unbekannt, kein Modell (Abschnitt 5, „falsche Zelle“). `Config2 = 0` bei ID 0/170 wird nicht geschrieben (nur lesend).
- **EEPROM-Zugriff:** Zellen aus dem DT über das nvmem-Gerät (`nvmem`/`nvmem-names = "pack"`) statt `gbms_storage` mit festen Adressen. **Nicht `nvmem-cells`** wie in 4.3 vorgesehen: fw_devlink macht daraus eine Lieferantenbindung, ein gescheiterter `at24`-Probe hielte den Messchip (und damit die Akkuanzeige) für immer auf. Damit entfällt auch `EEPROM_AT24=y`; der Notschalter „`nvmem-cells` aus dem DT nehmen“ heißt jetzt „`nvmem` aus dem DT nehmen“.
- **Schalter `gs101_modell` mit drei Stufen** (0/1/2) statt 0/1: Stufe 1 ist das reine Lesen. In Schritt 7 lautet die Kernel-Zeile dann `max17042_battery.gs101_modell=2`.
- Zustandsprüfung bei passender Version (`max_m5_model_check_state`, `Config.TEN`) fehlt noch (Schritt 4); das Urteil in `modell` kennt nur POR und Version.
- Kindknoten werden direkt unter `maxim,fg-data/maxim,config` gesucht (Android: `of_find_node_by_name` ab dem Chipknoten).

## Nachtrag 2026-12-14 09:30 – Schritt 2 am Gerät bestanden (r297, nur RAM)

- r297 (Patches 0177/0178, Kernel `865d2d6ab`/`485574d0b`, pmaports `14436bef49`, Export 0260): Start meldet „Zelle maxim,lsn-a1-3k (ID 3, EEPROM (BRID)), Version Chip 127 / Soll 7, Status 0x0082: Android würde das Modell laden (POR); GMSR gültig; nur lesend“. `modell`, `gmsr` (CRC 0xCA stimmt, Werte wie Schritt 1, CNHS 478,72 Zyklen) und `vergleich` wie erwartet; `laden` → `EPERM`.
- Registerabzug vor/nach dem Start: nur laufende Messwerte verschieden – kein Schreiben.
- Auffällige Abweichungen Chip ↔ Modell (Lishen): Config 0x2354/0x4217, Config2 0x0054/0x0090, FilterCfg, LearnCfg, RelaxCfg, MiscCfg, IChgTerm 0x03C0/0x05A0, FullSOCThr 0x5000/0x5F00, TGain/TOff, Curve, QRTable, RCOMP0/TempCo, TaskPeriod 0x1680/0x2D00; FullCapRep 4050 (Chip) gegen 4226 mAh (gelernt). RepSOC 100 % gegen VFSOC 95,6 %.
- deep 1/1 ohne Fehler. Danach Paket r296 zurückgespielt.

## Nachtrag 2026-12-14 09:45 (Uhr des Baurechners) – Schritt 0 erledigt, Schritt 3 gebaut: Kernel r298 (nicht am Gerät geprüft)

### Schritt 0 – Modelldaten gegen die Stock-dtbo: gleich

- Quelle: `stock/oriole-cp3a.261005.002.a1/dtbo.img` (sha256 `1cf225a501a6fc95…`), `mkdtboimg dump`, 18 Overlays, `dtc`. Der Messchip-Knoten `max77759fg@36` steht vollständig im Overlay (`fragment@33`), nicht in der Haupt-DTB. Dieses Handy nimmt Eintrag 0 (`board_id` 0x20304, `board_rev` 0x10000; `logbuch.md:883`).
- Verglichen wurde byteweise (`fdtget -t bx`) gegen `linux-k4/arch/arm64/boot/dts/exynos/google/gs101-oriole-battery-data.dtsi` (mit `cpp`/`dtc` übersetzt), alle drei Zellen, je Eigenschaft.

| Eigenschaft | Stock-Overlay 0x20304/0x10000 | r297-DT (Quellen) | Urteil |
|---|---|---|---|
| Zellknoten | `maxim,default-a1-0k`, `maxim,cos-a1-2k`, `maxim,lsn-a1-3k` | dieselben | gleich |
| `maxim,batt-id-kohm` (0k/2k/3k) | 0 / 2 / 3 | 0 / 2 / 3 | gleich |
| `maxim,model-version` | 1 / 7 / 7 | 1 / 7 / 7 | gleich |
| `maxim,fg-model` Lishen, 48 Wörter (96 Byte) | `a500 b750 b840 b9a0 bbe0 bcb0 be30 bfb0 c0e0 c3f0 c760 ca40 cd20 d160 d500 dc40 0120 12a0 0e80 0ef0 1450 1ae0 12f0 10f0 0a10 0790 07e0 0800 0680 0700 0660 0660`, dann 16 × `0200` | dieselben | gleich, Wort für Wort |
| `maxim,fg-model` generisch und Coslight | je 96 Byte | dieselben | gleich |
| `maxim,fg-params` Lishen, 27 Wörter (54 Byte) | `f060 0839 260e 4217 0090 5f00 0921 08d6 0c80 0092 0921 a561 2d00 1400 0780 0680 0760 0c02 05a0 ed51 1eba 0014 3870 0000 2241 c623 2d00` | dieselben | gleich |
| `maxim,fg-params` generisch und Coslight | je 54 Byte | dieselben | gleich |
| CGain (28. Wert) | fehlt | fehlt | gleich → Vorgabe 0x0400 |
| `maxim,rsense-default` | 500 (5 mΩ) | `shunt-resistor-micro-ohms = <5000>` | gleich |
| `maxim,batt-id-range-pct` | 0 | 0 | gleich |
| `maxim,filtercfg-temp` / `-hysteresis` | 100 / 30 | 100 / 30 | gleich |
| `maxim,filtercfg-default` / `-adjust` | 0xC623 / 0xC615 | 0xC623 / 0xC615 | gleich |
| `maxim,rc-enable`, `maxim,capacity-*`, `maxim,force-batt-id` | nicht vorhanden | nicht vorhanden | gleich (Drift-Korrektur und RC-Umschaltung bleiben aus) |
| `maxim,fg-aafv` (alle Zellen) | `0 95 15 0x5a0, 20 90 15 0x2d0, 40 85 15 0x2d0, 60 80 15 0x2d0, 80 75 15 0x2d0, 100 70 15 0x2d0` | `200 0 95 0xff, 400 20 90 0xff, …` | **weicht ab** – anderes Tabellenformat des neueren `google_battery`; der Messchip liest die Eigenschaft nicht, unser Treiber auch nicht. DT unverändert gelassen; fällig erst mit einem Port von `google_battery` (dann gilt die Stock-Fassung). |

- Die Overlays 0x20302 und 0x20303 (Rev. 0x10000/0x10100) tragen dieselben Modelldaten. Ältere Stände (0x20303 Rev. 0x10002, 0x2020x/0x2022x) haben Version 6 und andere Zellen (`cos-a1-1k`, `lwn-a1-4k`) – für dieses Handy ohne Belang.
- **Ergebnis:** Kennlinie, alle Parameter, Version, FilterCfg-Varianten und Rsense stimmen mit dem überein, was Android auf diesem Handy lädt. Keine DT-Änderung in r298.
- **Offen geblieben:** Bootloader-Reset (Funktionstabelle des Messchips im ABL) nicht aufgelöst. Die Abnahme von Schritt 3 beantwortet die Frage am Gerät (Punkt 9 unten: steht das Modell nach einem Neustart noch im Chip?). Datenblatt-Abgleich der Einschaltwerte entfällt, die Werte sind in Schritt 1/2 gelesen.

### Schritt 3 – Kernel r298

- **Stand:** Kernel `linux-k4` `haupt-r193` `02fdea9a7` (Patch 0179), pmaports `local/e2-aoc` `593eb00f23` (r298), Paket `~/kt-akku/linux-postmarketos-gs101-7.3-r298.apk` (Baurechner, sha256 `9949b87cf758cffd1f4c…`), pmaports-Export 0261. KUnit 15/15 (davon 6 neue gegen die Register-Attrappe), W=1 ohne Warnung, checkpatch 0 Fehler/0 Warnungen. Gegenproben brechen die Tests: 0x60-Freigabe = 0x000F, Entsperrcodes vertauscht, Kennlinie Big Endian, Vergleich beim Zurücklesen entfernt, zwei Parameter vertauscht.
- **Ladeweg** (`max77759_fg_model.c`, `m5_laden` → `m5_laden_kern`), Reihenfolge wie 2.2:
  1. Pack-EEPROM frisch lesen; nur beim ersten Laden seit dem Start die GMSR prüfen und einsetzen (RCOMP0, TempCo, FullCapRep, FullCapNom, QRTable00–30, dQacc = FullCapNom >> 4).
  2. `FStat.DNR` abwarten (20 × 50 ms; wie Android geht es auch weiter, wenn es stehen bleibt).
  3. `Config2.LdMdl` gesetzt → `-EINVAL`, kein Schreibzugriff.
  4. Kennlinie, bis 3 Versuche: 0x62/0x63 = 0x0059/0x00C4 in einer Übertragung (Bus: `62 59 00 c4 00`), 48 Wörter ab 0x80 als ein Block (`80 00 a5 50 b7 …`, 97 Byte), zurücklesen, vergleichen; danach sperren (`62 00 00 00 00`) und lesend prüfen (0xFFFF erwartet, kein Fehler).
  5. Bis 3 Durchläufe: 500 ms; `RepCap = 0`, `RelaxCfg`, **0x60 = 0x0080**, `VFSOC0 = VFSOC`, `LearnCfg`, `Config`, `Config2`, `FullSOCThr`, `FullCapRep`, `DesignCap`, `dPacc`, `dQacc`, `FullCapNom`, `V_empty`, `QRTable00/10/20/30`, `RCOMP0`, `TempCo`, `TaskPeriod`, `IChgTerm`, `TGain`, `TOff`, `MiscCfg`, 0x60 = 0x0080, `AtRate`, `CV_MixCap = FullCapNom · 75 %`, `CV_HalfTime = 0x0600`, `ConvgCfg`, 0x60 = 0; `TCurve`, `FilterCfg`, `CGain`, Version ins obere Byte von `TAlrtTh`; `Config2 |= LdMdl`, bis 20 × 50 ms auf Löschen und `RepCap ≠ 0` warten, Version gegenlesen; Plausibilität |FullCapNom − FullCapRep|. Rücklesen (3 Versuche, 10 ms) bei denselben Registern wie Android.
  6. POR löschen, Zyklen: `Cycles = CNHS · 2`, wenn größer als das Register.
  7. Treiber liest `TaskPeriod` neu (`max17042_modell_chip_neu`), `power_supply_changed`.
- **0x60:** nur über die Konstanten `M5_COMMAND_EXTRA_FREI` (0x0080), `…_GESPERRT` (0) und `M5_COMMAND_HARDWARE_RESET` (0x000F, nur in `m5_zuruecksetzen`); KUnit prüft, dass beim Laden kein Reset am Bus erscheint.
- **Sperren:** `chip->model_lock` (Androids `model_lock`) um `get_property`, `set_property` und den IRQ-Handler; das Laden hält sie durchgehend, dazu eine eigene Wakeup-Quelle `max77759-fg-modell`.
- **Kapazität (Patch 0005):** `max17042_apply_battery_capacity` schreibt nicht, wenn das Modell im Chip steht (`max77759_fg_model_im_chip`: POR gelöscht, Version ≠ 0x7F, TaskPeriod 0x2D00). Nach `zuruecksetzen` richtet der Treiber Kapazität und Alarme wie beim Start neu ein.
- **Bedingungen für `laden`** (sonst `-EBUSY`, Grund im dmesg und in `cat laden`): Schalter `gs101_modell` ≥ 1, Zelle mit Modelldaten, Pack-EEPROM lesbar, Modell noch nicht im Chip, **RepSOC und VFSOC beide 40–80 %**, Akkustrom höchstens +50 mA (Lader aus). `echo 1 > /sys/module/max77759_fg_model/parameters/laden_erzwingen` übergeht Akkustand, Strom, „schon geladen“ und das EEPROM (nur für Tests).
- **debugfs `max77759-fg/`:** `laden` (lesen: Bedingungen jetzt und letztes Ergebnis; `echo 1`: einmal laden), `zuruecksetzen` (`echo 1`: Androids `max1720x_full_reset` = 0x60 = 0x000F, 150 ms, POR prüfen, DNR abwarten, Treiber neu einrichten), `modell` (zusätzlich „Geladen: ja/NEIN, Zeit, Dauer, Fehler bei Schritt“, „Zurückgesetzt: …“, „Modell im Chip: ja/nein“), `gmsr`, `vergleich` wie r297.

### Abnahme Schritt 3 am Gerät (RAM, mit Rettungsmarke)

Vorbedingungen: geflasht bleibt r296. Das Handy steht bei 100 % am Kabel; nötig sind RepSOC **und** VFSOC ≤ 80 % (und ≥ 40 %).

0. Entladen: `python3 /var/tmp/lader.py aus`, dann Last. Bis 80 % fehlen rund 20 % ≈ 0,8–0,85 Ah: bei Display an im Leerlauf (≈ 150 mA) etwa 5,5 h, mit Last (Display hell + `glmark2` in offener SSH-Sitzung oder `stress-ng --cpu 8`, ≈ 1–1,5 A) etwa 35–50 min, bei Display aus wach (≈ 60 mA) etwa 14 h. Verfolgen: `/sys/class/power_supply/max170xx_battery/capacity` und `tools/fg/fg-lesen.py` (VFSOC). Ziel 70–75 %, damit beide Werte sicher im Fenster liegen.
1. Akkustand prüfen, Paket r298 aufs Handy (`scp -l 48000`) und installieren, `sudo touch /var/lib/oriole-testboot; sync`, RAM-Start r298, „USB eingerichtet“ abwarten. Danach erneut `lader.py aus` (nach einem Neustart ist der Lader vermutlich wieder an – mit `cat …/laden` am Strom prüfen), Last weg, Display aus, **10 min Ruhe** (SSH-Sitzung offen halten, kein Schlaf).
2. Vorher sichern: `fg-lesen.py --abzug --nur-android > vor.txt`; `sudo cat /sys/kernel/debug/max77759-fg/{modell,vergleich,gmsr} > vor-debugfs.txt`; `cat /sys/class/power_supply/max170xx_battery/{capacity,charge_full,charge_full_design,charge_now,cycle_count,voltage_now,temp}`.
3. `sudo cat /sys/kernel/debug/max77759-fg/laden` → `Jetzt: RepSOC … %, VFSOC … %, Strom -… mA -> frei`. Bei „gesperrt: …“ den Grund beheben.
4. `echo 1 | sudo tee /sys/kernel/debug/max77759-fg/laden` (dauert etwa 1,5–2,5 s), dann `sudo dmesg | grep Akkumodell`.
5. Prüfen: `sudo cat …/modell` und `…/vergleich`, `fg-lesen.py --abzug --nur-android > nach.txt`, power_supply-Werte wie in 2.
6. 30 min entladen und laden (`lader.py an`): Strom wie vorher, `charge_now` folgt dem Coulomb-Zähler, 1-%-Schritte, `Temp` bewegt sich; ein deep-Zyklus (`rtcwake -m no -s 30; systemctl suspend`), Weckungen je 1 % zählen (`/proc/interrupts`, IRQ des Messchips).
7. Zweites `echo 1 > laden` → „gesperrt: Modell steht schon im Chip“ (`tee` meldet „Device or resource busy“).
8. Rückweg prüfen: `echo 1 | sudo tee …/zuruecksetzen` → dmesg „Akkumodell zurücksetzen: Status 0x0002 (POR) …“, „Akkumodell: TaskPeriod 0x2d00 -> 0x1680 (Chip zurückgesetzt)“, „Kapazität 3000 -> 4524 (Register) …“; `modell`: Version Chip 127, POR 1, „Modell im Chip: nein“; `charge_full_design` weiter 4524000. Danach (Bedingungen noch erfüllt) noch einmal laden – der Chip soll für Punkt 9 das Modell tragen.
9. Frage H1/H2 beantworten: Neustart in den geflashten r296 (Paket r296 vorher zurückspielen), dann `fg-lesen.py --abzug --nur-android`: `TAlrtTh` 0x7F80 + POR → der Chip wird bei jedem Start zurückgesetzt (H1); 0x07xx ohne POR → das Modell überlebt den Neustart (r296 kommt damit zurecht: TaskPeriod 0x2D00 wird im Probe gelesen, Patch 0005 findet 2262 = Sollwert und schreibt nicht).

### Erwartete Ausgaben

- dmesg beim Laden (Lishen, GMSR des Handys):
  - `Akkumodell laden: Zelle maxim,lsn-a1-3k, RepSOC 7x %, VFSOC 7x %, Strom -… mA, laden_erzwingen=0: frei`
  - `Akkumodell laden, vorher: Status 0x0002|0x0082, TAlrtTh 0x7f80 (Version 127), RepSOC …, VFSOC …, RepCap …, VCell … mV, Cycles 0x00.., …`
  - neun Zeilen `Lernwert … statt …`: FullCapRep 0x0841 statt 0x0921, dQacc 0x0082 statt 0x0092, FullCapNom 0x0826 statt 0x0921, QRTable00–30 (gleiche Werte), RCOMP0 0x0757 statt 0x0760, TempCo 0x1002 statt 0x0c02
  - `FStat 0x…, DNR gelöscht`
  - `Kennlinie maxim,lsn-a1-3k geschrieben (0x80-0xaf, 48 Wörter), Zurücklesen gleich, 1. Versuch`
  - `Kennlinie gesperrt, Lesen liefert 0xFFFF wie bei Android (erstes Wort 0xffff)` (beantwortet Frage 6)
  - `Parameter, TCurve, FilterCfg, CGain und Version 7 geschrieben`
  - `LdMdl gelöscht nach … ms, RepCap 0x….` (Android nennt etwa 400 ms)
  - `geschrieben FullCapNom 0x0826, FullCapRep 0x0841, DesignCap 0x08d6 (Schwelle 49); gelesen Nom …, Rep … (Abstand ≤ 49), Durchlauf 0`
  - `Modell in Ordnung, POR gelöscht (0)`; `Zyklen Register 1xx, CNHS 4787x (Überlauf 0), schreiben: ja`
  - 28 Zeilen `Name 0xReg: alt -> neu (Modell …)`, darunter `Config 0x1d: 0x2354 -> 0x4217`, `Config2 0xbb: 0x0054 -> 0x0090`, `DesignCap 0x18: 0x11ac -> 0x08d6`, `TaskPeriod 0x3c: 0x1680 -> 0x2d00`, `FilterCfg 0x29: 0xcea4 -> 0xc623`, `IChgTerm 0x1e: 0x03c0 -> 0x05a0`, `IAvgEmpty … wird nicht geschrieben`
  - `Akkumodell laden, nachher: Status 0x0000|0x0080, TAlrtTh 0x0780 (Version 7), RepSOC ≈ VFSOC, …, Cycles 0xbb00, CV_MixCap 0x061c, CV_HalfTime 0x0600`
  - `Akkumodell: TaskPeriod 0x1680 -> 0x2d00 (Modell geladen)`
  - `Akkumodell laden: fertig in … ms (LdMdl … ms), Zelle maxim,lsn-a1-3k, Version 7, Lernwerte aus der GMSR`
- `modell`: `Modellversion: Chip 7 (TAlrtTh 0x0780) / DT 7 -> gleich`, `Status: 0x00.., POR 0`, `TaskPeriod: Chip 0x2d00 / Modell 0x2d00`, `Urteil: Modell im Chip, Android würde nicht laden`, `Geladen: ja, <Zeit> UTC (… s seit dem Start), Dauer … ms, Versuche 1`, `Lernwerte: GMSR; LdMdl … ms; POR löschen 0; Zyklen 0`, `Modell im Chip …: ja`.
- `vergleich`: alle Zeilen „gleich“ bis auf Register, die der Chip selbst fortschreibt (FullCapRep/FullCapNom/dQacc/QRTable/RCOMP0 dürfen nach einiger Zeit wandern; direkt nach dem Laden gleich oder wenige Schritte daneben) und IAvgEmpty (wird nicht geschrieben); `Zyklen: Chip 478,7x …, CNHS 478,7x … -> Android schriebe nichts`.
- power_supply: `charge_full_design` 4524000 (unverändert, jetzt 0x08D6 × 2), `charge_full` ≈ 4226000 statt ≈ 4050000, `charge_now` passend zu RepSOC, `cycle_count` ≈ 47870 (Mainline gibt das Register roh aus = Hundertstel; ganze Zyklen folgen mit Schritt 5 des Plans), `temp_alert_max` zeigt 7,0 °C (oberes Byte von TAlrtTh = Modellversion; Temperaturalarm ist mit Config2 0x0090 aus).
- **Gelungen heißt:** `TAlrtTh` 0x07xx, POR 0, `Config` 0x4217, `Config2` 0x0090 (ohne Bit 5), `TaskPeriod` 0x2D00, `DesignCap` 0x08D6, Kennlinie zurückgelesen gleich, `RepSOC` springt auf den neu aus der Spannung gebildeten Wert (höchstens wenige Prozent neben dem neuen `VFSOC`), keine I²C-Fehler, `Temp` plausibel und beweglich.

### Risiken

- **Sprung der Anzeige:** `RepSOC` wird aus `VFSOC` der richtigen Kennlinie neu gebildet. Wie weit der neue `VFSOC` vom alten liegt, ist unbekannt (Frage 7); das Fenster 40–80 % hält den Sprung von upowers Abschaltgrenze fern.
- **Abbruch mitten im Laden:** POR bleibt stehen, der Chip rechnet mit gemischten Werten weiter, `chip->task_period` wird dann nicht neu gelesen (Kapazitäten ggf. Faktor 2 falsch). Abhilfe: `zuruecksetzen` oder Neustart, dann erneut laden. `modell`/`laden` nennen den gescheiterten Schritt.
- **IRQ doppelt je 1 %:** Nach dem Laden meldet der Chip dSOCi (Config2.DSOCEN), Mainline setzt zusätzlich SALRT ±1 %. Der Handler behandelt beide; möglich sind zwei Unterbrechungen je Prozent bis Schritt 4.
- **`temp_alert_max`/`temp_alert_min` beschreiben** (sysfs) zerstört die Modellversion im oberen Byte von `TAlrtTh` – nicht benutzen; in Schritt 4 für den MAX77759 sperren.
- **Laden bei laufendem Lader oder außerhalb 40–80 %** nur mit `laden_erzwingen` – nicht für die Abnahme.
- **`zuruecksetzen`** bildet den Ladestand wieder aus der Standardkennlinie (wie nach jedem Start bisher); die Anzeige springt zurück.
- Das EEPROM wird nicht beschrieben (`read-only` im DT bleibt); die Lernwerte, die der Chip ab jetzt fortschreibt, gehen beim nächsten Chip-Reset verloren (bis Schritt 6).

### Abweichungen von Android (r298)

- Laden nur von Hand, ein Durchgang, keine Wiederholung nach 60 s; Bedingungen Akkustand/Lader/EEPROM (Android lädt bedingungslos und nimmt bei unlesbarem Speicher die Startwerte).
- Scheitert die Kennlinie dreimal, wird der Bereich trotzdem wieder gesperrt (Android kehrt mit offenem Bereich zurück).
- `msleep(50)` statt `mdelay(50)` beim Warten auf `LdMdl`.
- Leeres `CNHS` (0xFFFF): Android schriebe den halben Registerstand ins EEPROM; hier nichts.
- Nach dem Reset wartet `zuruecksetzen` zusätzlich auf `FStat.DNR` und richtet Patch-0005-Kapazität und Alarme ein (Android lüde an dieser Stelle sofort das Modell).
- Kein `max_m5_fixup_outliers`, kein `prime_battery_qh_capacity` (Drift-Korrektur und `google_battery` fehlen).
- Der Vergleich der Kennlinie und die Übertragungen sind auf Little Endian am Bus festgelegt (`__le16`), Android schreibt den Speicherinhalt (auf arm64 dasselbe).

### Was Schritt 4 braucht

- Selbsttätig laden bei POR (Probe und IRQ), Chip-Reset bei falscher Version, Zustandsprüfung bei passender Version (`max_m5_model_check_state`, `Config.TEN`); Wiederholung nach 60 s.
- Patch 0005 darf vor dem Laden nicht mehr schreiben (heute schreibt er im Probe bei POR weiter DesignCap 4524 und RepCap/MixCap).
- dSOCi statt SALRT, STATUS-Bits wie Android löschen; `temp_alert_*` für den MAX77759 nicht schreibbar; FilterCfg nach Temperatur.
- `at24` ist beim Probe noch nicht da: Laden aus der Erkennungs-Arbeit heraus, sobald das EEPROM gelesen ist.

## Nachtrag 2026-12-14 10:25 – Schritt 3 am Gerät bestanden (r298, nur RAM): Modell geladen, übersteht Neustart

- Vorbedingung: `scripts/entladen-bis.sh 78 4` (Lader aus, 4× yes, ~1,1–1,3 A, 09:27–10:09), RAM-Start r298, 7 min Ruhe; `laden` meldete „frei“ (RepSOC 78 %, VFSOC 76 %).
- **Laden (10:18, 1529 ms, LdMdl 600 ms):** FStat.DNR gelöscht, Kennlinie Lishen geschrieben/zurückgelesen gleich (1. Versuch), gesperrt (liest 0xFFFF wie Android), Parameter + Version 7, POR gelöscht, Lernwerte aus der GMSR (FullCapRep/Nom 0x0841/0x0826, RCOMP0, TempCo, dQacc), Zyklen aus CNHS (Cycles 0xBB00 = 478,7). Danach Config 0x4217, Config2 0x0090, TaskPeriod 0x2D00, DesignCap 0x08D6, FilterCfg 0xC623, LearnCfg 0x260E, IChgTerm 0x05A0.
- **Ladestand: RepSOC 78,6 → 68,1 %, VFSOC 76,4 → 69,1 %** bei VCell ≈ 4,0 V – das Standardmodell zeigte rund 10 Prozentpunkte zu viel. `charge_full` 4136 mAh, upower „capacity 91,4 %“, `cycle_count` 47872 (Hundertstel, Mainline-Anzeige).
- Zweites `laden` → `EBUSY` „Modell steht schon im Chip“. **Rückweg** `zuruecksetzen`: POR, Version 127, TaskPeriod 0x1680, Kapazität 3000 → 4524, RepSOC 74,4 % (Standardkennlinie bei derselben Spannung); erneutes Laden in 1271 ms → 66,6 %.
- deep 1/1 ohne Fehler, Modell danach unverändert im Chip.
- **Neustart in den geflashten r296** (Paket r296 zurück, `systemctl reboot`): **Modell bleibt im Chip** (TAlrtTh 0x0780, Cycles 478,7, Config 0x4217, TaskPeriod 0x2D00, DesignCap 0x08D6), Ladestand weiter 67 % – der Bootloader setzt den Messchip bei einem Warmstart nicht zurück; das POR stammte von einem echten Chip-Reset früher (Akku leer/Zelle getrennt). r296 kommt mit dem geladenen Modell zurecht.
- Statusbit Tmx gesetzt (TAlrtTh-Oberbyte = Version 7 = 7 °C, wie bei Android), aber kein Alarm: Config2 ohne TAlrtEn; Messchip-IRQ 1 in 60 s.
- Offen (Schritte 4–6): selbsttätiges Laden bei POR/Versionswechsel (nach einem echten Chip-Reset), dSOCi statt SALRT, FilterCfg nach Temperatur, Lernwerte ins EEPROM sichern, Flashen.

## Nachtrag 2026-12-14 13:45 (Uhr des Baurechners) – Schritte 4–6 gebaut: Kernel r299 (nicht am Gerät geprüft)

- **Stand:** Kernel `linux-k4` `haupt-r193`: `993ebe1bc` (Patch 0180, at24 + DT), `77547d7a4` (0181, Treiber Schritte 4–6), `bd8a85135` (0182, `cycle_count`); pmaports `local/e2-aoc` `c15dd61bb8` (r299); Paket `~/kt-akku/linux-postmarketos-gs101-7.3-r299.apk` (Baurechner, sha256 `90513dc61fd9dba0…`); pmaports-Export 0262 (im Repo, noch nicht committet). KUnit 25/25 (10 neue Fälle), W=1 ohne Warnung, checkpatch 0 Fehler/0 Warnungen (bis auf die Signaturzeile). Zehn Gegenproben brechen die Tests (dSOCi nicht gelöscht, Schreibgrenze 0x59, CNHS ohne Überlaufbit, CRC über 23 Byte, Hysterese, Versionswechsel ohne Reset, SALRT bleibt, Schalter übergangen, Grenze 32 statt 64, Sichern trotz POR).

### Was r299 tut

- **Schritt 4, `gs101_modell=2` (Vorgabe):** Nach der Zellerkennung (sobald `at24` das EEPROM liefert) läuft der Start wie `max1720x_init_chip`/`max1720x_init_max_m5`: BR/BI löschen, Zyklen aus CNHS wiederherstellen; ohne POR: Version im Chip ≠ DT → **Chip-Reset 0x60 = 0x000F, 150 ms**; sonst Zustand lesen (`max_m5_model_read_state`), prüfen (`max_m5_model_check_state`), `Config.TEN` prüfen (verdorben → Reset), Grenze der nächsten Sicherung setzen, Meldung „Modell im Chip, nichts zu laden“. Danach der Blick auf STATUS wie am Ende von `max1720x_init_work`: POR → `max1720x_model_reload` (nur wenn die Version im Chip abweicht – nach einem echten Reset steht dort 0x7F) → Arbeit `max1720x_model_work`: Laden ohne die Bedingung 40–80 %/Lader aus, unter der gemeinsamen Sperre mit den Lesern, POR erst nach gelungenem Laden gelöscht, bei Fehler alle 60 s wieder.
- **POR im Betrieb:** fällt wie bei Android im IRQ-Handler oder bei der Abfrage von `PRESENT` auf (nach einem Reset ist AEN aus, es kommt kein Alarm – Android verlässt sich auf die Abfragen aus dem Userspace, hier upower).
- **dSOCi statt SALRT:** Im Android-Betrieb schreibt der Treiber SALRT nicht mehr (im Probe einmal 0xFF00 = Einschaltwert = aus; Mainline hatte bis r298 ±1 % hinterlassen), `Config`/`Config2` kommen aus dem Modell (AEN, DSOCEN). Der IRQ-Handler löscht STATUS wie `max1720x_fg_irq_thread_fn`: nur dSOCi und die laut Config stehenbleibenden Alarme (bei 0x4217: SMN/SMX); POR, Tmx, BST bleiben stehen.
- **FilterCfg nach Temperatur:** bei jeder Abfrage von `temp`: bis 10,0 °C 0xC615, darüber 0xC623; geschrieben wie bei Android erst unter 10,0 °C bzw. ab 13,0 °C, beim ersten Mal immer; nicht solange POR steht.
- **Patch 0005 (Kapazität aus `monitored-battery`)** läuft im Android-Betrieb nicht mehr im Probe, nur als Rückfall, wenn es kein Modell gibt (keine Zelle, Akku-ID 0/170, EEPROM fehlt und keine erzwungene ID, Start aufgegeben) – dann auch SALRT ±1 % wie Mainline.
- **`temp_alert_min/max`** sind beim MAX77759 nicht mehr schreibbar (Datei 0444, `set_property` → `-EPERM`; auch bei `gs101_modell=0`, sobald ein Modell im Chip steht).
- **Schritt 5:** GMSR und CNHS kamen schon in r298 beim Laden aus dem EEPROM (`max_m5_load_state_data`, `max1720x_restore_battery_cycle`). Neu: Zyklen-Wiederherstellung auch beim Start ohne Laden, Zustand aus dem Chip beim Start ohne POR, ein zweites Laden im selben Lauf nimmt den zuletzt gelesenen Zustand statt der GMSR (wie Android), `cycle_count` in ganzen Zyklen (Register/100 gerundet + 655 je Überlauf, Stand des letzten dSOCi; heute 479 statt 47872).
- **Schritt 6:** Bei jedem dSOCi `max1720x_update_cycle_count`: CNHS = halber Registerstand (Bit 15 nach dem Überlauf), geschrieben, sobald er größer ist als der gemerkte (also alle 2 Registerschritte = 0,02 Zyklen); GMSR (`max1720x_set_next_update` → `max_m5_save_state_data`): nach einem Start mit Modell im Chip ab der nächsten 64er-Grenze des Zyklenregisters, nach einem Laden beim ersten dSOCi, danach alle 64 Schritte (0,64 Zyklen); Zustand aus dem Chip, Androids Prüfung, CRC8, byteweise mit 1 ms Abstand wie `gbee_storage_write`, Zurücklesen. Nicht bei POR, nicht bei Akku-ID 0, nicht im RC1-Stand.
- **Schreibschutz doppelt:** (1) `at24` hat die lokale DT-Eigenschaft `lokal,schreibbereiche = <0x42 0x17>, <0x5a 0x2>` (ersetzt `read-only`): jeder Schreibzugriff außerhalb gibt `-EPERM`, auch über die sysfs-Datei `eeprom`. (2) Im Treiber schreibt nur `m5_eeprom_schreiben`, und nur genau (0x42, 23) oder (0x5A, 2); weicht die Zellenadresse im DT von Androids Adresse ab, wird nicht geschrieben. Vor jedem Schreiben steht der alte Inhalt im dmesg (`Akkumodell sichern: GMSR 0x42 alt …/neu … (CRC8 …)`, `CNHS 0x5a alt …, neu …`).

### Schalter und Vorgaben

| Schalter | Werte | Vorgabe r299 |
|---|---|---|
| `max17042_battery.gs101_modell` (Kernel-Zeile, 0444) | 0 aus (wie r296), 1 Erkennung + Laden nur von Hand (wie r298, Mainline-Alarme), 2 selbsttätig wie Android | **2** |
| `max17042_battery.gs101_speichern` (Kernel-Zeile und zur Laufzeit, 0644) | 0 nie schreiben, 1 nur von Hand über debugfs `speichern`, 2 selbsttätig wie Android | **1** |
| `max17042_battery.gs101_batt_id` | −1 = aus dem EEPROM, sonst erzwungen | −1 |
| `max77759_fg_model.laden_erzwingen` | Bedingungen des Ladens von Hand übergehen | 0 |

- **Entscheidung `gs101_speichern`:** Vorgabe 1, nicht 2. Grund: Androids Regel kennt für CNHS keine Schwelle – mit Stufe 2 schriebe r299 schon beim Start bzw. beim ersten 1-%-Schritt ins EEPROM (Register/2 = 0x5D80 > CNHS 0x5D7F), also vor der Abnahme „von Hand mit Vergleich vorher/nachher“. Bei Stufe 1 zählt der Treiber die ausgelassenen Sicherungen und lässt die GMSR-Grenze stehen; mit `echo 2 > /sys/module/max17042_battery/parameters/gs101_speichern` wird beim nächsten dSOCi nachgeholt. Nach der Abnahme: Stufe 2 über die Kernel-Zeile (Gerätepaket r47) oder als neue Vorgabe.

### debugfs `/sys/kernel/debug/max77759-fg/`

- `speichern` (neu): lesen = Schalter, Zustand (selbsttätig, POR, Modell in Ordnung, Zyklenregister wiederhergestellt), Zyklenregister/ganze Zyklen/Versatz/gemerkter CNHS, nächste GMSR-Grenze, Protokoll der letzten Schreibzugriffe (Anzahl, Fehler, Zeit, GMSR alt/neu hex mit CRC, CNHS alt → neu), Zahl der ausgelassenen Sicherungen. `echo 1` = GMSR sofort einmal sichern (ohne Grenze), CNHS nach Androids Regel; `-EPERM` bei Schalter 0 oder Akku-ID 0, `-EBUSY` ohne Modell im Chip.
- `modell`: zusätzlich `gs101_speichern`, Zeile „Selbsttätig: ja/nein; POR gemerkt, Modell in Ordnung, Neuladen (−1/0/Versuche), Zustand gültig“, zuletzt geschriebener FilterCfg.
- `laden` (von Hand, Bedingungen wie r298), `zuruecksetzen` (bei Stufe 2 setzt der Reset das selbsttätige Laden an), `gmsr`, `vergleich` wie r298.

### Abnahme am Gerät (RAM, mit Rettungsmarke; geflasht bleibt r296)

Das Modell steht seit Schritt 3 im Chip. Reihenfolge so, dass zuerst nur gelesen wird.

1. Akkustand prüfen (> 30 %). Paket r299 aufs Handy (`scp -l 48000`), installieren, `sudo touch /var/lib/oriole-testboot; sync`, RAM-Start r299, „USB eingerichtet“ abwarten.
2. **Start ohne Laden:** `sudo dmesg | grep -i -e akkumodell -e at24`. Erwartet:
   - `at24 …: 1024 byte 24c08 EEPROM, writable, 1 bytes/write`
   - `Akkumodell: Zelle maxim,lsn-a1-3k (ID 3, EEPROM (BRID)), Version Chip 7 / Soll 7, Status 0x…: Modell im Chip, Android würde nicht laden; GMSR gültig; selbsttätig wie Android`
   - `Akkumodell: Zyklen Register 4787x, CNHS 47870 (Überlauf 0), schreiben: nein`
   - `Akkumodell: Modell im Chip, nichts zu laden (Version 7, Cycles 0xbb0x, nächste GMSR-Sicherung ab 0xbb40)`
   - `Akkumodell: TaskPeriod 0x2d00 -> 0x2d00 (Modell im Chip)`; nach der ersten Temperaturabfrage `Akkumodell: FilterCfg 0xc623 bei … Zehntelgrad (0)`
   - **kein** „Kapazität … -> …“, kein „laden:“, kein „sichern:“.
   - `cat /sys/module/max17042_battery/parameters/{gs101_modell,gs101_speichern}` → 2, 1; `modell`: „Selbsttätig: ja; POR gemerkt 0, Modell in Ordnung 1, Neuladen 0“; `cycle_count` 479; `charge_full_design` 4524000; `ls -l …/max170xx_battery/temp_alert_max` → `-r--r--r--`.
   - `tools/fg/fg-lesen.py --abzug --nur-android`: SAlrtTh 0xFF00, Config 0x4217, Config2 0x0090, TAlrtTh 0x07xx, Status ohne POR.
3. **EEPROM-Abzug vorher und Schreibschutz:** `sudo cat /sys/bus/i2c/devices/*-0050/eeprom > /var/tmp/ee-vor.bin` (1024 Byte; mit dem Rückweg-Abzug `stock/pack-eeprom-2026-12-14.bin` per `cmp` vergleichen – gleich). Gegenprobe des at24-Schutzes mit einem Byte, das seinen eigenen Wert behält: `sudo dd if=/var/tmp/ee-vor.bin of=$(ls /sys/bus/i2c/devices/*-0050/eeprom) bs=1 skip=256 seek=256 count=1 conv=notrunc` → „Operation not permitted“, dmesg `Schreiben 1 Byte ab 0x100 abgelehnt (lokal,schreibbereiche)`.
4. **dSOCi, genau 1 IRQ je 1 %:** `grep max170xx /proc/interrupts` und `capacity` notieren, Lader an (`lader.py an`), über 3 Prozentschritte laden: der Zähler steigt um genau 3 (vorher mit SALRT + dSOCi bis zu 2 je Schritt). Dabei `cat speichern`: „Ausgelassen …“ zählt je Schritt hoch (CNHS, an der Grenze GMSR), „GMSR geschrieben: 0“, „CNHS geschrieben: 0“.
5. **Sichern von Hand:** `sudo cat …/speichern`, dann `echo 1 | sudo tee /sys/kernel/debug/max77759-fg/speichern`, `sudo dmesg | grep "Akkumodell sichern"`: `GMSR 0x42 alt 57 07 02 10 41 08 e2 ba 26 08 00 2d 00 14 80 07 80 06 1c 06 00 06 ca`, `GMSR 0x42 neu … (CRC8 0x.., Cycles 0xbb0x)`, `GMSR geschrieben, Zurücklesen gleich`, `CNHS 0x5a alt 0x5d7f, neu 0x5d8x`. Dann `sudo cat /sys/bus/i2c/devices/*-0050/eeprom > /var/tmp/ee-nach.bin; cmp -l /var/tmp/ee-vor.bin /var/tmp/ee-nach.bin | awk '{print $1-1}'` → **nur Zahlen von 66 bis 88 (0x42–0x58) und 90/91 (0x5A/0x5B)**, 0x59 unverändert. `sudo cat …/gmsr`: CRC „stimmt“, Androids Prüfung „gültig“, Werte = Chip (`vergleich`), CNHS = Register/2. Haptik kurz prüfen (gleicher Bus).
6. **Selbsttätiges Laden über den Rückweg:** Akku 30–90 %, Lader aus, 5 min Ruhe (der Ladestand wird neu aus der Spannung gebildet). `capacity` notieren, `echo 1 | sudo tee …/zuruecksetzen`, dann `sudo dmesg | grep Akkumodell | tail -80`. Erwartet ohne weiteres Zutun: `zurücksetzen: Status 0x0002 (POR) …`, `TaskPeriod 0x2d00 -> 0x1680 (Modell wird geladen)`, `POR steht (Status 0x0002), Neuladen 0`, `Laden angesetzt, Akku-ID 3, Version 127 -> 7`, das Ladeprotokoll wie in Schritt 3 **mit den in Punkt 5 gesicherten Lernwerten** (`Lernwert … statt …`), `Zyklen Register 0, CNHS 4787x …, schreiben: ja`, `TaskPeriod 0x1680 -> 0x2d00 (Modell im Chip)`, `laden: fertig in … ms …, Lernwerte aus der GMSR`. Kein „Kapazität 3000 -> 4524“. Danach `modell`: Version 7, POR 0, „Modell in Ordnung 1, Neuladen 0“; `capacity` höchstens wenige Prozent neben vorher; `cycle_count` 479.
7. **Selbsttätig sichern (optional, nach 5 und 6):** `echo 2 | sudo tee /sys/module/max17042_battery/parameters/gs101_speichern`, einen 1-%-Schritt abwarten: nach dem Laden aus Punkt 6 sichert der erste dSOCi die GMSR, CNHS folgt alle 0,02 Zyklen; `speichern` zeigt die Zähler; EEPROM-Vergleich wie in 5. Zurück mit `echo 1`.
8. deep 1× (`rtcwake -m no -s 30; systemctl suspend`), `alltag-kabel.sh` kurz; Weckungen des Messchips beim Laden: eine je Prozent.
9. Notschalter: RAM-Start mit `max17042_battery.gs101_modell=1` (`scripts/bootimg-cmdline.py`) → wie r298 (kein selbsttätiges Laden, SALRT ±1 %, `cycle_count` roh); mit `=0` → wie r296.
10. Danach Paket r296 zurückspielen; flashen erst nach der Abnahme (Schritt 7 des Plans, Gerät r47 mit `gs101_speichern=2`).

### Risiken

- **Erster Schreibzugriff aufs Pack-EEPROM überhaupt** (Punkt 5). Rückweg: Vollabzug `stock/pack-eeprom-2026-12-14.bin`; zurückschreiben ließen sich mit r299 nur 0x42–0x58 und 0x5A–0x5B (mehr ändert r299 auch nicht). Ein Abbruch mitten in der GMSR (23 einzelne Bytes, ~50–150 ms) hinterlässt eine falsche CRC → Android und r299 verwerfen sie und nehmen die DT-Startwerte (Lernwerte weg, kein Schaden am Pack).
- **CNHS-Überlaufbit:** Liegt Register/2 unter dem gemerkten CNHS, setzt Androids Regel Bit 15 (+655 Zyklen, bleibend). Das darf nur nach dem echten Überlauf bei 655,35 Zyklen geschehen; r299 sichert deshalb wie Android nie bei POR und erst nach gelungener Wiederherstellung des Registers (`cycle_reg_ok`), von Hand ebenso. Der Akku steht bei 479 Zyklen, der Überlauf käme in ~176 Zyklen.
- **Laden ohne Bedingungen (Stufe 2):** Nach einem echten Chip-Reset (Akku leer/getrennt, `zuruecksetzen`, falsche Version) lädt der Treiber bei jedem Ladestand und mit laufendem Lader; der Ladestand wird neu aus der Spannung gebildet und kann springen (unter Last nach unten – unter ~5 % schaltet upower ab). Wie Android.
- **Scheitert das Laden dauerhaft**, wiederholt der Treiber alle 60 s (jedes Mal Kennlinie + Parameter, ~40 Zeilen dmesg); bis dahin Einschaltmodell ohne Kapazitätskorrektur und ohne 1-%-Meldung. Abhilfe: `gs101_modell=1`.
- **POR bei passender Version** (nur denkbar, wenn das Löschen von POR scheiterte): Android lädt dann nicht, r299 auch nicht (Meldung im dmesg); Sichern und FilterCfg ruhen.
- **STATUS-Bits bleiben stehen:** Der Android-Handler löscht BI/BR/IMN/IMX/Tmx nicht. Tmx steht wegen der Modellversion in TAlrtTh dauernd (ohne Alarm, Schritt 3). Träte ein nicht gelöschter Alarm mit gezogener ALRT-Leitung auf, käme alle 500 ms ein IRQ – in Punkt 4 auf die IRQ-Rate achten.
- **sysfs `eeprom`** ist jetzt für root schreibbar, durch at24 aber auf dieselben zwei Bereiche begrenzt (Punkt 3 prüft das).
- **Sichern unter der Lesersperre:** EEPROM-Zugriffe (bis ~150 ms) halten `get_property` so lange auf.
- **EEPROM-Verschleiß:** CNHS alle 0,02 Zyklen (≈ 50 Schreibzugriffe je Zyklus) wie Android; unkritisch (M24C08: Millionen Zyklen je Byte).
- **Rückkehr zu r296/r298 mit Modell im Chip:** Mainline schreibt wieder SALRT ±1 % (zwei IRQs je Prozent) – harmlos; r299 stellt beim nächsten Start 0xFF00 her.

### Abweichungen von Android (r299)

- Akku-ID 0 oder 170 und „EEPROM fehlt“: kein Laden, Mainline-Verhalten (Android lüde das generische Modell und schriebe `Config2 = 0`).
- Kein Löschen der GMSR beim Wechsel RC2 → RC1 (`max_m5_needs_reset_model_data`, für oriole nicht einschlägig), keine Ereigniszähler SELC/CELC, keine Drift-Korrektur.
- Nach „Zustand verdorben → Reset“ liest Android den Zustand noch einmal aus dem zurückgesetzten Chip und lüde bei ungültiger GMSR dessen Einschaltwerte; hier gelten dann die DT-Startwerte.
- `chip->por` folgt hier jedem Blick auf STATUS (IRQ, `PRESENT`, Start) und wird nach dem Löschen sofort zurückgenommen; Android erst bei der nächsten Abfrage von `PRESENT`.
- Nach dem Laden wählt der Treiber FilterCfg neu (Android ließe bei Kälte den Modellwert stehen, bis die Temperatur eine Schwelle kreuzt).
- CNHS wird nach dem Schreiben zurückgelesen (Android nur die GMSR); leeres CNHS wird nur bei `gs101_speichern=2` angelegt.
- dSOCi-Arbeit (Zyklen, Sichern) läuft aus einer Warteschlange nach dem IRQ statt im IRQ-Thread, unter der Lesersperre (Android ohne).
- `gs101_speichern` mit Stufe „nur von Hand“; at24-Schreibbereiche statt `gbee_storage_is_writable`.
- `-EOPNOTSUPP` statt `-ENOSYS` im RC1-Stand (checkpatch).

## Nachtrag 2026-12-14 14:10 – Schritte 4–6 am Gerät bestanden, r299 + Gerät r47 geflasht

- r299 (Patches 0180–0182, Kernel `993ebe1bc`/`77547d7a4`/`bd8a85135`, pmaports `c15dd61bb8`, Export 0262): selbsttätiges Laden wie Android, dSOCi statt SALRT, FilterCfg nach Temperatur, Patch 0005 nur noch Rückfall, `temp_alert_*` nur lesbar, `cycle_count` in ganzen Zyklen, Sichern von GMSR/CNHS ins Pack-EEPROM (at24 lässt nur 0x42/23 und 0x5A/2 schreiben).
- **RAM-Abnahme (13:47–13:54):** Start „Modell im Chip, nichts zu laden (Version 7, Cycles 0xbb09)“, kein Schreiben beim Start (EEPROM-Abzug gleich), `cycle_count` 479, SAlrtTh 0xFF00, Config2 0x0090 (dSOCen), `temp_alert_max` `-r--r--r--`. **dSOCi: genau 1 IRQ beim Schritt 84 → 85 %.** at24-Schutz: Schreiben auf 0x100 → `EPERM`. **`speichern` von Hand:** GMSR alt/neu im dmesg, Zurücklesen gleich, CRC 0x9A stimmt, CNHS 0x5D80 → 0x5D84; `cmp` vorher/nachher: nur 0x42, 0x48–0x4A, 0x54–0x55, 0x58 (CRC) und 0x5A verändert. **Selbsttätiges Laden:** `zuruecksetzen` (Lader aus) → Treiber lädt ohne Zutun in 1521 ms mit den eben gesicherten Lernwerten, 86 %, 479 Zyklen. deep 1/1.
- **Geflasht 13:55: Kernel r299** (Abbilder `stock/haupt-r299/`, Rettung r296 „USB eingerichtet“); **Gerät r47** (pmaports `f8f9d297cb`, Patch 0263): `max17042_battery.gs101_speichern=2` (selbsttätig wie Android); vendor_boot `stock/haupt-r299-g47/` RAM-geprüft (Schalter 2, „Ausgelassen 0“) und geflasht 14:07, Kaltstart „USB eingerichtet“. Rückweg: vendor_boot `stock/haupt-r299/`, Kernel `stock/haupt-r296-g46/` + Paket r296. Vollabzug des Pack-EEPROMs als Rückweg: `stock/akku/pack-eeprom-2026-12-14.bin` (nicht im Repo).
- Offen: Alltag – Ladestand gegen Spannung/Abschaltung bei leerem Akku (Plan-Schritt 8: voller Lade-/Entladezyklus mit Protokoll), erstes selbsttätiges GMSR-Sichern bei Zyklenregister 47936.
