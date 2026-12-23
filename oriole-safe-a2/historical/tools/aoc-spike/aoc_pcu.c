// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 4 (Wegwerf): nur lesend – wie weit kam das Trampolin aus
 * der image_config von aoc.bin? Es schreibt 3 nach PCU+0x819c, wartet auf
 * Bit 2 in PCU+0x2004, schreibt 2, wartet auf Bit 2 in PCU+0x2000, springt
 * nach 0x98001000. PCU = blk_aoc + 0xB00000 (DT pcu-base), dazu SRAM-Anfang.
 */
#include <linux/io.h>
#include <linux/module.h>

#define BLK_AOC		0x19000000UL
#define PCU		(BLK_AOC + 0xb00000UL)

static int __init aoc_pcu_init(void)
{
	void __iomem *pcu = ioremap(PCU, 0x10000);
	void __iomem *sram = ioremap(BLK_AOC, 0x1000);
	int i;

	if (pcu) {
		pr_info("aoc_pcu: PCU+0x819c %08x  +0x2000 %08x  +0x2004 %08x\n",
			readl(pcu + 0x819c), readl(pcu + 0x2000), readl(pcu + 0x2004));
		for (i = 0x8180; i < 0x81c0; i += 16)
			pr_info("aoc_pcu: PCU+%04x: %08x %08x %08x %08x\n", i,
				readl(pcu + i), readl(pcu + i + 4),
				readl(pcu + i + 8), readl(pcu + i + 12));
		iounmap(pcu);
	}
	if (sram) {
		for (i = 0; i < 0x80; i += 16)
			pr_info("aoc_pcu: SRAM+%03x: %08x %08x %08x %08x\n", i,
				readl(sram + i), readl(sram + i + 4),
				readl(sram + i + 8), readl(sram + i + 12));
		iounmap(sram);
	}
	return 0;
}

static void __exit aoc_pcu_exit(void)
{
}

module_init(aoc_pcu_init);
module_exit(aoc_pcu_exit);
MODULE_DESCRIPTION("AoC-Spike: PCU-Fortschritt des Trampolins lesen");
MODULE_LICENSE("GPL");
