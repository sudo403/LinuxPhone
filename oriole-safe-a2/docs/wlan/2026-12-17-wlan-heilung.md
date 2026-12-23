# WLAN startet nach einem Fehler selbst neu (2026-12-17)

Stürzt die Firmware des WLAN-Chips ab oder bricht seine PCIe-Verbindung weg, blieb das WLAN bisher tot, bis jemand den Treiber neu lud.
Ab Gerät r68 startet der Dienst `oriole-wlan-heilung` es neu wie Androids Framework.

**Stand: am Gerät bestanden (2026-12-17, Gerät r69).** Die Firmware absichtlich zum Absturz gebracht: nach 12,6 s war das WLAN ohne
Eingriff wieder verbunden, danach zweimal Tiefschlaf ohne Fehler.

## Ursache

`bcmdhd` räumt nach einem Fehler nicht selbst auf. Es merkt sich nur, dass der Chip beim nächsten Einschalten stromlos gemacht werden
muss (`wl_accel_force_reg_on`), und meldet „HANG“ (nl80211-Vendor-Ereignis 0x001018/33). Auf diese Meldung hörte niemand. Der Kernel
braucht keine Änderung: „Schnittstelle herunter und wieder hoch“ reicht, damit der Treiber Link und Chip neu aufbaut.

## Wie Android es macht, und was der Dienst tut

Quellen: AOSP `packages/modules/Wifi` (`SelfRecovery`, `ActiveModeWarden`, `WifiLastResortWatchdog`, `ClientModeImpl`, `config.xml`) und
`hardware/broadcom/wlan` (`SetRestartHandler`, `SubSystemRestart`), Kopien in `quellen/aosp-wifi/` (Zweig `main`).

| Anlass | Android | hier |
|---|---|---|
| Treiber meldet HANG | WLAN aus, 2 s warten, WLAN an; ohne Obergrenze | genauso, über die Eigenschaft `Managed` in NetworkManager. Der WLAN-Schalter bleibt unberührt |
| WLAN startet nicht | höchstens zwei weitere Versuche je Stunde, dann aus | genauso, Meldung im Journal |
| Verbindungen scheitern dauerhaft | je 7 Fehlversuche bei **allen** bekannten Netzen in Reichweite, eines davon war schon einmal verbunden: Chip stromlos, WLAN neu | genauso, gezählt aus NetworkManagers Gerätezustand |
| danach | erst wieder nach einer gelungenen Verbindung, oder nach 2 h bei einem neuen Netz | genauso |
| zählt nicht | falsches Passwort, Netz nicht gefunden, Abbruch einer bestehenden Verbindung | genauso |

Bewusste Abweichungen:
- Android zählt Netze erst nach zehn Suchläufen ohne Treffer als weg, hier gilt die aktuelle Liste von NetworkManager.
- Lehnt ein überlasteter Access Point ab, zählt Android das nicht. NetworkManager nennt diesen Grund nicht, hier zählt es mit.
- Während des Neustarts (einige Sekunden) hält der Dienst eine Schlafsperre, unter Android erledigt das ein Wakelock.

## Messung am Gerät

| Auslöser (Googles Testbefehl im Treiber) | wieder verbunden nach |
|---|---|
| `probe` (`MAKE_HANG 0x8004`): Der Treiber hält den Bus für tot | 12,5 s |
| `absturz` (`MAKE_HANG 0x8002`): Die Firmware stürzt wirklich ab | 12,6 s |

Davon sind 2 s Wartezeit wie bei Android und etwa 5 s die Netzsuche. Mit der ersten Fassung (r68) waren es 22,6 s: Beim Abgeben setzt
NetworkManager die MAC-Adresse zurück und fährt eine laufende Schnittstelle dafür wieder hoch. Deshalb fährt der Dienst sie jetzt
zuerst selbst herunter.

Wiederholen, über USB verbunden: `sudo /usr/lib/oriole/oriole-wlan-heilung absturz`, dann `journalctl -fu oriole-wlan-heilung`.

## Offen

- Der Weg „sieben gescheiterte Verbindungen“ ist nur am Rechner getestet.
- Ein Abbruch der PCIe-Verbindung lässt sich nicht gefahrlos nachstellen. Er führt im Treiber zur selben Meldung.
- RC-Seite wie Android (Zustand „Abbruch“, einfrierbare Warteschlange, IRQ-Leitung bei Link aus gesperrt):
  [Plan, Abschnitte 3.5 und 5.1](../vorarbeit/2026-11-24-pcie-restpunkte.md). Für die Heilung nicht nötig.

**Aus:** `systemctl disable --now oriole-wlan-heilung`. Quelle und Tests: `tools/wlan-heilung/`.
