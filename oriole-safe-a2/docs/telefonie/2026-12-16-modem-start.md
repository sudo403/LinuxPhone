# Telefonie M.0–M.2: Modem gesichert, eingeschaltet, antwortet

Stand 2026-12-16. Vorgeschichte und Stufenplan: [Machbarkeitsprüfung](2026-12-16-machbarkeit.md).

**Ergebnis: Das Modem läuft.** Googles Modemtreiber `cpif` ist portiert, Androids Startprogramm `cbd` lädt die Firmware, das
Modem meldet sich „ONLINE“ und beantwortet AT-Befehle. Eine SIM-Karte steckt nicht im Handy. Seit dem Abend ist es mit einer
Telekom-eSIM auch im Netz angemeldet, über LTE ([M.3](#m3--netzanmeldung)). Damit
ist die größte Unsicherheit der Machbarkeitsprüfung erledigt.

Noch nicht vorhanden: SMS in der Oberfläche, Daten, Anrufe, ein Dienst, der das Modem beim Start hochfährt, und die Anzeige in der
Oberfläche.

## M.0 – Sicherung

- `efs`, `efs_backup`, `modem_userdata`, `modem_a` und `persist` liegen als Abbilder in `stock/modem/` (nicht im Repo, nur für
  den Nutzer lesbar, mit `SHA256SUMS`). Sie enthalten IMEI, Funkabgleich und Werkskalibrierung und **sind nicht ersetzbar**.
- `persist` kam erst später dazu: Dort liegt `modem/cpsha`, die Signatur der IMEI, die `cbd` an das Modem gibt.
- Nach allen Versuchen verglichen: Die Partitionen auf dem Handy sind unverändert.

## M.1 – Strom und PCIe

- **CMU_HSI1** (0x11800000) hat einen Takttreiber, `pinctrl_hsi1` ist dadurch versorgt.
- **PCIe-Kanal 0** läuft über denselben Treiber wie der WLAN-Kanal, aber mit zwei Lanes, Gen3, eigener Interrupt-Verteilung und
  kohärentem DMA. Der Link ist nur oben, solange Daten fließen. WLAN behält die PCI-Domäne `0000`, das Modem hat `0001`.
- Das Modem meldet sich als `144d:a5a5` mit Geräteklasse 0. Solchen Geräten gibt der PCI-Kern keine Adressen, deshalb setzt der
  Treiber eine Klasse.
- **Schienen L16M/L18M:** Android hält sie dauernd, weil das Modem dort immer läuft. Bei uns hält sie der Treiber nur, solange
  das Modem eingeschaltet ist. Der Gewinn ist klein: Für beide Schienen zusammen zeigt der Messer abgeschaltet 2,3 mW an
  (Nullpunktfehler, fast alles an L16M), mit Spannung und heruntergefahrener PHY waren es 3,9 mW.

## M.2 – Firmware und erste Antwort

Ablauf: `cbd` schaltet das Modem über GPIOs ein, schickt 65 KB Startcode über SPI, das Modem baut den PCIe-Link auf und bekommt
die Firmware (98 MB in 0,5 s) samt Funkabgleich über den gemeinsamen Speicher. Danach „ONLINE“.

**Was es dafür brauchte**

| Befund | Folge |
|---|---|
| `ro.boot.cdt_hwid` fehlte (gibt unter Android der Bootloader) | `cbd` meldete Nullen als Hardware-Kennung, das Modem stürzte 1,57 s nach „ONLINE“ ab. Die Werte stehen im Gerätebaum unter `/chosen/plat`, `modem-umgebung cdt` baut die Kennung daraus |
| `cbd` und `rfsd` verständigen sich über Androids Properties | `tools/modem/libprop.c` ersetzt den Property-Dienst durch Dateien |
| **`rfsd` löscht die EFS-Dateien**, wenn es die Modem-Partition nicht lesen kann, wenn `persist.vendor.modem.efs.clear.action` nicht `done` ist oder wenn sich die Funkversion geändert hat | Die Programme bekommen ausschließlich Kopien. Das ist mehrfach passiert und blieb folgenlos |
| Nach dem Tiefschlaf erklärte der PCI-Kern das Modem für getrennt | Wartezeit des Root-Ports auf 0 (Patch 0203) |
| Nach dem Tiefschlaf blieben L16M/L18M an und zogen 44 mW | `s2mps11` wertet wie Android jeden Wert ungleich 0 als „an“ (Patch 0202) |

## Das Modem starten

Die Modemprogramme laufen nur in einer abgeschotteten Umgebung: eigenes `/dev` ohne Blockgeräte, kein Netz, keine Rechte zum
Einhängen oder Anlegen von Geräten, Partitionen nur als Kopie.

```sh
# einmalig, auf dem x1: Programme aus dem Stock-Abbild holen
tools/modem/umgebung-bauen.sh vendor.img /tmp/modem-umgebung
# einmalig, auf dem Handy als root: Umgebung und Kopien anlegen
./umgebung-einrichten

# jedes Mal, auf dem Handy als root
modprobe cpif
systemd-run --unit=modem-test --setenv=MIT="/vendor/bin/rfsd -d" --property=KillMode=mixed \
    /var/lib/modem/modem-umgebung start /vendor/bin/cbd -d -t s5100sit -P by-name/modem_a -s 2
cat /sys/devices/platform/cpif/modem_state      # ONLINE
python3 at.py AT ATI 'AT+CPIN?'
python3 cpctl.py aus                            # Modem stromlos
```

- `at.py` lehnt Befehle ab, die Kennungen oder PINs schreiben, und macht lange Ziffernfolgen unkenntlich.
- `cpif` lässt sich nicht entladen. Für eine neue Fassung neu starten.
- Beim Systemstart lädt sich nichts davon von selbst (`/usr/lib/modprobe.d/oriole-modem.conf`).

**Notschalter:** `pcie_gs101.modem=0` auf der Kernel-Zeile schaltet Kanal 0 ganz ab.

## Messwerte

| Zustand | Leistung |
|---|---|
| Modem läuft, PCIe-Link dauernd oben | ~0,9 W |
| Modem läuft, Funk aus, niemand liest seine Meldungen (`CFUN: 0`) | ~60 mW |
| Flugmodus (`AT+CFUN=4`) | 4,3 mW |
| Tiefschlaf (deep) mit laufendem Modem, `CFUN: 0`, 60 s | 6,6 mW im Mittel |

Alle Werte mit `odpm.py`, Kanal `m:VC2` (Versorgung des Modems), ohne die PCIe-Schienen.

## Schlaf und Abnahme

Kernel r313, im RAM abgenommen und am 2026-12-16 um 18:59 geflasht:

- Tiefschlaf mit Modem aus: 2 von 2, L16M/L18M danach wieder aus.
- Tiefschlaf mit laufendem Modem: 2 von 2, das Modem bleibt online und antwortet danach sofort. Einmal hat es das Handy nach
  wenigen Sekunden selbst geweckt, weil es Meldungen loswerden wollte, die noch niemand liest.
- Modemstart nach dem ersten Kaltstart: in Ordnung, `AT+CPIN?` meldet im Flugmodus `READY` (leere eSIM, siehe unten).
- KUnit für den PCIe-Treiber: 23 von 23.

Bekannt: Beim Laden des PCIe-Treibers wartet Kanal 0 eine Sekunde vergeblich auf das ausgeschaltete Modem („Device not found“).

## AT-Befehle

`AT+CLAC` liefert 199 Befehle ([Liste](at-befehle.txt)), darunter Wählen, Anrufliste, Makeln, SMS senden und lesen,
Datenverbindungen, Netzwahl und USSD. Der einfache Weg über AT-Befehle reicht damit voraussichtlich; Androids `libsitril` wäre
die Rückfallebene.

## SIM-Steckplätze

| Steckplatz (`AT+CSUS`) | Was dort sitzt | Befund |
|---|---|---|
| 1 (Vorgabe) | eingebauter eSIM-Chip | vor dem Laden des Profils `+CPIN: READY`, aber leer: ICCID nur Nullen, keine IMSI, kein Anbietername; die eSIM-Verwaltung (ISD-R) antwortet |
| 2 | Kartenschacht | `+CPIN: SIM not inserted` |

`READY` heißt also nicht, dass eine nutzbare SIM da ist. Für eine Karte im Schacht zuerst `AT+CSUS=2` senden.

### eSIM

Der eSIM-Chip lässt sich über das Modem verwalten. `tools/modem/esim.py` verbindet das freie Programm `lpac` mit dem AT-Kanal;
Auslesen geht mit `esim.py chip info` und `esim.py profile list` (Funk aus, nur lesend). Befund vom 2026-12-16 vor dem Laden: kein Profil
gespeichert, rund 900 KB frei, GSMA-Schlüssel für echte Anbieterprofile vorhanden.

**Profil geladen (2026-12-16, 19:34):** Der Anbieter hatte die eSIM für diesen Chip bereitgestellt. `esim.py abholen Telekom` fand sie über
das GSMA-Verzeichnis (`lpa.ds.gsma.com`) und lud sie über WLAN, ohne QR-Code. Sie steht im Chip als „Telekom.de“, Zustand
`disabled` (noch nicht eingeschaltet). Die Installation ist dem Server bestätigt.

Was dafür nötig war:
- Nach dem Modemstart zuerst `AT+CFUN=4` und auf `+CPIN: READY` warten, vorher antwortet der eSIM-Chip nicht.
- `AT+CGLA` kürzt Antworten auf rund 2000 Zeichen; `esim.py` nimmt deshalb `AT+CSIM`.
- `lpac` meldet bei jedem Fehler „Nutzer lehnt ab“ an den Server, das Profil könnte damit verfallen. `esim.py` hält das zurück.
- `lpac` prüft beim Verbinden keine TLS-Zertifikate (Quelltext 2.3.0). Den Server prüft der Chip selbst.

Das Profil ist seit
19:36 eingeschaltet (`profile enable`). **Danach muss das Modem neu starten**, sonst kennt es die eSIM nicht und meldet sich ohne
SIM an (Ablehnung, `CREG` 3).

## M.3 – Netzanmeldung

Am 2026-12-16 ab 19:37, Profil „Telekom.de“, keine PIN.

| Versuch | Ergebnis |
|---|---|
| Funk an ohne APN | LTE-Zelle der Telekom gefunden (26201, RSRP −107 dBm), Anmeldung bleibt bei „sucht“ (`CEREG` 2) |
| APN `internet.telekom` gesetzt, `AT+CGATT=1` | **angemeldet über 2G** (`CREG` 1, „Telekom.de“, `CGATT` 1), stabil über 45 s |
| `AT+CEMODE=2` (Daten vor Sprache) | bleibt auf LTE, Anmeldung hängt weiter bei „sucht“ |

Verbrauch des Modems (`m:VC2`): 49 mW angemeldet über 2G, 35 mW bei hängender LTE-Anmeldung.

**Gelöst am selben Abend (20:05): LTE.** Nach der Analyse von Androids `libsitril` ([SIT-Protokoll](2026-12-16-sit-protokoll.md))
meldet sich das Modem in weniger als 5 Sekunden über LTE an, für Daten und Sprache, zwei Minuten ohne Aussetzer, 33 mW. Neu
gegenüber den gescheiterten Versuchen, in dieser Reihenfolge wie Android:

1. Betreiberpaket `de_dtag` auf die Anfrage des Modems gesetzt
2. Anmelde-APN über SIT statt über `AT+CGDCONT`
3. Daten erlaubt
4. Funk über SIT eingeschaltet

Welcher der Schritte allein den Ausschlag gibt, ist nicht einzeln geprüft.

```sh
systemd-run --unit=modem-sit python3 -u sit.py; systemd-run --unit=modem-at python3 -u at-dienst.py
python3 at-dienst.py frage 'AT+CFUN=4'     # SIM einlesen, auf „0x4601 … Wert 1“ im Protokoll warten
python3 sit.py frage apn internet.telekom IPV4V6 telekom tm
python3 sit.py frage daten-erlauben 1
python3 sit.py frage funk 1
python3 sit.py frage daten
```

**SMS:** siehe [SMS und USSD](#sms-und-ussd).

## Mobiles Internet (M.3)

Am 2026-12-16 ab 20:18 über LTE, IPv4 und IPv6 gleichzeitig. `sit.py frage verbinden` baut die Verbindung auf und richtet
`rmnet0` ein, `trennen` baut sie ab. Beides geht auch wiederholt.

| Prüfung | Ergebnis |
|---|---|
| Ping (v4 und v6) | je 4 von 4, 35–108 ms; auch mit 1500-Byte-Paketen |
| DNS der Telekom | 4 von 4 Servern antworten |
| Laden 5 MB | v4 16,6 Mbit/s, v6 12,1 Mbit/s (RSRP −107 dBm, schwacher Empfang) |
| Hochladen 2 MB | 6,8 Mbit/s |
| Fehler am Treiber | 0 |
| Tiefschlaf mit Verbindung | 2 von 2, danach Ping 4 von 4 |

**Firewall:** postmarketOS sperrt eingehende Verbindungen nur auf `wwan*` und lässt SSH sonst zu. Über `rmnet0` wäre das Handy
aus dem Mobilfunknetz per SSH erreichbar. `sit.py` legt deshalb vor jeder Verbindung die Tabelle `inet modem_schutz` an, die auf
`rmnet*` nur Antworten durchlässt. **`rmnet*` nie ohne diese Sperre hochfahren.**

**Noch Versuchsfassung:** Die Verbindung hat eine eigene Routentabelle (100). Nur Programme, die ausdrücklich `rmnet0` benutzen,
gehen darüber, alles andere bleibt im WLAN. Umschalten zwischen WLAN und Mobilfunk kommt mit dem Dienst (M.4).

**Offen für den Schlaf (M.6):** Mit bestehender Verbindung weckt das Modem das Handy nach wenigen Sekunden wieder
(`cp2ap_wakeup`). Mögliche Gründe sind Meldungen des Modems (Android schaltet sie bei ausgeschaltetem Display ab) und Pakete
von außen. Noch nicht untersucht.

**Seit dem Abend läuft das alles von selbst als Dienst: [Modem im Alltag](2026-12-16-modem-dienst.md).** Die Abschnitte hier beschreiben den Weg dahin.

## SMS und USSD

Stand 2026-12-16, 20:49: **Senden und Empfangen gehen, über 2G.** Eine SMS an die eigene Nummer kam nach 5 Sekunden zurück, mit
Zustellbericht (Stand 0).

**Die SMS-Zentrale muss beim Senden mitgegeben werden.** Mit leerer Zentrale (so baut `libsitril` die Nachricht, wenn es keine
bekommt) meldet das Modem „gesendet“, die SMS geht aber verloren; so zweimal passiert. `sit.py` liest die Zentrale jetzt vorher
aus der SIM (0x0108) und trägt sie ein.

- `sit.py` schreibt jede eingehende SMS nach `/var/lib/modem/sms/` und bestätigt sie erst danach. `sit.py sms-liste` zeigt sie,
  `sit.py frage sms-senden DATEI` sendet. Das Format übernimmt `sms.py` (Umlaute, Emoji, lange und mehrteilige Texte,
  Zustellberichte; Selbsttest `sms.py test`).
- **Klassische Dienste fehlen über LTE:** Das Handy ist dort nur für Daten angemeldet (`CREG` 0). USSD lehnt das Modem dann ab,
  SMS gehen dort trotzdem (Test 20:52, `CREG` war da 1). Android nutzt dafür IMS, das gibt es hier noch nicht. Mit `sit.py frage netzarten 206`
  wechselt das Handy in etwa 16 Sekunden auf 2G, dort ist es voll angemeldet.
- USSD geht über 2G mit `AT+CUSD=1,"<code>",15`.

