# WLAN weckt im Heimnetz ständig (#34) – Ursachen und Behebung

Stand 2026-12-20 23:40. Ausgangslage: Mit WLAN im Schlaf (Vorgabe) schlief das Handy im Heimnetz in einer Stunde nur
13 Minuten und zog 174 mA (Kernel r329). Mit WLAN im Schlaf aus waren es 14 mA. Alle Messungen: `alltag-kabel.sh deep 600 ab`
(Alltagsweg mit Einschlafdienst, Kabelabzug nachgestellt, Lader aus), 10 Minuten, Akkuzähler mit 1 mAh Auflösung.

## Ursachen (in der Reihenfolge, in der sie sichtbar wurden)

1. **Bildschirm ging nach jedem Hintergrund-Wecken an.** PowerDevil schaltet nach dem Aufwachen ein, außer die Weckquelle
   ist ein Zeitgeber, Telefonie oder Netz. „Netz“ heißt: Das Gerät der Weckquelle hat ein `net/`-Unterverzeichnis.
   `wlan0` und `rmnet*` hingen bis Kernel r329 ohne Elterngerät unter `/sys/devices/virtual/net`.
   → bcmdhd-gs101 1.1, cpif-gs101 1.1 (Elterngerät wie Mainline-Treiber), Kernel r330; `oriole-system` 1.5.0 hält die
   Namen fest (`10-oriole-keep-names.link`).
2. **NetworkManager meldete bei jedem Schlaf „ASLEEP“**, Qt und KDE Connect sahen jedes Mal einen Netzwechsel.
   → NetworkManager-Fork r103 (Gesamtzustand bleibt, solange ein Gerät über den Schlaf verbunden bleibt).
3. **Abgebrochene Schlafversuche** (keine Weckquelle gezählt) schalteten den Bildschirm ein.
   → Fork `powerdevil` 6.8.4-r100 (ohne gezählte Weckquelle bleibt der Bildschirm aus, das Aufwachen gilt als dunkel).
4. **KDE Connect** kündigte sich nach jedem Aufwachen neu an (Erkennung beim Einschlafen aus, nach dem Aufwachen an, UDP-Rundruf
   von ~2,2 kB, fragmentiert). Die Firewall von postmarketOS ließ KDE Connect und mDNS nicht herein, also bauten die anderen
   Geräte immer neu Verbindungen auf (1640 SYN in 10 min).
   → `oriole-plasma` 1.2.0 (`/etc/nftables.d/50_kdeconnect.nft`, nur `wlan*`), Fork `kdeconnect` r100 (keine Neuankündigung
   nach dem Aufwachen, Erkennung läuft über den Schlaf weiter).
5. **Ungekoppelte Geräte** (x1, Pixel 10) hielten TCP-Verbindungen zum Handy; ihre Keepalives (KDE Connect: nach 30 s
   Leerlauf, dann alle 10 s) weckten es.
   → Fork `kdeconnect` r101: vor dem Schlaf Verbindungen zu ungekoppelten Geräten schließen, gekoppelte bleiben.
6. **WLAN-Trennung beim schnellen Wiedereinschlafen.** Der Schlaf-Hook schaltete WoWLAN nach jedem Aufwachen 3 s aus
   (Kniff aus S.1b, damit NetworkManager das „Wake-on-LAN-Gerät“ nach dem Aufwachen nicht herunternimmt). Schlief das Handy
   in diesen 3 s wieder ein, sah NetworkManager kein WoWLAN und trennte das WLAN („reason sleeping“), danach Neuaufbau.
   → `oriole-system` 1.6.0: `keep-on-suspend` (aus dem NetworkManager-Fork) auch fürs WLAN, Kniff entfernt.

## Messungen

| Stand | Strom | geschlafen | WLAN-Weckungen |
|---|---|---|---|
| r329, Ausgang (60 min) | 174 mA | 13 von 60 min | ~925/h |
| Kernel r330 | 192 mA | – | jede Phase ~3 s |
| + NetworkManager r103, PowerDevil r100 | 192 mA | – | 1640 SYN an Port 1716 |
| `kdeconnectd` beendet (Gegenprobe) | 36 mA | 592 von 603 s | – |
| Firewall-Regel zur Laufzeit | 119 mA | 403 von 603 s | 25 |
| + kdeconnect r100 | 96 mA | 405 von 600 s | 28, zwei WLAN-Trennungen |
| + kdeconnect r101, oriole-system 1.6.0 | **36 mA** | **591 von 600 s** | **0** |

Der Rest gegenüber 14 mA (WLAN im Schlaf aus, 1 h) liegt im Rahmen der Auflösung einer 10-Minuten-Messung (6 mAh) und
des WLAN-Anteils; eine Nachtmessung mit WLAN an steht in `docs/offene-tests.md`.

## Abweichungen von Android

- KDE Connect gibt es auf Android nicht als Systemdienst; die beiden Änderungen am Fork sind eigene Entscheidungen für ein
  Handy, das alle paar Sekunden schläft. Ungekoppelte Geräte erscheinen nach dem Aufwachen erst mit der nächsten Erkennung
  (z. B. „Aktualisieren“ in KDE Connect).
- Die Firewall-Regel öffnet KDE Connect (1714–1764) und mDNS (5353) nur im WLAN, nicht im Mobilfunk.
