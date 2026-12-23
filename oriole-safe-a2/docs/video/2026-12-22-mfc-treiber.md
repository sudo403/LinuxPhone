# Videocodec MFC: eigener Treiber (Decoder und Encoder), 2026-12-21/22

**Stand 2026-12-22:** Decoder und Encoder laufen am Handy und sind geprüft, siehe „Ergebnisse am Handy“. Im
Kernelpaket ab r331 (linux-gs101 `v7.3.9-r331`: MIF-Quelle, Decoder, Gerätebaum, Encoder, je ein Commit), Firmware im
privaten Paket `firmware-google-oriole-video`.

## Hardware (aus Androids Kernelquellen)

- MFC v14.2.1, Register 0x1C8D0000, Interrupt SPI 568, zwei SysMMU (0x1C870000/0x1C8A0000), Domäne
  `pd_mfc`, Takt über ACPM (`GS101_CLK_ACPM_DVFS_MFC`), Stufen wie Android 134–664 MHz.
- Eine Firmware (`mfc_fw.bin` aus Googles Vendor-Abbild, privat) läuft auf einem eigenen Kern. Sie
  liegt fest an Adresse 0x10000000, alle Puffer darüber.
- Kann H.264, HEVC, VP9, VP8, MPEG-2, MPEG-4, H.263; 10 Bit bei HEVC und VP9. AV1 macht ein anderer
  Block (BigOcean), der hier nicht vorkommt.

## Warum nicht `s5p-mfc` aus Mainline

Der kennt bis v12 nur den alten Ablauf mit festen Bildpuffern. Die gs101-Firmware bekommt mit jedem
Bild einen Zielpuffer und meldet, welche sie noch als Referenz braucht („dynamic DPB“). Androids
Treiber ist etwa 60 000 Zeilen groß (zwei Kerne, NAL-Warteschlange, DRM, Statistik); übernommen sind
Register, Startablauf, Takttabelle und Fehlerbehandlung, der Rest ist neu (~4700 Zeilen mit Encoder).

## Bewusste Abweichungen von Android

- **Größe des Eingabepuffers** (`CPB_SIZE`): Android rechnet nur den Rest hinter dem Offset, wir ab
  der Pufferadresse (wie `s5p-mfc`). Sonst reicht das Fenster bei langem SEI vor dem ersten Bild nicht.
- **Reine Kopf-Puffer** gibt der Treiber sofort zurück (wie `s5p-mfc`); GStreamer wartet sonst bei
  MPEG-2 ewig.
- **Leerlauf:** nach 1 s ohne Bild sichert die Firmware ihren Zustand und die Domäne geht aus.
  Android macht das nur beim Systemschlaf.
- VP9 mit Größenwechsel ohne Schlüsselbild: Neustart beim nächsten Schlüsselbild.
- **Bitrate ohne Vorgabe:** Android lässt die App wählen (`media_profiles`). Setzt ein Programm keine, nimmt der
  Encoder die Werte aus Androids Kameraprofilen für die Größe: 480p 6, 720p 12, 1080p 22, 2160p 48 Mbit/s bei
  30 Bildern/s, mal (Bildrate + 30)/60. Eine feste Vorgabe wäre für 4K viel zu klein.

## Prüfung in der VM (`tools/mfc-sim/`)

x86-Kernel mit KASAN, Lockdep und kmemleak, „Firmware“ mit libavcodec, Vergleich Bild für Bild mit
Software-Dekodierung:

| Prüfung | Ergebnis |
|---|---|
| `v4l2-compliance` mit Datenstrom | 54/54, 2 Hinweise (kein `CREATE_BUFS`) |
| ffmpeg: H.264 (3 Dateien), HEVC, VP9, VP8, MPEG-2 | bitgleich |
| GStreamer: dieselben, dazu HEVC 10 Bit | bitgleich |
| VP9 10 Bit | 60/60 Bilder; Prüfsumme nur nach Umrechnung verglichen, daher nicht bitgenau belegt |
| Größenwechsel 320×240 → 640×368 → 176×144 → 320×240 | bitgleich (GStreamer, ffmpeg) |
| je 30 Sprünge in H.264, HEVC, VP9 | gut |
| Pause (Sleep/Wakeup), Schlaf beim Dekodieren | bitgleich |
| 4 Streams + 3 abgebrochene gleichzeitig, 3 Runden; Modul neu laden | bitgleich, keine Lecks |
| Firmware antwortet nicht / Ausnahme | Client bekommt Fehler, nächster Lauf geht |

Gefunden und behoben: die ersten drei Punkte unter „Abweichungen“ bzw. unten – Eingabefenster,
Kopf-Puffer, fehlende `CROP`-Ziele bei `S_SELECTION` (ffmpeg zeigte 856 statt 854 Spalten), HEVC als
Vorgabe-Codec (GStreamer sah sonst kein P010).

Nicht prüfbar ohne Handy: ob die echte Firmware startet und dieselben Werte erwartet, Zugriff über die
SysMMU (S2MPU-Zustand), Tempo, Strom.

## Ergebnisse am Handy (2026-12-22, r330)

### Decoder

| Prüfung | Ergebnis |
|---|---|
| `v4l2-compliance` ohne / mit Datenstrom | 48/48, 54/54, je 2 Hinweise (kein `CREATE_BUFS`) |
| H.264, HEVC, VP8, VP9, HEVC 10 Bit, VP9 10 Bit; 1080p60; 4K60 H.264 und HEVC | bitgleich mit Software |
| MPEG-2 | höchstens 2 Stufen Abweichung, ~73 dB (Rundung der IDCT, von der Norm erlaubt) |
| Größenwechsel, 60 Sprünge, beschädigte Ströme, `kill -9`, Tiefschlaf beim Dekodieren | gut, keine SysMMU-Fehler |
| Tempo (Bilder/s) | 1080p: H.264 171, VP9 167; 4K: HEVC 98, HEVC 10 Bit 77, H.264 75 |
| 1080p60 H.264 (Summe der PMIC-Bucks, Bildschirm an) | Leerlauf 1460 mW, MFC 1532 mW, Software 2488 mW |
| 4K60 HEVC (eigene Messreihe) | Leerlauf 1633 mW, MFC 1976 mW, Software 4984 mW |

Nicht geprüft: MPEG-4, H.263, Prüfsumme von HEVC 10 Bit in 4K60 (nur angesehen).

Am Gerät gefunden und behoben: Absturz bei MPEG-2 (Codec-Puffer der Größe 0).

### Encoder (H.264, HEVC, VP8, VP9)

Startwerte aus Android: `2026-12-22-encoder-vorgaben-rea.md`.

| Prüfung | Ergebnis |
|---|---|
| `v4l2-compliance` mit Datenstrom | 54/54, keine Hinweise |
| NV12, NV21, YU12, YV12, RGBX, BGRX, P010; Quelle per DMA-BUF | 34–38 dB bei 20 Mbit/s, Ränder sauber |
| 1–2 B-Bilder, VBR/CBR/CQ, Schlüsselbild auf Wunsch, GOP und Bitrate im Lauf, Drain, Neustart, Ausschnitt | gut |
| Größen 32×32 (HEVC/VP9 64×64) bis 4096×4096, 2160×3840 | gut |
| vier Codecs gleichzeitig, Encoder neben Decoder, `kill -9` | gut |
| Zielpuffer zu klein (4K-Rauschen, CQ 100) | nur dieses Bild fehlt, der Rest bleibt dekodierbar |
| Tiefschlaf beim Kodieren | Datei gleich |
| Tempo (Bilder/s) H.264/HEVC/VP8/VP9 | 1080p 173/179/154/174, 4K 64/79/64/76 |
| Aufnahme 1080p30 | Leerquelle 661 mW, MFC 773 mW, x264 ultrafast 1091 mW |

Am Gerät gefunden und behoben: Nach dem Drain nimmt die Firmware nichts mehr an (Instanz neu öffnen); HEVC und VP9
unter 64 Bildpunkten abgelehnt; Ausschnitt muss auf 16 ausgerichtet sein; getrennter Kopf (`HEADER_MODE_SEPARATE`)
entfernt, weil FFmpeg ihn als eigenes Bild in die Datei schreibt; `NAL_ABORT` ohne auf „bereit“ zu warten (wie Android).

- Bei HEVC 10 Bit setzt die Firmware `pps_cb/cr_qp_offset` −12 wie unter Android: Farben genauer, Helligkeit ~2 dB schlechter.
- GStreamer wählt bei H.264 ohne Vorgabe das Profil Baseline; `video/x-h264,profile=high` angeben.
- FFmpeg kann über V4L2 keine B-Bilder kodieren.

- Bitrate ohne Vorgabe (siehe oben) nachgemessen: 6/12/22/48 Mbit/s je Größe, 83 Mbit/s bei 4096×4096; selbst gesetzte
  Werte bleiben, auch wenn sie der Vorgabe gleichen (`V4L2_CTRL_FLAG_EXECUTE_ON_WRITE`).

### `INIT_BUFFERS` nur einmal je Kopf

Kamen neue Zielpuffer, bevor das erste Bild fertig war, gab der Treiber der Firmware ein zweites `INIT_BUFFERS`; sie
nimmt es je Kopf nur einmal und meldete danach Fehler. FFmpeg traf das bei etwa jedem zehnten Start. Jetzt genau einmal
je Kopf, und `LAST`/`SOURCE_CHANGE` nur, wenn sich `G_FMT` wirklich ändert. Die nachgebaute Firmware in der VM lehnt ein
zweites `INIT_BUFFERS` seitdem auch ab (`t-erst.sh`). Am Handy danach 50 von 50 Starts gleich.

### Durchsicht vor der Veröffentlichung (22.12.)

Eine unabhängige Durchsicht des Treibers brachte zwölf Funde, alle behoben und in der VM und am Handy nachgeprüft
(`tools/mfc-sim/t-neu.sh`, Testprogramm `v4l2-client.c`):

- **Neuer Strom ohne Schließen der Datei** (neue Puffer am Eingang, `STREAMON`): Der Decoder behielt den alten Zustand
  und blieb stehen. Er beginnt jetzt von vorn (`mfc_dec_reset()`).
- **`S_FMT`, `S_SELECTION`, `S_PARM`, `*_CMD`** liefen ohne die Sperre des Kontexts neben den Puffer-Aufrufen.
- **Encoder bei Fehlern:** gab beim Abbruch die falsche Quelle zurück; jetzt nennt die Firmware sie
  (`ENCODED_SOURCE_ADDR`), und das Kodieren wird vor der Rückgabe der Puffer abgebrochen.
- **Nach einem schweren Hardwarefehler** blieb der Prozessor des Codecs eingeschaltet; jetzt stoppt er (`mfc_risc_off()`).
- **B-Bilder** zählten nicht bei der Mindestzahl der Puffer (jetzt B + 2) und konnten mitten im Lauf geändert werden.
- `stop_streaming` wartet auf laufende Arbeit, Größen sind gegen die Grenzen des Codecs geprüft, der Ausschnitt ist
  begrenzt, und der Treiber lässt sich nicht im Betrieb über sysfs abhängen.
- **Zeilenlängen wie Android:** Decoder 64 Bildpunkte (10 Bit: 128 Byte), Encoder 64 Byte, 128 bei drei Ebenen und
  bei 10 Bit.

Danach am Handy: alle Tests dieser Seite erneut bestanden, dazu 26 von 26 Wiederholungen gleich und 10 Bit bitgenau
(roh verglichen, HEVC und VP9 in vier Größen).

### Messfallen

- GStreamer schreibt Bilder in Dateien dicht gepackt und füllt nur am Ende auf; bei 10 Bit weicht zudem die Umrechnung
  von `videoconvert` ab. Bitgenau nur roh vergleichen (`p010-10le`, Zeilenlänge beachten).

- `videoconvert` dithert von sich aus: für Prüfsummen `dither=none chroma-mode=none matrix-mode=none`.
- `fakesink` lässt GStreamer jedes Bild kopieren (90 statt 170 Bilder/s): `fakevideosink` nehmen.
- ffmpegs `psnr`-Filter rechnet Farben um, wenn nur eine Seite als bt709 markiert ist (22 statt 35 dB): rohes YUV vergleichen.

## Anwendungen

- **GStreamer** (Showtime, Snapshot): nimmt `v4l2h264dec` usw. von selbst.
- **FFmpeg, Firefox, mpv:** FFmpegs `*_v4l2m2m`-Decoder geben nur kopierte Bilder aus, Firefox verlangt
  `AV_PIX_FMT_DRM_PRIME`. Dafür der Paket-Fork `ffmpeg` (pmaports-oriole, `forks/ffmpeg`, r107): DMA-BUF-Ausgabe,
  Springen, Größenwechsel, 10 Bit, Formatlisten der Encoder (Qt übergeht sie sonst). Zwei Fehler der Encoder in FFmpeg
  9.1 sind mit behoben: Bilder, deren Breite kein Vielfaches der Zeilenlänge des Treibers ist, waren zerstört
  (PSNR 7 dB), und ein Muxer, der auf Ton wartet, hielt alle vier Ausgabepuffer fest – die Aufnahme blieb stehen
  („All capture buffers returned to userspace“). Nicht möglich: 10 Bit kodieren, Matroska ohne vorherigen Kopf (MP4 geht).

### Firefox (ESR 153)

- Die ESR merkt sich nur den **ersten** Codec, den sie in Hardware dekodiert; jeder andere läuft bis zum Neustart in
  Software (feste Liste `mAcceleratedFormats`). Ab Firefox 164 ist das anders.
- YouTube schickt von sich aus AV1, das kann der MFC nicht (dav1d auf der CPU). `oriole-system` 1.7.0 legt darum
  Voreinstellungen ab (`oriole-video.js`): `media.av1.enabled=false`, `media.mediasource.vp9.enabled=false`. Dann kommt
  H.264, in Hardware (geprüft). VP9-Dateien gehen weiter, Dateien nur in AV1 nicht. Zurück: `about:config`.
- Verbrauch bei 1080p60 H.264 auf dem Bildschirm (Summe der PMIC-Kanäle, je zwei Läufe): Ruhe 505 mW, MFC 1913/1851 mW
  (CPU 149/153 %), Software 2618/2623 mW (247/250 %) – rund 740 mW (28 %) weniger. Verworfene Bilder ähnlich (113–144
  gegen 112–118 von 900): die Darstellung bremst, nicht der Codec.
- **Nachtrag 22.12.:** Diese Werte stammen von einem frischen Profil, in dem uBlock sich noch einrichtete. Der Abstand
  MFC gegen Software ist damit nur ein Anhalt; neu zu messen mit eingelaufenem Profil. Die Video-Ebene in Firefox:
  `docs/phase5/2026-12-22-5f-video-ebene-plan.md`, 6.8.
- Der Rest gegenüber Android liegt am Weg über die GPU. Android legt das Video direkt auf eine Anzeige-Ebene (DPP kann
  YUV); das wäre der nächste große Schritt.

### Snapshot

Mit GSettings `org.gnome.Snapshot enable-hardware-encoding=true` (Vorgabe ab `oriole-camera` 1.1.0) nimmt es
`v4l2h264enc`: 1080p, 65 statt 90 % CPU.

### Plasma Camera

Videos waren unabhängig vom MFC kaputt (26.08.3): Es nahm den Sucherstrom in voller Sensorgröße (4072×3072) und schickte per
Zeitgeber immer dasselbe `QVideoFrame`-Objekt, dessen Zeiten sich in der Warteschlange änderten – doppelte Zeitstempel,
„Failed to write packet“, Datei ohne `moov`. Paket-Fork `plasma-camera` (r102): im Videomodus ein Strom in der Größe
des Videos, jedes Kamerabild einmal mit seiner Aufnahmezeit, Hardware-Encoder statt x264, 30 Bilder/s als Vorgabe.

Hochkant gefilmte Videos lagen quer: `QVideoFrame::setRotation()` ändert nur die Anzeige, der Recorder nimmt die Drehung
aus dem Format des Puffers. Die App übergibt ihre Bilder jetzt in einem eigenen Puffer (`QAbstractVideoBuffer`), dessen
Format die Drehung beim Start der Aufnahme trägt. Die Frontkamera wird nicht gespiegelt aufgenommen (wie Android; viele
Abspieler kennen nur die Drehung). Ton in AAC statt MP3.

Ton fehlte in 4 von 16 ersten Aufnahmen nach dem Start der App (1,8–3,3 s Lücke): Qt Multimedia legt den Aufnahmepuffer
bei PulseAudio nur ein Fragment groß an (`maxlength` = 1024 Abtastwerte), und kommt die App einmal später zum Lesen, wirft
der Server Blöcke weg. In Qt 6.13 ist das noch so. Die App setzt darum beim Start `PULSE_LATENCY_MSEC=50`. Danach waren
24 von 24 Aufnahmen vollständig.

## Abnahme von Kernel r331 im RAM (22.12., 03:41)

Codec aus dem Kernelpaket statt von Hand geladen, FFmpeg r107, bcmdhd 1.2:

| Prüfung | Ergebnis |
|---|---|
| FFmpeg-Decoder H.264 und HEVC, je 13 Läufe | 26 von 26 bitgleich |
| Größenwechsel, 90 Sprünge, Abbrüche, beschädigte Ströme, Neustart ohne Schließen, B-Bilder, volle Zielpuffer | gut |
| FFmpeg-Encoder H.264 und HEVC, fünf Größen, NV12/YUV420P/BGR0 | 51–64 dB (vor r107: ~7 dB bei schmalen Bildern) |
| Tiefschlaf beim Dekodieren und beim Kodieren | bitgleich |
| Aufnahme in Plasma Camera | 1080p H.264 High in Hardware, Ton vollständig |
| WLAN, Mobilfunk, Bluetooth, Kameras, Ton, Sensoren nach dem Tiefschlaf | gehen |

- Messfalle: `videocodectestsink` liest die Bildpuffer ohne Zwischenspeicher der CPU, bei 1080p nur etwa 12 Bilder/s. Der
  Schlaftest mit dem 1080p60-Video läuft damit in die Zeitgrenze (auch mit r330), er braucht das kleine Video.
- Beim ersten Einschlafen nach dem Start meldet der PCI-Kern einmal „State of device not saved by dhdpcie_pm_suspend“.
  Das kommt vom WLAN-Treiber und stand schon mit r328 im Protokoll.

## Einfrieren bei Videos in Schleife (22.12., 08:30–09:05) – Ursache gefunden, behoben in Kernel r332

**Ursache:** Die Firmware erwartet für die Bildpuffer nach jedem Leeren (Flush) lückenlos aufsteigende Nummern ab 0. Der Treiber
übergab die V4L2-Indizes. Hält das Programm beim Leeren noch Bilder fest (Firefox tut das), fehlen Nummern; die Firmware meldet dann
`0x21` („kein freier Puffer“), obwohl nur 3–4 von 20 belegt sind, und verwirft alle Pakete bis zum nächsten Leeren. Android vergibt
eigene Nummern je Puffer, immer die niedrigste freie (`mfc_queue.c`, `__mfc_assign_dpb_index`).

**Korrektur** (linux-gs101 `v7.3.9-r332`, zwei Commits):

1. Puffernummern in der Reihenfolge der ersten Benutzung, nach jedem Leeren neu.
2. Takt wie Android: Bildrate als Median von 15 Zeitstempeln (bis dahin 240 Bilder/s, bleibt über das Leeren erhalten), dazu
   Mindesttakt nach Datenrate und die Zeit der Firmware je Bild.

| Prüfung | alter Treiber (r331) | neuer Treiber |
|---|---|---|
| eigener Client, 3 oder 6 Bilder festgehalten, 6 Runden, zweimal | jedes Mal 1 von 6 Runden kaputt | 0 von 6 |
| Firefox, 1080p60 mit 45 Mbit/s, Neubeginn alle 2 s | 39,9 Bilder/s, Stillstand bis 2,1 s | 57,7 Bilder/s, Lücken 0,6–0,8 s beim Neubeginn |
| Firefox, 1080p60 mit 11 Mbit/s, Neubeginn alle 2 s | 58,8 Bilder/s, Lücken bis 83 ms | 58,5 Bilder/s, Lücken bis 147 ms |
| H.264, HEVC, VP8, VP9, auch 10 Bit: Hardware gegen Software (15 Dateien) | – | bitgleich |
| Encoder H.264, HEVC, VP8: in Hardware und Software dekodiert | – | bitgleich |
| GStreamer, je 30 Sprünge in H.264, HEVC, VP9 | – | gut |
| VM mit KASAN: `schleife`, `neu`, `err`, `res`, `par` | `schleife` bleibt hängen | gut |

Die Firefox-Werte sind je ein Lauf von 12 s; Unterschiede wie 58,8 gegen 58,5 sagen nichts.

**Offen:**

- **Beim Neubeginn sehr datenreicher Videos ruckelt es weiter** (vom Nutzer gesehen; Nutzer 2026-12-22: Nebensache, zurückgestellt). Der Clip beginnt mit Paketen bis über 400 KB. Der
  Decoder braucht dafür 5–7 ms, das nächste Paket kommt aber erst nach rund 30 ms; in dieser Zeit rechnet ein Thread im
  Inhaltsprozess von Firefox etwa 19 ms je Paket. Womit, ist nicht untersucht. Videos mit üblicher Datenrate sind nicht betroffen.
- Abnahme von r332 im RAM (09:13, ohne Ton): 11 von 11 bestanden, Tiefschlaf 3 von 3; WLAN-Verbindung nicht geprüft (kein eingerichtetes
  Netz am Arbeitsplatz). Firefox mit r332: schwerer Clip 57,9, normaler 59,9 Bilder/s. Kaltstart aus Slot b (09:22) beim ersten
  Versuch gut, H.264 und HEVC bitgleich.

**Messfallen:** `t-ff.sh`, `t-err.sh` und `t-seek.sh` brauchen `vids=` bzw. `faults=` als Kernelparameter, sonst prüfen sie nichts und
melden trotzdem `bugs=0`. Die 10-Bit-Vergleiche in der VM weichen mit altem und neuem Treiber gleich ab (Nachbildung, nicht Treiber).
FFmpeg-Encoder in eine `.mkv`-Datei bricht mit altem und neuem Treiber ab und beendet sich nicht („Invalid data found“); `.mp4` und
`.ivf` gehen. Ursache offen.
