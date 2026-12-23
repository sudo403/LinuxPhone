// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 4 (Wegwerf): nur lesend – kam der AoC-Bootloader bis zu
 * seiner ersten Mailbox-Anfrage? Der Bootloader in aoc.bin (0x98001000, per
 * REA/Ghidra zerlegt) schaltet die MMU ein und schreibt dann an AoC-Adresse
 * 0xDE030000 (Seitentabelle: 0xC0000000+ → 0x80000000+, IOMMU-Eintrag
 * 0x9E000000 → AP 0x17600000, also AP 0x17630000):
 *   +0x24 = 0xffffffff, +0x80 = 0x08ab0080, +0x84 = 0x312, +0x40 = 1,
 *   danach Warten auf Bit 0 in +0x2c.
 * Stehen SR0/SR1 auf diesen Werten, lief der AoC bis dahin.
 */
#include <linux/io.h>
#include <linux/module.h>

#define MB	0x17630000UL

static int __init aoc_mb_init(void)
{
	void __iomem *mb = ioremap(MB, 0x1000);
	int i;

	if (!mb)
		return 0;
	for (i = 0; i < 0x100; i += 0x20)
		pr_info("aoc_mb: +%03x: %08x %08x %08x %08x %08x %08x %08x %08x\n",
			i, readl(mb + i), readl(mb + i + 4), readl(mb + i + 8),
			readl(mb + i + 12), readl(mb + i + 16), readl(mb + i + 20),
			readl(mb + i + 24), readl(mb + i + 28));
	iounmap(mb);
	return 0;
}

static void __exit aoc_mb_exit(void)
{
}

module_init(aoc_mb_init);
module_exit(aoc_mb_exit);
MODULE_DESCRIPTION("AoC-Spike: Mailbox des AoC-Bootloaders nur lesend ansehen");
MODULE_LICENSE("GPL");
