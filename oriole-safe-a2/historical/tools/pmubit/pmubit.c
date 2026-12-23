// SPDX-License-Identifier: GPL-2.0
/*
 * pmubit – Diagnosemodul Pixel 6 (S.2.3 Reststrom): ein PMU-Register über die
 * SMC-Regmap lesen und Bits setzen/löschen. Gedacht für SYSTEM_OPTION (0x3a0c),
 * dessen Bits nur die ACPM-Firmware auswertet (REA 2026-11-13):
 *   Bit 2  Dauer jeder abgeschlossenen Folge ins obere SRAM (0x3f400 + (id*2+richtung)*4)
 *   Bit 3  Wartestellen ohne Zeitgrenze (Firmware hinge statt abzustürzen) – NICHT setzen
 *
 *   insmod pmubit.ko off=0x3a0c maske=4 wert=4
 *   insmod pmubit.ko off=0x3a0c                 nur lesen
 *   insmod pmubit.ko off=0x810 maske=0xff wert=0xfc   Reboot-Modus „Bootloader“ vormerken (für fastboot oem dmesg nach einem Firmware-Absturz)
 *   insmod pmubit.ko off=0x1c00 maske=1 wert=0        Domäne EH aus wie Androids eh_off (wartet auf EH_STATUS), wert=1 wieder an
 *   … atomar=1                                  über den Atomar-Alias (+0xc000/+0x8000)
 *
 * Nur Register, deren Bedeutung aus der Firmware oder Androids Quellen bekannt ist.
 * Das Modul bleibt nicht geladen (init liefert -EAGAIN), der Wert bleibt.
 */
#include <linux/arm-smccc.h>
#include <linux/delay.h>
#include <linux/module.h>
#include <linux/regmap.h>
#include <linux/soc/samsung/exynos-pmu.h>

static unsigned int off, maske, wert, atomar;
module_param(atomar, uint, 0444);
module_param(off, uint, 0444);
module_param(maske, uint, 0444);
module_param(wert, uint, 0444);

static int __init pmubit_init(void)
{
	struct regmap *pmu = exynos_get_pmu_regmap();
	u32 alt = 0, neu = 0;
	int r = 0;

	if (IS_ERR_OR_NULL(pmu))
		return -ENODEV;
	/* erlaubt: SYSTEM_OPTION Bit 2 (Zeitmessung) und SYSIP_DAT0 (Reboot-Modus, 0xfc = Bootloader) */
	if (!((off == 0x3a0c && !(maske & ~0x4)) || (off == 0x810 && !(maske & ~0xff) && !atomar) ||
	      (off == 0x1c00 && !(maske & ~0x1) && !atomar)))
		return -EPERM;
	regmap_read(pmu, off, &alt);
	neu = alt;
	if (maske && atomar) {
		/* Atomar-Alias wie im PMU-Treiber: +0xc000 setzt, +0x8000 löscht das Bit mit der geschriebenen Nummer */
		struct arm_smccc_res res;

		arm_smccc_smc(0x82000504, 0x17460000 + (off | ((wert & 4) ? 0xc000 : 0x8000)), 1, 2, 0, 0, 0, 0, &res);
		r = (int)res.a0;
		regmap_read(pmu, off, &neu);
	} else if (maske) {
		r = regmap_write(pmu, off, (alt & ~maske) | (wert & maske));
		regmap_read(pmu, off, &neu);
		if (off == 0x1c00) {
			u32 st = 0;
			int i;

			for (i = 0; i < 200; i++) {
				regmap_read(pmu, off + 4, &st);
				if ((st & 1) == (wert & 1))
					break;
				udelay(500);
			}
			pr_info("pmubit: EH_STATUS %08x nach %d Abfragen\n", st, i);
		}
	}
	pr_info("pmubit: %04x ist %08x -> %08x (Schreiben: %d)\n", off, alt, neu, r);
	return -EAGAIN;
}
module_init(pmubit_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Pixel 6: Diagnose-Bit in PMU SYSTEM_OPTION setzen");
