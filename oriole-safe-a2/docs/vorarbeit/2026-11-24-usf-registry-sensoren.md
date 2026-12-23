# Vorarbeit: USF-Registry und Sensoren am AoC (Pixel 6, oriole)

Stand 2026-11-24. Reine Quellen-/REA-Arbeit am Rechner; **kein Gerätezugriff, nichts gebaut, nichts am Handy geprüft.**
**Nachtrag 2026-12-15:** Schritt 1 ist erledigt, mehrere Annahmen hier sind berichtigt (u. a. Registry nie zeilenweise
setzen, Meldemodi, Feld „nicht wecken“): [Protokoll und Werkzeug](../e/2026-12-15-sensoren-usf-protokoll.md).

Alles unter „belegt“ stammt aus Quellen oder Dekompilaten (Fundstelle steht dabei). Alles unter „vermutet“ ist
Schlussfolgerung und muss vor einer Umsetzung geprüft werden.

Kurzfassung:

- Die echte Registry ist ein **Textskript** (`oriole_*.reg`, 6 kB), das Androids Sensor-Sub-HAL `sensors.usf.so` über
  `/dev/acd-com.google.usf` an den Registry-Server des USF schickt. Unsere Marke `/ loaded=1` schließt nur den
  USF-Start ab; **ohne Registry gibt es im AoC keinen einzigen physischen Sensor** (keine Treiberinstanz für IMU,
  Licht/Näherung, Kompass, Barometer).
- Das Protokoll zwischen HAL und AoC ist weitgehend entschlüsselt: FlatBuffers in drei Schichten, Nachrichtenkennungen
  und Server-UUIDs für „Sensorliste → Sensor starten → Samples“ sind belegt; das Sample-Format (kompakter Stapel) ist
  aus dem Serialisierer belegt. Es fehlen einzelne Feldnamen und der Kanal-Anmeldeschritt des HAL.
- Die Firmware hat eine eigene Debug-Shell mit `usf_reg_edit` (nutzen wir schon) **und `sensor_test`**
  (`info`, `sample`, `onoff`, `selftest`). Damit lässt sich der ganze Weg ohne neuen Code am Gerät erproben (Stufe 0).
- Empfehlung: eigener kleiner Dienst (ersetzt `oriole-aoc-registry`), der die Registry wie Android lädt, die Kanäle
  liest und die Sensoren nach oben reicht. Die Android-HAL-Chroot ist der Rückfallweg.
- Hauptrisiko: Die Registry aktiviert im AoC auch den **Touch-Treiber FTM5 samt Bus-Übergabe (TBN)**. Unser Kernel
  hat keinen TBN-Gegenpart – das darf nicht blind mitgeladen werden.

## 0. Quellenlage

| Was | Ort | Zustand |
|---|---|---|
| AoC-Kernelmodule (Android) | `quellen/gm-aoc/` (`aoc.c`, `aoc_channel_dev.c`, `uapi/`) | Quelltext |
| Unser Port der Module | `linux-k4/drivers/soc/google/aoc/` | `aoc_channel_dev.c` bis auf 0600-Knoten, Aushängen beim Lesen und `sched_set_fifo` gleich Google (`diff` geprüft) |
| Vendor-Auszug | `quellen/aoc-fw-rea/vendor/x/`: `sensors.usf.so`, `libusf.so`, `libsensorsuez.so`, `usf_stats`, `aocd`, `android.hardware.sensors-service.multihal`, `init.usf.rc`, `sensors/hals.conf`, `sensors/registry/*.reg`, `sensors/device_cal_info` | Binärdateien **mit C++-Symbolnamen** (`nm -D`: 1991 Symbole in `libusf.so`, 453 in `sensors.usf.so`) |
| Ghidra-Projekt HAL | `quellen/aoc-fw-rea/proj-hal/` (enthält `libusf.so`, `sensors.usf.so`, analysiert), Skripte `tools/aoc-fw-rea/` (`gh.sh`, `Dekomp.java`) | vorhanden; Abbildbasis 0x100000 (Adresse = Symbol + 0x100000) |
| Dekompilate vom 21.11. | `quellen/aoc-fw-rea/h1.c`–`h5.c` (HAL/libusf), `d*.c`–`g*.c` (Firmware) | vorhanden |
| AoC-Firmware | `stock/fw-aoc/aoc.bin`, zerlegt in `quellen/aoc-fw-rea/` (`a32.elf`, `strings.txt`) | Firmware ohne Symbole, aber mit Dateinamen und Meldungstexten |
| Frühere Befunde | `docs/suspend/2026-11-11-s2-3-acpm-rea.md` Nachtrag 10/11, `docs/suspend/2026-11-21-android-kernel-bestandsaufnahme.md` (Rang 2), `logbuch.md` 2026-11-21 16:00–19:45 | gelesen |

Für diesen Bericht zusätzlich dekompiliert (nur lesend, auf einer Kopie des Ghidra-Projekts; Ausgabe nicht im Repo):
`libusf.so`: `UsfApiImpl::{StartSampling,StopSampling,ReconfigSampling,LookUpServers,Connect,HandleUsfEvent}`,
`UsfClientGetServer`, `UsfReq::Finish`, `Usf{Start,Stop,Reconfig}SamplingReq::Finish`, `UsfTransport::{ProcessBatchMsg,
DispatchTransportEventOnMsg}`, `EfwTransportClient::{ReadAndProcessMessage,TransportThreadFunc}`,
`UsfShMemTransportClient::*`, `UsfMsgSampleEventChannel::SendCompactSampleBatchMsg`, `CreateSensorSampleReport`,
mehrere `UsfRespGetMsg`; `sensors.usf.so`: `SensorHal::{Connect,CreateHalClientSensorList,Activate,Batch,LoadRegistry,
UsfSampleEventMsgHandler,DispatchSensorReport}`, `Sensor::{Activate,Batch,GetSampleData}`.
Wer weiterarbeitet, erzeugt sie mit `tools/aoc-fw-rea/gh.sh libusf.so Dekomp.java <ausgabe> <adressen…>` neu.

## 1. Wie Android die Registry lädt

### 1.1 Prozess und Dateien (belegt)

- Prozess: `/vendor/bin/hw/android.hardware.sensors-service.multihal` (`init.usf.rc`: Nutzer `system`, Gruppen
  `system wakelock context_hub input uhid audio`, `capabilities BLOCK_SUSPEND`). Er lädt laut
  `vendor/x/sensors/hals.conf` die Sub-HALs `sensors.dynamic_sensor_hal.so` und **`sensors.usf.so`**.
- `sensors.usf.so` → `usf::SensorHal::Init` → `Connect` → `LoadRegistry` (Dekompilat `h1.c:5`, `h5.c:6`, `h1.c:1162`).
- `LoadRegistry` ruft **viermal** `usf::UsfRegistryStoreFile::LoadFromPath` (libusf) und schickt danach eine
  `UsfRegistrySetReq` (Nachrichtenkennung 0x16) für `/` mit `loaded=<Wert>`
  (`kRegistryRootNode`, `kRegistryPropLoadedName`, `kRegistryPropLoadedValue`). Meldung bei Wiederverbinden:
  „Registry already loaded! Skipping re-load.“
- Pfade (Zeichenketten in `sensors.usf.so`): `/vendor/etc/sensors/registry`, `/vendor/etc/sensors/registry/append`,
  `/mnt/vendor/persist/sensors/registry`, `/data/vendor/sensors/registry`; dazu
  `/data/vendor/sensors/registry/persist.reg` (`kPersistRegScriptFilePath`, Ziel von `SavePersistRegistry` – das HAL
  holt per `UsfRegistryProdScriptReq` ein Skript aus dem AoC zurück und schreibt es dorthin, zeitgesteuert über
  `SavePersistRegistryTimerCallback`).
- `LoadFromPath` (`h2.c:1335`): Verzeichnis → `LoadFromDirPath` (jede Datei), Datei → `LoadFromFilePath`: ganze Datei in
  einen Puffer lesen, als **eine** `UsfRegistryLoadScriptReq` (Kennung 0x18) schicken, synchron auf die Antwort warten
  („Loading registry from script file …“, „Registry script loading failed with error %d.“).
- Gerätefilter im HAL (libusf `UsfRegistryStoreFile::GetDevCdtInfo`, `GetDevMlbInfo`, `h2.c:1429–1655`): liest
  `/sys/firmware/devicetree/base/chosen/plat/{product,stage,major,minor,variant}` und
  `/sys/firmware/devicetree/base/chosen/config/pcbcfg` (muss mit „MLB“ beginnen) und vergleicht mit den Filterzeilen
  des Skripts („The reg cdt matches the device cdt.“ / „… does not match …“).

### 1.2 Format der Skripte (belegt aus den Dateien)

`vendor/x/sensors/registry/oriole_{dev,dvt,evt_1_0,evt_1_1,evt_old_imu,evt_win}.reg` und `append/motion_state.reg`:

- `# Kommentar`
- `?+0xWERT[:MASKE]` / `?-0xWERT[:MASKE]` – Filter auf die CDT-Kennung (`<0xPPPPSJIV>`); z. B. DVT:
  `?+0x30000:0xFFFF0000`, `?-0x32000:0xFFFFF000`, `?-0x33000:0xFFFFF000`. Seriengeräte fallen damit auf
  `oriole_dvt.reg` (vermutet: Stufe ≥ DVT hat 0x34000 aufwärts; am Gerät aus `/chosen/plat` ablesbar).
- `+/pfad/zum/knoten` – Knoten anlegen bzw. wählen; danach `name=wert`-Zeilen (Zahlen, Fließkomma, Listen mit
  Leerzeichen, Zeichenketten).
- Am Ende `+/` mit `reg_script=oriole_dvt.reg` (Herkunftsvermerk).

Inhalt von `oriole_dvt.reg` (das ist die „Sensor-Konfiguration“):

| Knoten | Bedeutung |
|---|---|
| `/dev/lsm6dsr/0` (+ `accel`, `gyro`, `temp`, `motion_detect`, `stationary_detect`, `free_fall_detect`) | IMU an `i3c0` (Adr. 0x6a, I3C 0xa), Interrupt 45, FIFO, Bewegungserkennung 1,2264 m/s², `orientation_transform=2 1 -3` |
| `/dev/icp10101/0` (+ `baro`) | Barometer an `i2c0` 0x63 |
| `/dev/vd6282/0` (+ `spectral`, `rls`, `flicker`) | Rückseiten-Licht-/Flimmersensor an `i2c0` 0x20 |
| `/dev/tmd3719/0` (+ `als`, `prox`) | Helligkeit/Näherung an `i2c0` 0x39, Interrupt 15, TE2-Abgleich, Lux-Skala, Farbkoeffizienten, Schwellen und Pulsparameter der Näherung |
| `/dev/mmc56x3x/0` (+ `mag`) | Kompass an `i3c0` 0x30, Ausrichtung, Werks-Transformation, Strom-Kompensation |
| `/dev/camera_vsync/0…3` | VSYNC-Interrupts 56–59 der Kameras |
| `/dev/display_info/0` | `panel_max_rr=90`, Verweis auf den ALS |
| `/dev/magcc/0` | Pfade für die Ladestrom-Kompensation des Kompasses (liest das **HAL** aus `/sys/class/power_supply/…`) |
| **`/dev/ftm5/0`** | **Touch-Controller an `spi0`** (Gesten Einzeltipp/Langdruck im Schlaf), Interrupt 17 |
| **`/tbn`** | Touch-Bus-Übergabe AP↔AoC: `tbn_mode=1`, `ap2aoc_gpio_id=gpio39`, `aoc2ap_gpio_id=gpio90` |
| `/vsc`, `/vsc/auto_brightness` | virtuelle Sensoren: `single_tap_enable`, `long_press_enable`, `quick_pick_up_enable`, Entprellung der Helligkeit |
| `/dev/motionstate/0` (aus `append/`) | virtueller Sensor „Motion State“ |

Werkskalibrierung: `vendor/x/sensors/device_cal_info` nennt die Knoten `/fac_cal/dev/lsm6dsr/0/{accel,gyro,temp}`,
`/fac_cal/dev/tmd3719/0/{als,prox}`, `/fac_cal/dev/icp10101/0/baro`, `/fac_cal/dev/fusion_mag/0/mag`,
`/fac_cal/dev/vd6282/0/rls` mit ihren Parametern (z. B. `lux_scale`, `hp_pdata0_offset`, `vcsel_ma`). Diese Werte
liegen **gerätespezifisch auf der Partition `persist`** (`/mnt/vendor/persist/sensors/registry`), nicht im
Vendor-Abbild. Die Firmware meldet ihr Fehlen ausdrücklich („TMD3719: Unable to get factory-calibrated low-power
PDATA0 scale“, `strings.txt:7428` ff.).

### 1.3 Kanal und Nachrichten (belegt)

- Zeichengeräte: `EfwTransportClient` öffnet zwei Knoten (`O_RDWR|O_NONBLOCK`, 0x802) – Namen in `libusf.so`
  (.rodata 0x3db00): **`acd-com.google.usf`** und **`acd-com.google.usf.non_wake_up`** – und startet den Faden
  „UsfTransport“ (`h3.c:143`). Lesen: je `read()` höchstens 1024 Byte = genau eine Nachricht
  (`EfwTransportClient::ReadAndProcessMessage`); der Kanaltreiber stellt jeder Nachricht intern 4 Byte Kanalnummer voran
  und entfernt sie beim Lesen wieder (`quellen/gm-aoc/aoc_channel_dev.c:97–101`, `:540–610`, `:625–660`,
  `AOCC_MAX_MSG_SIZE 1024`). Nutzdaten je Nachricht also höchstens 1020 Byte; Größeres wird vom USF fragmentiert
  (`UsfTransport::SendFragmentedMsg`, Nachrichtenart 3).
- Öffnen eines Knotens meldet dem AoC `AOCC_CMD_OPEN_CHANNEL` mit neuer Kanalnummer, Schließen
  `AOCC_CMD_CLOSE_CHANNEL`; läuft die Warteschlange eines Lesers voll, sperrt der Treiber den Kanal
  (`AOCC_CMD_BLOCK_CHANNEL`) – **wer einen Knoten öffnet, muss ihn auch lesen** (`aoc_channel_dev.c:206–263`).
- Nachrichten vom Kanal ohne `non_wake_up` halten 200 ms eine Wecksperre (`aoc_channel_dev.c:252–256`).
- Server-Kennungen (16 Byte, `libusf.so` .rodata 0x3db34–0x3db67, `sensors.usf.so` 0x193a4–0x193d3):
  - Registry-Server `d76a14cc264deea1c6406f8b461682c0`
  - Sensor-Manager `6b31cbf0744a14a1d4e8ae8a3e09fc4d`
  - Sample-Ereignis-Kanal-Server `ca185f2c64426f9543d22783b36ee139` (nur im HAL)
  - `8bb81b18254c299f0a45deb4d8cbc541` (in libusf zweimal; Zuordnung offen – vermutet Zeit- oder ShMem-Server)
- Aufbau jeder Nachricht siehe Abschnitt 2.2. Registry-Nachrichten:
  - `UsfMsgRegistryLoadScriptReq` (Kennung **0x18**, an den Registry-Server): Feld 0 = Skripttext als Bytevektor,
    Feld 1 und 2 = zwei `int` (`UsfRegistryLoadScriptReq::Finish`, `h2.c:1049`; vermutet: CDT- und MLB-Kennung des
    Geräts, belegt nur, dass sie aus `UsfRegistryStoreFile` +0x28/+0x2c kommen).
  - `UsfMsgRegistrySetReq` (Kennung **0x16**): Knotenpfad + Eigenschaften (`h3.c:684`).
  - weitere vorhandene Typen: `RegistryGetReq/Resp`, `RegistryRemoveReq`, `RegistryProdScriptReq/Resp`,
    `RegistryProdScriptNodeReq/Resp` (Kennungen noch nicht ausgelesen).

### 1.4 Was unsere Marke bewirkt – und was die echte Registry zusätzlich bewirkt

Belegt (REA-Bericht Nachtrag 10, Logbuch 2026-11-21 16:00):

- `usf_startup_mgr.cc` bleibt bei der Stufe „Registry Loaded“ stehen, bis `/ loaded` ≠ 0 ist. CHRE wartet in seiner
  Initialisierung ohne Zeitgrenze auf „Physical Devices Ready“ und hält so lange die DRAM-Stimmen (App 1 USF, App 3
  CHRE) → MIF geht im Schlaf nie aus.
- Mit der Marke allein läuft der Start durch, aber mit **leerer** Registry: `usf_reg_edit get /` zeigt nur `log` und
  `dev`. Die Firmware meldet danach „Initializing VSC and ASH“, veröffentlicht 15 virtuelle Sensoren und scheitert an
  den fehlenden Quellen („Failed to get USF server handler for sensor :3.0“, „Failed to subscribe to sensors“).
- Setzt man die Marke in den ersten 20 s nach dem AoC-Start bei leerer Sensorliste, bricht CHRE mit „Missing
  required sensor(s)“ ab – deshalb wartet `oriole-aoc-registry` 30 s.

Was die echte Registry zusätzlich bewirkt:

- **belegt:** Erst die `/dev/…`-Knoten erzeugen Treiberinstanzen („Initializing physical devices.“,
  `strings.txt:6292`); Bus, Adresse, Interrupt, Ausrichtung und Abstimmwerte kommen ausschließlich von dort. Ohne
  Registry gibt es keine Beschleunigung, kein Licht, keine Näherung.
- **belegt:** Kalibrierdaten (`/fac_cal/…`) kommen aus `persist`; ohne sie rechnen ALS/Näherung/Kompass mit den
  Vorgaben des Vendor-Skripts (Näherung dann evtl. mit falscher Grundlinie).
- **vermutet (Stromverhalten):** Die Sensorbausteine sind heute versorgt (LDO6S/LDO7S über `sensor_power_list`), aber
  von niemandem eingerichtet. Im deep-Schlaf misst `docs/suspend/2026-11-24-odpm-deep-zerlegung.md` auf diesen
  Schienen **L6S_PROX 2,8 mW und L7S_SENSORS 1,2 mW**. Mit Registry initialisiert der AoC die Bausteine und legt
  ungenutzte schlafen – das kann diese ~4 mW senken; umgekehrt laufen dann Bewegungs­erkennung und ggf.
  Näherung/Touch-Gesten dauernd (Abschnitt 4). Vorzeichen und Größe sind nur am Gerät messbar.
- **vermutet:** Die „Missing required sensor(s)“-Falle entfällt, weil CHRE seine Pflichtsensoren findet; die 30 s
  Wartezeit wäre dann unnötig (Android lädt sofort beim HAL-Start).
- **belegt (Risiko):** Die Registry schaltet auch `/dev/ftm5/0` und `/tbn` ein. Im AoC gibt es dafür
  `usf_tbn_server.cc` und den Dienst `com.google.tbn_service` (`strings.txt:21992`); Android-Kernel-Gegenstück ist
  `quellen/gm-aoc/aoc_tbn_service_dev.c` plus der Touch-Treiber mit Bus-Übergabe. **Unser Port hat keins von beiden**
  (`linux-k4/drivers/soc/google/aoc/` enthält kein `aoc_tbn_service_dev.c`). Was der AoC-Touch-Treiber ohne
  TBN-Partner auf `spi0` tut, ist nicht untersucht – angesichts der offenen Touch-SPI-Störung vom 23.11. nicht
  ausprobieren, sondern vorher klären (siehe 5.2).

## 2. Wie Androids Sensor-HAL mit dem AoC spricht

### 2.1 Beteiligte (belegt)

- Sensoren laufen **nicht** über CHRE. CHRE (`/dev/acd-com.google.chre[.non_wake_up]`, Daemon nicht im Auszug) ist
  der Weg für Nanoapps (Aktivität, WLAN-/Ortungs-Hilfen). Das Sensor-HAL benutzt nur die beiden USF-Kanäle und
  `/dev/aoc` (für Direktkanäle: `AOC_IOCTL_ION_FD_TO_HANDLE`, „/dev/aoc FD_TO_HANDLE command failed“).
- Bibliothek `libusf.so` ist dieselbe USF-Codebasis wie in der Firmware (Server- **und** Client-Klassen, daher sind
  auch die Sender-Seiten der Nachrichten mit Namen dekompilierbar).
- Optionaler zweiter Transportweg „Shared Memory“ (`UsfShMemTransportClient`, Türklingel-Gerät
  `/dev/acd-usf_sh_mem_doorbell`, ioctl `AOCC_IOCTL_ENABLE_SH_MEM_DOORBELL` = `_IO(0xac, 1)`): wird nur benutzt, wenn
  die Registry `/sh_mem_transport` `enabled` setzt (`LoadRegistrySettings`, Zeichenketten bei 0x3df30). **Die
  oriole-Skripte enthalten diesen Knoten nicht** → auf dem Pixel 6 laufen auch die Samples über die Nachrichtenkanäle
  (vermutet aus dem Fehlen des Knotens; die Firmware könnte eine eigene Vorgabe haben).

### 2.2 Nachrichtenaufbau (belegt aus Dekompilat)

Jede Nachricht auf dem Kanal ist ein FlatBuffer **ohne** Längen- oder Dateikennung (erste 4 Byte = Wurzel-Offset).
Drei Schichten:

1. **Hülle `UsfMsg`** (`UsfTxMsg::Finish` `h4.c:5`, `UsfTxMsg::SetData` `h4.c:210`, Auswertung
   `UsfTransport::ProcessMsg` `h3.c:1201`):
   - Feld 0 (`int`): Nachrichtenart – **1 Anfrage, 2 Antwort, 3 Fragment, 4 Stapel, 5 Ereignis, 9 Rohdaten-Ereignis
     (Samples)**
   - Feld 1 (`[byte]`): Inhalt der nächsten Schicht
2. **Anfrage `UsfMsgReq`** (`UsfReq::Finish` @0x192980, `UsfReq::SetData` `h3.c:646`):
   - Feld 0 (`int`): Nachrichtenkennung (siehe Tabelle)
   - Feld 1 (`int`): laufende Anfragenummer (≠ 0, `UsfReqMgr::next_req_id_`)
   - Feld 2 (`int`): Server-Handle des Empfängers
   - Feld 3 (`[byte]`): eigentliche Nachricht
   Antworten tragen die Anfragenummer zurück (`UsfTransportClient::ProcessRespMsg`, `h4.c:607`); ihr genauer Kopf
   (Fehlercode-Feld) ist noch auszulesen (`UsfServerResp::Finish`, `h4.c:248`).
3. **Eigentliche Nachricht** (ein FlatBuffer je Typ, Klassen `UsfMsg…Req/Resp`).

Bisher belegte Kennungen:

| Kennung | Nachricht | Empfänger | Fundstelle |
|---|---|---|---|
| 3 | `GetServerReq` (Feld 0 = UUID, 16 Byte) → Antwort Feld 0 = Server-Handle | fester Handle **1** | `usf::UsfClientGetServer` @0x1f2d80 |
| 5 | `SensorListReq` → `SensorListResp` Feld 0 = `[uint32]` Sensor-Handles | Sensor-Manager | `UsfApiImpl::LookUpServers` @0x169ff0 |
| 4 | `SensorInfoReq` → `SensorInfoResp`: Feld 0 Name, Feld 1 Typ (`UsfSensorType`), Feld 11 ein `int` (vermutet Index/Variante); weitere Felder (Vektoren bei 7 und 10, Skalare 4–6, 8, 9, 12–14) noch ohne Namen | Handle des Sensors | ebd.; `UsfRespGetMsg(…UsfMsgSensorInfoResp…)` @0x1961a0 |
| 8 | `StartSamplingReq` → `StartSamplingResp` Feld 0 = Abo-Kennung | Handle des Sensors | `UsfApiImpl::StartSampling` @0x167a80, `UsfStartSamplingReq::Finish` @0x1b5160 |
| 9 | `StopSamplingReq` (Feld 0 = Abo-Kennung) | Handle des Sensors | `UsfApiImpl::StopSampling` @0x1687c0, `…::Finish` @0x1b5fe0 |
| 10 | `ReconfigSamplingReq` | Handle des Sensors | `UsfApiImpl::ReconfigSampling` @0x168270 |
| 0x16 | `RegistrySetReq` | Registry-Server | `SensorHal::LoadRegistry` |
| 0x18 | `RegistryLoadScriptReq` | Registry-Server | `UsfRegistryStoreFile::LoadFromFilePath` |

`StartSamplingReq` (Felder nach Position; Namen aus den Parametern von `UsfApiImpl::StartSampling(UsfSensorType,
name, period, latency, UsfSensorReportingMode, cookie&, …, bool)` abgeleitet):
Feld 0 `int` Meldemodus, Feld 1 `long` Abtastperiode ns, Feld 2 `long` größte Verzögerung ns (Stapeln), Felder 3–5
je 1 Byte (Feld 5 = Weck-Variante, bestimmt beim Senden den Kanal – vermutet), Felder 6–8 `int`, Feld 9 `int`
(Vorgabe 3), Feld 10 `long` (**Client-Kennung**, kommt in jedem Sample-Stapel zurück), Feld 11 Byte „Zeitstempel in
Android-Zeit umrechnen“, Felder 12–14 Byte. Die genaue Bedeutung der Einzel-Bytes fehlt noch.

### 2.3 Samples (belegt aus dem Serialisierer)

`UsfMsgSampleEventChannel::SendCompactSampleBatchMsg` @0x19a0b0 (Senderseite, identisch in der Firmware) schreibt in
eine Hülle der Art **9** rohe Daten (kein FlatBuffer):

```
u32  format        = 1 (kompakt; 2 = „large“, SendCompactLargeSampleBatchMsg @0x19a560)
u32  client_id     = Feld 10 der StartSamplingReq
u32  abo           = Kennung des Abos (Reporter +0xf0)
u32  kopf          = dim << 26 | anzahl << 16 | sensor16     (dim ≤ 63 Werte je Sample, anzahl ≤ 1023)
je Sample (8 + 4·dim Byte):
  u64  zeit        = Bits 0–59 Zeitstempel in ns, Bits 60–63 Genauigkeit
  f32  werte[dim]
```

Empfang: `UsfTransport::DispatchTransportEventOnMsg` @0x1f1530 (Arten 5 und 9) → `UsfTransportMsgEvent` →
`usf::CreateSensorSampleReport` @0x1b4d60 (prüft `format` 1 oder 2) → im HAL
`SensorHal::UsfSampleEventMsgHandler` @0x3b880 → `DispatchSensorReport` @0x418c0 (sucht den Sensor über die
Client-Kennung: „No sensor found to handle samples from client ID 0x%x.“) → `Sensor::ProcessSensorReport` →
`Sensor::GetSampleData` (Umsetzung je Android-Sensortyp, @0x53cf0).

Zeitbasis: AoC-Zeit; das HAL gleicht regelmäßig ab (`UsfSyncAndroidAndSensorCoreTime`, `h2.c:6`, `SyncTimeReq`,
`GetTimeResp`).

Ereignisse der Art 5 sind FlatBuffers `UsfMsgEvent` (Feld 0 = Ereignistyp, Feld 1 = Daten); belegt sind Typ 4
(Flimmerdaten) und 0xd (Flimmerformat) in `UsfApiImpl::HandleUsfEvent` @0x1692c0; das HAL nutzt weitere
(`ProxMonitorService::UsfEventMsgHandler`, Suez-Diagnose).

### 2.4 Ablauf „Liste → aktivieren → Samples“

Belegt (libusf-Client `UsfApiImpl`, den auch `sensor_test`/`usf_stats` benutzen):

1. Beide Knoten öffnen, Lesefaden starten.
2. `GetServer(Registry-UUID)`; `RegistryGet / loaded` (`UsfApiImpl::IsRegistryLoaded`, `h2.c:489`) – ohne geladene
   Registry wartet der Client („USF_API: Registry not loaded yet.“).
3. `GetServer(Sensor-Manager-UUID)` → `SensorListReq` → je Handle `SensorInfoReq`.
4. `StartSamplingReq` an den Sensor-Handle → Abo-Kennung.
5. Samples als Art-9-Nachrichten lesen; `StopSamplingReq` zum Beenden.

Das HAL (`SensorHal::Connect` @0x39710) macht zusätzlich (belegt aus Meldungen und Symbolen): bis zu N Versuche, bis
der AoC bereit ist; Anzeige-Infos in die Registry (`AddPanelInfosToRegistry`: Seriennummer, `panel_extinfo`,
`panel_name` aus `/sys/class/drm/card0/device/primary-panel/…`); Registry laden; Handles für Registry,
**Sample-Ereignis-Kanal** und Sensor-Manager holen; Zuhörer für Samples, Ereignisse und Verbindungsabbruch anmelden;
`DisplayInfoService` (meldet dem AoC Helligkeit, `power_state`, `op_hz`, `te2_rate_hz` – der ALS sitzt unter dem
Display und braucht das für die Kompensation); `ProxMonitorService`; `MagSensor` meldet Ladeströme
(`UsfMsgUsbChargingCurrent`). Nach AoC-Neustart: `Reconnect`.

### 2.5 Was fehlt (weitere REA nötig)

| Lücke | Binärdatei | Funktionen |
|---|---|---|
| Anmeldung am Sample-Ereignis-Kanal (`UsfMsgRegSampleChannelReq/Resp`, `UnregSampleChannelReq`, `ReportSensorActiveReq`): Kennungen, Felder, ob für den Nachrichtenweg überhaupt nötig (libusf-`UsfApiImpl` kommt ohne aus) | `sensors.usf.so` | `usf::Sensor::StartSampling` @0x50740, `StopSampling` @0x50450, `ReconfigSampling` @0x51f40, `SensorHal::Connect` @0x39710 |
| Namen der restlichen Felder von `StartSamplingReq`, `SensorInfoResp`, Antwortkopf | `libusf.so` | `UsfStartSamplingReq::Finish` @0xb5160 mit seinen Settern, `UsfServerResp::Finish` @0x93fd0, serverseitige `UsfServerReqGetMsg(…)` |
| Werte von `UsfSensorType` und `UsfSensorReportingMode` | `sensors.usf.so` | `usf::Sensor::GetDescription(UsfSensorType)` @0x4fa70, `SensorHal::CreateHalClientSensorList` @0x3a8f0, `…::PopulateHalSensorInfo` |
| Einheiten/Achsen je Sensortyp (Näherung: Abstand oder 0/1? ALS: Lux?) | `sensors.usf.so` | `Sensor::GetSampleData`-Überladungen @0x53ca0–0x54130 |
| Anzeige-Meldungen an den AoC (`UsfMsgDisplayInfoEvent`): nötig für richtige Lux-Werte bei eingeschaltetem Display | `sensors.usf.so` | `DisplayInfoService::{Connect,SendInfoReq,UpdateSensorSetting,DisplayStateMonitor}` @0x2aed0/0x26eb0 |
| Verhalten des AoC-Touch-Treibers und des TBN ohne Kernel-Partner | `aoc.bin` (A32-Teil) | über die Zeichenketten `usf_tbn_server.cc`, `tbn_mode`, „FTM5: Failed to register TBN event listener“ (`strings.txt:6354–6378`, `:6694`) |
| Welche Sensoren CHRE-Nanoapps und VSC von sich aus abonnieren | `aoc.bin` | „Missing required sensor(s)“ (`strings.txt:22476`), `VSC: … Published … sensor`, `[QuickPickup]`, `MoSt:` |
| Fragmentierung (Art 3) und Stapel (Art 4) beim Empfang | `libusf.so` | `UsfTransport::ProcessFragMsg` (`h4.c:454`), `ProcessBatchMsg` @0x1f1d80 |
| CHRE-Daemon und Nanoapps (nicht im Auszug) | Vendor-Abbild | `/vendor/bin/chre`, `/vendor/etc/chre/*` |

## 3. Stufenplan für pmOS

### 3.1 Optionen

| | Weg | Aufwand | Risiko | Bewertung |
|---|---|---|---|---|
| A | **Eigener Dienst** (root, ersetzt `oriole-aoc-registry`): lädt die Registry wie Android (Kennung 0x18, dann `loaded`), hält beide USF-Kanäle offen und liest sie, fragt die Sensorliste ab, startet Sensoren bei Bedarf | mittel: Protokoll ist klein (FlatBuffers von Hand oder mit `flatc` aus nachgebautem Schema), Lücken aus 2.5 zuerst schließen | mittel – Fehler treffen nur den Sensor-Hub; Stromverhalten messbar | **empfohlen** |
| B | **Android-HAL in der Chroot** wie `gnss-google-oriole`: `android.hardware.sensors-service.multihal` + `sensors.usf.so` + `libusf.so` + Abhängigkeiten, dazu ein eigener Binder-Client (HIDL `ISensors@2.1`), der nach Linux übersetzt | hoch: `hwservicemanager`, HIDL-Bibliotheken, `libsensorsuez.so`, `libsueznanoappclients.so`, Statistik-/Anzeige-/Audio-AIDL (nur als optionale Verbindungen), `libui`/Gralloc für Direktkanäle; `CONFIG_ANDROID_BINDERFS` ist bei uns aus (Binder selbst an) | mittel–hoch – viele Teile, dauerhaft laufender Bionic-Prozess mit `BLOCK_SUSPEND`-Erwartung | exakt Androids Verhalten, aber groß; **Rückfall**, falls A an Protokolldetails scheitert. Für die REA nützlich: HAL einmal in der Chroot starten und den Kanalverkehr mitschneiden |
| C | Nur die Firmware-Shell (`/dev/acd-debug`: `usf_reg_edit set …`, `sensor_test …`) | sehr klein | klein | **Stufe 0 / Erprobung**, kein Dauerbetrieb (Textausgabe, ein Kanal) |
| D | Mainline-IIO-Treiber direkt an den Bausteinen | – | – | scheidet aus: I3C/I²C-Controller gehören dem AoC (Spike `docs/e/2026-10-18-e-spike.md`), `CONFIG_I3C` ist aus |

Weg nach oben (für A): drei Möglichkeiten, Entscheidung nach Stufe 2:

1. **UHID-Sensor-Hub**: der Dienst legt per `/dev/uhid` ein HID-Sensor-Gerät an (Beschleunigung, Licht, Näherung);
   der Kernel macht daraus echte IIO-Geräte, `iio-sensor-proxy` läuft unverändert, Ein-/Ausschalten kommt als
   HID-Feature-Report („Power State“/„Report Interval“) zurück und wird zu Start/Stop-Sampling. Im Kernel schon da:
   `CONFIG_UHID=m`, `HID_SENSOR_HUB=m`, `HID_SENSOR_ACCEL_3D=m`, `HID_SENSOR_ALS=m`, Gyro, Kompass; **es fehlen
   `HID_SENSOR_PROX` und `HID_SENSOR_PRESS`** (Paket-Config). Kein Fork nötig.
2. Der Dienst stellt selbst die D-Bus-Schnittstelle `net.hadess.SensorProxy` bereit (Phosh braucht nur sie). Wenig
   Code, aber ersetzt das Paket `iio-sensor-proxy` und dessen Logik (Ausrichtung, Näherungsschwelle).
3. Treiber im `iio-sensor-proxy`-Fork (Vorbild: dessen SSC-Treiber für Qualcomm). Sauber, aber ein weiterer Fork in
   `pmaports/temp/`, der bei jeder Alpine-Version nachgezogen werden muss.

Empfehlung: **A mit Variante 1**, Variante 2 als schnelle Zwischenlösung für die ersten sichtbaren Ergebnisse
(Bildschirmdrehung). Abweichung von Android nur oberhalb des HAL (Linux hat kein Sensor-Framework) – der Verkehr zum
AoC soll Androids HAL entsprechen.

### 3.2 Stufen

**Stufe 0 – Erprobung über die Firmware-Shell (kein neuer Code im Dauerbetrieb)**

1. Lesend am Gerät: `cat /sys/firmware/devicetree/base/chosen/plat/*` und `…/chosen/config/pcbcfg` → welche
   `.reg`-Datei Android wählen würde (erwartet `oriole_dvt.reg`).
2. `persist` sichern (nur lesen): Partition `persist` als Abbild ziehen, `sensors/registry/*` herausnehmen
   (Werkskalibrierung; ohne sie nur Vorgabewerte).
3. Registry von Hand setzen, **ohne `/dev/ftm5/0`, `/tbn` und mit `single_tap_enable=0`, `long_press_enable=0`**
   (bewusste, vorläufige Abweichung, siehe 5.2): `.reg` in `usf_reg_edit set <pfad> name=wert …`-Zeilen umsetzen und
   über `/dev/acd-debug` schicken, **bevor** die Marke gesetzt wird (Dienst `oriole-aoc-registry` für den Versuch
   anhalten; der AoC muss dafür frisch gestartet sein). Danach `usf_reg_edit set / loaded=1`.
   `usf_reg_edit load` braucht ein Dateisystem im AoC – vermutlich nicht nutzbar.
4. `sensor_test info` (Sensorliste mit Nummern), dann `sensor_test sample --sensor N --rate 5 --time 3`.
   Erwartung: Beschleunigungswerte ~9,81 m/s². Ob `sensor_test` im Serienabbild als Shell-Befehl registriert ist,
   ist **nicht belegt** (Hilfetexte und `sensor_test.cc` sind enthalten; `usf_reg_edit` aus demselben Satz
   funktioniert).
5. Strom vor/nach im deep mit `tools/odpm/odpm.py` (L6S, L7S, Summe) und MIF-Abschaltung (`sleep_mif=1`) prüfen.

Abbruchkriterien: AoC-Absturz/Neustart, Touch-Ausfall, MIF bleibt im Schlaf an.

**Stufe 1 – Registry-Lader wie Android (ersetzt die Marke)**

Dienst öffnet `/dev/acd-com.google.usf` und `…non_wake_up`, liest beide dauerhaft, holt den Registry-Server
(`GetServer`), schickt die gewählte `.reg` als `RegistryLoadScriptReq` (Text, wie das HAL), dann `append/`, dann die
`persist`-Skripte, zuletzt `RegistrySet / loaded=1`. Skripte als Paket `firmware-google-oriole-sensors` (privat, wie
die anderen Firmware-Pakete) nach `/usr/share/oriole/sensors/registry/`; `persist`-Anteil gerätespezifisch unter
`/var/lib/oriole/sensors/`. Die Schlafmeldung an USF macht weiter der Kernel (`aoc_channel_dev`, PM-`prepare`/
`complete`).

**Stufe 2 – Sensorliste und Samples (Kommandozeilenwerkzeug)**

`GetServer(Sensor-Manager)` → `SensorList` → `SensorInfo` → `StartSampling` → Art-9-Stapel dekodieren →
`StopSampling`. Erst als Werkzeug (`tools/usf/`), Abgleich gegen `sensor_test`.

**Stufe 3 – Anbindung nach oben**

Beschleunigung → Bildschirmdrehung; ALS → Helligkeitsautomatik; Näherung → Telefonie. Für den ALS zusätzlich die
Anzeige-Meldungen (`DisplayInfoService`) nachbauen – unser `gs101-drm` kennt die Sysfs-Knoten
`primary-panel/power_state`, `op_hz`, `te2_rate_hz` nicht; der Dienst muss die Werte anders beschaffen
(Backlight-Sysfs, DPMS-Zustand). Sensoren nur bei Bedarf starten (Anspruch durch `iio-sensor-proxy`/Phosh), im
Schlaf nur Nicht-Weck-Varianten.

**Stufe 4 – Rest wie Android**

TBN/Touch-Gesten (nur mit portiertem `aoc_tbn_service_dev` und Bus-Übergabe im Touch-Treiber), Kompass mit
Ladestrom-Kompensation, Barometer, CHRE-Gegenstelle (`acd-com.google.chre`), Speichern der Laufzeit-Kalibrierung
(`SavePersistRegistry`).

### 3.3 Benötigte Dateien aus dem Stock-Abbild

- schon ausgepackt (`quellen/aoc-fw-rea/vendor/x/`): `sensors/registry/*.reg`, `append/motion_state.reg`,
  `sensors/device_cal_info`, `sensors.usf.so`, `libusf.so`, `usf_stats`, `init.usf.rc`.
- für Option B bzw. zum Mitschneiden zusätzlich aus `stock/vendor-extrakt/vendor.img`: `libaoc.so`,
  `libsensorsuez.so` (vorhanden), `libsueznanoappclients.so`, `android.hardware.sensors@2.0-ScopedWakelock.so`,
  `sensors.dynamic_sensor_hal.so`, VINTF-Manifest des Sensor-HAL; aus dem System-Abbild `hwservicemanager` und die
  HIDL-Bibliotheken (die GNSS-Chroot `stock/gnss-root.tar` bringt `servicemanager`, `vndservicemanager`, `linker64`,
  `libbinder` schon mit).
- für CHRE: `/vendor/bin/chre` und `/vendor/etc/chre/` (noch nicht ausgepackt).
- **vom Gerät** (nicht im Abbild): `persist:/sensors/registry/*` (Werkskalibrierung).

## 4. Stromseite

### 4.1 Sensor-Versorgung (belegt)

- Androids AoC-Treiber hält die Regler aus `sensor_power_list` ab dem Probe dauerhaft an
  (`quellen/gm-aoc/aoc.c:2611–2634`: `devm_regulator_get_exclusive`, `reset_sensor_power(prvdata, true)`); nur beim
  AoC-Neustart schaltet er sie für 150 ms aus und wieder ein (`aoc.c:1476–1510`, Aufruf `aoc_v1.c:184`). Von Hand:
  sysfs `sensor_power_enable` (`aoc.c:995`). **Im Schlaf schaltet Android die Sensor-Schienen nicht ab** – die
  Sensoren müssen für Wecksensoren versorgt bleiben.
- Bei uns seit r220 gleich: `sensor_1v8-supply = <&ldo7s_reg>`, `sensor_3v3-supply = <&ldo6s_reg>`,
  `sensor_power_list` (`linux-k4/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi:1388–1390`).
- Messung deep (ohne Registry): L6S_PROX 2,8 mW, L7S_SENSORS 1,2 mW
  (`docs/suspend/2026-11-24-odpm-deep-zerlegung.md`).

### 4.2 Was der AoC ohne Registry und ohne Client aktiv hält

- **belegt:** Ohne Registry existiert kein physischer Sensor im USF (Abschnitt 1.4) – die Firmware betreibt also
  keinen Sensor. Die Bausteine stehen im Einschaltzustand ihrer Hersteller; die 4 mW oben sind deren Ruhe- bzw.
  Vorgabeverbrauch (vermutet: vor allem TMD3719/VD6282 an 3,3 V).
- **belegt:** Die DRAM-Stimmen von USF (App 1) und CHRE (App 3) fallen mit der Marke bzw. nach dem ersten
  CHRE-Ereignis; USF hält MIF sonst nur nach Lastregel (Sensorrate > 100 Hz, `efw_power.cc`, Logbuch 2026-11-21) –
  hohe Raten im Schlaf würden MIF wieder anhalten.
- **belegt:** Die 15 virtuellen Sensoren (VSC) werden veröffentlicht, ihre Abos auf physische Sensoren scheitern.

### 4.3 Was mit echter Registry dauernd läuft (vermutet, aus Registry und Zeichenketten)

- `quick_pick_up_enable=1`, `/dev/lsm6dsr/0/motion_detect`, „Motion State“ (`MoSt:`), `[QuickPickup]`-Automat
  (`strings.txt:17339–17391`): die IMU läuft im Bewegungs­erkennungs-Modus weiter (typisch einige zehn µA).
- `single_tap_enable`/`long_press_enable` + `/dev/ftm5/0`: Touch im „low-power-scanning-mode“
  (`strings.txt:6706`) unter AoC-Kontrolle – unter Android nur nach Bus-Übergabe im Schlaf.
- Näherung mit „Low-power“- und „High-power“-Parametersatz (`pulse_len_us=32` gegen `hp_pulse_len_us=128`); wann
  welcher gilt, steuert Android über Abos und `ProxMonitorService`.
- CHRE-Nanoapps können eigene Abos halten („Missing required sensor(s)“ zeigt, dass mindestens eine Nanoapp
  Pflichtsensoren erwartet); welche, ist offen (2.5).
- Wecksensoren schicken über den Kanal ohne `non_wake_up`; jede solche Nachricht weckt den AP und hält 200 ms eine
  Wecksperre (`aoc_channel_dev.c:252`). Ein Dienst, der Wecksensoren abonniert lässt, verhindert Tiefschlaf-Phasen.

### 4.4 Was Android im Schlaf tut (belegt)

- Kernel: `AOCC_CMD_SUSPEND_PREPARE` vor, `AOCC_CMD_WAKEUP_COMPELTE` nach dem Schlaf an `com.google.usf`
  (`aoc_channel_dev.c:868–897`) – bei uns seit r221.
- Voll gelaufene Nicht-Weck-Kanäle werden gesperrt statt den AP zu wecken (`AOCC_CMD_BLOCK_CHANNEL`).
- Das HAL meldet dem AoC den Anzeigezustand (`DisplayInfoService::DisplayStateMonitor`); Android-Framework stoppt
  beim Display-Aus alle Nicht-Weck-Abos. Übrig bleiben Wecksensoren (Näherung beim Telefonat, Gesten, Bewegung).

## 5. Offene Punkte und Risiken

### 5.1 Vor jedem Geräteversuch klären

- CDT/`pcbcfg` des Geräts (lesend) → richtige `.reg`.
- `persist`-Sicherung.
- Ob `sensor_test` in der Shell vorhanden ist (ein Aufruf `sensor_test --help` über `/dev/acd-debug`).

### 5.2 Touch/TBN (wichtigster Vorbehalt)

Die Registry enthält den AoC-Touch-Treiber und `tbn_mode=1`. Android hat dazu im Kernel `aoc_tbn_service_dev.c` und
einen Touch-Treiber, der den SPI-Bus vor dem Schlaf an den AoC übergibt. Bei uns fehlt beides, und es gibt die
ungeklärte Touch-SPI-Störung vom 23.11. Vorgehen nach Projektregel („wie Android, per REA, keine Versuchsreihen“):

1. REA der Firmware-Seite (`usf_tbn_server.cc`, FTM5-Treiber): greift der AoC ohne TBN-Freigabe überhaupt auf `spi0`
   zu? Was passiert bei `tbn_mode=0` bzw. fehlendem `/tbn`-Knoten („Invalid TBN mode %d!“, „Failed to add the TBN
   registry node“)?
2. Bis dahin Registry **ohne** `/dev/ftm5/0`, `/tbn` und ohne Tipp-/Langdruck-VSC laden – dokumentierte Abweichung.
3. Ziel (Stufe 4): TBN wie Android portieren, dann vollständige Registry.

### 5.3 Sonstiges

- Die Knoten `acd-*` sind bei uns 0600/root – der Dienst läuft als root oder bekommt eine eigene Gruppe per udev.
- Der Dienst muss jeden geöffneten Kanal lesen (sonst sperrt der Treiber ihn) und beim AoC-Neustart neu verbinden
  (`-ESHUTDOWN` beim Lesen, Android: `Reconnect`).
- Zeitpunkt des Ladens: Android lädt beim HAL-Start; die 20-s-Falle („Missing required sensor(s)“) galt für die
  **leere** Registry. Mit echter Registry früh laden und prüfen, ob die Wartezeit entfallen kann.
- ALS-Werte bei eingeschaltetem Display sind ohne Anzeige-Meldungen nicht wie Android (Kompensation des
  Display-Lichts, `LeakageCalculator` im HAL) – das ist HAL-Logik, nicht Firmware, und müsste nachgebaut werden.
- `usf_stats get` antwortet in diesem Abbild immer „Not enough SRAM“ (Logbuch 2026-11-21) – als Diagnoseweg
  unbrauchbar.

## 6. Erste konkrete Schritte (Reihenfolge)

1. (Rechner) REA-Lücken TBN/FTM5 und `Sensor::StartSampling` schließen (Tabelle 2.5, Zeilen 1 und 6).
2. (Rechner) FlatBuffers-Schema `usf.fbs` aus den `…Builder`-/`Verify`-Funktionen nachbauen; Werkzeug
   `tools/usf/` (Python, liest/schreibt die Kanäle) gegen Mitschnitte prüfen.
3. (Gerät, lesend, mit Nutzer) CDT, `pcbcfg`, `persist` sichern; `sensor_test --help` über `/dev/acd-debug`.
4. (Gerät) Stufe 0 mit gekürzter Registry; Strom und MIF-Abschaltung messen; Eintrag in `logbuch.md`.
5. Stufe 1 als Ersatz für `oriole-aoc-registry` (Gerätepaket), danach Stufen 2–3.
