// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Phase B (Wegwerf, nur lesend): nachsehen, ob der AoC nach dem
 * Start sein IPC-Kontrollblock-Magic (0xA0C00A0C, gm-aoc-ipc) geschrieben hat.
 * Liest die IPC-Region (Carveout + ipc_offset), durchsucht die ersten 256 KiB
 * der Region nach dem Magic und liest den Ramdump-Kopf (Carveout + 32 MiB).
 * Den gesperrten Body (Carveout 0 … ipc_offset) nicht anfassen.
 */
#include <linux/io.h>
#include <linux/module.h>

#define CARVEOUT	0x94000000UL
#define IPC_OFF		0x1400000UL
#define RAMDUMP_OFF	0x2000000UL
#define AOC_MAGIC	0xa0c00a0c

static void dump(const char *was, void __iomem *p, int n)
{
	int i;

	for (i = 0; i < n; i += 8)
		pr_info("aoc_look2: %s +%03x: %08x %08x %08x %08x %08x %08x %08x %08x\n",
			was, i * 4, readl(p + i * 4), readl(p + i * 4 + 4),
			readl(p + i * 4 + 8), readl(p + i * 4 + 12),
			readl(p + i * 4 + 16), readl(p + i * 4 + 20),
			readl(p + i * 4 + 24), readl(p + i * 4 + 28));
}

static int __init aoc_look2_init(void)
{
	void __iomem *ipc = ioremap_wc(CARVEOUT + IPC_OFF, 0x40000);
	void __iomem *rd = ioremap_wc(CARVEOUT + RAMDUMP_OFF, 0x1000);
	int i, gefunden = -1;

	if (!ipc || !rd)
		goto aus;

	dump("IPC-Anfang", ipc, 32);
	for (i = 0; i < 0x40000 / 4; i++) {
		if (readl(ipc + i * 4) == AOC_MAGIC) {
			gefunden = i * 4;
			break;
		}
	}
	if (gefunden >= 0)
		pr_info("aoc_look2: AOC_MAGIC gefunden bei Carveout+0x%lx (ipc+0x%x) ← AoC läuft!\n",
			IPC_OFF + gefunden, gefunden);
	else
		pr_info("aoc_look2: AOC_MAGIC in den ersten 256 KiB der IPC-Region NICHT gefunden\n");
	dump("Ramdump", rd, 16);
aus:
	if (rd)
		iounmap(rd);
	if (ipc)
		iounmap(ipc);
	return 0;
}

static void __exit aoc_look2_exit(void) { }
module_init(aoc_look2_init);
module_exit(aoc_look2_exit);
MODULE_DESCRIPTION("AoC-Spike: IPC-Region nach AOC_MAGIC absuchen (nur lesend)");
MODULE_LICENSE("GPL");
