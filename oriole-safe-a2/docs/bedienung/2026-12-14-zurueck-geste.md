# Nebenprojekt Bedienung wie Android – Zurück-Geste (Plasma Mobile)

Stand 2026-12-14 22:05. Ziel des Nutzers: Bedienung so leicht wie Android; erster Punkt: **Wischen vom linken oder
rechten Rand zur Mitte = ein Schritt zurück.** Grundlage ist Plasma Mobile 6.8.4 (Nutzerentscheid 2026-12-14,
zusätzlich zu Phosh installiert, Sitzungswahl in phrog).

## Aufbau (Entwurf 1, von Hand installiert, noch nicht im Gerätepaket)
- **KWin-Skript** `oriole-zurueck` (`tools/zurueck/kwin/`, auf dem Handy `~/.local/share/kwin/scripts/oriole-zurueck`,
  `kwinrc` `[Plugins] oriole-zurueckEnabled=true`): `registerTouchScreenEdge(KWin.ElectricLeft/Right, …)` – KWin
  nimmt den Randwisch selbst ab, die App sieht ihn nicht; ruft `org.oriole.Zurueck.Zurueck()` auf.
- **Nutzerdienst** `oriole-zurueck` (`/usr/lib/oriole/oriole-zurueck`, `systemd --user`, Python + py3-evdev + Gio):
  virtuelles Eingabegerät „oriole-zurueck“, sendet `KEY_BACK` (XF86Back), dazu feedbackd `button-pressed`.
- **udev** `/etc/udev/rules.d/70-oriole-uinput.rules`: `/dev/uinput` mit `uaccess` für den Nutzer am Sitz.
- Geprüft: D-Bus-Aufruf → `KEY_BACK` an `event3` (evtest). Offen: Wisch am Gerät durch den Nutzer, Verhalten je App
  (Firefox, Kirigami-Apps, libadwaita-Apps), Rückmeldung beim Ziehen (Pfeil wie Android), Aufnahme ins Gerätepaket.

## Abschalten
`systemctl --user disable --now oriole-zurueck`. Die KWin-Erweiterung (ab Gerät r67) fängt ohne den Dienst nichts ab. Läuft noch das KWin-Skript
(bis r66 oder als Rückfall): `kwriteconfig6 --file kwinrc --group Plugins --key oriole-zurueckEnabled false` und
`busctl --user call org.kde.KWin /KWin org.kde.KWin reconfigure`.

## Entwurf 2 (2026-12-14 22:30): Pfeil-Animation und Haptik wie Android

**Androids Ablauf** (AOSP main, SystemUI `navigationbar/gestural/`: `EdgeBackGestureHandler.java`, `BackPanelController.kt`,
`BackPanel.kt`, `EdgePanelParams.kt`, `res/values/dimens.xml`; `NavigationBarModeGesturalOverlay` config):
- Randzone 30 dp (`config_backGestureInset`), unten 48 dp frei; Start nach 12 dp (`EDGE_SLOP`), Langdruck > 250 ms bricht ab,
  zweiter Finger bricht ab.
- Zustände GONE → ENTRY → ACTIVE ↔ INACTIVE → COMMITTED/FLUNG/CANCELLED. ACTIVE ab 16 dp Zug und `2·dx ≥ |dy|`;
  INACTIVE nach 32 dp Rückweg (frühestens 300 ms nach ENTRY); wieder ACTIVE nach 32 dp Vorwärtsweg.
- Bild: Hintergrund (Rechteck, Eckenradien Rand/fern) mit Pfeil (Chevron, 4 dp Strich). Maße je Zustand (B×H, Ecken,
  Pfeil L×H, Randabstand, Scale): entry 0×48/6/6/8,6×5/4/0,98 – vor Schwelle 51×46/16/20/8×5,6/4/0,98 – aktiv
  48×48/24/24/6,4×7,2/14/1 – gestreckt 60×48/24/24/5,6×8/18/1 (Streckung über 412 dp); Federn je Zustand aus
  `EdgePanelParams.kt`; Panel 105×268 dp, Mitte 64 dp über dem Finger.
- Loslassen: ACTIVE → KEY_BACK, Scale 0,86, Ausblenden nach 80 ms (Feder 1400/1); sonst Abbruch (Breite → 0, Alpha
  450/1); spätestens nach 350 ms weg.
- Haptik: ACTIVE `HapticFeedbackConstants.GESTURE_THRESHOLD_ACTIVATE` → `VibrationEffect.EFFECT_TICK` (MEDIUM);
  INACTIVE `GESTURE_THRESHOLD_DEACTIVATE` → `PRIMITIVE_TICK` × 0,4 (`HapticFeedbackVibrationProvider.java`).

**Pixel-Vibrations-HAL (cs40l25)**, aus dem Stock-Vendor-Abbild `android.hardware.vibrator-impl.cs40l25.so` (llvm-objdump):
- `getSimpleDetails`: Stärken LIGHT/MEDIUM/STRONG = 0,5/0,7/1,0; CLICK → Wellenform 2 × 0,7, TICK → 2 × 0,5,
  HEAVY_CLICK → 2 × 1,0 (alle mit `v_click`), TEXTURE_TICK → 9 × 0,5 (`v_tick`).
- `getPrimitiveDetails`: CLICK 2, THUD 4, SPIN 5, QUICK_RISE 6, SLOW_RISE 7, QUICK_FALL 8, LIGHT_TICK (= Javas
  PRIMITIVE_TICK) 9, LOW_TICK 10. `intensityToVolLevel`: Index 6/8 → `v_long`, 7 → `v_click`, 9 → `v_tick`, sonst `v_click`;
  `vol = round(i·(max−min)) + min` (float, fcvtas).
- `setEffectAmplitude`: `cp_dig_scale = round(−20·log10(vol/100)·8)`; HwApi: `cp_dig_scale` = Effektstärke, `dig_scale` =
  global (für kurze Effekte 0).
- Kalibrierung dieses Geräts (persist `haptics/cs40l25a.cal`): `v_click 5 95`, `v_tick 5 100`, `v_long 5 94`,
  f0 2429555, ReDC 298621, Q 1836836. **Befund nebenbei:** der Chip läuft bei uns mit f0/ReDC/Q-Vorgaben (2514000/327728/
  1769472) und `dig_scale` 80 – Android schreibt die Kalibrierwerte beim Start (offen für E.1).
- Ergebnis: Tick = Wellenform 2, `cp_dig_scale` 69; Rücknahme = Wellenform 9, `cp_dig_scale` 59. Wellenformdauern:
  Platz 2 522 Samples (≈ 11 ms bei 48 kHz), Platz 9 216 (≈ 4,5 ms).

**Umsetzung** (`tools/zurueck/oriole-zurueck`, Python/GTK4/gtk4-layer-shell/pycairo): liest den Finger direkt vom fts
(evdev, uaccess), führt Androids Zustandsautomaten mit obigen Werten, zeichnet das Panel als Overlay (Eingaben gehen
durch) mit Feder-Physik, Haptik über `/sys/class/leds/vibrator` (udev: Gruppe feedbackd), KEY_BACK über uinput.
KWin-Skript reserviert nur noch den Rand (`[ScreenEdges] TouchTarget = 29` logische px = 30 dp bei Skalierung 2,75);
KWins Ecken (40 logische px) bleiben frei. Abweichungen: keine Fling-Erkennung, Pfeil folgt dem Finger vertikal nicht,
feste Farben (Material-3-Grundpalette), INACTIVE→ACTIVE ohne 160-ms-Haltezeit. Pakete dazu: py3-evdev, py3-cairo,
gtk4-layer-shell.

**Abnahme 2026-12-14 (Nutzer am Gerät): […] Offen: Aufnahme ins Gerätepaket (Dienst, udev-Regel,
KWin-Skript, `kwinrc`-Vorgabe, Kalibrierkopie aus persist, Abhängigkeiten py3-evdev/py3-cairo/gtk4-layer-shell) – sobald der
Baurechner erreichbar ist.

## Bildschirmtastatur (2026-12-17, Gerät r66)

KWins Touch-Rand verschluckt jede Berührung, nicht nur den Wisch. Das traf die äußeren Tasten (Q, A, Ü, Ä). Solange die Tastatur offen ist
(`org.kde.kwin.VirtualKeyboard`, `visible`), entlädt der Dienst das KWin-Skript, danach lädt er es wieder. Die Geste erkennt er weiterhin selbst.

Seit Gerät r67 gilt das nur noch für den Rückfall ohne KWin-Erweiterung, siehe nächster Abschnitt.

## Tippen am Rand wie Android (2026-12-17, Gerät r67, `kwin-rand-google-oriole` r0)

Vom Nutzer abgenommen am 2026-12-17. Bis r66 kam Tippen in den äußeren 5 mm bei Apps nicht an. Jetzt entscheidet die KWin-Erweiterung `oriole-rand` (C++, `tools/zurueck/kwin-rand/`) wie
Androids `EdgeBackGestureHandler.onMotionEvent()`:

| Schritt | Regel (AOSP main) |
|---|---|
| Aufsetzen | in den äußeren 30 dp, nicht in den unteren 48 dp; die App bekommt die Berührung sofort |
| Wisch erkannt | waagerecht mehr als senkrecht und mehr als 6 dp (Touch-Slop 8 dp × 0,75) |
| gehört der App | senkrecht mehr als waagerecht und über 6 dp, länger als 250 ms, zweiter Finger |
| nach dem Erkennen | App bekommt `wl_touch.cancel` (Androids `pilferPointers`), alles Weitere geht an den Dienst, bis alle Finger weg sind |

- Den Abbruch macht KWin bei seinen Dreifinger-Gesten genauso (`processFilters(&InputEventFilter::touchCancel)`).
- Die Erweiterung meldet Beginn, Bewegung und Ende per D-Bus gezielt an `org.oriole.Zurueck`. Der Dienst zeichnet, vibriert und sendet `KEY_BACK` wie
  bisher. Läuft er nicht, fängt die Erweiterung nichts ab.
- Nebenwirkungen: Die Geste geht jetzt auch im Querformat (Koordinaten kommen gedreht von KWin), auch in den oberen Ecken, und nicht mehr auf dem
  Sperrbildschirm.
- **Nach jedem KWin-Update neu bauen** (`pkgrel` erhöhen): KWin nimmt nur Erweiterungen mit genau seiner Version an. Bis dahin nimmt der Dienst das
  KWin-Skript wie bis r66; im Journal steht dann „ohne KWin-Erweiterung oriole-rand“.
- Prüfen ohne Finger: `tools/zurueck/rand-test.sh` startet ein eigenes, unsichtbares KWin (auf dem Handy oder am Rechner) und zeigt, was App und
  Dienst bekommen.

Abweichungen von Android: Apps können am Rand keine Ausschlusszonen anmelden (`systemGestureExclusionRects` gibt es unter Wayland nicht). Programme
unter X11 kennen keinen Abbruch, Xwayland macht daraus ein Loslassen: Ein Wisch, der dort auf einem Knopf beginnt, kann ihn auslösen.
