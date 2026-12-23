# Speichertakt-Regler `gs101-mif` und der Kamera-Reset – Stand 2026-11-12 10:25 (Baurechner)

Vorgeschichte: `docs/mif/2026-11-11-mif-regler-stand.md`. Messungen: Logbuch 2026-11-12 (zwei Einträge, der zweite berichtigt den ersten), Beleg `docs/mif/2026-11-12-kamerafolge-resets.log`.

## Ergebnis
- **Der Regler ist nicht die Ursache der Resets.** Der Reset tritt auch auf dem reinen, geflashten r180 auf.
- **Auslöser:** Display aus (DPU/DISP stromlos) **und** Start einer anderen Kamera als der zuletzt benutzten → harter Reset. Mit `gs101_drm.pd_keep=1` (Domänen bleiben an) 90 von 90 Kamerastarts gut, auf r180 und auf r190 mit aktivem Regler. Dieselbe Kamera wiederholt läuft auch ohne `pd_keep` (90 von 90).
- Die zwischenzeitliche Erklärung „hoher Speichertakt bei INT 200 MHz“ war ein Fehlschluss (die guten Läufe waren vor dem Display-Aus fertig).
- **r190** (= r180 + Regler + INT wie Androids `mif_int_map`) bestand: Durchsatz (großer Kern 10220 MiB/s), Kamerafolge 90/90 mit `pd_keep=1`; auf r189: s2idle 6/6, glmark2 973. Leerlaufstrom Regler an/aus (Testmodul, r180): kein messbarer Unterschied.

## Offen
**Nachtrag 2026-11-12 nachmittags: Punkt 1 ist aufgeklärt – Ursache CAM-DVFS (Spannung), siehe `docs/kamera/2026-11-12-kamera-reset-cam-dvfs.md`. „Kamerawechsel“ war ein Scheinmerkmal (GN1 fällt aus, IMX386 nicht).**
1. **Kamera-Reset bei stromlosen Anzeige-Domänen** (eigener Fehler, betrifft den geflashten Stand): Mechanismus finden. Ansätze: `dmesg -w` und `pm_genpd_summary`/`clk_summary` unmittelbar vor dem Start der zweiten Kamera mit und ohne `pd_keep`; welche Takte/Regler/Domänen teilen Anzeige und die drei Sensoren (CSIS-Links, MCLK, I²C-Busse `usi@109000c0/109100c0/109200c0`); was sichert/schreibt `exynos-pd` beim Aus von DPU/DISP zurück (S.3, r167/r176). Nachstellen: Display aus abwarten, `sh /var/tmp/campaar.sh 1 2 3`.
2. **Regler:** Alltagstest r190 (Akku über einen Tag gegen r180); später auf die Hauptlinie `local/e2-aoc` übernehmen.

## Handy
**r190 ist seit 2026-11-12 10:35 geflasht und als Paket installiert** (Ton geprüft). Rückweg: `stock/e2-r180/` flashen und das r180-Paket einspielen.

## Werkzeuge
`scripts/camfolge.sh N` (Kameras 1–3 ohne Pause), `scripts/cameins.sh K N`, `scripts/campaar.sh A B N`, `tools/mifrate`.
