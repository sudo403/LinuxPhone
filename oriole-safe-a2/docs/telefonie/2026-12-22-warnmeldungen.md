# Warnmeldungen (Cell Broadcast, DE-Alert)

Stand 2026-12-22, zu Issue #13. Am Handy geprüft: Das Modem nimmt die Kanäle an, und die Anzeige geht mit erfundener Meldung, der Ton ist
aber noch nicht beurteilt. **Empfangen wurde noch keine einzige echte Meldung.** Eingebaut seit 2026-12-22 15:53 mit `oriole-modem` 1.2.0.

## Stand am Handy (2026-12-22, Kernel r334)

Gilt für den neuen Zweig **`cell-broadcast`** von `oriole-modem`: nur die Warnmeldungen, auf 1.1.0, **ohne den Notruf-Umbau**. Damit entfällt die
Sperre für Notrufe aus W1 unten, Notrufe verhalten sich wie bisher. `cb-mms` (Abschnitt 5) ist dadurch überholt, bis auf den letzten Commit (MMS).

| Prüfung | Ergebnis |
|---|---|
| W1 Kanäle | **bestanden.** Vorher war im Modem kein Kanal gesetzt. Zurückgelesen genau die gesetzte Liste. Netz, Daten und IMS nach 4 s wieder da |
| W2 Funk aus und an | **bestanden.** Kanäle nach 1 s von selbst wieder gesetzt. `nmcli radio` über SSH nur als root, sonst ohne Wirkung und ohne Fehlermeldung |
| W3 Anzeige | **bestanden bis auf den hörbaren Ton** (stummes Abspielprogramm): Meldung mit OK auf dem Sperrbildschirm, Bildschirm geht an, stumm wird für 4370 aufgehoben und danach samt Lautstärke wiederhergestellt, 4372 vibriert nur, Lautstärketaste beendet den Alarm |
| W4 Schlaf | **bestanden**, eine Stunde statt einer Nacht (Wunsch des Nutzers, 2026-12-22 18:09–19:09, Kabel ab nachgestellt): Schlaf und gesamt je 26 mA, 4 Weckvorgänge. Vorher am selben Ort 24,5 und 28 mA, 6 Weckvorgänge; der Unterschied liegt in der Messgenauigkeit (±2 mA). Seit dem Vergleich auch neuer Kernel (r336) und Systemupdate |
| W5 Tests auf dem Handy | **bestanden** |
| Gebiet und Zelle aus 0x0701 | plausibel und stabil |
| W6 echter Empfang | offen bis zum Warntag |

- `cellbroadcastd` läuft auf dem Handy schon als Nutzerdienst (von Phosh) und ergänzt 919 und 4370–4392. Das schadet nicht: `oriole-cell-alert` zeigt nur,
  was nach Androids Tabelle eingeschaltet ist.
- **Behoben:** Das Einschalten des Bildschirms über KWin benutzte eine ungültige Wayland-Nummer.
- **Behoben:** Ein Programm der Sitzung konnte mit vielen Zusatzkanälen verhindern, dass der Dienst die Warnkanäle setzt und IMS startet. Jetzt höchstens
  40 Zusatzbereiche; im Zweifel fallen sie weg, nie die Warnkanäle.
- **Ton abgespielt** (12:23–12:24, mit Zustimmung): 4396 bei 60 %, 4370 10 s bei 100 %, danach wieder stumm und 95 %. Der Nutzer hat den Hörtest gestrichen, der Klang ist nicht beurteilt.
- **Eingebaut (15:53):** Paket 1.2.0, Kanäle 919, 4370–4392 und 4396–4397 gesetzt, Netz nach 4 s wieder da, IMS angemeldet, 3× deep in Ordnung. Der Versuchsstand in `/opt/cb` ist gelöscht.
- **Ausschalten:** `systemctl --user mask --now oriole-cell-alert` (keine Anzeige), einzelne Stufen über `cell_broadcast` in `/var/lib/modem/service.json`.

## Ergebnis

- **Heute** (`oriole-modem` 1.1.0) kommt keine Warnung an: Der Dienst schaltet keine Kanäle frei, und Plasma Mobile hat keine Anzeige.
- **Das Modem kann es**, und das Format ist vollständig belegt: drei SIT-Befehle für die Kanäle, eine Meldung für den Inhalt.
- **Zweig `cb-mms`** (auf `emergency`): Der Dienst setzt Androids deutsche Kanäle, dekodiert, erkennt Wiederholungen und bietet die
  Meldungen über ModemManagers Schnittstelle an. Ein neues Programm `oriole-cell-alert` zeigt sie unter Plasma mit Signalton,
  Vibration und eingeschaltetem Bildschirm, nach Androids Regeln je Stufe.
- **Vor dem Einbau** W1 bis W4 am Handy. Einen echten Empfang gibt es sicher erst am Warntag (W6).

Kennzeichnung: **B** = belegt (Quelle, Dekompilat), **V** = vermutet, **O** = offen.

## 1. Was das Modem versteht (SIT)

Quelle: `libsitril` und `vendor.radio.protocol.sit.stream.so` (Funktionen bei 0x1812d0, 0x181350, 0x181630, 0x168c20). Versätze in der
ganzen Nachricht, Kopf 12 Byte bei Anfragen, 8 bei Meldungen.

| Nummer | Bedeutung | Inhalt |
|---|---|---|
| 0x0105 | Kanäle lesen | Antwort: u8 Anzahl bei 12, dann Einträge wie unten (B) |
| 0x0106 | Kanäle setzen | u8 Anzahl bei 12 (höchstens 50), dann je 7 Byte: u16 von, u16 bis, u8 Kodierung von, u8 bis, u8 gewählt (B) |
| 0x0107 | Empfang schalten | u32 bei 12: **0 = an, 1 = aus** (B) |
| 0x0110 | Meldung | s16 Länge bei 8, ab 10 die Nachricht (B) |

Androids Framework (`IccSmsInterfaceManager.java`) schickt immer die ganze Liste mit Kodierung 0–255 und schaltet danach ein; nach dem
Flugmodus alles noch einmal (B). Unser Dienst macht es genauso und liest zur Kontrolle mit 0x0105 zurück.

## 2. Kanäle in Deutschland

Androids ausgelieferte Konfiguration (CellBroadcastReceiver, Werte für MCC 262) und die Richtlinie der Bundesnetzagentur
([TR DE-Alert 1.1](https://www.bundesnetzagentur.de/tr-de-alert), 23.11.2022, Tabellen 3 und 5) nennen dieselben Kanäle und Titel (B).

| Kanal (deutsch / weitere Sprache) | Titel | Ab Werk | Ton bei stumm oder „Nicht stören“ | Dauer bei Android |
|---|---|---|---|---|
| 4370 / 4383 | Notfallalarm | an, **nicht abschaltbar** | **ja** | bis OK, höchstens 5 min |
| 4372 / 4385 | Extreme Gefahr | an | nein | Signalton einmal (10,5 s) |
| 4378 / 4391 | Erhebliche Gefahr | an | nein | einmal |
| 4396 / 4397 | Gefahreninformation (auch Entwarnung) | an | nein | gewöhnlicher Benachrichtigungston |
| 4398 / 4399 | Testwarnung | aus | nein | einmal |
| 4381 / 4394, 4382 / 4395, 4380 / 4393 | Übungsalarm, EU-Reserved, Cell Broadcast Test | aus | nein | einmal |

- **919 gehört nicht dazu.** Der Kanal steht für Deutschland nur in `mobile-broadband-provider-info`, weder bei Android noch in der
  Richtlinie (B).
- **Die zweite Spalte** ist die Fassung in einer anderen Sprache, zurzeit Englisch. Android zeigt sie nur, wenn ihre Sprache unbekannt
  ist oder zur Sprache des Telefons passt (B).
- **ETWS** (Erdbeben, Tsunami; 4352–4356) ist in Deutschland leer, in Androids Standardtabelle an (B).
- **Im Ausland** nimmt Android zu den deutschen Kanälen die des Landes hinzu (B). Android hat 67 Ländertabellen; wir haben die
  deutsche und die Standardtabelle, ergänzt um 4396–4399.

Abweichung innerhalb der Quellen: Die Richtlinie verlangt für Stufe 1 bis 4 einen „Swelling siren“-Ton und 10 s. Android spielt für Stufe 1
bis 3 seinen Standardton und für Stufe 4 den Benachrichtigungston. Wir folgen Android.

## 3. Aufbau der Meldung (B)

Quellen: Androids CellBroadcastService (`SmsCbHeader`, `GsmSmsCbMessage`, `CellBroadcastHandler`), 3GPP TS 23.041 und 23.038.

- **Bis 88 Byte: 2G-Format**, eine Seite je Meldung: Seriennummer, Kanal, Kodierung, Seite x von y, Text. Mehrere Seiten sammelt der
  Dienst; Seiten einer verlassenen Zelle verwirft er.
- **Darüber: 3G/4G-Format**, alle Seiten (je 82 Byte, höchstens 15) in einer Meldung, danach wahlweise ein Warngebiet.
- **Kodierung:** GSM-Alphabet mit 7 Bit oder UCS-2; die Sprache steht in der Kodierung oder in den ersten Zeichen.
- **ETWS-Erstmeldung:** bis 56 Byte, ohne Text, nur die Art der Gefahr. Den Text liefert das Telefon.
- **Wiederholung:** gleiche Seriennummer, gleicher Kanal, gleicher Ort innerhalb von 24 Stunden. Was „Ort“ heißt (Zelle, Gebiet, Netz),
  sagen die obersten zwei Bit der Seriennummer. Eine Aktualisierung hat eine neue Seriennummer und klingelt wieder.
- **Warngebiet** (Vielecke und Kreise): Android wartet auf den Standort und zeigt die Meldung nur im Gebiet, ohne Standort immer. Für
  Deutschland erwähnt die Richtlinie keine Gebiete.

## 4. Was es schon gab

| Programm | Befund |
|---|---|
| Plasma Mobile 6.8, Spacebar | **nichts** im Quelltext; [KDE-Fehler 498935](https://bugs.kde.org/show_bug.cgi?id=498935) ist offen (B) |
| Phosh | eigene Anzeige über `cellbroadcastd` (B) |
| `cellbroadcastd` 0.0.3 (`cbd`) | speichert Meldungen, Benachrichtigung ab Werk aus; kein Ton, keine Vibration, keine Rücksicht auf „Nicht stören“, keine Sprachwahl (B) |
| ModemManager 1.25.95 (auf dem Handy) | `Modem.CellBroadcast` und `Cbm` sind definiert, `Cbm` hat dort zusätzlich `Language` (B) |

Zwei Fallen bei `cellbroadcastd`:

1. **4372 fehlt in seiner Kanalliste.** `mobile-broadband-provider-info` führt für Deutschland 4371 statt 4372. Stellte er allein die Kanäle
   ein, käme „Extreme Gefahr“ nie an. Deshalb kann ein Programm bei uns Kanäle nur hinzufügen, nicht wegnehmen.
2. **Er stuft ModemManager 1.24 als nicht unterstützt ein** (`cbd-mm-manager.c`), weil 1.24 keine Kanäle setzen kann. Unser Dienst meldete
   sich als 1.24.0, jetzt als 1.25.95.

Darum gibt es ein eigenes kleines Programm für die Anzeige. `cellbroadcastd` lässt sich daneben als Verlauf betreiben.

## 5. Umsetzung (Zweig `cb-mms`)

| Teil | Aufgabe |
|---|---|
| `src/cbm.py` | Kanaltabellen, Nachrichten bauen, Dekoder, Seiten, Wiederholungen, Ton- und Vibrationsregeln je Stufe |
| `src/oriole-modem` | setzt Kanäle nach „Funk an“ und bei Landeswechsel, veröffentlicht Meldungen für 24 Stunden, `/var/lib/modem/cbm.json` |
| `src/oriole-cell-alert`, Nutzerdienst nur für Plasma | Benachrichtigung, Ton, Vibration, Bildschirm an, Schlafsperre |

- **Bleibt stehen, bis man sie schließt:** Benachrichtigung mit höchster Dringlichkeit. Plasma zeigt solche ab Werk auch bei „Nicht stören“
  (`CriticalInDndMode`, B).
- **Signalton:** 853 und 960 Hz zugleich, 2 s, 1 s, 1 s, zweimal. Gemessen an Androids Standardton und selbst erzeugt, keine Google-Datei.
  Er läuft auf jedem echten Ausgang, weil der eingestellte ein Kopfhörer im Nebenzimmer sein kann.
- **Höchste Stufe:** Stummschaltung auf, 100 %, danach alles wie vorher. Im Gespräch nur 12,5 % (Android).
- **Beenden:** OK, Schließen oder eine Lautstärketaste.
- **Vor der Anmeldung empfangen:** Die Meldung kommt nach der Anmeldung, mit Empfangszeit.
- **Protokoll:** nur Kanal, Seriennummer, Stufe, Sprache und Länge, nie Text oder Standort.

Einstellungen: `"cell_broadcast": {"severe": false}` in `service.json` schaltet Stufen ab (die höchste nicht), `{"test": true}` den
Testkanal ein. `ORIOLE_ALERT_LOUD=extreme,severe` lässt weitere Stufen auch bei stumm klingen.

Beim Paketieren kommt die Abhängigkeit `pulseaudio-utils` (`pactl`, `pacat`) dazu; die neuen Dateien legt `make install` ab.

### Abweichungen von Android

| Android | Wir | Warum |
|---|---|---|
| eigene Weckerlautstärke | nicht stumm: mindestens 60 % des Ausgangs | Plasma hat keine eigene Lautstärke für Alarme |
| Klingelmodus lautlos / Vibration | „Nicht stören“ = lautlos, stumm = Vibration | Plasma kennt die Modi nicht |
| Vollbild | Benachrichtigung | kein Vollbild in Plasma dafür |
| Warngebiet wird geprüft | Meldung kommt immer | lieber eine Warnung zu viel |
| liest den Text vor | nein | nicht gebaut |
| Einschalttaste beendet den Ton | nein, nur Lautstärke | die Sitzung sieht die Taste nicht |
| Empfang ohne SIM | nein | der Dienst hält das Funkteil ohne SIM aus |
| 67 Ländertabellen | 2 | nur Deutschland gebraucht |

## 6. Prüfungen am Rechner

`make check` ist grün. Neu:

- **`src/cbm.py test`:** Bytes der Befehle, Kanallisten gegen die Tabelle oben, beide Formate, alle Kodierungen, beschädigte Nachrichten.
- **`tests/test_cell_broadcast.py`:** der ganze Dienst am nachgebildeten Modem: Reihenfolge der Befehle, Wiederholung, Löschen, Flugmodus,
  Ablehnung durch das Modem, Ausland, Absturz des Modems, Ablauf nach 24 Stunden.
- **`tests/test_oriole_cell_alert.py`:** Regeln für Ton, Stummschaltung, „Nicht stören“, Sprache, Gespräch, Lautstärketaste, Neustart.
- Zusätzlich von Hand: derselbe Diensttest mit den Schnittstellen-Dateien und den **D-Bus-Rechten des Handy-Pakets** (1.25.95): Ein
  gewöhnlicher Nutzer darf lesen, löschen und Kanäle setzen. Neun absichtlich eingebaute Fehler wurden alle gefunden.

## 7. Prüfplan am Handy

**W1 – Aufspielen.** Läuft aus `/opt/cb`, das installierte Paket bleibt unberührt. Der Zweig enthält auch den Notruf-Stand, darum mit
geschlossener Sperre. **Solange sie zu ist, gehen echte Notrufe nicht.**

```sh
# x1
cd ~/Projekte/oriole/oriole-modem-cb-mms && ssh user@172.16.42.1 mkdir -p kt/cb && scp -r src tests user@172.16.42.1:kt/cb/
# Handy, als root
mkdir -p /opt/cb && cp -r /home/user/kt/cb/. /opt/cb/ && ln -sfn /usr/lib/oriole-modem/android /opt/cb/src/android
mkdir -p /run/systemd/system/oriole-modem.service.d
printf '[Service]\nExecStart=\nExecStart=/opt/cb/src/oriole-modem\nEnvironment=MODEM_EMERGENCY=dry\n' > /run/systemd/system/oriole-modem.service.d/cb.conf
touch /run/oriole-modem/emergency-dry-run
systemctl daemon-reload; systemctl restart oriole-modem; sleep 40
journalctl -u oriole-modem -b -o cat | grep 'LOCKED\|Warning messages\|WARNING'
```

Erwartet: `EMERGENCY CALLS ARE LOCKED (dry run)` und
`Warning messages: channels 4370, 4372, 4378, 4383, 4385, 4391, 4396-4397`. **Steht dahinter `THE MODEM SAYS …`, hat das Modem etwas anderes
gespeichert; bei `ARE NOT RECEIVED` hat es abgelehnt.** Beides notieren und hier abbrechen. Danach Netz, mobile Daten und eine SMS wie vorher.

**W2 – Flugmodus und Schnittstelle.** Als angemeldeter Nutzer:

```sh
mmcli -m any --cell-broadcast-status
nmcli radio wwan off; sleep 5; nmcli radio wwan on; sleep 40
journalctl -u oriole-modem -b -o cat | grep -c 'Warning messages: channels'
```

Erwartet: die Kanäle von oben; die Zahl ist danach um 1 höher.

**W3 – Anzeige mit erfundener Meldung. Laut! Vorher Bescheid sagen.** Im Terminal der Sitzung am Handy, nicht über SSH (dort fehlt die
richtige PulseAudio-Sitzung). Nichts geht ins Netz, der Text beginnt mit „TEST“.

```sh
sudo apk add pulseaudio-utils        # falls pactl fehlt
cd /opt/cb/src
python3 oriole-cell-alert demo 4396  # leise anfangen: Benachrichtigungston
python3 oriole-cell-alert demo 4372
python3 oriole-cell-alert demo 4370  # volle Lautstärke, bis OK
```

| Lage | 4372 | 4370 |
|---|---|---|
| normal | Ton einmal, Vibration | Ton wiederholt sich, OK beendet |
| stumm | nur Vibration | voller Ton, danach wieder stumm |
| „Nicht stören“ | nur Anzeige | voller Ton |
| Bildschirm aus und gesperrt (`sleep 20;` davor) | Bildschirm geht an, Meldung auf dem Sperrbildschirm | ebenso |
| Lautstärketaste während des Tons | Ton aus, Meldung bleibt | ebenso |
| Bluetooth-Kopfhörer verbunden | Ton an beiden | ebenso |

Nach jedem Lauf: Lautstärke und Stummschaltung wie vorher? Geht der Bildschirm nur mit der Zeile `Screen switched on over KWin` an, reicht
`SimulateUserActivity` nicht; auch das ist in Ordnung.

**W4 – Schlaf.** Eine Nacht mit dem neuen Dienst; Weckzahl und Akku wie vorher? Cell Broadcast wird im Leerlauf mitgehört, Android filtert es
im Schlaf nicht aus (B). Wie viel das hier kostet: O.

**W5 – Tests des Dienstes auf dem Handy** (eigener Bus, kein Modem, wählt und funkt nichts):

```sh
cd /opt/cb && python3 src/cbm.py test && dbus-run-session -- python3 tests/test_cell_broadcast.py
```

**W6 – Echter Empfang.** Eine Meldung selbst auszusenden ist nicht erlaubt. Möglich ist nur das Mitwarten:

- **Bundesweiter Warntag am 9. September 2027, 11 Uhr**, Entwarnung gegen 11:45 Uhr
  ([Bundesregierung](https://www.bundesregierung.de/breg-de/aktuelles/bundesweiter-warntag-2383690)). Die Entwarnung kommt als
  Gefahreninformation ([Berliner Zeitung](https://www.berliner-zeitung.de/article/bundesweiter-warntag-2026-10335534)), also vermutlich auf 4396 (V).
- Einige Länder testen im März, 2026 etwa Bayern, Hessen, Nordrhein-Westfalen und Rheinland-Pfalz am 12. März
  ([ZDF](https://www.zdfheute.de/panorama/warntag-alarm-sirenen-katastrophe-app-2026-100.html)). Für 2027 fand sich noch kein Termin.
- Vorher `"cell_broadcast": {"test": true}` setzen und ein zweites Telefon danebenlegen.

Danach `journalctl -u oriole-modem -b -o cat | grep -i warning` sichern. Gibt es `not readable, kept in …`, liegt die Rohmeldung in
`/var/lib/modem/sms/`.

**Rückweg:** Neustart, dann läuft wieder das installierte Paket. Aufräumen: `rm -r /opt/cb /home/user/kt/cb`.

## 8. Offen und unsicher

- **Echter Empfang**, auch aus dem Tiefschlaf: O bis W6.
- **Gebiet und Zelle** für die Wiederholungen stammen aus 0x0701 (TAC bei 0x19, Zelle bei 0x21; `libsitril`, B), am Handy nur auf Plausibilität geprüft. Sind sie
  falsch, kann eine an Zelle oder Gebiet gebundene Meldung nach einem Ortswechsel zu oft kommen oder als Wiederholung wegfallen. Für
  Meldungen, die für das ganze Netz gelten, spielt das keine Rolle.
- **Sperrbildschirm:** Plasma zeigt Benachrichtigungen dort über denselben Speicher (B); sie erscheint dort mit OK-Knopf (2026-12-22).
- **Vor der Anmeldung** gibt es weder Ton noch Anzeige. Android warnt auch dann.
- **Neustart des Dienstes während einer laufenden Warnung:** In den ersten Sekunden ist das Netz unbekannt, die Wiederholung kann einmal neu
  klingeln.

## 9. Entscheidungen des Nutzers

1. **Sollen „Extreme Gefahr“ und „Erhebliche Gefahr“ auch bei stumm klingen?** Gebaut ist es wie bei Android: nein.
2. **`cellbroadcastd` unter Plasma als Verlauf mitinstallieren?** Ohne ihn bleibt eine Meldung nur 24 Stunden abrufbar. Vorschlag: vorerst nein.
3. **Einbau vor dem Warntag**, sobald W1 bis W4 gut sind? Vorschlag: ja, mit dem Hinweis „nie mit echter Warnung geprüft“.
