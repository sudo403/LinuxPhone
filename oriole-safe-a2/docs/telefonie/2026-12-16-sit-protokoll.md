# SIT: So spricht Android mit dem Modem

Stand 2026-12-16. Quelle: `libsitril.so`, `vendor.radio.protocol.sit.{base,stream}.so` und `rfsd` aus der Stock-Firmware, mit
Ghidra zerlegt (Ergebnisse in `quellen/ril-rea/`, nicht im Repo). Nachgebaut in `tools/modem/sit.py`, am Gerät geprüft.

Android benutzt für Telefonie, SMS und Daten nicht den AT-Kanal, sondern das Protokoll SIT auf `/dev/umts_ipc0` (zweite SIM:
`umts_ipc1`). Ein Lese- oder Schreibvorgang ist eine Nachricht.

## Aufbau (little endian)

| Versatz | Feld | Bemerkung |
|---|---|---|
| 0 | u8 Art | 0 Anfrage, 1 Antwort, 2 Meldung |
| 2 | u16 Nummer | z. B. 0x603 |
| 4 | u16 Länge | gesamte Nachricht |
| 6 | u32 Kennzahl | nur Anfrage und Antwort |
| 10 | u8 Fehler | nur Antwort, 0 = in Ordnung |
| 12 | Daten | bei Meldungen ab 8 |

## Benutzte Nachrichten

| Nummer | Zweck | Daten (Versatz in der ganzen Nachricht) |
|---|---|---|
| 0x0100 | SMS senden, Länge 0x10F | 13 Länge und 14 Adresse der SMS-Zentrale wie von 0x0108 geliefert (leer = SMS geht verloren), 26 Länge, 27 PDU (SUBMIT ohne Zentrale). Antwort: 12 laufende Nummer, 0x105 u32 Grund |
| 0x0102 | SMS bestätigen, Länge 0x15 | 12 u32: 1 = angenommen, 16 Kennung aus der Meldung, 17 u32 Grund |
| 0x0108 | SMS-Zentrale abfragen | – |
| 0x010C / 0x010D | Meldung: neue SMS / Zustellbericht | 8 Kennung, 9 Länge, 10 PDU mit Zentrale |
| 0x0200 | SIM-Zustand | – |
| 0x0505 | USSD senden, Länge 0xC5 | 12 = 1, 13 Kodierung (0x0F), 14 Länge, 15 Text in 7 Bit. **Blieb am Gerät ohne Antwort**, auch über 2G |
| 0x0603 | Anmelde-APN setzen, Länge 0xFB | 12 cid = 1, 13 Funkart = 14 (LTE), 14 Datenprofil, 15 APN-Art, 16 APN, 117 Benutzer, 167 Kennwort, 217 Anmeldeverfahren (3 = PAP/CHAP), 218 IP-Art (3 = v4 und v6), 219 P-CSCF, 248 IP-Art beim Roaming |
| 0x0600 | Datenverbindung aufbauen, Länge 0xF6 | 12–219 wie 0x0603 |
| 0x0601 | Datenverbindung abbauen | 12 cid, 13 Grund |
| 0x0700 / 0x0701 | Anmeldestand Sprache / Daten | Antwort: 12 Stand, 13 Ablehnungsgrund, 14 bzw. 15 Funkart |
| 0x074F / 0x0750 | erlaubte Netzarten setzen / abfragen | u32 Maske, 0x206 = nur 2G |
| 0x0710 | Daten erlauben | 12: 1 = ja |
| 0x0800 / 0x0801 | Funk schalten / abfragen | 12 u32: 2 = an, 1 = aus |
| 0x0802 | Meldung: Funkzustand | u32 |
| 0x0949 | Uhrzeit setzen | Jahr − 1900, Monat ab 0, Tag, Stunde, Minute, Sekunde |
| 0x4600 | Betreiberpaket setzen, Länge 0x214 | 12 u32 Länge, 16 Ordner, 0x110 u32 Länge, 0x114 SHA-1 des Manifests |
| 0x4601 | Meldung: Betreiberpaket | 0 = nicht übernommen, 1 = übernommen (beobachtet) |
| 0x4602 | Meldung: SIM gelesen, welches Paket? | ICCID, IMSI, Länge der Netzkennung (0x41), Anbietername (0x42), GID … |

## Antwort auf 0x0600 (Versatz ab den Daten)

| Versatz | Inhalt |
|---|---|
| 0 | u16 Ablehnungsgrund, 0 = verbunden |
| 2 | cid; die Schnittstelle ist `rmnet<cid − 1>` |
| 4 | IP-Art: 1 = v4, 2 = v6, 3 = beide |
| 5, 9 | IPv4- und IPv6-Adresse |
| 0x19 | Art der DNS-Angaben, 0x1A/0x2E DNS v4, 0x1E/0x32 DNS v6 |
| 0x7F | u32 MTU |

Android schickt inzwischen eine längere Fassung von 0x0600 (0x27E bzw. 0x3D7 Byte, mit 5G-Angaben). Das Modem nimmt die kurze an.

## Betreiberpaket

`/vendor/firmware/carrierconfig/` enthält je Netzbetreiber Einstellungen fürs Modem. `cfg.db` ordnet der SIM ein Paket zu, für
die Telekom `de_dtag`. Nach 0x4600 liest das Modem die Dateien selbst über `rfsd` und legt die Werte in `nv_normal.bin` ab.

Vorher meldete `AT+GOOGCONFPACK?` „Blobs are not loaded“. Diese Abfrage zeigt das auch nach dem Laden noch an, sie taugt also
nicht als Nachweis. Maßgeblich ist 0x4601 mit Wert 1.
