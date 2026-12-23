# Push-Nachrichten unterwegs: mobile Daten im Tiefschlaf (2026-12-17)

Nur mit Mobilfunk (WLAN aus) weckt eine Nachricht das schlafende Handy und kommt in derselben Sekunde an. Die Verbindung bleibt
über den Schlaf bestehen. Pakete: `networkmanager` r100 (eigene Abspaltung), `modem-google-oriole` r9, Gerät r63.

## Was im Weg stand

| Ursache | Wirkung | Lösung |
|---|---|---|
| NetworkManager trennt ein Modem vor jedem Schlaf, eine Einstellung dagegen gibt es nicht | Nachrichten erst nach dem Aufwachen | Patch `keep-on-suspend.patch`: Geräteschalter `keep-on-suspend`, gesetzt in `90-oriole-modem.conf` |
| Das Modem meldet seine Temperatur als **Anfrage** auf `/dev/oem_ipc1`. Unter Android antwortet `shared_modem_platform`, bei uns niemand. Es wiederholt die Anfrage alle 10 s, weckt damit das Handy, und das hält wieder den Funk wach | Aufwachen alle 7 bis 10 s, auch lange nach dem letzten Paket | `oriole-modem` antwortet |
| `systemd-timesyncd` fragt nach jedem Aufwachen die Uhrzeit ab | jedes Aufwachen öffnet den Funkkanal neu | Dienst `oriole-zeit`: beim Start und zweimal täglich (Android alle 18 h) |
| `systemd-resolved` ruft nach jedem Aufwachen per LLMNR den eigenen Namen ins Netz, auch ins Mobilfunknetz | rund 3 s länger wach, überflüssige Pakete | `LLMNR=no` (gibt es unter Android nicht) |

Einmal weckt das Modem rund 10 s nach einem Paket noch, wenn das Netz den Funkkanal abbaut (Meldung 0x0604). Das ist unter Android genauso.

## Messung (ntfy-Abo, dessen Server alle 45 s ein Lebenszeichen schickt)

| Stand | Schlafphasen |
|---|---|
| vorher | 7 bis 10 s, dazwischen einzelne mit 35 s |
| nachher | 42 s, also bis zum nächsten Lebenszeichen |
| nachher, ohne Abo | 267 s am Stück bis zum Testwecker |

Werkzeuge: `scripts/deep-push-lte.sh` (kommt die Nachricht an?), `scripts/lte-ruhe.sh` (wie oft weckt der Funk?), `scripts/weckpakete.py <h> rmnet`.

## Temperaturanfrage (REA)

`vendor/bin/shared_modem_platform`, `libmodem_svc_proto_legacy_soong.so`. Nachricht `ModemSvcMessage` (protobuf): Feld 1 Art (1 Anfrage,
2 Antwort, 3 Meldung), Feld 2 Nummer (fixed32, 10 = Temperatur), Feld 3 Kennzahl (fixed32), Feld 10 Inhalt mit fünf Fühlern in
Tausendstel Grad. Antwort: `08 02 15 0a000000 1d <Kennzahl> 52 02 12 00`. Andere Anfragen meldet der Dienst einmal im Protokoll.

## Nebenbei am Modemdienst

- Signalmeldungen kommen wie unter Android nur noch bei eingeschaltetem Display. Bisher fragte der Dienst bei jeder Meldung, also
  jede Sekunde, vier Dinge nach; jetzt liest er die Werte aus der Meldung.
- Blieb beim Trennen die Antwort aus, räumte der Dienst 30 s später die inzwischen neue Verbindung ab. Behoben.
- **Klingeln stumm:** Lautstärke- oder Einschalttaste stellt den Klingelton ab, der Anruf läuft weiter. Ohne Anruf geprüft
  (`tools/modem/lautstaerke-probe.py`), mit einem echten Anruf noch nicht.

## Offen

- Verbrauch einer Nacht mit Funk.
- **Paketpflege:** `networkmanager` r100 wird bei einem `apk upgrade` auf eine neuere Version ersetzt, dann trennt NetworkManager wieder.
- **Zurück:** Pakete in `~/kt/nm-r2`, `~/kt/r59` und `~/kt/r59b` auf dem Handy.
