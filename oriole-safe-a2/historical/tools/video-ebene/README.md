# ebene-test – Prüfprogramm für die Video-Ebene (Phase 5f)

Legt ohne KWin RGB- und NV12-Bilder auf die beiden Ebenen von `gs101-drm` und vergleicht die Prüfsumme (CRC), die der DECON über jedes gesendete Bild bildet. Niemand muss auf den Bildschirm schauen: gleiche CRC heißt gleiches Bild. Farben misst es, indem es das einfarbige RGB-Bild mit derselben CRC sucht.

Ablauf am Handy, erwartete Werte und Abbruchkriterien: `docs/phase5/2026-12-22-5f-geraetetests.md`.

## Bauen

Nur Kernel-Schnittstellen, keine Bibliothek außer `libm`. Statisch gebaut läuft es auch unter Alpine (musl), auf dem Handy muss nichts installiert werden:

```sh
aarch64-linux-gnu-gcc -O2 -Wall -static -o /tmp/ebene/ebene-test tools/video-ebene/ebene-test.c -lm
```

Auf einem Alpine-Rechner stattdessen `gcc -O2 -Wall -static -o ebene-test ebene-test.c -lm` mit `gcc musl-dev linux-headers`.

## Aufruf

Als root, mit gestopptem KWin und Einschlafdienst (`systemctl stop oriole-suspend plasma-mobile`, danach `systemctl start plasma-mobile oriole-suspend`): `ebene-test [--hz 60|90] [--crc 1|2] [--heap system] [--ohne-farbkette] TEST[=N] …`. Ohne Angaben zeigt es alle Tests. Rückgabe 0 = alles in Ordnung, 1 = mindestens ein `FEHLER`, 2 = nicht gelaufen.

Das Programm vergleicht vor und nach jedem Test die Fehlerzähler aus debugfs (`dpp1`, `decon`, `ebenen`) und meldet jeden Anstieg als `FEHLER`.

## Die CRC als Messgerät

Der Treiber bildet sie in der DSIMIF, hinter der DSC-Kompression, und gibt sie in debugfs `crc` aus. Vor jedem Lauf probiert das Programm beide Modi und nimmt den empfindlicheren: 1 = Startbit bleibt gesetzt wie bei Android, 2 = zwischen zwei Bildern neu gestartet. Am gs101 taugt nur Modus 2. Er erkennt ein einziges Pixel, das um eine Stufe abweicht. Modus 1 bleibt ab und zu auf dem alten Wert stehen.

Bis Testkernel r932 startete Modus 2 die CRC im Commit neu, bei Flip am Bildstart also mitten im alten Bild. Auf solchen Kerneln stellt das Programm für `flips`, `anaus` und `takte` den Parameter `flip_bei_start` auf 0 und danach zurück. Wird es dabei mit `kill -9` beendet: `echo 1 > /sys/module/gs101_drm/parameters/flip_bei_start`.

Die drei Zahlen der CRC sind keine Farbkanäle: Sie liegt hinter der DSC-Kompression. Mit Farbkurve rechnet der DPP in 10 Bit und rastert auf 8, das Bild ist dann nur bei jedem vierten Wert einfarbig. `lut` zeigt darum jede Kurve um 0 bis 4 Stufen angehoben und bestimmt so den 10-Bit-Wert.

Das Flip-Ereignis kommt am Anfang des Bilds, seine CRC erst am Ende. Wer eine Szene mit `show_scene` zeigt, ohne die CRC zu lesen, darf sie nicht stehen lassen, sonst sind alle folgenden um ein Bild verschoben. Das Programm merkt sich das (`unread`) und liest sie vor der nächsten Messung weg.

Ein Puffer, der noch gezeigt wird, darf nicht einfach freigegeben werden: Der Kernel schaltet dann den CRTC ab, und der nächste Commit scheitert mit EINVAL. `buf_free` wechselt deshalb vorher auf ein schwarzes Bild.

## Was geprüft ist

Am gs101 (Testkernel r932 bis r936, 2026-12-22): alle außer `muster`, `ruhe` und `halten` auch mit Farbkurve und Tiefschlaf.

In einer VM gegen ein umgebautes `vkms` (CRC auf 8 Bit gerundet, Farbkette aus Fixed Matrix und 1D LUT, CRTC nie ohne Ebene) laufen `info`, `crc`, `nv12`, `drehen`, `farben`, `lut`, `kurve`, `flips`, `anaus`, `ruhe` und `halten` ohne Fehler. `fenster`, `muster` und `takte` brauchen `gs101-drm`, `skalieren` und `rand` ebenso (`vkms` kann nicht skalieren). Ob der Treiber alle Szenen bei 60 Hz annimmt, ist mit seinen eigenen Prüf- und Taktfunktionen nachgerechnet.

## KWin verfolgen

`kwin-scanout.py` zeigt mit gdb am laufenden KWin, welche Farbkette es für ein Video verlangt und an welcher Prüfung die Ebene scheitert. Aufruf im Kopf der Datei.
