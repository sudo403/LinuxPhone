# Pixel 6 – Phase G.3: GPS im Alltag (Design)

**Umsetzung: erledigt (2026-10-15) – Paket `gnss-google-oriole` r2, Gerätepaket r12; Karten-App zeigt GPS. Strom 2026-10-16: ohne GPS 183 mA, mit 218 mA, danach 186 mA (Standby ok). Offen: Draußen-Test.**
Stand 2026-10-15 · Roadmap G (GPS) · nach G.2: Die Broadcom-Kette (`lhd`, `gpsd`, `gnss-bridge`) liefert am Fenster einen Fix nach ~33 s (Logbuch 2026-10-15). Bisher startet sie nur von Hand über `/opt/gnss-test.sh`.

## 1. Ziel
GPS funktioniert auf dem Handy ohne Handgriffe: Fragt eine App GeoClue nach der Position, startet die Kette von selbst. Ist die App fertig, geht die Kette wieder aus. Eine Neuinstallation (`pmbootstrap install`) bringt alles mit.

**Abnahme G.3:**
1. Karten-App (oder `where-am-i`) öffnen → Kette startet → Fix in GeoClue (am Fenster/draußen).
2. App schließen → spätestens nach ~60 s läuft kein Prozess der Kette mehr.
3. Zweiter Start mit gespeicherter Position liefert den Fix mindestens so schnell wie der erste.
4. Neustart des Handys: Ablauf 1–2 funktioniert ohne Eingriff.
5. Strom: Grundlast ohne GPS gleich wie vor G.3 (Kette aus, Chip im Standby); Verbrauch mit GPS gemessen und notiert.

**Nicht Teil:** SUPL, eigene NMEA-Ausgabe der Bridge über den HAL-Rückruf (bleibt leer), A-GNSS über das Modem, Geofencing/Batching, Sensorfusion.

## 2. Befunde (G.2 und Vorversuch 2026-10-15)
- **GeoClue 2.8.2 verbindet sich nur bei Bedarf** mit `nmea-socket` (`/run/gnss-share.sock`): ohne Client keine Verbindung, mit `where-am-i` Verbindung nach dem Start, Trennung sofort beim Ende des Clients (Test-Lauscher, 09:00). Damit taugt der Socket als Ein-/Aus-Schalter.
- **LTO wird genutzt** (`lto2.dat` in `LtoDir`), es fehlte die Näherungsposition. `inject_location` vor `start` (auch ±50 km, 55 km daneben) → Höhe/Azimut sofort, Fix am Fenster nach ~33 s.
- NMEA kommt nur über das Android-Log (`gps.xml` `Log="LOGCAT"`, `LogFacMask="LOG_NMEA"`) an `/dev/socket/logdw`; `logdw-empfaenger.py` filtert `GL_NMEA[0][$…]` und verteilt an Socket-Clients. Der HAL-Rückruf der Bridge bleibt leer, die Bridge wird aber für `init`/`inject_*`/`start`/`stop` gebraucht.
- Ein 5-min-Lauf erzeugt ~2,5 MB Logcat (meist `D`-Zeilen); `lhd` schreibt mit `Log=FILE` weitere Dateilogs, der ausführliche gpsd-Lauf 23 MB/min. `data/` der Chroot wuchs so auf 43 MB.
- `gpsd` meldet „LTO download request“ (`HttpSyncLto="true"`); ob er selbst lädt, ist ungeprüft (DNS aus bionic ohne `netd` vermutlich nicht).
- Die Chroot (`/opt/android-gnss`, ohne `data/` ~24 MB) besteht aus Stock-Blobs (Android 17 `CP3A.261005.002.A1`, erzeugt per `scripts/android-mkroot.py`) plus eigenen NDK-Programmen (`tools/gnss-bridge/`, NDK r27c auf dem Baurechner). Die Dummy-SELinux-Richtlinie (`/opt/gnss-selinux/dummy.pol`) muss nach jedem Neustart geladen werden.

## 3. Design

### 3.1 Paket `gnss-google-oriole` (privat, lokal in pmaports)
Nach dem Muster von `firmware-google-oriole-bt`: `license="proprietary"`, `options="!check !strip !archcheck !tracedeps pmb:cross-native"`, **nie veröffentlichen** (pmaports-Klon wird nicht gepusht). Inhalt:

| Quelle | Ziel |
|---|---|
| `android-gnss-root.tar.gz` (Chroot ohne `data/`, deterministisch gepackt) | `/usr/lib/gnss-oriole/root/` |
| NDK-Programme `gnss-bridge`, `fake-sensorservice`, `preload-exec`, `libgnss-shim.so` (vorgebaut) | in der Chroot unter `vendor/bin` bzw. `vendor/lib64` |
| `gps.xml`, `lhd.conf` (Normalbetrieb: NMEA ins Log, keine Dateilogs) | `vendor/etc/gnss/` der Chroot |
| `dummy.pol` | `/usr/lib/gnss-oriole/dummy.pol` |
| `logdw-empfaenger.py` (erweitert, 3.3) | `/usr/lib/gnss-oriole/` |
| `gnss-oriole-start` (Startskript, 3.2) | `/usr/lib/gnss-oriole/` |
| `gnss-oriole.socket`, `gnss-oriole.service`, `gnss-oriole-lto.service`, `gnss-oriole-lto.timer` | `/usr/lib/systemd/system/` |
| GeoClue-Drop-in `90-oriole-gnss.conf` | `/etc/geoclue/conf.d/` |
| `tmpfiles.d`-Eintrag | `/var/lib/gnss-oriole` (root, 0755) |

Die Chroot bleibt im Paket schreibgeschützt; Laufzeitdaten liegen in `/var/lib/gnss-oriole` (wird in der Chroot als `/data/vendor/gps` eingebunden). Abhängigkeiten: `python3`, `geoclue` (`wget`, `unshare`, `chroot`, `mountpoint` sind auf dem Gerät vorhanden; LTO per `wget`). Socket und Timer werden per `post-install`/systemd-Preset aktiviert. Das Gerätepaket bekommt `gnss-google-oriole` als Abhängigkeit (pkgrel +1), damit es bei `pmbootstrap install` mitkommt.

Bauweg für den Tarball und die NDK-Programme: neues Skript `scripts/export-gnss.sh` (Baurechner) – baut die NDK-Programme, nimmt die Chroot als **Abzug der erprobten `/opt/android-gnss` vom Handy** (einmalig nach `stock/gnss-root.tar`; sie entstand per `android-mkroot.py` plus Handarbeit – Tethering-APEX-Bibliothek, `*service_contexts`, Konfigurationen –, ein Neuaufbau aus den Abbildern wäre fehleranfällig), ersetzt die eigenen Programme und Konfigurationen, packt deterministisch (`--sort=name --mtime=@0 --owner=0 --group=0`, `gzip -n`) und legt alles ins Paketverzeichnis. Wie bei den Firmware-Paketen landen die Blobs damit auch in `patches/pmaports/` (privates Forgejo-Repo).

### 3.2 Ablauf (systemd)
- **`gnss-oriole.socket`:** `ListenStream=/run/gnss-share.sock`, `SocketMode=0666`, `Accept=no`, `WantedBy=sockets.target`. systemd hält den Socket ab dem Systemstart offen.
- **`gnss-oriole.service`:** `ExecStart=/usr/lib/gnss-oriole/gnss-oriole-start`, `Type=simple`, kein `Restart` (die nächste Anfrage startet neu), `KillMode=control-group`, `TimeoutStopSec=15`.
- **Startskript** (Nachfolger von `gnss-test.sh`):
  1. SELinux: `selinuxfs` einhängen, falls nicht vorhanden; Dummy-Richtlinie laden, falls `deny_unknown` ≠ 0.
  2. `logdw-empfaenger.py` starten (übernimmt den Socket von systemd über `LISTEN_FDS`, legt `/dev/socket/logdw` an).
  3. Im eigenen Mount-Namespace (`unshare -m`): `/dev`, `/proc`, `/sys`, `selinuxfs` und `/var/lib/gnss-oriole` → `/data/vendor/gps` in die Chroot einbinden; `vndservicemanager`, `fake-sensorservice`, `lhd` starten; warten, bis `lhd` bereit ist (statt fester 12 s: der Empfänger legt `/run/gnss-oriole/lhd-bereit` an, sobald `lhd` „OnLhReady“ ins Log schreibt; höchstens 20 s); `gpsd` per `preload-exec` mit Shim; `gnss-bridge` mit gespeicherter Position (3.4).
  4. Beendet sich der Empfänger (Leerlauf, 3.3) oder stirbt ein Teil der Kette, stoppt das Skript die Bridge mit `SIGINT` (→ `stop`/`cleanup`, Chip geht über `nstandby` in Standby), danach `gpsd`, `lhd`, `fake-sensorservice`, `vndservicemanager`, und beendet sich (Leerlauf → Code 0, Fehler → Code ≠ 0).

### 3.3 Empfänger (`logdw-empfaenger.py`, erweitert)
- Übernimmt den lauschenden Socket per `LISTEN_FDS` (Rückfall: selbst anlegen wie bisher, für Handbetrieb).
- **Leerlauf:** Ist 60 s lang kein Client verbunden (gezählt ab dem Start bzw. ab der letzten Trennung), beendet er sich mit Code 0.
- **Journal:** schreibt nur Meldungen ab Priorität `E` auf stdout (→ Journal); NMEA und Rest werden verworfen. Mit Umgebungsvariable `GNSS_LOG=voll` (Drop-in) alles wie bisher.
- **Letzte Position:** bei GGA mit Qualität ≥ 1 höchstens einmal pro Minute `breite länge` atomar nach `/var/lib/gnss-oriole/letzte-position` (temporäre Datei + `rename`).

### 3.4 Startposition
Das Startskript liest `/var/lib/gnss-oriole/letzte-position`; vorhanden → `gnss-bridge … <breite> <länge> 50000`. Fehlt sie, gilt optional `/etc/gnss-oriole.conf` (`ERSATZ_POSITION="breite länge genauigkeit"`), sonst Start ohne Position. Bewusst kein Rückgriff auf GeoClue (wäre ein Kreis: GeoClue fragt gerade uns).

### 3.5 LTO
`gnss-oriole-lto.timer` (täglich, `Persistent=true`, `RandomizedDelaySec=1h`) → `gnss-oriole-lto.service` lädt `http://gllto2.glpals.com/4day/v5/latest/lto2.dat` per `wget` in eine temporäre Datei, prüft die Mindestgröße (> 50 KB) und ersetzt `/var/lib/gnss-oriole/lto2.dat` atomar. Ohne Netz scheitert der Dienst still; der Timer versucht es beim nächsten Mal. Die Datei gilt 4 Tage.

### 3.6 Logs und Diagnose
`gps.xml`: `Log="LOGCAT"`, `LogPriMask="LOG_WARNING"`, `LogFacMask="LOG_NMEA"`. `lhd.conf`: `Log=LOGCAT` statt `FILE` (keine Dateilogs; seine Meldungen braucht der Empfänger für „OnLhReady“, ins Journal geht nur `E`/`F`). Diagnose: Drop-in mit `Environment=GNSS_LOG=voll`: das Startskript nimmt dann `gps-diagnose.xml` (weiter `Log="LOGCAT"`, damit NMEA ankommt, aber `LOG_DEBUG`/`LOG_DEFAULT_FULL`), der Empfänger gibt alles aus, und das Startskript leitet seine Ausgabe nach `/var/lib/gnss-oriole/log/logcat-<Zeit>.txt` statt ins Journal (bis ~23 MB/min).

### 3.7 Notschalter und Übergang
- Aus: `systemctl mask --now gnss-oriole.socket` (GeoClue fällt dann auf WLAN/IP-Ortung zurück).
- Übergang vom Handbetrieb: `/opt/android-gnss`, `/opt/gnss-*`, `/opt/logdw-empfaenger.py` und die alten Logs werden nach erfolgreicher Abnahme entfernt; bis dahin bleibt `/opt/gnss-test.sh` als Rückfall (läuft nicht gleichzeitig mit dem Dienst – Socket-Pfad belegt).

## 4. Tests
1. Paket bauen (`pmbootstrap build --lax gnss-google-oriole`), auf dem Handy installieren (`apk add` aus dem lokalen Repo); Dateien, Units und Socket vorhanden (`systemctl status gnss-oriole.socket` = listening).
2. Ohne Client: keine Kette (`pgrep gpsd` leer) über 5 min.
3. `where-am-i -t 120` am Fenster: Dienst startet, Fix in GeoClue (Genauigkeit < 100 m); danach ≤ 60 s bis alle Prozesse weg sind (`systemctl status gnss-oriole.service` = inactive, Code 0).
4. `letzte-position` geschrieben; zweiter Lauf: Zeit bis zum Fix notieren.
5. Karten-App (Phosh) zeigt GPS-Position; schließen → Kette aus.
6. LTO-Timer einmal von Hand (`systemctl start gnss-oriole-lto.service`): Datei aktualisiert.
7. Neustart: Tests 2–3 ohne Eingriff.
8. Strom: Grundlast mit Display aus ohne GPS (Vergleich vor G.3) und während eines Fix-Laufs (`~/stromlog5d.sh`).
9. Fehlerfall: `lhd` während des Laufs beenden → Dienst endet mit Fehler, nächste Anfrage startet sauber.

## 5. Risiken
- **Socket-Übergabe an Python** (`LISTEN_FDS`) und gleichzeitig `/dev/socket/logdw`: zwei Sockets im selben Prozess – geht mit Threads wie bisher.
- **GeoClue erwartet bei Verbindung sofort Daten?** Bis `gpsd` läuft, vergehen ~20 s ohne NMEA. Falls GeoClue dann trennt, Leerlauf-Zähler beachten (Trennung → 60 s Frist, kein sofortiger Stopp) und ggf. Platzhalter-GGA ohne Fix senden.
- **Chip-Strom nach Stopp:** ob `nstandby` den Chip wirklich in Standby bringt, misst Test 8; falls nicht, Regler-Steuerung im Treiber (eigenes Thema).
- **Paketgröße und Blobs:** ~24 MB proprietäre Dateien im lokalen pmaports-Commit (wie WLAN/BT-Firmware) – nie pushen.
- **SELinux-Dummy-Richtlinie** gilt systemweit bis zum Neustart (alles erlaubt); auf dem Gerät ohne weitere SELinux-Nutzer folgenlos, aber im Blick behalten.
