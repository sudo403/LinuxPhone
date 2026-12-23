# Ausgeschaltet am Kabel: Ladeanzeige wie Android (2026-12-17, Kernel r315, Gerät r63)

Wer das Handy am Kabel ausschaltet oder im ausgeschalteten Zustand ansteckt, sieht jetzt ein Akkusymbol statt der Oberfläche.

| Bedienung | Wirkung |
|---|---|
| nichts | nach 12 s geht das Display aus, geladen wird weiter |
| Einschalttaste kurz | Anzeige an oder aus |
| Einschalttaste 2 s halten | normaler Start, Oberfläche nach rund 5 s |
| Kabel ab | nach 10 s aus |

## Warum das Handy bisher normal startete

Der Wiederanlauf am Kabel ist gewollt, der Stromchip schaltet bei angelegtem Ladegerät ein. Der Bootloader setzt dann
`androidboot.mode=charger`, aber nur, wenn alles zutrifft (REA des ABL, `FUN_ffff0000f88089c0`):

1. `off-mode-charge` ist an (ist es, `fastboot getvar off-mode-charge`),
2. echter Kaltstart (`RST_STAT` 0xC0000) und Einschaltquelle genau 4 (Ladegerät),
3. **Bit 4 (COLDRST) im Register 0x03 der Uhr ist gelöscht.** Das tut Androids Uhrentreiber beim Ausschalten, unserer nicht,
4. kein Notaus-Zähler, Akku-Messchip nicht zurückgesetzt.

Seit r315 löscht `rtc-s5m` beim Ausschalten WTSR, COLDRST und SMPL wie `s2m_rtc_shutdown`. `CONFIG_BOOT_CONFIG` (r314) macht die Angaben in
`/proc/bootconfig` lesbar.

## Umsetzung

- `tools/lademodus/`: Generator wählt `oriole-laden.target` statt der Oberfläche, `oriole-lademodus` zeichnet. Kerne 1–3 und 5–7 aus wie Android.
- SSH über USB bleibt erreichbar.
- Die Textkonsole malte über das Bild und schob es mit (Nutzer 2026-12-17); sie ist jetzt für die Zeit stillgelegt.
- Abweichungen: normaler Start ohne Neustart, kein Schlaf im Lademodus.
- **Probe ohne Ausschalten:** `touch /var/lib/oriole-lademodus-probe`, neu starten. **Abschalten:** `touch /etc/oriole-lademodus-aus`.

Geprüft: echtes Ausschalten am x1, Anzeige, Frist, Taste kurz, Halten, normaler Start. **Offen:** Anstecken im ausgeschalteten Zustand an einem
Netzteil, Kabel ab, Blick des Nutzers auf die berichtigte Anzeige.
