# Titan M2: Wie Weaver falsche Schlüssel drosselt (REA, Issue #31)

Stand 2026-12-19. Anlass: In der Abnahme V9 der Verschlüsselung (#10) bekam der Weaver-Testplatz 62 18 falsche
Schlüssel ohne Wartezeit (`wrong-key`, `throttle_msec` 0, nie THROTTLE). Ergebnis der REA: **Der Chip drosselt.
Der Test war falsch angelegt:** Er schickte immer dieselbe falsche PIN (`1111`, sechsmal im Probeskript, die
Direktaufrufe mit festem Schlüssel), und einen falschen Schlüssel, den der Titan noch kennt, zählt er absichtlich
nicht erneut. Die Bestätigung am Handy steht noch aus (`scripts/fde-pin-probe.sh`, neue Fassung).

## Quellen

- Android-Teile aus dem Factory-Image (`quellen/fp-rea/vendor/`): `android.hardware.weaver-service.citadel`,
  `android.hardware.weaver-bridge.nos.so`, `android.hardware.weaver-impl.nos.so`, `android.hardware.weaver2-impl.nos.so`,
  `nos_app_weaver.so`, `libnos_feature.so`, `libnos_citadeld_proxy.so`, `libnos_client_citadel.so`,
  `libnos_transport.so`, `libnosprotos.so`, `citadeld`, `init_citadel`. Dekompiliert mit Ghidra (headless, `Alle.java`).
- Titan-M2-Firmware `vendor/firmware/dauntless/evt.ec.bin` (Chip „Dauntless D2 (evt)“, Stand
  `nugget_v0.0.ab15203921-02e2916-r` – derselbe, der auf dem Handy läuft). Aufbau: RO_A 0x0, RW_A 0x20000, RO_B 0x80000,
  RW_B 0xa0000, je mit signiertem Kopf (0x400 Bytes); Flash liegt ab Adresse 0x80000 (RW_A `ro_base` 0xa0000,
  `rx_base` 0xa0400). Code RISC-V 32 Bit mit komprimierten Befehlen; in Ghidra als Rohabbild `RISCV:LE:32:default`
  ab 0x80000 (erste 0x60000 Bytes), Startpunkte 0x80400/0xa0400, „Aggressive Instruction Finder“.
- Weaver steckt in der Firmware als Rust-App (`WeaverRust`, `app/weaver_rs/src/weaver.rs`, `…/slots.rs`).

## Androids Seite

- `weaver.proto` (eingebettet in `libnosprotos.so`): `ReadResponse` hat **vier** Felder – `error` (1),
  `throttle32` (2), `value` (3), **`throttle64` (4, uint64)**. Neu gegenüber AOSP sind außerdem `WarmUp` (Methode 4,
  leer) und `GetTimeout` (Methode 5: Anfrage `slot` (1), Antwort `status` (1: OK 0, FAILED 1) und `timeout64` (2) in ms).
- `WeaverAidl.cpp` (Protobuf-Weg) nimmt als Wartezeit `throttle64`, wenn gesetzt, sonst `throttle32`.
- `WeaverBridge` wählt per `nos::has_feature(client, 5, 0)` zwischen Protobuf-Weg und einem „no-proto“-Weg
  (`Weaver2Aidl.cpp`, feste Strukturen mit Kopf `0xe0000`). `has_feature` ist der Nugget-Aufruf App 0, Parameter
  `0x1c`, Anfrage `(feature_app << 24) | feature`, Antwort 1 Byte. Beide Wege gehen über dasselbe
  `nos_call_application` mit App 3 und der Methodennummer als Parameter; der Chip unterscheidet am Inhalt.
- `citadeld` ist nur ein Vermittler (kein gesicherter Kanal, keine Zeit- oder Startmeldung an den Titan).
  `init_citadel` aktualisiert nur die Firmware. Android teilt dem Titan also vor Weaver-Aufrufen **nichts** mit, was
  Linux fehlt – die Drosselung hängt allein am Chip.

## Firmware: Read (Methode 2, Handler 0xd7ff0)

Methodentabelle 0xdfa34: GetConfig 0xd7bba, Write 0xd7be8, Read 0xd7ff0, EraseValue 0xd8446, WarmUp 0xd84da,
GetTimeout 0xd84f6. Die Anfrage dekodiert 0xd22aa (nanopb), die Antwort kodiert 0xd248a; der Protobuf-Weg, den
`oriole-weaver`/`oriole-fde` benutzen, läuft also **durch denselben Handler** wie bei Android.

Platzdatensatz (geladen von 0xd78c8, Formate V3/V4/V5 mit Migration): Schlüssel 16 Bytes, Wert 16 Bytes,
Fehlerzähler `u16` (+0x28), Merker „letzter Versuch falsch“ (+0x2a).

Ablauf eines Read:

1. Zeit holen: Systemaufruf `ecall` mit `t6 = 0x59` → µs (u64).
2. Ist der Merker gesetzt und liegt die Zeit vor `Frist − 4 % der Wartezeit` (Tabelle im RAM 0x1cd30, je Platz
   Frist und Toleranz): Antwort **THROTTLE** mit der Restzeit in ms (auf volle Sekunden aufgerundet), ohne zu zählen.
3. Ist der Merker gesetzt und steht der Schlüssel in der Liste der zuletzt falschen Schlüssel (0xd837e; 15 Einträge
   „Schlüssel + Platz“ ab 0x1cc00 plus der letzte in 0x1cd18/0x1cd28, nur im RAM): Antwort **WRONG_KEY mit
   Wartezeit 0, Zähler bleibt** – ein schon bekannter falscher Schlüssel kostet keinen Versuch.
4. Sonst: Zähler + 1 (ohne gesetzten Merker auf 1), Wartezeit für den neuen Zählerstand berechnen und die Frist
   setzen (0xd7a84), **Datensatz mit dem erhöhten Zähler schreiben, bevor** verglichen wird (Stromausfall hilft nicht).
5. Richtiger Schlüssel: Merker löschen, Liste der falschen Schlüssel des Platzes leeren, Wert zurück, Wartezeit 0.
   Falscher Schlüssel: in die Liste aufnehmen, Antwort WRONG_KEY mit der Wartezeit bis zum nächsten Versuch.

Wartezeit nach Zählerstand (0xd7a84, Sekunden):

| Fehlversuch | 1–4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | ab 19 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Wartezeit | 0 | 1 min | 5 min | 15 min | 30 min | 90 min | 4 h | 12 h | 36 h | 4 Tage | 13 Tage | 41 Tage | 123 Tage | 1 Jahr | 3 Jahre | 9 Jahre |

Ab dem 16. Fehlversuch passt die Zeit in ms nicht mehr in 32 Bit; dann steht in `throttle32` 0xffffffff und die
echte Zeit nur in `throttle64`.

**Neustart:** Beim Start der Weaver-App (0xd869a) setzt die Firmware für jeden Platz die Frist aus dem gespeicherten
Zähler neu (volle Wartezeit ab dem Start). Ausschalten verkürzt die Wartezeit also nicht.

`GetTimeout` (0xd84f6) rechnet dieselbe Restzeit wie Schritt 2 und meldet 0, wenn der Merker nicht gesetzt ist.

## Folgen

- Der alte Test zählte nur einen Fehlversuch. Neue Probe (`scripts/fde-pin-probe.sh`): `1111` zweimal (zählt
  einmal), dann `1112`…`1115` (5. Fehlversuch → „Next attempt in 60 s“), `1116` sofort (THROTTLE, „Too many
  attempts“), warten, richtige PIN öffnet; danach `oriole-weaver timeout 62` = 0.
- Unsere PIN-Kette ist deterministisch (PIN → scrypt → Weaver-Schlüssel): dieselbe falsche PIN zweimal kostet wie
  bei Android nur einen Versuch.
- `oriole-fde` (nach 0.1.2, noch ohne Release): Wartezeit 64 Bit aus `throttle64` (vorher zeigte es ab dem 16.
  Fehlversuch 0 s), Meldung in Minuten/Stunden/Tagen, `oriole-weaver timeout SLOT`.
- Nicht übernommen: der „no-proto“-Weg und `has_feature` (Nugget-Parameter `0x1c`, vom Kernelfilter gesperrt) –
  der Protobuf-Weg läuft im Chip durch denselben Handler.
