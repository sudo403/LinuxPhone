# Stabile Ausgabe statt edge? (Issue #24)

Stand 2026-12-22. Nur verglichen, am Handy nichts geändert. **Entscheidung des Nutzers am 2026-12-22: kein Wechsel auf 26.12, das Handy bleibt auf edge.**

## Ergebnis

- **Es geht, ist aber größer als hier zuerst angenommen (siehe Nachtrag).** Nura (früher postmarketOS) hat am 18.12.2026 die Ausgabe **26.12** veröffentlicht: Alpine 3.25,
  systemd 262, Plasma Mobile 6.8, Phosh 0.59 ([Ankündigung](https://nura.eco/blog/2026/12/18/v26.12-release/)).
- Das Handy steht auf edge fast auf demselben Stand. Je weiter edge läuft, desto mehr Pakete müssten beim Wechsel zurück.
- **Alle unsere Forks passen unverändert:** Ihre Grundlage hat in 26.12 genau dieselbe Version.

## Nachtrag 2026-12-22 15:15: Trockenlauf am Handy, jetzt eher nicht wechseln

`apk upgrade --available --simulate` mit den Quellen von 26.12 (eigene Quellendatei und eigener Zwischenspeicher, nichts geändert) geht auf, tauscht aber
fast das ganze System:

| Änderung | Pakete |
|---|---|
| gleiche Version, anderer Bau | 1263 |
| ältere Version | 155, darunter systemd 263 → 262.2, `libxml2` 2.15 → 2.13, GStreamer, libinput |
| gleiche Version, ältere Baunummer | 187 |
| neuer / neu / entfernt | 10 / 8 / 18 |
| **zusammen** | **1641** |

- Der Vergleich unten zählte nur Versionen und war deshalb zu günstig; außerdem kam danach das Systemupdate mit 119 Änderungen dazu.
- Von unseren Paketen bräuchte nur `ffmpeg` einen eigenen Bau: `ffmpeg-libavformat` fiele auf Alpines Fassung zurück. Alle anderen blieben.
- `oriole-upgrade --rollback` deckt einen solchen Wechsel noch nicht ab, es kennt nur `apk upgrade` ohne `--available`.
- Der Hauptgrund für den Wechsel wiegt weniger als vorher: Updates auf edge lassen sich seit heute zurücknehmen (#9) und in drei Minuten prüfen (#23).

**Ergebnis:** auf edge bleiben und nur alle paar Wochen aktualisieren. Zur nächsten Ausgabe (voraussichtlich Juni 2027) lässt sich neu entscheiden: am Tag der
Veröffentlichung ist der Abstand am kleinsten. Quellen: `cdn.alpinelinux.org/v3.25/{main,community}`, `postmarketos/v26.12`,
`postmarketos/extra-repos/systemd/v26.12`; `@testing` muss für ATL bleiben, sonst bricht apk ab.

## Vergleich der installierten Pakete (ohne unsere eigenen)

| Verhältnis zu 26.12 | Pakete |
|---|---|
| gleiche Version | 1534 |
| in 26.12 neuer | 13 |
| in 26.12 älter | 113, darunter systemd (263 → 262.2), Samba, `android-tools`, `feedbackd` |
| in 26.12 nicht vorhanden | 15, vor allem die Android-Laufzeit ATL (nur in Alpines `testing`) |

| Grundlage der Forks | Handy | 26.12 |
|---|---|---|
| mesa | 26.3.2 | 26.3.2 |
| qt6-qtbase / qtsvg | 6.12.1 | 6.12.1 |
| kwin, powerdevil | 6.8.4 | 6.8.4 |
| ffmpeg | 9.1 | 9.1 |
| networkmanager | 1.58.0 | 1.58.0 |
| gst-plugins-base | 1.28.9 | 1.28.9 |
| kdeconnect, plasma-camera | 26.08.3 | 26.08.3 |
| libcamera | 0.8.0 | 0.8.0 |

## Was für und gegen den Wechsel spricht

| Dafür | Dagegen |
|---|---|
| Kein Update mehr mit Hunderten Paketen aus heiterem Himmel (Dezember: 553, danach kein Start) | Neue Plasma-Versionen kommen erst mit der nächsten Ausgabe |
| Forks müssen viel seltener nachgezogen, gebaut und geprüft werden | Alle halben Jahre ein großer Wechsel statt vieler kleiner |
| Der Update-Wächter meldet nur noch Fehlerbehebungen | ATL (Android-Apps, ruht) nur noch über einen Umweg |
| | Wie lange 26.12 Updates bekommt, sagt die Ankündigung nicht |

## Wie der Wechsel ginge (nicht ausprobiert)

1. Erledigt 2026-12-22: `oriole-system` 1.9.0 mit dem neuen Rückweg am Handy erprobt (#9).
2. In `/etc/apk/repositories` edge durch `v3.25` und `v26.12` ersetzen, Trockenlauf mit `apk upgrade --available --simulate`.
3. Unsere Pakete für 26.12 bauen (pmbootstrap-Kanal umstellen), mindestens die Forks; Update-Wächter auf dieselben Quellen setzen.
4. Umstellen, neu starten, mit `tools/abnahme/abnahme.sh jetzt` prüfen.

Ob Nura einen Wechsel von edge auf eine stabile Ausgabe unterstützt, steht in der Ankündigung nicht; üblich ist die Neuinstallation.
Der Vergleich lässt sich wiederholen: Paketlisten von `v3.25` (main, community) und `v26.12` (auch `extra-repos/systemd`) gegen `apk info -v`.
