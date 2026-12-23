# Fingerabdruck: Androids Kette läuft (2026-12-17)

**Stand: Sensor, Trusty-Programm und Androids Dienst laufen als Paket `finger-google-oriole` r5 mit Kernel r320 (geflasht). Die
Werkskalibrierung ist in Trusty gespeichert (17:48, mit Zustimmung des Nutzers). Anlernen über die Einstellungen und Entsperren gehen, vom Nutzer bestätigt (18:32).** Grundlage: [Machbarkeit](2026-12-17-fingerabdruck-machbarkeit.md). Werkzeuge: `tools/fingerabdruck/`.

| Schritt | Ergebnis |
|---|---|
| F.0 Sicherung | ✅ RPMB (16 MB), `mfg_data` und `persist` liegen in `stock/fingerabdruck/` und `stock/persist/` (nicht im Repo) |
| F.1 Kernel | ✅ `goodix_fp` (Patch 0215, r319): Reset gpp4-3, Interrupt gpa9-2, L27M, Takte; geflasht mit r320 |
| F.2 Trusty | ✅ nimmt `g6.app` an („passed policy“), auch bei entsperrtem Bootloader |
| F.3 Sensor | ✅ erkannt: Goodix G6 („delmar_t“), Mitte 540/1769, Radius 113, höchstens 5 Finger |
| F.4 Licht | ✅ LHBM im Panel-Treiber (Patch 0216, r320), sysfs `lhbm` |
| F.5 Anlernen | ✅ über die Einstellungen, 20 Schritte, bestätigt 2026-12-17 |
| F.6 Alltag | ✅ Sperrbildschirm entsperrt rund 0,2 s nach dem Auflegen. Sensor in Ruhe 0,5 mW (L27M). Offen: Trefferquote, Nacht, Gesamtstrom im Schlaf |

## Aufbau

```
Sperrbildschirm, PAM ── D-Bus (fprintd) ── oriole-finger ── fp-bruecke ── Binder ── Goodix-Dienst ── Trusty (g6.app) ── SPI ── Sensor
                                              │  │              └─ IDisplay: heller Fleck → sysfs lhbm
                                              │  └─ Touchscreen: Finger über dem Sensor?
                                              └─ freigabe.py: Gatekeeper und Keymaster in Trusty
speicher.py ── Trustys Speicher: persist/ss (Dateien) und RPMB (UFS)
```

- **`speicher.py`** ersetzt Androids `storageproxyd`. Vorgabe ist der Trockenlauf: RPMB-Schreiben wird abgelehnt, Dateien ändern sich nur im
  RAM. Den RPMB-Schlüssel setzt es nie. `/dev/bsg/0:0:0:49476` reicht, `CHR_DEV_SG` ist nicht nötig. Befehl `0x1e` (Googles Erweiterung)
  ist Trustys Bereit-Meldung und muss mit „in Ordnung“ beantwortet werden. Sonst bleiben Trustys Ports bis zum Neustart belegt.
- **`freigabe.py`**: Der Gatekeeper signiert nur, wenn der Keymaster seit dem Start eingerichtet ist (`CONFIGURE`, danach der gemeinsame
  Schlüssel; bei Android macht das `keystore2`). Als Geheimnis dient ein Zufallswert nur für root. Wer Finger anlernen darf, entscheidet polkit.
- **Dienstverwalter:** Er braucht `libbinder.so` aus `system` (die Fassung aus `vendor` spricht mit `/dev/vndbinder`) und VINTF-Einträge
  für jeden Dienst. `IPower` gibt es als leeren Platzhalter, sonst wartet der Goodix-Dienst 5 s.

## Finger hinzufügen

**Einstellungen → Benutzer → eigener Name → „Fingerabdruck-Authentifizierung einrichten …“ → Hinzufügen.** Die Seite ist Plasmas `kcm_users` und
arbeitet unverändert mit dem Dienst; vor dem Anlernen fragt polkit nach der PIN. `oriole-finger-punkt` (Nutzerdienst, r1) zeigt währenddessen ein
Symbol genau über dem Sensor und fängt die Berührung ab. Ohne es träfe der Finger den Bereich unter dem Dialog.

Plasma wartet höchstens 25 s auf die Antwort von `EnrollStart`. Die PIN-Frage dauert oft länger: Beim ersten Mal (18:13) meldete die Seite deshalb
einen Fehler, obwohl Trusty den Finger fertig anlernte. Ab r2 antwortet der Dienst sofort und fragt danach.

## Sperrbildschirm

Plasma Mobile prüft Fingerabdrücke von sich aus über `/etc/pam.d/kde-fingerprint`. Das Paket ersetzt zwei Dateien anderer Pakete, **bei neuen
Fassungen von `plasma-mobile` und `kscreenlocker` vergleichen:**

- `kde-fingerprint`: `timeout=-1 max-tries=-1`. Mit der Vorgabe endet die Prüfung 30 s nach dem Sperren und beginnt nicht wieder.
- `BottomIconIndicator.qml`: Symbol über dem Sensor statt am unteren Rand.

Nach fünf Fehlversuchen sperrt der Androiddienst. Nach Eingabe der PIN hebt `oriole-finger` die Sperre auf (`LockedHint` von logind).

## Vibration wie Android (r5)

Aus SystemUI und Einstellungen der Stock-Firmware gelesen (jadx), Stärken wie Pixels Vibrations-HAL. `tools/fingerabdruck/haptik.py`.

| Anlass | Android | Motor |
|---|---|---|
| Finger erkannt | `MSDLToken.UNLOCK`: Tick, 52 ms Pause, Klick | Folge `9.100,52,2.95` |
| Finger nicht erkannt | `MSDLToken.FAILURE`: drei Klicks mit 114 ms Pause | Folge `2.95,114,2.95,114,2.95` |
| Schritt beim Anlernen | `EFFECT_CLICK` | Wellenform 2, `cp_dig_scale` 50 |
| nur aufgelegt | nichts (nur mit TalkBack) | – |

## Befunde

- **Takte:** Der Sensor hängt an USI0 von PERIC1 (0x10D10000). Der Bus gehört Trusty und arbeitet mit dem gesicherten DMA (SPDMA). Linux
  hielt beide für unbenutzt und schaltete ihre Takte ab, Android lässt sie an. Der Treiber hält sie, solange der Dienst läuft.
  **Ohne geöffnetes `/dev/goodix_fp` nie das Trusty-Programm den Sensor ansprechen lassen.**
- **Trustys Speicher auf `persist` ist leer:** Das Dateisystem ist gültig, enthält aber keine Datei, auch keine Kalibrierung. Vermutlich
  wurde es beim Entsperren oder Flashen im Oktober geleert (nicht belegt). Ein Überschreiben kann dort also nichts Bestehendes zerstören.
- **Die Werkskalibrierung liegt noch in `mfg_data`** (gut 1 MB, signiert), aber mit der Markierung „schon übertragen“ (Byte 8 und 9).
  Androids Dienst überträgt sie nur ohne diese Markierung. Mit einer Kopie ohne Markierung meldet Trusty „Calibration signature matches“
  und will sie speichern. Das Original bleibt unverändert.
- Der Gatekeeper führt seine Merker im RPMB (Block 90), der Fingerabdruck seine Dateien in `persist/0` (Superblock in RPMB-Block 8).
- Den hellen Fleck schaltet der Goodix-Dienst erst auf `onUiReady`, also muss der Aufrufer das direkt nach `onPointerDown` melden.
- **Erster Anlernversuch (18:03) gescheitert:** Das Geheimnis stammte aus dem Trockenlauf, der Gatekeeper hatte seinen Vermerk nur im RAM. Nach einem
  Neustart meldet er „unbekannt“. Der Dienst richtet es jetzt neu ein, solange kein Finger angelernt ist.
- **Berührung nur mit `onPointerDownWithContext`/`onPointerUpWithContext` melden (r4):** Nur sie setzen den Merker „Finger liegt auf“, den der
  Dienst beim Prüfen abfragt. Mit `onPointerDown` endete jede Prüfung nach 3–8 ms als „zu schnell abgehoben“ (`aufnahme 6`), Anlernen ging damit.
- RPMB-Zähler nach allen Trockenläufen unverändert 486910. Echtes Schreiben der Kalibrierung: 56 Vorgänge ohne Fehler, Zähler 486966.

## Echter Schreibzugriff

Seit 2026-12-17 17:47. Trusty schützt `persist/ss/0` mit einem Zähler im RPMB, der sich nicht zurückdrehen lässt. Nach dem ersten echten Schreiben passt die
Sicherung von `persist/ss` nicht mehr zum RPMB. Deshalb immer mit dem **Original** auf `persist` arbeiten, nie mit einer Kopie. Dann bleibt der
Zustand so stimmig, als hätte Android geschrieben.

Die Sicherungen von `persist` in `stock/` sind seitdem nur noch für die übrigen Dateien brauchbar, **`ss/0` nie daraus zurückspielen**.

## Auf dem Handy

| Was | Wo |
|---|---|
| Programme und Android-Umgebung | `/usr/lib/oriole/finger/` (gebaut mit `scripts/export-finger.sh`) |
| Trustys Datei `0`, Kopie von `mfg_data`, Fingerliste, Geheimnis | `/var/lib/oriole-finger/` (nur root) |
| Dienste | `oriole-finger-speicher` → `oriole-finger-trusty` → `fprintd` |
| Abschalten | `systemctl disable --now fprintd oriole-finger-trusty oriole-finger-speicher` |
