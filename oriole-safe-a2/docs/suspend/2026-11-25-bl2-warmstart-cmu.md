# BL2-Warmstart nach deep: welche CMU-Werte verloren gehen (2026-11-25)

Nur gelesen (Gerät per `/dev/mem` an CMU_PERIC0/1 und CMU_TOP, Quellen und Dekompilate). Anlass: Touch-SPI hing nach deep (r261).

## Mechanismus
- Beim Aufwachen aus SYS_SLEEP läuft der **BL2 als Warmstart** und richtet die CMUs neu ein (CMU-Init `FUN_000034ec` mit Unterfunktionen, `quellen/abl-rea/bl2-dekomp.c` :1495–1690, im Hauptablauf ohne Bedingung :2847). Der **ABL läuft dabei nicht**.
- Werte, die nach dem BL2 noch der ABL oder Linux verstellt hat, stehen nach deep also auf dem BL2-Wert. Der Mainline-Taktbaum merkt das nicht (Raten im Cache, `clk_set_rate` bricht bei gleicher gerundeter Rate ab). Android liest jede vclk-Rate per cal-if aus der Hardware (`CLK_GET_RATE_NOCACHE`, `clk/gs/composite.c:1627`) und rechnet Abhängiges neu.
- Androids `save_sleep` (`flexpmu_cal_system_gs101.h`) sichert davon nichts: in CMU_TOP nur 0x800, 0x810, 0x850, 0x3004–0x3020; in PERIC nur USER-Muxe und Q-Channels.

## Betroffen (gemessen) und Abhilfe
| Register | Kaltstart | nach deep | Folge | Abhilfe |
|---|---|---|---|---|
| CMU_PERIC0/1 USI-/I3C-Teiler 0x1800–0x1834 / 0x1800–0x1818 | von Linux gesetzt (z. B. USI11 9 = 40 MHz, USI13 1) | 0 (BL2 :1627–1637, :1660 ff.) | Touch-SPI 399 statt 40 MHz → hängt; Verstärker-SPI doppelt so schnell | r262: in `gs101-sleep.c` gesichert und nach `exit_sleep` zurückgeschrieben |
| CMU_TOP `CLK_CON_DIV_CLKCMU_HSI2_UFS_EMBD` 0x18a4 | 3 = ÷4, 133,2 MHz (ABL `abl-dekomp.c:57690-57691`) | 2 = ÷3, 177,7 MHz (BL2 :1504) | ufs-exynos rechnet Zeitwerte nur beim Probe (`ufs-exynos.c:579`) – nach deep 25 % zu kurz (COMP_CLK_PERIOD, RX/TX_CLK_PRD, Line-Reset-Zeiten, Aggregationszeit); Fehler bisher nicht beobachtet | r264: ebenso gesichert (Androids Kaltstart-Zustand) |

## Nicht betroffen bzw. gedeckt
- CMU_TOP sonst: über deep gleich bis auf DVFS-Register (G3D_BUSD/GLB, TPU_TPUCTL, CSIS_BUS) – die setzen Firmware/ACPM, Linux fordert sie bei Bedarf neu an.
- Abgleich aller BL2-CMU-Init-Zuweisungen gegen die ABL-Schreibzugriffe (Liste `2026-11-25-bl2-cmu-init-liste.txt`): außer dem UFS-Teiler nur USB20_REF-Mux in CMU_HSI0 (Linux schreibt CMU_HSI0 über Runtime-PM der Domäne selbst zurück) und USI-Takte für Titan M2/eSIM (USI10, USI14, USI6 – in Linux ungenutzt, ohnehin gesichert).
- Nur vom ABL geschriebene SYSREG-Werte: UFS-Sharability (`ufs-exynos` schreibt sie im Resume), USI SW_CONF (`exynos-usi` im Resume und SPI-Runtime-Resume), SYSREG_HSI0 +0x700 (Bedeutung unklar, USB ohne `dma-coherent`).
- Unklar: Rücksetzwerte (nicht in den Quellen), Pegel von GPA1[6] für den USB20_REF-Mux, wer die DVFS-Register nach deep setzt (BL2-ECT-Tabelle „dvfs to boot freq.“ oder ACPM).

## Werkzeuge
- `scripts/peric-teiler.py` – PERIC-Teiler Hardware gegen Linux-Cache.
- `scripts/cmutop-roh.py` – 150 CMU_TOP-Register roh (frisch gegen nach deep vergleichen).
- **Nicht** `clk_summary` lesen, um Takte zu prüfen: es berechnet die Teilbäume unter den NOCACHE-PLLs neu und verändert damit, was der nächste `clk_set_rate` tut.
