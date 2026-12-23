# 5f Video-Ebene – Gerätetests Schritt 3 bis 8

Stand: 2026-12-22 05:35, Zweig `video-plane` von linux-gs101 (`6d446ab2c`). Plan: [2026-12-22-5f-video-ebene-plan.md](2026-12-22-5f-video-ebene-plan.md).

Alle Tests laufen ohne Blick auf den Bildschirm: Das Programm `ebene-test` vergleicht die Prüfsumme (CRC) jedes gesendeten Bilds mit der eines RGB-Vergleichsbilds und liest die Fehlerzähler des Treibers.

## Ergebnisse bisher

Testkernel r932 (`f5143aee2`), r934 (`d20c85203`), r935 (`d20c85203` + Kamera) und r936 (`de99c338d` + Kamera), RAM-Start:

| Abschnitt | Ergebnis |
|---|---|
| Schritt 1, 2 (`video_ebene=0`) | bestanden |
| A `crc`, `fenster` | bestanden; Modus 2 erkennt ein Pixel um eine Stufe, Modus 1 taugt nicht |
| B `info`, `nv12`, `--heap system` | bestanden (17/18, der eine Fehler war eine falsche Erwartung im Programm) |
| B `flips`, `anaus` | bestanden: `flips=10000`, `anaus=1000` mit `flip_bei_start=0` (r932), kurz im Normalbetrieb (r934), je 0 falsche Bilder |
| C `skalieren` | bestanden, 12/12 |
| C `drehen` | bestanden, 8/8 (r934, nach `b0e0d67f0`) |
| C `farben` | begrenzt exakt; voll bis 5 Stufen neben der Norm, genau wie Androids Matrix (kein Fehler, `d20c85203`) |
| D ohne Farbkette | bestanden: `ruhe=100`, `halten` mit 5× deep (162 Bilder), je 0 falsche; Sicherheitsregister bleiben 1 |
| E `lut` | auf r936 bestanden (Tabellenformat behoben in `b8f7abc02`): BT.1886 und Gerade höchstens 2 von 1023 daneben. Die zwei „FEHLER“ bei Y 235 waren ein falsches Soll (siehe unten) |
| E `kurve` | auf r936 bestanden, neue Tabellen gelten ab dem ersten Bild |
| E `ruhe`, `halten` mit Farbkette | auf r936 bestanden: `halten=5`, `ruhe=20`, je 0 falsche |
| F deep mit Farbkette | auf r936 bestanden: `ruhe=100`, `halten=165` mit 4× deep, 0 falsche (ein fünfter Versuch brach am WLAN ab, bekannt) |
| G `takte=500`, 90 Hz | bestanden mit `bts=2`: 3000 Commits, 1014× hoch, 507× herunter, 0 Fehler, längster Wechsel 1266 µs; `--hz 90 flips=5000` 90,4/s, 0 falsche. Seit `de99c338d` Vorgabe bei `video_ebene=1` (r936: `--hz 90 flips=500` ohne Schalter, 0 falsche) |
| I.1 (KWin unverändert) | bestanden: 20× Display aus/an, 2× deep, nichts abgelehnt |
| I.2 bis I.5 (KWin mit Ebene) | bestanden auf **r937** (`6d446ab2c`) mit KWin-Fork ab r103, Skalierung 2,75, ohne Eingriffe: Vollbild-Video hochkant und quer (beide Seiten) dauerhaft über L1, 60 Bilder/s, Kurve an, GPU aus. Werte: Plan, 6.7 |
| Nachprüfung r937 (`nv12 rand lut flips=300`, 60 Hz) | **38 ok, 0 Fehler**: gebrochene und überstehende Ausschnitte (`rand`) 10 von 10, Rundungsrauschen einer Kurve angenommen, 300 Bilder ohne ein falsches |
| H | offen |

**Zuerst mit dem neuen Kernel** (`6d446ab2c`, ohne weitere Schalter), zusammen etwa zwei Minuten:

```sh
./ebene-test --hz 60 nv12 rand lut flips=300
```

Erwartet: `rand` 10/10 („wie Quelle …“), ohne „Vergleich taugt nicht“; `nv12` drei Ablehnungen (Bruchteil und ungerader Ausschnitt werden jetzt gerundet); `lut` drei Kurven mit höchstens 4 von 1023 Abweichung, „Rundungsrauschen in Rot und Blau: Bild wie ohne“, vier Ablehnungen; `flips` 0 falsche. Danach KWin mit Skalierung 2,75.

**Weiß mit Kurve ist 1018 bis 1019 statt 1023:** Die fest verdrahtete Matrix liefert für Y 235 nur 1020 (876 · 0x254/0x200 = 1019,7; Y wird vermutlich auf 940 begrenzt, die übrigen Werte passen zu 8 Bit mit wiederholten oberen Bits). Ohne Kurve ergibt das genau 255. Android hat dasselbe Weiß: gleiche Matrix, und seine Tabelle für BT.709 endet ebenfalls erst bei 1024 (`exynos_hdr_lut.h:66-85`). Der Treiber gleicht das nicht aus, `ebene-test` rechnet das Soll jetzt daraus.

**Fehler im Testprogramm bis 2026-12-22 05:00:** Blieb die CRC eines Bilds ungelesen (Szene ohne Messung gezeigt), gehörte ab da jede gelesene CRC zum Bild davor. So wurde bei `halten` und `ruhe` mit Farbkette das Bild mit der Oberfläche allein zum Soll. Das EINVAL kam vom Ausschalten mit Flip-Ereignis aus der Hibernation, das der DRM-Kern ablehnt.

In einer VM gegen ein umgebautes `vkms` laufen alle Tests außer `fenster`, `muster`, `takte`, `skalieren` und `rand`; diese gibt es nur am gs101.

## Übersicht in der Reihenfolge der Ausführung

Schritt 6 steht absichtlich am Schluss der Programmtests, weil er als einziger Takte im laufenden Bild umstellt.

| Nr. | Schritt | Aufruf | KWin | Hänger möglich? |
|---|---|---|---|---|
| A | 3 | `crc`, `fenster` | gestoppt | kaum: neue DECON-Register, die Android genauso benutzt |
| B | 4 | `info`, `nv12`, `anaus`, `flips` | gestoppt | **ja**: erster DMA von L1 (falsche Adresse wäre nur ein SysMMU-Fehler) |
| C | 5 | `farben`, `skalieren`, `rand`, `drehen` | gestoppt | gering: eher Streifen oder `timeouts` |
| D | 7 | `ruhe --ohne-farbkette`, dann deep | gestoppt | **ja**: Registerzugriff bei stromloser Domäne wäre ein Hänger |
| E | 8 | `kurve`, `lut`, `ruhe` | gestoppt | gering, der HDR-Block ist am Gerät beschrieben |
| F | 7/8 | deep mit Farbkette | gestoppt | **ja**, wie D |
| G | 6 | `takte` | gestoppt | gering, einmal bestanden |
| H | 6 | `decon_fifo=7`, `bts=3` | gestoppt | **ja**, beides freiwillig |
| I | 8 | KWin mit Ebene | **läuft**, entsperrt | wie oben, erst nach A bis G |

**Nach einem Hänger** startet der Watchdog den geflashten Kernel, und der wartet auf die PIN. Dann ist das Handy ohne Nutzer nicht mehr per SSH erreichbar. Nachts also nach jedem Abschnitt die Ergebnisse sichern und D bis H nur beginnen, wenn das in Kauf genommen wird.

## Vorbereitung

1. **Programm:** Quelle `tools/video-ebene/ebene-test.c`, fertig gebaut auf dem x1 unter `/tmp/ebene/ebene-test` (statisch, aarch64, läuft unter musl; auf dem Handy nichts installieren). Neu bauen:

   ```sh
   aarch64-linux-gnu-gcc -O2 -Wall -static -o /tmp/ebene/ebene-test tools/video-ebene/ebene-test.c -lm
   ```

   Auf das Handy, als root ausführbar nach `/var/tmp/ebene-test`.

2. **Kernel-Zeile:** Ab Abschnitt B muss `gs101_drm.video_ebene=1` schon beim Laden gelten. `gs101_drm` lädt im Initramfs, `/etc/modprobe.d` der Wurzel wirkt deshalb nicht:

   ```sh
   scripts/bootimg-cmdline.py boot.img boot-ve.img "gs101_drm.video_ebene=1"
   ```

   Kontrolle: `/sys/module/gs101_drm/parameters/video_ebene` = `Y`; im Journal „Video-Ebene angeboten (video_ebene=1, RGB und NV12/NV21)“. Steht dort „nur RGB, L1 fehlt“, passt der Gerätebaum nicht zum Kernel.

3. **Oberfläche stoppen,** auch den Einschlafdienst, sonst legt er das Handy mitten im Test schlafen:

   ```sh
   systemctl stop oriole-suspend plasma-mobile
   ```

4. **Ausgangsstand sichern** (nach jedem Abschnitt wiederholen):

   ```sh
   D=/sys/kernel/debug/gs101-drm
   cat $D/ebenen $D/dpp1 $D/decon; journalctl -k -b | grep -iE "gs101|sysmmu|dpp|decon|L1" | tail -40
   ```

Alle Aufrufe mit `--hz 60`, wo nichts anderes steht. Bei 90 Hz brauchen 1080p auf volle Breite DISP 465 MHz und 4:1 533 MHz; mit `bts` 0 oder 1 (Vorgabe bis r935) lehnt der Treiber das zu Recht ab, das Programm meldet dann „ausgelassen“.

### Was für alle Tests gilt

- **Bestanden:** Rückgabe 0, letzte Zeile „… 0 Fehler“. In der Zeile „Zähler“ stehen `Fehler`, `Recovery`, `Bilder ohne Video`, `EXTRA-IRQs`, `timeouts`, `Starts ohne RUN` und `Seitenfehler` auf 0. „Commits bei laufendem Bild“ darf steigen.
- **Sofort aufhören bei:** „Commit … Connection timed out“ (kein Bildstart), „keine CRC nach dem Bild“, steigenden `timeouts`, `Seitenfehler` oder `EXTRA-IRQs`, „L1 gesperrt“ im Journal, SSH antwortet nicht.
- **Nicht aufhören, nur notieren:** einzelne `FEHLER` mit Farb- oder Lageangabe. Das Bild ist dann falsch, aber die Anzeige läuft.
- **Rückweg:** `systemctl start plasma-mobile oriole-suspend`. Videos zur Laufzeit abschalten: `echo 0 > /sys/module/gs101_drm/parameters/video_ebene`. Ganz zurück: normaler Neustart (nur RAM-Start, nichts geflasht).
- Nach dem Programm ist das Display aus; `ebenen` zeigt den Plan des letzten Bilds, `dpp1` „Zustand aus“ und „Domäne aus“.

## A. Schritt 3 – CRC und zweites Fenster (geht auch mit `video_ebene=0`)

```sh
./ebene-test --hz 60 crc
./ebene-test --hz 60 fenster
```

| Prüfung | Erwartet |
|---|---|
| `crc` | Modus 2: 24 von 24 gleich, alle 13 Proben erkannt, einfarbige Bilder alle unterscheidbar, danach und nach Pausen wieder gleich; „CRC brauchbar, genommen wird Modus 2“. Modus 1 darf durchfallen |
| `fenster` | 6× ok: `USER_DEFINED` = `COPY`; Farbfenster unter dem Loch; darüber; Pixel-Alpha 128 über Grau 200 = 163 bis 165 (Soll 164) |
| `ebenen` danach | „Fenster geschrieben“ größer 0 (jetzt richtig, der Test ändert die Fenster) |
| `decon` | Konflikte 0, Zeitüberschreitungen 0 |

- **Gelingt `crc` mit keinem Modus:** hier aufhören. Alle folgenden Vergleiche hängen daran. Ausgabe und `cat $D/crc` sichern.
- **Bei `FEHLER` in `fenster`:** `echo off > $D/fenster-test` (macht das Programm auch selbst). Schritt 4 geht trotzdem, aber die Fälle „Video unter einem Loch“ sind dann verdächtig.

**Mit laufendem KWin** geht nur die Stichprobe `echo 1 > $D/crc; sleep 5; cat $D/crc; echo 0 > $D/crc`: Es müssen Zeilen „Bild R G B“ erscheinen, solange sich auf dem Bildschirm etwas ändert.

## B. Schritt 4 – erstes Bild über L1

```sh
./ebene-test info
./ebene-test --hz 60 nv12
./ebene-test --hz 60 anaus=20 flips=200     # kurz, dann Zähler ansehen
./ebene-test --hz 60 anaus=1000             # 2000 Bilder, gut 30 s
./ebene-test --hz 60 flips=10000            # knapp 3 min
./ebene-test --hz 60 --heap system nv12 flips=1000   # Puffer von außen wie vom Videocodec
```

| Prüfung | Erwartet |
|---|---|
| `info` | zwei Ebenen, beide mit `XR24 AR24 NV12 NV21`; Eigenschaften `zpos`, `alpha`, `pixel blend mode`, `rotation`, `COLOR_ENCODING`, `COLOR_RANGE` |
| `nv12` Graustufen | Y 16/89/162/235 → 0/85/170/255, je höchstens 1 daneben |
| `nv12` Lage | sieben Vergleiche „Pixel für Pixel“ ok (Ebene 0, Ebene 1, über und unter der Oberfläche, Ebenen vertauscht, Ausschnitt, halbes Alpha) |
| `nv12` Farbe | NV12 und NV21 rot, höchstens 3 neben `fe0000` |
| `nv12` Ablehnung | 3× „abgelehnt“ (zwei Videos, zwei Oberflächen, 5:1 mit ERANGE); bis `de99c338d` auch Bruchteil und ungerade |
| `anaus`, `flips` | 0 falsche Bilder; rund 60 Commits/s; „Abstand über 1,8 Bildern“ nahe 0 |
| `dpp1` danach | Inits = Stopps, `Ruhe` größer 0 nach `anaus`; „Bildenden DMA/DPP“ beide etwa gleich und größer 0; Fehler 0, Recovery 0, kein „gesperrt“ |

Während `flips` läuft (zweite SSH-Sitzung):

| Datei | Erwartet |
|---|---|
| `ebenen` | Fenster 5: Kanal L1, `0,100 bis 1079,705`, FUNC `0x00ff0d02 0x060b060b`; Fenster 4: Kanal L0, `0,0 bis 1079,2399`, FUNC `0x00ff0d02 0x06000600`; Bedarf DISP 286251 kHz (Stufe 310000), MIF 233952 kHz (Stufe 0), INT 155000 kHz |
| `dpp1` | Zustand an; `RDMA_IN_CTRL_0` von L1 `0xff401900` (Format 25 = NV12); `DPP_COM_IO_CON` 2; `CONFIG_ERR_STATUS` 0; Kurve „nie benutzt“ |

Fehlerbilder:

- **„U und V VERTAUSCHT“:** die Codes sind anders herum als in Androids Tabelle. Gegenprobe: `echo 0x18 > $D/dpp1_format_override`, `nv12` noch einmal: NV12 muss dann stimmen (NV21 nicht). Zurück mit `echo 0xffffffff`. Ich drehe die Tabelle dann per Commit.
- **Seitenfehler:** Journal „Video L1 (…): Luma … Chroma …“ sichern, das nennt die betroffene Ebene des Puffers.
- **Mehr als 8 Fehler:** der Treiber sperrt L1 selbst bis zum nächsten Display-Aus. Das ist Absicht.
- **Graustufen nicht erkannt** („mehr als 8 Bit?“): CRC sieht Zwischenstufen. Dann nur `anaus`, `flips`, `ruhe` auswerten, die vergleichen L1 mit sich selbst.

**`muster` nur zur Fehlersuche,** wenn `nv12` schwarz bleibt: Es unterscheidet „Kanal kommt nicht an“ von „Speicher wird falsch gelesen“. Es schreibt vier Register (DPU_DMA 0xF20 bis 0xF2C), die Android nur in einem Testbau benutzt und die bei uns noch nie angefasst wurden – **kann hängen**.

## C. Schritt 5 – Farbe, Skalierer, Drehung

```sh
./ebene-test --hz 60 skalieren rand
./ebene-test --hz 60 drehen
./ebene-test --hz 60 farben
```

| Prüfung | Erwartet |
|---|---|
| `skalieren` | 8× „Fläche und Rand exakt“, nichts ausgelassen |
| `rand` | 10× „wie Quelle …“: Bild ragt über den Bildschirm (KWin bei 2,75: 1081 breit), krumme Ausschnitte; ab `bf89d6061`, vorher „Commit Invalid argument“ |
| `drehen` | 8× „verlangt X, gezeigt: X“ |
| `farben` | sechs Zeilen, größte Abweichung höchstens 1; bei „voll“ gegen Androids Matrix, der Abstand zur Norm (bis 5) wird nur genannt |
| `dpp1` | „Skalierer Satz …“, „× geschrieben“ steigt nur bei neuem Verhältnis |

- **`drehen`:** Vorgabe ist seit `b0e0d67f0` `vg_drehung=2` (wie DRM es meint, am Gerät gemessen). `1` setzt die Bits wie Androids Treiber, dann sind 90° und 270° sowie die Spiegelungen vertauscht.
- **`farben` mit „→?“:** Farbe liegt mehr als 3 Stufen neben dem Soll. Zeile sichern, weitermachen. Dauert dann länger (bis zu 343 Vergleichsbilder je Farbe).
- **`timeouts` oder EXTRA-IRQs beim Skalieren:** zu wenig Takt oder Puffer, weiter mit H (`decon_fifo`), nicht mit G.
- Die **Schärfe** beim Skalieren kann die CRC nicht beurteilen. Das bleibt für den Nutzer.
- **Notschalter:** `vg_skalierer=0`, `vg_drehung=0` unter `/sys/module/gs101_drm/parameters/`.

## D. Schritt 7 – Hibernation, Display aus, deep

**Kann hängen.** Zuerst ohne Farbkette, damit der HDR-Block unberührt bleibt.

```sh
./ebene-test --hz 60 --ohne-farbkette ruhe=10
./ebene-test --hz 60 --ohne-farbkette ruhe=100
```

| Prüfung | Erwartet |
|---|---|
| `ruhe` | „Hibernation 100×: 0 falsche Bilder“, „Display aus/an 100×: 0 falsche Bilder“ |
| `dpp1` | Inits = Stopps, beide um mindestens 200 höher; „Skalierer … × geschrieben“ steigt mit jedem Init (der Reset löscht die Koeffizienten) |
| `ebenen` | „Bilder ohne Video 0“ |

Dass die Domäne wirklich aus war: `pm_genpd_summary` in den Pausen, `dpu` und `disp` = `off-0`. Dazu `--ohne-farbkette halten=20` laufen lassen und dabei mehrmals lesen.

Dann deep mit stehendem Video. Als Dienst, weil SSH im Schlaf abreißt:

```sh
systemd-run --unit=ebene --collect -p StandardOutput=file:/var/tmp/ebene-deep.log \
  /var/tmp/ebene-test --hz 60 --ohne-farbkette halten=600
sleep 10
for i in 1 2 3 4 5; do rtcwake -m no -s 40; systemctl suspend -i; sleep 30; done
cat /sys/power/suspend_stats/success; cat /var/tmp/ebene-deep.log
```

| Prüfung | Erwartet |
|---|---|
| `ebene-deep.log` | je Zyklus eine Zeile „geschlafen … s“, am Ende „… Bilder, 0 falsche“ |
| `suspend_stats/success` | um 5 höher |
| `dpp1` | `MST_SECURITY`, `SLV_SECURITY`, `TZPC` weiter 1; kein „gesperrt: Sicherheitsregister“ |

- **Genau ein falsches Bild direkt nach dem Aufwachen:** Koeffizienten oder Fensterplan kamen zu spät, bitte Nummer und CRC-Zeile melden.
- **„L1 gesperrt (MST …)“:** kein Hänger, Videos gehen über die GPU. Die drei Werte sichern, Abschnitt beenden.
- **Notschalter:** `hibernation=0`; `pd_keep=1` (erst `hibernation` auf 0, dann `pd_keep`).

## E. Schritt 8 – Farbkette ohne KWin

```sh
./ebene-test --hz 60 kurve lut
cat $D/dpp1 | grep Kurve
./ebene-test --hz 60 ruhe=100
```

| Prüfung | Erwartet |
|---|---|
| `kurve` | 18× ok: neun Übergänge, einmal mit einfarbigem Bild und konstanten Tabellen, einmal mit echten Kurven. Bei `FEHLER` steht je Bild da, welche Tabelle wirklich galt |
| `lut` | „Tabelle mit 129 Stützstellen“; Matrix der Farbkette = `COLOR_ENCODING`; drei Kurven, größte Abweichung je höchstens 4 von 1023 (eine Stufe von 8 Bit); „Kurve wieder aus: Bild wie vorher“; „Rundungsrauschen … Bild wie ohne“ (ab `6d446ab2c`); 4× abgelehnt (ungleiches Blau, fallende Kurve, NV12 ohne Matrix, Farbkette auf RGB) |
| `dpp1` | Kurve „aus“ oder „nach Reset offen“, 3× geschrieben oder mehr (nach jedem Reset neu) |
| `dpp1-hdr` während `halten` | COM_CTRL Bit 0 = 1; MOD_CTRL ungleich 0 |
| `ruhe=100` | wie in D, jetzt mit Kurve |

- **Raster:** Mit Kurve rechnet der DPP in 10 Bit und rastert auf 8. Einfarbig wird das Bild nur bei jedem vierten Wert; `lut` hebt die Kurve darum um 0 bis 4 Stufen an und bestimmt so den genauen Wert. „kein gleiches 2×2-Raster“ ist nur eine Auskunft über das Muster, kein Fehler.
- **Nur „steil im Dunkeln“ falsch:** Genauigkeit des Blocks im Dunkeln, die ganze Zeile „Y→gemessen/Soll“ sichern. Kein Abbruch.
- **Alle Kurven gleich der Geraden:** der Block wirkt nicht. Dann bleibt KWin bei der GPU.
- **Notschalter:** `vg_lut=0` (Laufzeit: neue Bilder mit Kurve ablehnen).

## F. deep mit Farbkette

Wie in D, ohne `--ohne-farbkette`, Protokoll nach `/var/tmp/ebene-deep-lut.log`. Gleiche Erwartungen.

## G. Schritt 6 – Takte anfordern

Einmal bestanden (r934). Die Spannung führt die Firmware. Ab `de99c338d` ist `bts` = -1 Vorgabe und heißt mit `video_ebene=1` dasselbe wie 2; auf älteren Kerneln vorher `echo 2 > /sys/module/gs101_drm/parameters/bts`.

```sh
grep Takte $D/ebenen          # DISP 400000 kHz (ohne Anforderung 400000), kein „fehlt noch“
./ebene-test --hz 60 takte=5
grep -A1 Takte $D/ebenen
./ebene-test --hz 60 takte=500   # 3000 Bilder, knapp 1 min
./ebene-test --hz 90 flips=5000
```

Der Takt `disp` wird bei `video_ebene=1` ab dem Laden im Hintergrund gesucht (Journal: „ACPM-Takt DISP gelesen 400000 kHz, ohne Anforderung 400000 kHz“). Mit `video_ebene=0` sucht r932 ihn gar nicht; ab `808308cb1` beginnt die Suche auch, wenn `bts=2` erst zur Laufzeit gesetzt wird.

| Prüfung | Erwartet |
|---|---|
| `takte` | 0 falsche Bilder; bei `bts` 0/1 „ausgelassen“ statt Fehler |
| `DISP-Wechsel` | je Runde etwa 2 hoch und 1 herunter, **0 Fehler**; „längster“ notieren (sollte weit unter 16 000 µs liegen) |
| während `takte` | `ebenen`: DISP wechselt 400000/465000/664000, MIF-Anforderung 0 oder 546000; `/sys/module/gs101_mif/parameters/stand`, Feld `dpu` ebenso |
| danach, Display aus | DISP 400000, MIF-Anforderung 0; `scripts/dvfs-stand.sh`: `disp` wieder wie vor dem Test |
| `flips` mit 90 Hz | rund 90 Commits/s, 0 falsche; `ebenen` DISP 465000 |

- **Abbruch:** `Fehler` größer 0 bei DISP-Wechsel, „DISP … -> … kHz: -…“ im Journal, falsche Bilder.
- **Rückweg:** `echo 1 > …/bts`. Das nächste Bild ohne Video senkt wieder auf 400 MHz.

Zusätzlich mit `bts=2` ein Durchgang deep wie in F; danach `dvfs-stand.sh`: `disp` muss auf dem Stand vor dem Schlaf stehen.

## H. Freiwillig, jeweils einzeln

**`decon_fifo`** (Ausgabepuffer wie Android, 1 = 13 SRAMs, 2 = Urgent, 4 = DTA; wirkt ab der nächsten Einrichtung, das Programm richtet beim Start neu ein). **Kann hängen.**

```sh
for f in 1 3 7; do echo $f > /sys/module/gs101_drm/parameters/decon_fifo
  ./ebene-test --hz 60 crc nv12 skalieren || break; done
./ebene-test --hz 90 flips=5000 takte=200
echo 0 > /sys/module/gs101_drm/parameters/decon_fifo
```

Erwartet: gleiche Ergebnisse wie mit 0. Sinnvoll vor allem, wenn in C oder G `timeouts` auftreten.

**`bts=3`** senkt DISP zusätzlich unter 400 MHz, auch für die Oberfläche allein. **Höchstes Risiko der Liste,** nützt nur dem Stromverbrauch; besser mit Nutzer am Handy.

```sh
echo 3 > /sys/module/gs101_drm/parameters/bts
./ebene-test --hz 60 crc nv12 takte=100 ruhe=20
```

Erwartet: `ebenen` DISP 134000 bei RGB und kleinem Video, 0 Fehler, 0 falsche Bilder. Rückweg `echo 1 > …/bts` und ein neues Bild; bei Streifen Neustart.

## I. Schritt 8 – mit KWin

1. **Nur `video_ebene=1`, KWin unverändert** (geht gesperrt, unbeaufsichtigt): `systemctl start plasma-mobile`. Erwartet: normale Oberfläche, `ebenen` Fenster 5 Kanal L0, Fenster 4 aus; keine „Ebene abgelehnt“-Flut, keine Atomic-Fehler im Journal von `kwin_wayland`. Bildschirmfoto mit `spectacle` und `frame_count` steigt. 20× Display aus/an, 2× deep. Dieser Punkt zählt am meisten: Die Primär-Ebene hat jetzt zusätzliche Eigenschaften.
2. **KWin-Schalter setzen** (Benutzer `user`), dann neu anmelden:

   ```ini
   # ~/.config/systemd/user/plasma-kwin_wayland.service.d/ebene.conf
   [Service]
   Environment=KWIN_USE_OVERLAYS=1 KWIN_DRM_USE_COLOR_PIPELINE=1
   ```

   Kontrolle: `tr '\0' '\n' < /proc/$(pidof kwin_wayland)/environ | grep KWIN_`. Wie der Dienst auf dem Handy heißt, habe ich nicht geprüft (`systemctl --user list-units '*kwin*'`).
3. **Video abspielen,** erst wenn der Bildschirm entsperrt ist (macht der Nutzer). Unter der Sperre zeigt KWin das Video nicht, L1 bleibt dann zu Recht aus. Der Decoder-Puffer muss ohne Kopie ankommen: `mpv --vo=dmabuf-wayland` mit einem `--hwdec` ohne `-copy` (welcher Wert auf dem Handy passt, steht in der Codec-Notiz; hier nicht geprüft). `--hwdec=v4l2m2m-copy` taugt nicht.
   Erwartet: `dpp1` Zustand an, „Bildenden“ steigt mit der Bildrate des Videos, Kurve an; `ebenen` ein Fenster mit Kanal L1.
4. **Bleibt L1 aus:** `echo 0x4 > /sys/module/drm/parameters/debug`, einige Sekunden Video, wieder auf 0; das Journal nennt den Grund („Ebene N abgelehnt: …“ oder „Commit abgelehnt: …“).
5. **Bildschirmfoto taugt hier nicht als Beweis:** `spectacle` lässt KWin das Bild mit der GPU zusammensetzen. Für das wirklich gesendete Bild zählen nur CRC und Zähler.

**Mit dem Nutzer:** Farbeindruck gegen GPU-Ausgabe (`video_ebene` 1 und 0 im Wechsel), Schärfe, Bedienleiste über dem Video, Drehen während der Wiedergabe, Nachtlicht (muss auf GPU wechseln).

**Rückweg:** Datei `ebene.conf` löschen, `systemctl --user daemon-reload`, neu anmelden.

## Offene Fragen, die diese Tests beantworten

| Frage | Test | Schalter, falls anders als angenommen |
|---|---|---|
| CRC stabil, je Bild oder aufsummiert? | **beantwortet:** Modus 2, zwischen zwei Bildern neu gestartet | – |
| CRC trotz mehr als 8 Bit in der Kette brauchbar? | **beantwortet:** ja, Grau und begrenzte Farben exakt | – |
| NV12/NV21-Codes richtig herum? | **beantwortet:** ja | – |
| Drehrichtung bei 90° | **beantwortet:** Hardware dreht im Uhrzeigersinn, dann spiegelt sie am Bildschirm | `vg_drehung` |
| CRC-Neustart am Bildende bei schon angefordertem Shadow-Update? | **beantwortet:** ja (r934, 0 falsche Bilder) | – |
| Reichen vier SRAMs mit Skalierer? | **beantwortet:** ja, auch 1080p bei 90 Hz ohne `timeouts` | – |
| Löscht der DPP-Reset den HDR-Block? | E `ruhe` | Treiber schreibt nach jedem Reset neu |
| Kurve im EOTF-Block genau genug? | ja, höchstens 2 von 1023 daneben (r936) | `vg_lut=0` |
| Sicherheitsregister nach deep mit Video | **beantwortet:** bleiben 1 (D) | – |
| DISP-Wechsel im laufenden Bild? | **beantwortet:** ja, 1521 Wechsel ohne Fehler; unter 400 MHz offen (H) | `bts` |
| DISP-Stand der Firmware nach deep | G, `dvfs-stand.sh` | `bts=1` |
| Nimmt KWin die Farbkette an? | I | `vg_lut=0`, KWin-Variablen weg |
