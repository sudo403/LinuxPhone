// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 3 (Wegwerf): antwortet der GSA über seine Mailbox?
 * Ablauf wie Androids gsa_mbox.c (exec_mbox_cmd_sync_locked), aber per
 * Abfrage statt IRQ (SPI 447 ist in Linux nicht angemeldet): SR0 = Befehl,
 * SR1 = argc, ab SR2 Argumente; INTCR0/INTMR0 Bit 0, INTGR1 = 1; Antwort
 * SR0 = Befehl | 1 << 31, SR1 = Fehler, SR2 = argc, ab SR3 Werte.
 * Nur lesende Befehle: 100 SJTAG_GET_STATUS, 101 SJTAG_GET_CHIP_ID,
 * optional 91 AOC_CMD mit GSA_AOC_GET_STATE (0).
 */
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/jiffies.h>
#include <linux/module.h>

#define GSA_MBOX	0x17c90000
#define MCUCTLR		0x00
#define INTCR0		0x24
#define INTMR0		0x28
#define INTSR0		0x2c
#define INTMSR0		0x30
#define INTGR1		0x40
#define INTMR1		0x48
#define INTSR1		0x4c
#define SR(n)		(0x80 + (n) * 4)

static bool aoc_zustand;
module_param(aoc_zustand, bool, 0444);
MODULE_PARM_DESC(aoc_zustand, "zusätzlich 91 AOC_CMD GET_STATE senden");

static void __iomem *mb;

static void zustand(const char *wann)
{
	pr_info("gsa_probe: %s: MCUCTLR %08x INTMR0 %08x INTSR0 %08x INTMSR0 %08x INTMR1 %08x INTSR1 %08x SR0-3 %08x %08x %08x %08x\n",
		wann, readl(mb + MCUCTLR), readl(mb + INTMR0), readl(mb + INTSR0),
		readl(mb + INTMSR0), readl(mb + INTMR1), readl(mb + INTSR1),
		readl(mb + SR(0)), readl(mb + SR(1)), readl(mb + SR(2)),
		readl(mb + SR(3)));
}

static int befehl(u32 cmd, const u32 *args, u32 argc)
{
	unsigned long ende;
	u32 i, rcmd, err, n;

	writel(cmd, mb + SR(0));
	writel(argc, mb + SR(1));
	for (i = 0; i < argc; i++)
		writel(args[i], mb + SR(i + 2));

	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) & ~1u, mb + INTMR0);
	writel(1, mb + INTGR1);

	ende = jiffies + msecs_to_jiffies(500);
	while (!(readl(mb + INTSR0) & 1)) {
		if (time_after(jiffies, ende)) {
			pr_info("gsa_probe: Befehl %u: keine Antwort (INTSR1 %08x)\n",
				cmd, readl(mb + INTSR1));
			writel(readl(mb + INTMR0) | 1, mb + INTMR0);
			return -ETIMEDOUT;
		}
		usleep_range(100, 200);
	}

	rcmd = readl(mb + SR(0));
	err = readl(mb + SR(1));
	n = readl(mb + SR(2));
	pr_info("gsa_probe: Befehl %u: Antwort cmd %08x err %u argc %u\n",
		cmd, rcmd, err, n);
	for (i = 0; i < n && i < 13; i++)
		pr_info("gsa_probe:   Wert %u = %08x\n", i, readl(mb + SR(i + 3)));

	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) | 1, mb + INTMR0);

	return err;
}

static int __init gsa_probe_init(void)
{
	static const u32 get_state[] = { 0 };	/* GSA_AOC_GET_STATE */

	mb = ioremap(GSA_MBOX, 0x1000);
	if (!mb)
		return -ENOMEM;

	zustand("vorher");
	writel(0xffff, mb + INTMR0);	/* wie Androids Probe: alles maskiert */

	befehl(100, NULL, 0);		/* SJTAG_GET_STATUS */
	befehl(101, NULL, 0);		/* SJTAG_GET_CHIP_ID */
	if (aoc_zustand)
		befehl(91, get_state, 1);	/* AOC_CMD GET_STATE */

	zustand("nachher");
	iounmap(mb);

	return 0;
}

static void __exit gsa_probe_exit(void)
{
}

module_init(gsa_probe_init);
module_exit(gsa_probe_exit);
MODULE_DESCRIPTION("AoC-Spike: GSA-Mailbox-Ping (nur lesende Befehle)");
MODULE_LICENSE("GPL");
