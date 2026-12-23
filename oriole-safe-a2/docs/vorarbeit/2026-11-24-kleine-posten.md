# Vorarbeit: kleine offene Posten (Stand 2026-11-24)

Reine Lese-/Analysearbeit am Baurechner. Kein Zugriff aufs Handy, nichts gebaut, nichts geändert.
Ziel je Posten: was macht Android genau (Quelle), was haben wir, Umsetzungsplan mit Zielstelle, Werten, Risiko, Abnahme.

**Quellen dieser Sitzung**
- Stock-`vendor.img` (`stock/vendor-extrakt/vendor.img`, ext4, gelesen mit `debugfs -R dump`): `etc/init/*.rc`, `etc/ueventd.rc`, `etc/mixer_paths.xml`, `lib64/audio_spk_35l41.so`, `lib64/hw/android.hardware.vibrator-impl.cs40l25.so`, `bin/hw/android.hardware.vibrator-service.cs40l25`.
- Neu dekompiliert (Ghidra headless, alle Funktionen): `audio_spk_35l41.so`, Vibrator-Dienst und `vibrator-impl.cs40l25.so`. Die Dekompilate lagen nur im Sitzungs-Scratchpad und sind **nicht** im Repo; bei Bedarf neu erzeugen (je < 1 min, Skript wie `tools/acpm-rea/AcpmDekomp.java` ohne den Zeiger-Teil). Adressen unten = Ghidra-Adressen (Basis 0x100000).
- Vorhandene Dekompilate: `quellen/ghidra-lyric/e5-lampe*/` (Kamera-HAL, LM3644), `quellen/abl-rea/abl-dekomp.c` (Bootloader).
- GPL-Quellen: `quellen/soc/gs/…`, `quellen/devices-gs101/dts/gs101.dtsi`, `quellen/display/samsung/panel/`, `bcmdhd/` (Zweig `oriole`), unser Kernel `linux-k4/`.
- Googles cs40l2x-Treiber liegt unverändert (plus unsere FF-Schicht) in `linux-k4/drivers/input/misc/cs40l2x/cs40l2x.c` – „Android-Treiber“ meint unten diese Datei.

**Kennzeichnung:** „Belegt“ = in den genannten Dateien/Dekompilaten in dieser Sitzung gelesen. „Vermutet“ = aus dem Gedächtnis (AOSP-Quellen, Datenblätter) oder Schluss ohne lokale Quelle; vor der Umsetzung nachprüfen.

**Wichtigster Querbefund:** Die Stück-Kalibrierungen von Haptik **und** Lautsprecher liegen bei Android in der Partition `persist` (`/mnt/vendor/persist/haptics/cs40l25a.cal`, `/mnt/vendor/persist/audio/speaker.cal`). Laut `CLAUDE.md` haben wir nur `boot_a`, `vendor_boot_a`, `vbmeta_a`, `userdata` und `dtbo_a` überschrieben – `persist` sollte also noch die Werkswerte dieses Handys enthalten (vermutet, am Gerät nur lesend zu prüfen: `ro`-Mount von `/dev/disk/by-partlabel/persist`). Damit lassen sich Posten 1 und 2 ohne eigene Messung „wie Android“ lösen.

---

## 1. Haptik CS40L25A (E.1): Stärke und Hibernation

> **Umgesetzt 2026-12-17** (Kernel r316, Gerät r64): Schritte 1, 3, 4 und 5. Stärke über `cp_dig_scale`, Höchstwert `ff_staerke_max` aus `v_long`; gemessen 5 bis 6 dB je
> Halbierung. `oriole-haptik-kal` schreibt f0, ReDC und Güte aus `persist` in den Chip und schaltet CLAB ein: Der Motor läuft seitdem auf 148 statt 153 Hz und ist
> dadurch 5 dB kräftiger. `dig_scale` ist 0 wie unter Android. feedbackd deckelt selbst auf 75 %. Bewusst nicht: Kurzwelle 0x8003 unter 50 ms (Schritt 2).

### Was Android macht

**Belegt (Vibrator-HAL, Dekompilat `vibrator-impl.cs40l25.so` + Dienst; `etc/init/android.hardware.vibrator-service.cs40l25.rc`)**
- Der HAL steuert nur über sysfs unter `/sys/class/leds/vibrator/` (`HWAPI_PATH_PREFIX`), Kalibrierdatei `CALIBRATION_FILEPATH=/mnt/vendor/persist/haptics/cs40l25a.cal`, Eigenschaften mit Präfix `ro.vendor.vibrator.hal.` (in `vendor/build.prop` ist keine gesetzt → Vorgaben des HAL gelten).
- Start (`Vibrator::Vibrator` @00106570): `state`=1; aus der Kalibrierdatei `f0_measured` → `device/f0_stored`, `redc_measured` → `device/redc_stored`, `q_measured` → `device/q_stored`. Fehlt `q_measured`: aus `q_index` → `q = q_index × 0x18000 + 0x20000` (Q16: 1,5 × Index + 2), fehlt auch das: `0xF8000` (15,5) (`HwCal::getQ` @0010c6a0). Danach `device/clab_enable`=1.
- Stärkebereiche aus der Kalibrierdatei, je `{min, max}` in Prozent: `v_tick`, `v_click`, `v_long`; Vorgabe ohne Datei jeweils **{10, 70}** (`getTickVolLevels`/`getClickVolLevels`/`getLongVolLevels` @0010cb70 ff., Konstante `0x460000000a`). Dateiversion `version`, Vorgabe 1 (dann altes Format `v_levels`).
- Umrechnung Stärke → Chip (`setEffectAmplitude` @00107c20): `cp_dig_scale = (int)(−20 · log10(Amplitude / Maximum) · 8)`, also Dämpfung in 0,125-dB-Schritten, **abgeschnitten**, in `device/cp_dig_scale`. `setGlobalAmplitude` @00107350 schreibt denselben Ausdruck mit `v_long.max / 100` nach `device/dig_scale`, aber nur bei externer Steuerung (Audio-Haptik über ASP), sonst **0**.
- Dauervibration (`Vibrator::on(timeoutMs)` @00107420): Index **0** bei ≥ 50 ms, sonst **0x8003** (Kurzwelle 3 + 0x8000); Dauer + 6 ms (Kaltstart-Zuschlag); davor `setEffectAmplitude(v_long.max, 100)`; dann `device/cp_trigger_index`, `duration`, `activate`.
- `setAmplitude(a)` (@00107b40, 0 < a ≤ 1): `setEffectAmplitude(a, 1.0)` → `cp_dig_scale = −20·log10(a)·8`. Das ist die Stelle für „Stärke“.
- Feste Effekte (`getSimpleDetails` @00109030): CLICK → Wellenindex 2 mit Stärke 0,7 × Stufe, TICK → Index 2 mit 0,5 ×, HEAVY_CLICK → Index 2 mit 1,0 ×, TEXTURE_TICK → Index 9 mit 0,5 ×; Stufe LIGHT/MEDIUM/STRONG = 0,5/0,7/1,0 (Tabelle @0010497c); Spannungsstufe = `min + Stärke × (max − min)` aus `v_click` bzw. `v_tick` (`intensityToVolLevel` @00108b40).
- Der HAL setzt **keine** Hibernation-Zeit; `standby_timeout`, `hiber_*` werden nur per `chown` freigegeben bzw. gar nicht benutzt.

**Belegt (Treiber, `linux-k4/drivers/input/misc/cs40l2x/cs40l2x.c`)**
- Hibernation ist Sache des Treibers über Runtime-PM: `cs40l2x_suspend()` (Z. 11895) schaltet bei `gpio1_mode == AUTO` den GPIO1-Auslöser ein und schickt bei `cirrus,hiber-enable` `CS40L2X_POWERCONTROL_HIBERNATE`; `cs40l2x_resume()` (Z. 11932) weckt und schaltet GPIO1 wieder ab. Auslöser ist der Autosuspend nach `CS40L2X_AUTOSUSPEND_DELAY_MS` = **3000 ms** (`include/linux/mfd/cs40l2x.h:1202`, gesetzt Z. 9595/11702). Hibernation nur mit Chip-Revision B1 (Z. 10709); unser Chip ist B1 (Spike: REVID 0xb1).
- System-Schlaf: `cs40l2x_sys_suspend*` (Z. 11969 ff.) schalten nur den Interrupt um; der Chip bleibt im (runtime-)Hibernate.
- `dig_scale` (Z. 4514) schreibt `AMP_DIG_VOL_CTRL` und die Wecksequenz; `cp_dig_scale` (Z. 5111/5164) ist die Stärke je Wiedergabe.

**Vermutet:** Wellenindizes der Tabelle `cs40l20.bin` (2 = Klick, 4 = Thud, 5 = Spin, 6/7 = Quick/Slow Rise, 8 = Quick Fall, 9 = Light Tick, 10 = Low Tick) nach der AOSP-Quelle `hardware/google/pixel/vibrator/cs40l25/Vibrator.cpp` (lokal nicht vorhanden; im Dekompilat bestätigt sind nur 0, 0x8003, 2 und 9).

### Was wir haben
- DT `haptics@43` (`gs101-pixel-common.dtsi:732–767`) entspricht der Stock-dtbo (`docs/e/2026-10-18-stock-dtbo-haptik.dts`) **einschließlich** `cirrus,hiber-enable` und `cirrus,gpio1-mode = <2>`. Es fehlt nur `async-suspend` (ohne Belang). Hibernation im Leerlauf ist damit schon aktiv; `docs/status.md` (r254) nennt die Haptik „im Leerlauf suspendiert“. Offen ist nur der Nachweis (Strom, „vibriert nach langer Nacht“ – `docs/offene-tests.md:65`).
- FF-Schicht (Z. 8284–8375): ff-memless, `FF_RUMBLE`, jede Wirkung = Index 0 an/aus; `strong_magnitude`/`weak_magnitude` werden nur auf „≠ 0“ geprüft – **Stärke fehlt**.
- udev `71-oriole-haptik.rules`: `dig_scale` = 80 (−10 dB) fest, weil „voll“ dem Nutzer zu laut war. Kalibrierung: DT-Vorgaben (f0 153 Hz, ReDC 14,6 Ω), keine Stückwerte.
- Abweichung von Android: Android lässt `dig_scale` auf 0 und dämpft je Wiedergabe über `cp_dig_scale`; Android-Vorgabe für Dauervibration ohne Kalibrierdatei ist 70 % → `cp_dig_scale` 24 (−3,1 dB). Unsere −10 dB sind deutlich leiser als Android.

### Umsetzungsplan
1. **Stärke (Kernel, `cs40l2x_ff_play`/`cs40l2x_ff_worker`):** größte der beiden Rumble-Stärken merken (0…0xFFFF), im Worker vor `cs40l2x_cp_trigger_index_impl()` `cs40l2x_cp_dig_scale_set(cs40l2x, skala)` aufrufen. `skala = (int)(−160 · log10(mag/65535 × v_long.max/100))`, gedeckelt auf `CS40L2X_DIG_SCALE_MAX` (816). Im Kernel als Tabelle (z. B. 32 Stützstellen) statt Gleitkomma. Ändert sich nur die Stärke bei laufender Vibration, genügt der neue `cp_dig_scale`-Wert (prüfen, ob er ohne Neustart der Welle wirkt – sonst nur beim Start anwenden, wie der HAL es auch tut).
2. **Kurze Vibration wie Android:** Dauer < 50 ms → Index 0x8003 statt 0. ff-memless meldet die Dauer nicht an `play`; Abhilfe: eigenes `upload`/`playback` statt ff-memless **oder** bei 0 bleiben und als bewusste Abweichung eintragen. Empfehlung: zunächst nur Schritt 1.
3. **Globale Dämpfung zurück auf Android:** `dig_scale` 0, Lautheit über `v_long.max` (Modulparameter oder sysfs der FF-Schicht, Vorgabe 70; aus `cs40l25a.cal` übernehmen, sobald gelesen). Die Nutzer-Vorliebe […] dann über feedbackd (`max-haptic-strength` im Profil) statt über den Treiber.
4. **Kalibrierung aus `persist`:** `cs40l25a.cal` einmal nur lesend sichern (Format: Textzeilen `schlüssel: wert…`, Schlüssel belegt: `f0_measured`, `redc_measured`, `q_measured`/`q_index`, `v_tick`, `v_click`, `v_long`, `version`). Werte per udev-Regel beim Erscheinen des Geräts nach `device/f0_stored`, `redc_stored`, `q_stored` schreiben (Reihenfolge wie der HAL: f0, ReDC, Q), danach `clab_enable` = 1. Datei ins private Firmware-Paket bzw. nach `/etc/oriole/` (gerätespezifisch, nicht ins Repo).
5. **Hibernation nachweisen:** `cat /sys/bus/i2c/devices/0-0043/power/runtime_status` (3 s nach der letzten Vibration `suspended`), `dmesg` ohne „Failed to hibernate/wake“; Strom mit `tools/odpm/odpm.py` auf der Haptik-Schiene vor/nach. Kein Kernel-Umbau nötig.

**Risiko:** gering. `f0_stored`/`redc_stored` außerhalb der DT-Grenzen (`f0-min/max`, `redc-min/max`) lehnt der Treiber ab. Boost-/Schutzwerte bleiben unberührt. `cp_dig_scale` 0 = volle Spannung (Android-Normalfall bei STRONG).
**Abnahme:** `scripts/ff-rumble.py` mit drei Stärken → fühlbar gestuft; `fbcli -E message-new-instant`; nach einer Nacht Schlaf vibriert es, keine `cs40l2x`-Fehler; `runtime_status` wechselt.

---

## 2. Lautsprecher CS35L41 (E.2): Kalibrierung, Abstimmung, Knoten härten

### Was Android macht

**Belegt (`audio_spk_35l41.so`, Funktion `cs35l41_apply_calibration_thread` @00108fe0, enthält eingebettet `cs35l41_get_speaker_cal_data_from_file_path`, `cs35l41_load_protection_firmware`, `cs35l41_set_calibration_data_from_file`, `cs35l41_apply_calibration_data`)**
- Datei `/mnt/vendor/persist/audio/speaker.cal` (init: `chmod 644`, `init.raviole.rc:48`). Format: je Verstärker **24 Byte = 6 × u32 (little-endian)**: `cal_r`, `cal_status`, `cal_checksum`, `cal_ambient`, `amp_pcm_gain`, `digital_pcm_gain`; Dateigröße muss durch 24 teilbar sein; Reihenfolge der Verstärker „Left/Top“, „Right/Bottom“ (weitere Namen für 4-fach-Geräte).
- Umrechnung im Protokoll: `R [Ω] = cal_r × 5,857143 / 8192`. Sonderwerte `0xfffffd`/`0xfffffe`. `cal_r == 0` gilt als ungültig (Datei wird verworfen).
- Ablauf: (1) Pfad `cs35l41-load-protection-firmware-start` (`DSP Booted`/`R DSP Booted` = 0, `DSP1 Preload Switch` = 0), dann `…-end` (`Preload Switch` = 1) aus `mixer_paths.xml:827–839` → Firmware „Protection“ lädt neu. (2) Je Verstärker vier Regler schreiben, Werte **byteweise gedreht (big-endian), 4 Byte, `mixer_ctl_set_array`**: `[R ]DSP1 Protection [cd ]CAL_R`, `…CAL_STATUS`, `…CAL_CHECKSUM`, `…CAL_AMBIENT` (Namensschema `"%s DSP1 %s %s"`; bei uns heißen sie `L/R DSP1 Protection cd CAL_*`, siehe E.2-Plan). (3) Pfade `speaker` und `deep-buffer-playbackP` anwenden, PCM des Deep-Buffer-Geräts öffnen und **`pcm_start`** (Verstärker läuft, ohne Nutzdaten). (4) `CAL_SET_STATUS` lesen, bis zu 3 × im Abstand 10 ms: **2 = Kalibrierung übernommen**, 1 = „Use default calibration data“, sonst Fehler. (5) `pcm_stop`, Pfade zurücksetzen.
- Fehlt die Datei: Protokoll „NO speaker.cal FILE“, die Wartephase entfällt, der DSP läuft mit seiner Vorgabe-Kalibrierung. **Genau das ist unser heutiger Zustand** (`CAL_R` = 0, `CAL_STATUS` = 0).
- Die eigentliche Messung (Firmware „Calibration“, `CSPL_COMMAND`) macht nicht der Audio-HAL im Normalbetrieb; die Werte stammen aus der Fertigung. `CSPL_COMMAND` kommt in der Bibliothek nur als Protokollausgabe des Überwachungs-Threads vor (@ Zeile 3567 des Dekompilats).

**Belegt (`etc/mixer_paths.xml`)**
- Grundzustand: `AMP PCM Gain` = **17** (L und R), `Digital PCM Volume` = 817, `PCM Source` = DSP, `DSP1 Firmware` = Protection, `DSP RX1/RX2 Source` = ASPRX1, `Boost Peak Current Limit` = 3.50A, `ASP TX1/TX2 Source` = VMON/IMON, `VBSTMON Output Switch` = 1, `DRE DRE Switch` = 1.
- Pfad `speaker`: `Boost Peak Current Limit` **1.70A** (oben/L) und **1.90A** (unten/R), `Main AMP Enable Switch` = 1 für beide. Pfad `handset`: `PCM Source` = ASP, `AMP PCM Gain` = 6.
- Der Name der Abstimmung (`…17.5dB…`, E.2-Plan) passt zu Verstärkung 17. Die Angabe „Android nutzt 13“ im Kopf von `oriole-audio` ist durch die Stock-Datei **nicht** gedeckt (Herkunft unklar; evtl. Verwechslung mit der Mainline-Skala – prüfen: Mainline `Analog PCM Volume` 0…20 ≙ 0,5…20,5 dB, Android `AMP PCM Gain` gleiche Skala → vermutet 1:1).

**Belegt (Geräteknoten, `etc/ueventd.rc:80–96, 140–145`; `init.gs101.rc:641–643`)**
- `/dev/acd-audio_*`, `acd-sound_trigger`, `acd-hotword_*`, `acd-ambient_pcm`, `acd-model_data`, `acd-debug`, `acd-audio_tap*`, `acd-audio_dcdoff_ref`, `/dev/amcs`: **0660 system:audio**.
- `/dev/aoc`: **0660 system:system**; `/dev/acd-com.google.usf*`: 0660 system:system.
- `/sys/devices/platform/19000000.aoc/reset`: `chown root system`, `chmod 0220`.
- Android härtet also per ueventd; die 0666 im Treiber (`devnode`-Rückruf) sind nur die Kernel-Vorgabe.

### Was wir haben
- `oriole-audio` (Gerätepaket): Firmware „Protection“ + Preload, `L/R Analog PCM Volume` = 10, keine Kalibrierung, R-Verstärker mit L-Abstimmung (Legacy-Dateiname, `R-cs35l41-dsp1-spk-prot.bin` ungenutzt), `Boost Peak Current Limit` unverändert (Vorgabe), kein `PCM Source`-Umschalten.
- Knoten: `acd-*` bereits 0600 (`aoc_char_dev.c:101`, `aoc_channel_dev.c:366`). **Noch 0666: `/dev/aoc`** (`linux-k4/drivers/soc/google/aoc/aoc.c:2094`) – mit ioctls `AOC_IOCTL_FORCE_VNOM`, `DISABLE_MM`, `DISABLE_AP_RESETS`, `ENABLE_UART_TX`, `FORCE_SPEAKER_ULTRASONIC`, `VOLTE_RELEASE_MIF` (Z. 1938–2060), ohne Rechteprüfung.
- Aus dem Review vom 19.10. weiter offen: `snd_aoc_pcm_mmap` (`aoc-alsa/aoc_alsa_pcm.c:755–786`) mappt `vm_end − vm_start` ohne Vergleich mit `ring_size` und ohne Prüfung von `vm_pgoff`/`aoc_ring_base`.

### Umsetzungsplan
1. **`speaker.cal` aus `persist` lesen** (nur lesend; erwartet 48 Byte = 2 Verstärker). Werte mit `R = cal_r × 5,857143 / 8192` gegenprüfen (Erwartung: einige Ohm, plausibel 6–9 Ω; L und R verschieden).
2. **Einspielen in `oriole-audio`** (nach Preload, vor dem ersten Ton), exakt Androids Reihenfolge: Preload aus/an → vier `CAL_*` je Seite als 4 Byte big-endian (`amixer cset name='L DSP1 Protection cd CAL_R' 0x..,0x..,0x..,0x..`) → Verstärker kurz laufen lassen (kurzer stiller Stream über den Soundserver, da `hw:0,0` belegt ist) → `CAL_SET_STATUS` = 2 prüfen und protokollieren. Die `cal_ambient`-Angabe kommt aus der Datei (nicht selbst messen).
3. **Abstimmung wie Android:** getrennte R-Abstimmung laden (DT `cirrus,firmware-name`/Systemname oder Dateinamen so legen, dass der rechte Verstärker `R-…prot.bin` bekommt – im Mainline-`cs35l41` über `cirrus,system-name`; vor der Umsetzung im Treiber nachlesen), `Boost Peak Current Limit` 1,70 A/1,90 A, danach Verstärkung schrittweise bis 17 mit Hörprobe. Übersteuert 13 nach der Kalibrierung nicht mehr, ist die Ursache bestätigt.
4. **Härten:** (a) `aoc.c:2094` auf 0600 (oder udev-Regel `KERNEL=="aoc", MODE="0600"`), (b) in `snd_aoc_pcm_mmap` `vma->vm_pgoff != 0` und Länge > `PAGE_ALIGN(ring_size)` mit `-EINVAL` ablehnen, `aoc_ring_base == 0` prüfen, `VM_DONTEXPAND | VM_DONTDUMP` setzen, (c) `reset`-sysfs wie Android nur schreibbar für root. Nutzer des Tons ist der Soundserver über ALSA – der braucht keinen der `/dev/acd-*`-Knoten; `oriole-aoc-registry` läuft als root.

**Risiko:** Mittel beim Verstärkungsanheben (Lautsprecher!): erst Kalibrierung mit `CAL_SET_STATUS` = 2 nachweisen, dann Verstärkung; bei Kratzen sofort zurück. Falsche Byte-Reihenfolge oder Checksumme → DSP nimmt Vorgabe (Status 1), kein Schaden. Härten: gering, aber Kernel-Neubau (mmap) bzw. Gerätepaket.
**Abnahme:** `CAL_SET_STATUS` = 2 auf L und R; Verstärkung 17 ohne Kratzen (Nutzer-Urteil, Musik + Sprache); `ls -l /dev/aoc /dev/acd-*` nur root; Ton, Schlaf und `oriole-aoc-registry` weiter in Ordnung.

**Offen/nicht belegt:** ob der HAL `amp_pcm_gain`/`digital_pcm_gain` aus der Datei anwendet (im gelesenen Teil nur Protokoll); Rolle von `cs35l41_set_hibernate` („Hibernate Force Wake“, @0010baf0) für den Schlafstrom – lohnt bei S.2.3-Reststrom einen zweiten Blick.

---

## 3. Blitz für Fotos, LM3644 (E.5)

### Was Android macht

**Belegt (`liblyric_hwl.so`, `flash_lm3644_base.cc`; `quellen/ghidra-lyric/e5-lampe2/00d7f870.c` und `00d7dff0.c`, Tabelle in `docs/e/2026-11-13-taschenlampe-rea.md`)**
- Einschalten/Init (`FUN_00d7dff0`): Zeitgrenze in Register **0x08, Maske 0x0F** (Code aus einer Tabelle Dauer → Code; Fehlertext „Error while setting the flash timeout duration“), dann Blitzstrom-Vorgabe **600 mA je LED** (`0x44160000` = 600,0; überschreibbar mit `vendor.camera.debug.flash_led_flash_brightness`) und Torch-Vorgabe 57,5 mA.
- Betriebsarten (`FUN_00d7f870`, Schreiben auf Register **0x01 mit Maske 0xAF**; `LEDs` = Bit 0/1 für LED1/LED2):
  - aus: `0x80`
  - Blitz (Modus 1): `LEDs | 0x8C` (TX-Bit + Modus 11 = Flash, per I²C ausgelöst)
  - Torch (Modus 2): `LEDs | 0x88`
  - **„control by strobe“ (Modus 3): `LEDs | 0x24`** (Strobe-Freigabe Bit 5 + Modus 01), nur wenn die Gerätebeschreibung es erlaubt („Control by strobe is not allowed in this device“ sonst). Der Strom wird vorher wie beim Blitz gesetzt (`FUN_00d7f0e0`).
- Blitzstrom: Bereich 10,9–1500 mA, Schritt 11,73 mA (`FlashDeviceSpec`), Code = (I − 10,9) / 11,73.
- Protokolltexte: „flash strobe on, request current: … applied current: … mA each led“, „flash control by strobe on, current …“.

**Vermutet**
- Register 0x03/0x04 = Blitzstrom LED1/LED2 (Datenblatt; in `FUN_00d7f0e0` nicht nachgelesen). Zeitgrenzen-Codes laut Datenblatt 0–9 = 10…100 ms in 10-ms-Schritten, 10–15 = 150…400 ms. **Welche Dauer Android wählt, ist nicht belegt** (virtuelle Funktion, Tabelle nicht aufgelöst) – vor einer Umsetzung per `Erkunde.java` an `FUN_00d7dff0` (Aufruf über `*param_2 + 0x48`) klären.
- Ob Oriole Modus 3 (Strobe-Pin gpp27-0, vom Sensor/ISP getaktet) oder Modus 1 (I²C) nutzt: nicht belegt. Für Blitzfotos typisch ist bei Googles HAL die Folge Vorblitz (Torch, AE/AWB) → Hauptblitz über ein bis zwei Bilder („AE Flash LED“, `tes_pre_flash`-Texte in der HAL).

### Was wir haben
- `linux-k4/drivers/leds/leds-lm3644.c`: reine LED-Klasse (`white:torch`), Register 0x01/0x05, HWEN nur beim Leuchten. STROBE (gpp27-0) im DT nicht belegt (`gs101-oriole-camera.dtsi:121`).
- libcamera (Fork r50, Simple-Pipeline + Soft-IPA) hat keine Blitzsteuerung; GNOME Snapshot bietet keinen Blitz an. Es gibt also derzeit **keinen Abnehmer** im Userspace.

### Umsetzungsplan (zweistufig)
1. **Kernel (klein, sinnvoll auch ohne Abnehmer):** `leds-lm3644` auf `led_classdev_flash` erweitern (`flash_brightness_set` → Register 0x03/0x04 bzw. 0x03 mit „LED2 wie LED1“, `timeout_set` → 0x08[3:0], `strobe_set` → 0x01 = `LEDs | 0x8C`, `strobe_get`/`fault_get` aus Flags 0x0A/0x0B), DT `flash-max-microamp` = 1500000 je LED, Vorgabe 600 mA, `flash-max-timeout-us` nach REA. Optional `v4l2_flash_init()` → Subdev mit `V4L2_CID_FLASH_*`. sysfs-Test: `flash_brightness`, `flash_timeout`, `flash_strobe`.
2. **Userspace (größer, zurückstellen):** libcamera-Fork: Blitz als Aktor neben Linse (Pipeline öffnet das Flash-Subdev bzw. die LED), IPA-Ablauf Vorblitz → AE/AWB sperren → Hauptblitz synchron zum Belichtungsbeginn des Einzelbilds. Dazu müsste Snapshot einen Blitzschalter bekommen (gibt es nicht) – realistischer Zwischenweg: Torch während der Aufnahme („Dauerlicht“) über eine kleine Hilfsoption.

**Risiko:** 1,5 A je LED ohne korrekte Zeitgrenze kann die LED thermisch schädigen – Zeitgrenze **vor** jedem Strobe setzen, im Treiber hart deckeln (Chip-Maximum 400 ms; Start mit 100 ms/600 mA wie Androids Vorgabe). Akku-Einbruch bei Kälte (Chip hat IVFM/UVLO, Flags auswerten).
**Abnahme:** Strobe über sysfs blitzt einmal und erlischt von selbst; Flags ohne Fehler; Kamera/NFC am selben Bus ungestört.

---

## 4. Temperatur: „pause“ bei 108 °C und CPU-hardlimit

### Was Android macht

**Belegt (`quellen/soc/gs/drivers/thermal/samsung/gs_tmu_v3.c`, `quellen/devices-gs101/dts/gs101.dtsi:1594–1745`)**
- Bei jeder Temperaturmessung (Z. 1072–1100) vier unabhängige Zweipunktregler mit eigener kthread-Arbeit:
  - **hardlimit** (Z. 1095, Arbeit `gs_throttle_hard_limit` Z. 1762): ab `hardlimit_threshold` wird die Kühlstufe auf `hardlimit_cooling_state` gesetzt (`THERMAL_NO_LIMIT` = höchste Stufe = niedrigste Frequenz, `max(…, max_cdev)`), unter `hardlimit_clr_threshold` zurück auf den Wert des PI-Reglers (falls dieser eingeschaltet ist) bzw. 0. Es übersteuert den PI-Regler also nach unten.
  - **pause** (Z. 1088, Arbeit `gs_throttle_pause` Z. 1668): ab `pause_threshold` `pause_cpus(&mask)`, unter `resume_threshold` `resume_cpus(&mask)`; Wiederholung bei Fehlschlag, nicht während des Suspend (`gs_tmu_in_suspend`). `pause_cpus` ist eine Android-GKI-Erweiterung („ANDROID: cpu/hotplug: add pause/resume_cpus interface“, Z. 1945) – leichter als Hotplug, in Mainline nicht vorhanden.
  - **cpu_hw_throttling** (Z. 1081, nur BIG): 103/98 °C, `ppm_level = 0x66`, `mpmm_level = 0x10` (Arm-Leistungsbegrenzer in den X1-Kernen über Systemregister).
  - hotplug (im DT für gs101 nicht eingeschaltet).
- DT-Werte Oriole (gs101.dtsi):

| Zone | pause / resume | pause_cpus | hardlimit / clr | Stufe | Sonstiges |
|---|---|---|---|---|---|
| BIG (Z. 1597) | 108 / 103 °C | „6-7“ | 103 / 98 °C | NO_LIMIT | cpu_hw_throttling 103/98, PI 60/60/50, 2000 mW |
| MID (Z. 1635) | 108 / 103 °C | „4-5“ | 98 / 93 °C | NO_LIMIT | PI |
| LITTLE (Z. 1667) | – | – | – | – | nur PI |
| G3D (Z. 1690) | – | – | 98 / 93 °C | NO_LIMIT | |
| TPU (Z. 1730) | 108 (Rückruf an den TPU-Treiber) | – | 98 / 93 °C | NO_LIMIT | |

### Was wir haben
- `linux-k4/drivers/thermal/samsung/gs101-acpm-tmu.c`: Interrupt-Thread, `power_allocator` mit Androids Beiwerten. DT (`gs101.dtsi:536–700`): Trips „hardlimit“ 103 °C und „pause“ 108 °C als `active`, Kühlzuordnung `map1` (hardlimit → cpu6/cpu7 Stufe 16) – wirkt aber nur unter `step_wise`, weil `power_allocator` nur die Regelschwelle bedient (`docs/e/2026-11-13-thermal-rea.md`, Abschnitt Abweichungen).
- CPU-Hotplug funktioniert auf gs101 (`exynos-pmu.c:428/514` `gs101_cpuhp_pmu_online/offline`, CPD-Hinweis nach Patch 0091); `CONFIG_HOTPLUG_CPU=y`, `CONFIG_CPU_THERMAL=y`; `CPU_IDLE_THERMAL`/`IDLE_INJECT` nicht gesetzt.
- Gemessen bleibt BIG unter 96 °C (r214) – beide Mechanismen sind Notbremsen, die im Normalfall nie auslösen.

### Umsetzungsplan (Mainline-Mittel, im eigenen Treiber, wie Android als Zweipunktregler neben dem Regler)
1. **hardlimit:** im TMU-Treiber je CPU-Zone eine `freq_qos_request` (FREQ_QOS_MAX) an der cpufreq-Policy des Clusters. In `gs101_tmu_irq` bzw. im Auslese-Pfad: Temperatur ≥ Schwelle → Request auf die kleinste OPP-Frequenz; < clr → `FREQ_QOS_MAX_DEFAULT_VALUE`. Das entspricht „höchste Kühlstufe“ und überlagert den PI-Regler wie bei Android (das Minimum aller Max-Grenzen gewinnt). Schwellen als DT-Eigenschaften im `tmu`-Knoten analog `google,k-po` (z. B. `google,hardlimit-mc = <103000 98000 0 …>`, `google,hardlimit-clr-mc`), Werte aus der Tabelle. G3D hat das schon über `step_wise`.
2. **pause:** eigene Arbeit (nicht im IRQ-Thread): ≥ 108 °C → `remove_cpu()` für die Kerne der Zone (BIG 6–7, MID 4–5), < 103 °C → `add_cpu()` (beide `EXPORT_SYMBOL_GPL`, `kernel/cpu.c:1521/1737`). Während Suspend nichts tun (PM-Notifier, wie `gs_tmu_in_suspend`); Zustand merken, damit nur selbst abgeschaltete Kerne zurückkommen. `remove_cpu` ist schwerer als Androids `pause_cpus` (volle Hotplug-Zustandsmaschine, ~10–50 ms), funktional aber gleichwertig – als bewusste Abweichung im Ledger vermerken. Alternative `cpu_idle_cooling` (Idle-Injektion) bildet „Kern stillgelegt“ schlechter ab und bräuchte `IDLE_INJECT` + DT `thermal-idle`; nicht empfohlen.
3. **cpu_hw_throttling (PPM/MPMM):** nicht umsetzen, solange die Registerbedeutung nicht aus `gs_throttle_arm` (Z. ~1590) und der Arm-Doku belegt ist; dokumentierte Abweichung.
4. Die Trips 103/108 °C im DT bleiben (die Firmware braucht alle acht Plätze); die TMU-Interrupts bei 103 und 108 °C kommen schon – nur die Auswertung fehlt.
5. Notschalter: Modulparameter `gs101_acpm_tmu.pause=0`/`hardlimit=0`.

**Risiko:** Mittel. Hotplug der großen Kerne unter Volllast ist auf unserem Kernel wenig erprobt (CPD-Pfad, `cpuhp`-Rückrufe von cpufreq/ACPM, Zusammenspiel mit deep). Fehlauslösung nach echtem deep ausgeschlossen halten: Die Firmware liefert dann kurz 10 °C (`CLAUDE.md`), das löst nichts aus – aber „resume“ darf nicht auf einen Messwert vor `tz_control` reagieren.
**Abnahme:** (a) Trockenlauf mit zur Laufzeit abgesenkten Schwellen (z. B. hardlimit 80/75, pause 85/80 über debugfs/Parameter) unter `scripts/thermal-spitze.sh`: `scaling_max_freq` fällt und kommt zurück, Kerne 6–7 gehen offline/online, `dmesg` sauber; (b) 20 Zyklen pause/resume unter Last; (c) s2idle und deep je 3 × mit einem gerade pausierten Cluster; (d) Rückstellen der Schwellen, `thermal-leistung.sh` unverändert gegen r214.

---

## 5. Anzeige: 90 Hz (5e.1), HBM, AOD/LP

### Was Android macht

**Belegt (`quellen/display/samsung/panel/panel-samsung-s6e3fc3.c`, gemeinsamer Teil `panel-samsung-drv.c`)**
- **Modi** (Z. 479–548): 60 Hz und 90 Hz mit identischen Zeiten (1080+32+12+26 × 2400+12+4+26), Takt 168498 bzw. 252747 kHz, DSC 2 Slices, Höhe 48, gleiche PPS; `te_usec` 5630 (60 Hz) / 140 (90 Hz); `vblank_usec` 120. LP-Modus (Z. 550): 30 Hz, Takt 84249, `is_lp_mode`.
- **60 ↔ 90 Hz** (`s6e3fc3_change_frequency`, Z. 247): `F0 5A 5A` → `60 08` (90 Hz) bzw. `60 00` (60 Hz) → `F7 0F` → `F0 A5 A5`. Gesendet in `s6e3fc3_enable` (Z. 343) direkt nach der Init-Folge und bei `mode_set`; nahtlos, wenn sich nur der Takt ändert (`s6e3fc3_is_mode_seamless`, Z. 442).
- **Init-Folge** (Z. 121–157) enthält „FQ CON setting“ (`B0 27 F2`, `F2 00`, `F7 0F`) und die Lage des Local-HBM-Kreises; danach DSC-Befehle, `update_wrctrld`, Display an.
- **Helligkeit/HBM:** `max_brightness` 4095, `min` 4, Vorgabe 1023 (Z. 638 ff.); Bereich normal 4–2047 = 2–500 nits, **HBM 2048–4095 = 550–800 nits** (Z. 607–636). HBM wird nicht über den Helligkeitswert, sondern über einen eigenen Schalter aktiviert (sysfs `hbm_mode` am Backlight, `panel-samsung-drv.c:2788`, bzw. Connector-Eigenschaft `hbm_mode`, `exynos_drm_connector.c:200`): `s6e3fc3_set_hbm_mode` (Z. 387) → `s6e3fc3_update_wrctrld` (Z. 261) schreibt **`0x53` = 0x20 (BCTRL) | 0xC0 (HBM) | 0x08 (Dimmen) | 0x10 (Local HBM)**. Wechselt „IRC aus“: `F0 5A 5A`, `B0 03 8F`, `8F 05` (IRC aus) bzw. `8F 25` (IRC an), `F0 A5 A5`. Bedingungen: Panel aktiv, **nicht im LP-Modus** (`hbm_mode_store` gibt sonst `-EPERM`). Helligkeit selbst weiter über `0x51` (16 Bit, big-endian).
- **AOD/LP:** Eintritt `exynos_panel_set_lp_mode` → `s6e3fc3_lp_cmds` = `28` (Display aus); danach wählt `exynos_panel_set_binned_lp` (`panel-samsung-drv.c:815`) nach der Helligkeit: ≤ 0 „off“ (`28`), ≤ 80 „low“ = `53 25` (AOD 10 nit), 17 ms warten, `29`; ≤ 2047 „high“ = `53 24` (AOD 50 nit), 17 ms, `29` (Z. 57–119). Austritt `s6e3fc3_set_nolp_mode` (Z. 285): `28`, `0x53` neu, Frequenz setzen, eine Bildzeit × 1,02 warten, `29`. Im LP-Modus läuft das Panel mit 30 Hz; TE2-Sonderwerte nur für Androids Sensor-Synchronisation.
- **DSIM bei Bildratenwechsel** (Notiz 5e.1, dort aus den Android-Quellen hergeleitet): `CMD_TE_CTRL1` 60 Hz `0x2B4B3221` → 90 Hz `0x1CDC216B`; Underrun 60 Hz `0x1E79` → 90 Hz `0xF6E`.

### Was wir haben
- `linux-k4/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c`: ein fester Modus (`drm_connector_helper_get_modes_fixed`, Z. 304–307), Backlight 4–2047 (`S6E3FC3_BL_MAX`, Z. 31), kein `0x60`-Befehl, kein HBM, kein LP.
- `gs101_dsim_seq.c:37–39`: `UNDERRUN` und `TE_CTRL1` als feste 60-Hz-Konstanten (Bootloader-Werte `0x1DA7`, `0x2B343138`).
- Kein Vblank-Zeitgeber; Flip-Ereignis bei FRAME_DONE.

### Was konkret fehlt
**90 Hz (Aufwand mittel):**
1. Panel: zweiter Modus (252747 kHz), bevorzugt nach Nutzerentscheidung 90 Hz; Befehlsfolge `0x60` in `enable` nach der Init-Folge und bei Wechsel.
2. Wechselweg: `drm_panel_funcs` hat keinen Moduswechsel – Panel als eigene `drm_bridge` (Empfehlung A der Notiz) oder private Funktion Panel ↔ DSIM; Encoder-`atomic_check` macht reine Taktänderung zum „Fastset“; im Commit erst DSIM (`TE_CTRL1`, Underrun für die Zielrate), dann Panelbefehl, dann Planes.
3. DSIM: die beiden Konstanten als Funktion der Bildrate (CAL-Formeln aus der Notiz) – auch im Init- und Übernahmeweg (fbdev wählt schon den bevorzugten Modus).
4. Notschalter `gs101_drm.nur_60hz`, KUnit für die Registerfolge (`gs101_dsim_seq_test.c`), Messung `frame_count` ≈ 900/10 s, Strom 60 ↔ 90 Hz.
5. Offen (nicht belegt): ob phoc ohne Vblank-Ereignisse sauber auf 90 Hz taktet; ob Phosh-Einstellungen die Rate anbieten.

**HBM (Aufwand klein):** `max_brightness` 4095 freigeben und beim Überschreiten von 2047 `0x53` auf `0xE0 | Dimmen` setzen (darunter `0x20 | Dimmen`) – Android trennt Schalter und Wert; für uns ist „Wert > 2047 ⇒ HBM an“ die einfachste Abbildung (bewusste Abweichung, weil Phosh keinen HBM-Schalter kennt). IRC-Befehl nur, wenn „IRC aus“ gewünscht (Android: Sonnenlicht-Modus des HWC) – weglassen. Bedingung wie Android: nicht im LP-Modus. Phosh nutzt den ganzen Bereich für die automatische/manuelle Helligkeit; ohne Umgebungslichtsensor (hängt am AoC) würde der Regler dauerhaft in den HBM reichen → Vorschlag: `max_brightness` bleibt 2047, HBM als eigener sysfs-Schalter `hbm_mode` wie bei Android, den der Nutzer bzw. ein späterer Lichtsensor-Dienst setzt. **Risiko:** Einbrennen/Wärme bei Dauer-HBM (550–800 nits); Android begrenzt die Dauer über den HWC (nicht in den Quellen hier) – ohne Zeitbegrenzung nicht freigeben.

**AOD/LP (Aufwand groß, Nutzen gering):** Die Befehle sind einfach (`28` → `53 25/24` → `29`), aber es fehlt alles darum herum: ein DRM-LP-Modus (30 Hz, DECON/DSIM bleiben an bzw. Android-„hibernation“ `exynos_drm_hibernation.c`), ein Abnehmer (Phosh hat keinen Always-on-Bildschirm) und der Schlafpfad (Display an im s2idle/deep widerspricht dem jetzigen DPU/DISP-aus). Empfehlung: nicht angehen, nur die Befehle hier festhalten.

**Risiko 90 Hz:** falsche TE-Zeitgeber → Bildstillstand (der vorhandene Wächter `GS101_FRAME_TIMEOUT_MS` und `gs101-drm/recover` fangen das); Panelbefehl während laufender Bildübertragung – DSIM sperrt Befehle nach TE-an bis zum ersten Bild (`CLAUDE.md`), Wechsel daher im Commit vor den Planes. Erst RAM-Abnahme.
**Abnahme:** `wlr-randr` zeigt 60 und 90 Hz, Wechsel ohne Schwarzbild in beide Richtungen 20 ×, `frame_count`-Zuwachs, Display aus/an und s2idle/deep mit beiden Raten, glmark2, Strommessung.

---

## 6. Selbststart nach Ausschalten am Kabel; Weckquelle „S5“

### Befundlage in den Ledgern
- Selbststart: `logbuch.md:782` (Test U2, 2026-10-17): nach `systemctl poweroff` am Kabel war das Handy aus und startete ~30 s später ohne Tastendruck; „unabhängig vom Schlaf“. `docs/offene-tests.md:40`, S.1-Ledger Task 6. Mehr steht nicht da.
- S5: `logbuch.md:775`, `docs/offene-tests.md:41`: Aufwachen nach 80 s ohne Spur an RTC/gpa0/gpa10; Nutzerangabe zum Tastendruck widersprüchlich ([…]); Kandidat BT `host_wake`. Ein einzelnes Ereignis vom 17.10. (Kernel r67), seitdem nicht wieder berichtet.

### Android-Verhalten
**Belegt (`quellen/abl-rea/abl-dekomp.c`)**
- Der Bootloader kennt den Fastboot-Befehl **`oem off-mode-charge <0|1>`** (`FUN_ffff0000f882fa90`, Z. 31304: Antwort „FAILoff_mode_charge <0|1>“ ohne Argument; Speichern über `thunk_FUN_ffff0000f8841bfc`) und fragt die Einstellung beim Start ab (Z. 119505–119535: „off mode charge is not enabled“ bzw. Ladezustand lesen → Entscheidung). Der Startmodus wird als `bootmode=%s` protokolliert (Z. 118757).
- Android reagiert auf den Lademodus mit `on charger` (`init.gs101.rc:764`, eigenes Thermal-Profil `thermal_info_config_charge.json`) und `ro.bootmode=charger` → `sys.usb.config charger` (`init.gs101.usb.rc:502`). Android fährt also bei „aus + Kabel“ **absichtlich** in einen Lade-Bildschirm hoch; das Einschalten selbst macht der Bootloader bzw. PMIC.

**Einordnung (vermutet, schlüssig):** Unser Selbststart ist dieser Off-Mode-Charge-Start. Der Bootloader übergibt dabei vermutlich `androidboot.mode=charger` (Bootconfig/Kernel-Zeile); postmarketOS wertet das nicht aus und startet normal. Die ~30 s passen zu „PMIC schaltet ab, Kabel liegt an → Wiederanlauf“.

### Plan
1. **Beleg am Gerät (nur lesen):** nach einem solchen Selbststart `cat /proc/cmdline; cat /proc/bootconfig | grep -i mode` – steht dort `charger`?
2. Zwei Wege, Entscheidung beim Nutzer:
   - **Wie Android:** Lademodus umsetzen – Initramfs-/systemd-Weiche bei `androidboot.mode=charger` in ein kleines Ziel (Akkuanzeige, Display nach kurzer Zeit aus, Power-Taste lang = normal starten, Kabel ab = ausschalten). postmarketOS hat dafür `charging-sdl` (vermutet: Paket und Hook existieren, Eignung für gs101-drm ungeprüft).
   - **Einfach:** `fastboot oem off-mode-charge 0` – Handy bleibt am Kabel aus. Umkehrbar mit `1`, ist aber ein Bootloader-Schreibbefehl → nur nach ausdrücklicher Bestätigung; vorher `fastboot oem off-mode-charge` ohne Argument bzw. `getvar all` für den Ist-Wert.
3. **S5:** kein Android-Bezug herstellbar; als „nicht reproduziert, vermutlich Tastendruck“ einordnen. Beim nächsten unklaren Aufwachen reicht `cat /sys/power/pm_wakeup_irq` plus `/sys/kernel/debug/wakeup_sources` (seit r67 verfügbar). Empfehlung: Punkt in `docs/offene-tests.md` auf „beobachten“ herabstufen statt eigene Arbeit.

**Risiko:** Lademodus: gering, aber Zusatzpflege. `off-mode-charge 0`: gering; Nebenwirkung: leerer Akku lädt am Kabel trotzdem (Bootloader-Schwelle), ungeprüft.

---

## 7. Zufalls-MAC fürs WLAN (C.2)

### Was NetworkManager/wpa_supplicant brauchen
- **Scan-Randomisierung** (`wifi.scan-rand-mac-address`, Vorgabe an): Treiber muss `NL80211_FEATURE_SCAN_RANDOM_MAC_ADDR` (und für geplante Scans `…SCHED_SCAN_RANDOM_MAC_ADDR`) melden und `NL80211_ATTR_MAC`/`MAC_MASK` im Scan-Auftrag umsetzen.
- **Verbindungs-MAC** (`wifi.cloned-mac-address=stable|random`): NM nimmt die Schnittstelle **herunter**, setzt die Adresse (`RTM_NEWLINK`/`SIOCSIFHWADDR` → `ndo_set_mac_address`), nimmt sie wieder hoch. wpa_supplicant (`mac_addr=1/2`) macht dasselbe (vermutet aus dem bekannten Ablauf `wpa_drv_set_mac_addr`: down → set → up). Der Treiber muss also eine MAC-Änderung **bei heruntergefahrener Schnittstelle** annehmen und beim Hochfahren anwenden.

### Was Googles bcmdhd unter Android setzt
**Belegt (`bcmdhd/`)**
- `Kbuild:405` `-DWL_USE_RANDOMIZED_SCAN`, `:476` `-DSUPPORT_RANDOM_MAC_SCAN`, `:408` `-DWL_STA_ASSOC_RAND`, `:113` `-DDHD_USE_RANDMAC`.
- `wl_cfg80211.c:12090–12095`: `wiphy->features |= NL80211_FEATURE_SCHED_SCAN_RANDOM_MAC_ADDR | NL80211_FEATURE_SCAN_RANDOM_MAC_ADDR`; Umsetzung über den Firmware-iovar `scanmac` (`wl_cfgscan.c:1865–1920, 3433 ff.`). `NL80211_EXT_FEATURE_MGMT_TX_RANDOM_TA` (Z. 12078). → **Scan-Randomisierung ist vorhanden** (am Gerät mit `iw phy | grep -i random` zu bestätigen).
- Verbindungs-MAC: `dhd_set_mac_address` (`dhd_linux.c:3531`): merkt die Adresse (`dhdif->mac_addr`, `set_macaddress = TRUE`); für STA gilt `wl_cfg80211_macaddr_sync_reqd` → erst `wl_cfg80211_handle_macaddr_change` (trennt eine bestehende Verbindung, `wl_cfg80211.c:24274`), dann **sofort** `_dhd_set_mac_address` → Firmware-iovar `cur_etheraddr` (Z. 3082); `netdev`-Adresse wird nur bei Erfolg gesetzt, der Fehler geht an den Aufrufer zurück.
- Für statische Schnittstellen (SoftAP) hat Google den Fall „nicht hochgefahren“ ausdrücklich: Adresse nur in die `net_device` schreiben, 0 zurückgeben, „macaddr will be applied from interface create context“ (Z. 3571–3580).

**Vermutet (AOSP, lokal nicht vorhanden):** Androids WLAN-HAL setzt die MAC bei **hochgefahrener** Schnittstelle (`WIFI_AVOID_IFACE_RESET_MAC_CHANGE` in der Geräte-Konfiguration, `wifi_iface_util.cpp::setMacAddress`), der Bus ist dann wach und `cur_etheraddr` gelingt. Deshalb fällt der Fehler unter Android nicht auf.

### Woran es bei uns scheitert (Ledger `docs/wlan/2026-10-14-c2-ledger.md:32`)
NM setzt die MAC bei `wlan0` down. bcmdhd hält dann den Bus im Suspend (WiFi-Accel, „wifi off with accel boot“, `dhd_pcie_linux.c:1612`); `cur_etheraddr` scheitert mit „bus is in suspend(3)“ (`dhd_common.c:1988`), `dhd_set_mac_address` gibt den Fehler zurück, und die gemerkte Adresse wird in `dhd_open` nicht nachgezogen (`set_macaddress` wird nur in `dhd_set_mac_addr_handler`, Z. 3424, ausgewertet). Folge: immer die echte MAC.

### Umsetzungsplan (bcmdhd, Zweig `oriole`, klein)
1. `dhd_set_mac_address`: wenn die Schnittstelle nicht `IFF_UP` ist (oder der Bus im Suspend: `dhdp->busstate`/`DHD_BUS_CHECK_SUSPEND_OR_ANY_SUSPEND_IN_PROGRESS`), Adresse wie im `WL_STATIC_IF`-Zweig nur merken: `NETDEV_ADDR_SET(dev, …)`, `set_macaddress = TRUE` lassen, **0 zurückgeben**.
2. `dhd_open` (nach `wl_android_wifi_accel_on` bzw. dem Bus-Resume, Bereich Z. 7095 ff.): steht `set_macaddress` an und weicht `dhd->pub.mac` ab → `_dhd_set_mac_address(dhd, 0, ifp->mac_addr)`, dann `set_macaddress = FALSE`; Fehler protokollieren und `netdev`-Adresse auf die Firmware-Adresse zurücksetzen, damit beide nie auseinanderlaufen.
3. `perm_addr` bleibt die Werks-MAC (setzt der Treiber schon, Z. 12058), damit NM „permanent“ erkennt.
4. Zu prüfen beim Umsetzen: P2P-/NAN-Geräteadressen leiten sich aus der Primär-MAC ab (`wl_cfgp2p`); NM ignoriert diese Schnittstellen bei uns ohnehin (Gerät r10). Schlafmodus-Hook `oriole-s2idle` nimmt `wlan0` teils herunter – die gemerkte Adresse muss über down/up erhalten bleiben (bleibt in `ifp->mac_addr`).
5. Gerätepaket: `90-oriole-wlan.conf` um `wifi.cloned-mac-address=stable` ergänzen (Entscheidung Nutzer; `stable` = je Netz gleichbleibend, wie Androids „persistent randomized MAC“).
6. Export `scripts/export-bcmdhd.sh`, Kernelpaket nächste freie Nummer.

**Risiko:** gering. Schlimmster Fall: Verbindungsaufbau scheitert mit falscher Adresse im Treiberzustand → Notschalter `wifi.cloned-mac-address=permanent`; bekannter Reload-Fix (`rmmod`/`modprobe bcmdhd4389`).
**Abnahme:** `ip link show wlan0` zeigt nach dem Verbinden die NM-Adresse, `iw dev wlan0 link` verbunden, am AP/Router erscheint die Zufalls-MAC; WPA2 und WPA3; Aus/An per `rfkill` 5 ×; s2idle und deep mit WLAN im Schlaf (ntfy weckt); `iw phy` meldet die Random-Scan-Merkmale; Probe-Requests (zweites Gerät im Monitor-Modus, optional) tragen beim Scan eine Zufallsadresse.

---

## Rangliste nach Nutzen/Aufwand

| Rang | Posten | Nutzen | Aufwand | Begründung |
|---|---|---|---|---|
| 1 | **7 Zufalls-MAC** | hoch (Datenschutz im Alltag) | klein (zwei Stellen in bcmdhd + NM-Zeile) | Ursache vollständig belegt, Google-Muster im selben Treiber vorhanden, geringes Risiko |
| 2 | **2a Lautsprecher-Kalibrierung aus `persist`** | hoch (lauter/voller ohne Kratzen, Schutz wirkt mit Stückwerten) | klein–mittel (Datei lesen, `oriole-audio` erweitern) | Ablauf und Dateiformat per REA belegt; hängt nur am Lesen von `persist` |
| 3 | **1 Haptik-Stärke + Kalibrierung** | mittel–hoch (feedbackd-Stärken, Android-Lautheit) | klein (FF-Schicht + udev) | Formel und Vorgaben belegt; Hibernation ist schon aktiv, nur nachweisen |
| 4 | **2b Knoten härten** (`/dev/aoc` 0600, mmap-Grenzen) | mittel (Sicherheit) | klein | Android: 0660 system; ein Einzeiler plus kleine Prüfung |
| 5 | **6 Selbststart** | mittel (Alltag: „aus heißt aus“) | sehr klein (`off-mode-charge 0`) bzw. mittel (Lademodus) | Bootloader-Befehl belegt; braucht Nutzerentscheidung |
| 6 | **4 pause/hardlimit** | gering im Normalfall (Notbremse, bisher nie erreicht), Sicherheitsnetz | mittel (Treiber + Hotplug-Tests) | Werte belegt; Hotplug unter Last und mit deep sorgfältig testen |
| 7 | **5 90 Hz** | hoch (spürbar), aber | mittel–groß (Bridge-Umbau, DSIM-Zeitgeber, Tests) | Befehle und Werte belegt; eigener Phasenschnitt 5e.1 mit Spec |
| 8 | **5 HBM** | gering (ohne Lichtsensor kaum sinnvoll) | klein | nur mit Zeitbegrenzung/Schalter |
| 9 | **3 Blitz** | gering (kein Abnehmer in libcamera/Snapshot) | Kernel klein, Userspace groß | Register/Modi belegt, Zeitgrenze noch per REA zu klären |
| 10 | **5 AOD/LP**, **6 S5** | sehr gering | groß bzw. nicht greifbar | nicht angehen; S5 nur beobachten |

**Empfohlene Reihenfolge:** 7 → (einmaliges Lesen von `persist`: `speaker.cal`, `cs40l25a.cal`) → 2a → 1 → 2b → 6 (Entscheidung) → 4 → 5e.1 als eigene Phase.

**Für die Hauptlinie vorzumerken (nicht in dieser Sitzung geändert):** Kommentar „Android nutzt 13“ in `oriole-audio` stimmt nicht mit `mixer_paths.xml` (17) überein; `docs/offene-tests.md:66` (dig_scale-Stufen) wird mit Posten 1 hinfällig.
