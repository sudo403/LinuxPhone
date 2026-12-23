# Touch-SPI-Störung vom 2026-11-23 – Quellenvergleich mit Android (2026-11-24)

Nur gelesen (Agent, Fable); Kernaussagen zum Fehlerzweig und zur Zeitgrenze von Hand gegengelesen. `K` = `linux-k4`, `A` = `quellen/soc/gs`.
Androids fts-Touch-Treiber liegt nicht in `quellen/` – ein Vergleich der Touch-Treiber war nicht möglich.

## Ergebnis
- **Ursache nicht belegt.** Belegt ist: Der Controller (spi_11, 0x10d40000) schob nach diesem Aufwachen kein Bit mehr, bei funktionierendem Registerzugriff.
- `-EIO` kommt aus `s3c64xx_wait_for_pio` (`K/drivers/spi/spi-s3c64xx.c`): Der RX-Füllstand erreichte die Länge nicht (1 Byte, PIO, ohne DMA/IRQ), Zeitgrenze 10 ms (Android mindestens 100 ms, `A/drivers/spi/spi-s3c64xx.c:687-689`).
- **„TX overrun“ ist Folge, nicht Ursache:** Unser Treiber leerte den FIFO nur im Erfolgsfall; je Fehlversuch blieb ein Byte liegen, nach 64 Versuchen lief der TX-FIFO über. Android meldet im Fehlerfall die Register und leert den FIFO (`A:1102-1103`). **Ab r255 übernommen.**
- Kein Wettlauf des Touch-Treibers: `fts_ts_sleep_work` wartet auf `pm_resume_completion`; ein Transfer vor dem Resume des Controllers gäbe `-ESHUTDOWN`, nicht `-EIO`.
- **Abweichungen von Android, die als Ursache in Frage kommen (Vermutung):**
  1. Android richtet USI bei **jedem Runtime-Resume** des SPI-Controllers neu ein (SW_CONF auf I2C, USI_CON-Reset lösen, SW_CONF auf SPI, `hwinit`; `A:1949-1979`). Bei uns setzt nur `exynos_usi_resume_noirq` USI_CON/SW_CONF, einmal je System-Resume (`K/drivers/soc/samsung/exynos-usi.c:332-337`).
  2. Android meldet den SPI-Controller dem cpupm als beschäftigt (idle-ip), SICD wird dann nicht betreten. Unser SICD kennt keine idle-ip; `in_s2idle` bleibt bis `exynos_cpupm_resume_noirq` gesetzt – ruhen in dem Fenster nach dem USI-Resume alle Kerne, könnte die Firmware noch einmal in SICD gehen und USI11 danach wieder im Reset stehen.
  3. Alternative: IP-Takt per HWACG nicht angefordert (`samsung,clkreq-on` fehlt an usi11).
  4. Pins `default`/`idle` am Controller (Android-DT `ts_spi_*_sleep`) – Abweichung, aber keine Erklärung für diesen Fehler.

## Offen (Korrektur wie Android, noch nicht umgesetzt)
- ~~USI-Neueinrichtung im Runtime-Resume des SPI-Controllers~~ – umgesetzt in r256 (`exynos_usi_reconfigure()`).
- ~~SICD-Fenster schließen~~ – umgesetzt in r257 (CPD/SICD nur bei `idle_should_enter_s2idle()`).

## Beim nächsten Auftreten vor dem Neustart sichern
- Die neue Kernelzeile `CH_CFG … MODE_CFG … CS_REG … STATUS … PACKET_CNT …` (ab r255) und ob die Fehler nach dem FIFO-Leeren von selbst enden.
- `/dev/mem` lesend an 0x10d40000: USI_CON +0xC4, USI_OPTION +0xC8 (**nicht** RX_DATA +0x1C); SW_CONF 0x10c2100c (nur dieses Wort).
- `clk_summary` (Zeilen `peric1_top0_ipclk_4`/`pclk_4`), `power/runtime_status` von `10d40000.spi`, `pinmux-pins` von PERIC1 (10c40000), `/sys/module/exynos_pmu/parameters/gs101_sicd_zahl` und `gs101_s2idle_zahl`, `journalctl -k -b`.
- Entscheidender Test: `10d400c0.usi` vom Treiber `exynos-usi` lösen und wieder binden. Läuft der Bus danach, lag es an USI; sonst am Takt.

## Nachtrag 2026-11-25 06:40 – Ursache gefunden: USI11-Teiler nach deep verloren

- Mit r261 (Touch-Schlafablauf wie ftm5) war die Störung nach jedem deep sofort nachstellbar: erstes Display an nach deep → jeder Touch-Transfer läuft in die Zeitgrenze (`STATUS 00000000`, bei 3 Byte bleiben 2 im TX-FIFO – der Controller schiebt nicht), `fts_system_reset … failed after 3 attempts`. Verstärker-SPI und i2c-5 (gleiche Pin-Bank) liefen.
- Pins (Hardware über debugfs `pins` von PERIC1), Pad-Haltung, SW_CONF und USI-Einrichtung in Ordnung. Ursache: `CLK_CON_DIV_DIV_CLK_PERIC1_USI11_USI` steht nach SYS_SLEEP auf 0 (Hardware gelesen per `/dev/mem`, `scripts/peric-teiler.py`), Linux hält 39,936 MHz im Cache. `clk_set_rate(40 MHz)` rundet auf den Cache-Wert und schreibt nicht – der Controller bekommt 399 MHz und hängt, bis zum Neustart. Zufällig geheilt durch das Lesen von `clk_summary` (rechnet den Teilbaum unter `fout_shared2_pll` neu; der nächste `clk_set_rate` schrieb dann).
- Android sichert diese Teiler ebenfalls nicht (`save_sleep`), liest aber jede vclk-Rate über cal-if aus der Hardware (`CLK_GET_RATE_NOCACHE`, `clk/gs/composite.c:1627`) und setzt sie neu, wenn sie abweicht (`spi-s3c64xx.c:847`). Abhilfe ab Kernel r262: gs101-sleep sichert die 18 USI-/I3C-Teiler von CMU_PERIC0/1 und schreibt sie nach `exit_sleep` zurück.
- Die früheren Hypothesen (USI-Reset im Runtime-Resume, SICD-Fenster, Autosuspend) waren nicht die Ursache; die zugehörigen Änderungen (r256, r257, r260) sind trotzdem Android-gleich und bleiben.
