# Speichertakt (MIF) an die CPU-Last koppeln – Stand und Übergabe (2026-11-11 abends, Laptop x1)

## Worum es geht
Der Bootloader lässt den DRAM-Takt (ACPM-Domäne MIF) auf der kleinsten Stufe 421 MHz. Android hebt ihn mit einem devfreq-Regler nach Buslast an (bis 3172 MHz). Bei uns hob ihn bisher nur das GPU-devfreq mit der GPU-Stufe an; reine CPU-Last lief immer mit dem langsamsten Speicher. Messungen (Logbuch 2026-11-11 20:20–20:30):

| Probe | 421 MHz | 3172 MHz |
|---|---|---|
| 256 MiB kopieren, großer Kern (`scripts/membench.py`) | ~1850 MiB/s | ~10330 MiB/s |
| kleiner Kern | 1425 MiB/s | 5926 MiB/s |
| speicherlastige Probe (`scripts/bench-speicherlast.py`, „dict“) | 5,75 s | 1,26 s |
| zlib (rechenlastig) | 0,42 s | 0,40 s |

Kosten: MIF dauerhaft auf 3172 MHz im Leerlauf (wach, Display aus, Lader aus) **+54 mA** (Mittel 355 gegen 301 mA, 4 Wechsel je 40 s, `scripts/mif-strom.sh`). Der Takt muss also nach der Last sofort wieder herunter.

## Lösung: `gs101-mif`
- Quelle: `tools/mifgov/gs101-mif.c` (+ `gs101-mif.h`); dieselbe Datei liegt im Kernel unter `drivers/soc/samsung/gs101-mif.c` bzw. `include/linux/soc/samsung/gs101-mif.h`. Als externes Modul baubar (`tools/mifgov/Makefile`, `-DGS101_MIF_EXTERN`) zum Abstimmen auf dem laufenden Handy.
- Sammelt Anforderungen (`gs101_mif_anfordern(quelle, kHz)`, größte gewinnt) und setzt den Takt über `clk-acpm` (`/firmware/power-management`, Index 0).
- **CPU-Seite:** tastet die Auslastung je Kern ab (`get_cpu_idle_time_us`); ab 60 % eines Kerns im Fenster 3172 MHz, ab 30 % 2028 MHz, ab 15 % 1352 MHz; anheben sofort, absenken nach 4 ruhigen Fenstern (40 ms). Angestoßen wird die Abtastung von einem Frequenzanstieg eines CPU-Clusters (cpufreq-Übergang, Treiber `cpufreq-dt` + schedutil), dazu ein Rückfall-Zeitgeber alle 250 ms. (Ein aufschiebbarer Zeitgeber taugte nicht: Er feuert auf einem schlafenden Kern nicht, während ein anderer rechnet – Last auf den großen Kernen wurde verpasst.)
- **GPU-Seite:** `panfrost_devfreq` setzt MIF nicht mehr selbst, sondern meldet den Bedarf der GPU-Stufe.
- Vor dem Suspend gilt 421 MHz (Androids `suspend_freq`).
- Schalter unter `/sys/module/gs101_mif/parameters/`: `cpu` (0 = CPU-Kopplung aus, auch als `gs101_mif.cpu=0` auf der Kernel-Zeile), `hoch`/`mittel`/`niedrig`/`halten`; nur lesen: `stand`, `zahl_hoch`/`_mittel`/`_niedrig`/`_setzen`/`_fehler`.

## Ergebnis mit dem Testmodul (auf dem geflashten r180, 20:43)
- Ohne Zutun: großer Kern 10331 MiB/s, mittlerer 9448, kleiner 5902; „dict“ 1,27 s. Eine Sekunde nach der Last steht MIF wieder auf 421 MHz. 20 s Leerlauf (Display aus): keine einzige Anhebung.
- Einschränkung des Testmoduls: Auf r180 setzt panfrost MIF noch selbst; beide können sich überschreiben. Erst r189 führt beides zusammen.

## Wo was liegt
- Kernel: Baurechner `linux-k4`, Zweig **`mif-last`** (ab `s3-aufwach` = r180), Commit `2e5be875f`.
- pmaports: Baurechner, Zweig **`local/mif`** (ab `b85528abd0` = r180), Commit `4c276324e3`: Patch `0094-soc-samsung-gs101-mif.patch`, **pkgrel 189**. Bewusst ohne die deep-Patches 0090–0093 von r188 (Zweig `local/e2-aoc`). Export des einen Commits: `patches/pmaports-mif/` (nicht in der fortlaufenden Reihe `patches/pmaports/`, weil Seitenzweig).
- Paket: Baurechner `stock/mif-r189/linux-postmarketos-gs101-7.3-r189.apk` (gebaut 20:46, **ungetestet**; Abbilder entstehen erst beim `apk add` auf dem Handy).
- Werkzeuge: `tools/mifrate` (Takte von Hand setzen), `scripts/acpm-mifwatch.py` (Takt der Firmware beobachten), `scripts/mif-strom.sh`, `scripts/mifgov-strom.sh` (Strommessungen), `scripts/membench.py`, `scripts/bench-speicherlast.py`.

**Fortsetzung 2026-11-12: `docs/mif/2026-11-12-mif-kamera-reset.md` – r189 setzt beim Kamerastart zurück, INT muss mitgeführt werden (r190), ein seltener Reset ist noch offen.**

## Nächste Schritte (am PC)
1. `git pull`; Handy anschließen. Ergebnis der letzten Messung ansehen: `/var/tmp/mif-strom.log` auf dem Handy (Abschnitt „MIF-Regler an/aus im Leerlauf“, lief beim Abbruch noch; falls das Handy inzwischen neu gestartet wurde, ist das Testmodul weg, die Datei bleibt).
2. r189 aufs Handy (`apk add --no-network --allow-untrusted`), `/boot`-Abbilder nach `stock/mif-r189/` sichern, `reboot bootloader`, RAM-Boot (`fastboot stage vendor_boot.img && fastboot boot boot.img`).
3. Prüfen: `dmesg | grep gs101-mif` („Speichertakt 421000 kHz, CPU-Kopplung an“); `cat /sys/module/gs101_mif/parameters/stand`; `membench.py`/`bench-speicherlast.py` ohne Handgriff; Display an + GPU-Last (glmark2 in offener SSH-Sitzung): `stand` zeigt `gpu …`, Wert vorher/nachher mit r180 vergleichen (glmark2 zuletzt 853–1088); Leerlauf Display an (Phosh): wie oft wird angehoben (`zahl_*` über 60 s), Strom mit `mifgov-strom.sh` (Regler an/aus).
4. Schlaf: `scripts/aufwach-loop.sh 6` (s2idle) – MIF muss vor dem Schlaf auf 421 MHz stehen (`acpm-mifwatch.py` bzw. `stand` zeigt „Schlaf“ nur währenddessen), WLAN/Schreibprobe ok; Kameras 1/2/3, Ton.
5. Wenn alles gut: Freigabe zum Flashen einholen, danach Alltagstest (Akku über einen Tag gegen r180). Bei Bedarf Schwellen anpassen (z. B. `niedrig` höher, falls Phosh im Leerlauf zu oft anhebt).
6. Später: den Commit auf die Hauptlinie (`local/e2-aoc`, r188+) übernehmen und `patches/pmaports/` wieder fortlaufend exportieren; INT wie Android mitziehen (`mif_int_map`) prüfen.
