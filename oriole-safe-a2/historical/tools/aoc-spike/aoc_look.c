// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 4 (Wegwerf): nur lesend nachsehen, was der AoC macht –
 * GSA-Zustand (91 GET_STATE), Kontrollblock an Carveout + ipc_offset
 * (Magic 0xA0C00A0C, gm-aoc-ipc aoc_ipc_core_internal.h), Ramdump-Kopf bei
 * Carveout + 32 MiB („AOCDUMP“, aoc_ramdump_regions.h), aoc_req-Quittung.
 * Den gesperrten Body (Carveout + 0 … ipc_offset) nie lesen.
 */
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/jiffies.h>
#include <linux/module.h>

#define GSA_MBOX	0x17c90000
#define INTCR0		0x24
#define INTMR0		0x28
#define INTSR0		0x2c
#define INTGR1		0x40
#define SR(n)		(0x80 + (n) * 4)
#define AOC_REQ		0x175d0000
#define IPC		(0x94000000UL + 0x1400000UL)
#define RAMDUMP		(0x94000000UL + 0x2000000UL)

static void dump(const char *was, void __iomem *p, int n)
{
	int i;

	for (i = 0; i < n; i += 8)
		pr_info("aoc_look: %s +%03x: %08x %08x %08x %08x %08x %08x %08x %08x\n",
			was, i * 4, readl(p + i * 4), readl(p + i * 4 + 4),
			readl(p + i * 4 + 8), readl(p + i * 4 + 12),
			readl(p + i * 4 + 16), readl(p + i * 4 + 20),
			readl(p + i * 4 + 24), readl(p + i * 4 + 28));
}

static int __init aoc_look_init(void)
{
	void __iomem *mb = ioremap(GSA_MBOX, 0x1000);
	void __iomem *req = ioremap(AOC_REQ, 0x1000);
	void __iomem *ipc = ioremap_wc(IPC, 0x1000);
	void __iomem *rd = ioremap_wc(RAMDUMP, 0x1000);
	unsigned long ende;

	if (!mb || !req || !ipc || !rd)
		goto aus;

	writel(91, mb + SR(0));
	writel(1, mb + SR(1));
	writel(0, mb + SR(2));
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) & ~1u, mb + INTMR0);
	writel(1, mb + INTGR1);
	ende = jiffies + msecs_to_jiffies(500);
	while (!(readl(mb + INTSR0) & 1) && time_before(jiffies, ende))
		usleep_range(200, 400);
	pr_info("aoc_look: GSA 91 GET_STATE: cmd %08x err %u argc %u Zustand %u\n",
		readl(mb + SR(0)), readl(mb + SR(1)), readl(mb + SR(2)),
		readl(mb + SR(3)));
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) | 1, mb + INTMR0);

	pr_info("aoc_look: aoc_req %08x Quittung %08x\n", readl(req), readl(req + 0x40));
	dump("IPC", ipc, 32);
	dump("Ramdump", rd, 48);
aus:
	if (rd)
		iounmap(rd);
	if (ipc)
		iounmap(ipc);
	if (req)
		iounmap(req);
	if (mb)
		iounmap(mb);
	return 0;
}

static void __exit aoc_look_exit(void)
{
}

module_init(aoc_look_init);
module_exit(aoc_look_exit);
MODULE_DESCRIPTION("AoC-Spike: AoC-Zustand nur lesend ansehen");
MODULE_LICENSE("GPL");
