// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 4 (Wegwerf): einen GSA-AoC-Befehl (Mailbox 91) senden und
 * 10 s lang den Kontrollblock an Carveout + ipc_offset beobachten
 * (Magic 0xA0C00A0C). Erlaubt: 0 GET_STATE, 1 START, 5 RELEASE_RESET.
 * Nie PCU (0x19B00000) lesen – synchronous external abort im GSA-Modus.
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
#define IPC		(0x94000000UL + 0x1400000UL)
#define AOC_MAGIC	0xa0c00a0c

static int cmd;
module_param(cmd, int, 0444);

static int __init aoc_cmd_init(void)
{
	void __iomem *mb, *ipc;
	unsigned long ende;
	u32 v;

	if (cmd != 0 && cmd != 1 && cmd != 5)
		return -EINVAL;
	mb = ioremap(GSA_MBOX, 0x1000);
	ipc = ioremap_wc(IPC, 0x1000);
	if (!mb || !ipc)
		goto aus;

	writel(91, mb + SR(0));
	writel(1, mb + SR(1));
	writel(cmd, mb + SR(2));
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) & ~1u, mb + INTMR0);
	writel(1, mb + INTGR1);
	ende = jiffies + msecs_to_jiffies(5000);
	while (!(readl(mb + INTSR0) & 1) && time_before(jiffies, ende))
		usleep_range(200, 400);
	pr_info("aoc_cmd: 91/%d: cmd %08x err %u argc %u Zustand %u\n", cmd,
		readl(mb + SR(0)), readl(mb + SR(1)), readl(mb + SR(2)),
		readl(mb + SR(3)));
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) | 1, mb + INTMR0);

	ende = jiffies + msecs_to_jiffies(10000);
	do {
		v = readl(ipc);
		if (v != 0x0a0cda7a)
			break;
		msleep(100);
	} while (time_before(jiffies, ende));
	pr_info("aoc_cmd: IPC: %08x %08x %08x %08x %08x %08x %08x %08x%s\n",
		readl(ipc), readl(ipc + 4), readl(ipc + 8), readl(ipc + 12),
		readl(ipc + 16), readl(ipc + 20), readl(ipc + 24), readl(ipc + 28),
		v == AOC_MAGIC ? "  ← AoC-Magic!" : "");
aus:
	if (ipc)
		iounmap(ipc);
	if (mb)
		iounmap(mb);
	return 0;
}

static void __exit aoc_cmd_exit(void)
{
}

module_init(aoc_cmd_init);
module_exit(aoc_cmd_exit);
MODULE_DESCRIPTION("AoC-Spike: GSA-AoC-Befehl senden und Kontrollblock beobachten");
MODULE_LICENSE("GPL");
