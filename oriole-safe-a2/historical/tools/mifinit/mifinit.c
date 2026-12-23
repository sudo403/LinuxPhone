// SPDX-License-Identifier: GPL-2.0
/*
 * mifinit – Diagnosemodul Pixel 6 (S.2.3 Reststrom): holt Androids
 * pmucal_lpm_init (flexpmu_cal_system_gs101.h) von Hand nach, das bei uns nie
 * läuft – nur die Einträge in immer eingeschalteten Blöcken (lpm-cal.h, erzeugt
 * aus Androids Tabelle). Nur zum Testen, nicht für den Alltag.
 *
 *   insmod mifinit.ko was=<Maske>    0 = nur lesen und Abweichungen ausgeben
 *     1  TCXO_DURATION (PMU)            2  SYSREG_MIF0..3 DRCG_EN/MEMCLK
 *     4  CMU_CPUCL0..2, CMU_MISC        8  CMU_TOP/BUS0..2/CORE/MIF0..3
 *     16 SYSREG APM/BUS/CORE/CPUCL0/MISC/PERIC/HSI1/HSI2 (DRCG_EN, MEMCLK, MASK_IRQ0)
 *     32 UFS DRCG, EARLY_WAKEUP_DPU     64 SMC0..3 PwrMgmtMode
 *
 * Das Modul bleibt nicht geladen (init liefert -EAGAIN), die Werte bleiben.
 */
#include <linux/io.h>
#include <linux/module.h>
#include <linux/regmap.h>
#include <linux/soc/samsung/exynos-pmu.h>

#include "lpm-cal.h"

#define PMU	0x17460000
#define CHIPID	0x09845001	/* gs101 B0, Bedingung der SMC-Einträge */

static unsigned int was;
module_param(was, uint, 0444);

static int __init mifinit_init(void)
{
	struct regmap *pmu = exynos_get_pmu_regmap();
	unsigned int i, abw = 0, geschr = 0;

	if (IS_ERR_OR_NULL(pmu))
		return -ENODEV;

	for (i = 0; i < ARRAY_SIZE(lpm); i++) {
		u32 alt = 0, neu, soll;
		void __iomem *va = NULL;

		if (lpm[i].cmask && lpm[i].cval != CHIPID)
			continue;
		if (lpm[i].base == PMU) {
			regmap_read(pmu, lpm[i].off, &alt);
		} else {
			va = ioremap(lpm[i].base + (lpm[i].off & ~0xfff), 0x1000);
			if (!va)
				return -ENOMEM;
			alt = readl(va + (lpm[i].off & 0xfff));
		}
		soll = (alt & ~lpm[i].mask) | (lpm[i].val & lpm[i].mask);
		neu = alt;
		if (alt != soll && (was & lpm[i].g)) {
			if (va)
				writel(soll, va + (lpm[i].off & 0xfff));
			else
				regmap_write(pmu, lpm[i].off, soll);
			if (va)
				neu = readl(va + (lpm[i].off & 0xfff));
			else
				regmap_read(pmu, lpm[i].off, &neu);
			geschr++;
		}
		if (alt != soll) {
			abw++;
			pr_info("mifinit: g%-2u %08x %-40.40s ist %08x soll %08x%s -> %08x\n",
				lpm[i].g, lpm[i].base + lpm[i].off, lpm[i].name, alt, soll,
				(was & lpm[i].g) ? " geschrieben" : "", neu);
		}
		if (va)
			iounmap(va);
	}
	pr_info("mifinit: was=%u, %u Abweichungen von lpm_init, %u geschrieben\n", was, abw, geschr);
	return -EAGAIN;
}
module_init(mifinit_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Pixel 6: Androids lpm_init in immer eingeschalteten Blöcken nachholen (Diagnose)");
