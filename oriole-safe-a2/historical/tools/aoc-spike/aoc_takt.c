// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 4 (Wegwerf): die AoC-Takte im APM-Block einschalten und
 * halten, solange das Modul geladen ist. clk_disable_unused schaltet sie ab
 * (kein Linux-Nutzer), damit ist der Busport AoC→APM (LHM_AXI_P_AOCAPM) zu
 * und die erste Mailbox-Anfrage des AoC-Bootloaders (0x17630000) bleibt
 * hängen bzw. bricht beim Lesen vom AP aus ab.
 * Danach nur lesend: Mailbox 0x17630000 und AP↔AoC-Mailbox 0x176A0000.
 */
#include <dt-bindings/clock/google,gs101.h>
#include <linux/clk.h>
#include <linux/clk-provider.h>
#include <linux/delay.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>

static const unsigned int ids[] = {
	CLK_GOUT_APM_LHM_AXI_P_AOCAPM_I_CLK,
	CLK_GOUT_APM_UASC_P_AOCAPM_ACLK,
	CLK_GOUT_APM_UASC_P_AOCAPM_PCLK,
	CLK_GOUT_APM_MAILBOX_APM_AOC_PCLK,
	CLK_GOUT_APM_MAILBOX_AP_AOC_PCLK,
};

static struct clk *clks[ARRAY_SIZE(ids)];

static int lesen;
module_param(lesen, int, 0444);
MODULE_PARM_DESC(lesen, "0 = nur Takte, 1 = + AP-AoC-Mailbox, 2 = + Mailbox 0x17630000");

static void dump(const char *was, phys_addr_t pa)
{
	void __iomem *mb = ioremap(pa, 0x1000);
	int i;

	if (!mb)
		return;
	for (i = 0; i < 0xa0; i += 0x20)
		pr_info("aoc_takt: %s +%03x: %08x %08x %08x %08x %08x %08x %08x %08x\n",
			was, i, readl(mb + i), readl(mb + i + 4), readl(mb + i + 8),
			readl(mb + i + 12), readl(mb + i + 16), readl(mb + i + 20),
			readl(mb + i + 24), readl(mb + i + 28));
	iounmap(mb);
}

static int __init aoc_takt_init(void)
{
	struct of_phandle_args args = { .args_count = 1 };
	int i, ret;

	args.np = of_find_compatible_node(NULL, NULL, "google,gs101-cmu-apm");
	if (!args.np)
		return -ENODEV;

	for (i = 0; i < ARRAY_SIZE(ids); i++) {
		args.args[0] = ids[i];
		clks[i] = of_clk_get_from_provider(&args);
		if (IS_ERR(clks[i])) {
			ret = PTR_ERR(clks[i]);
			clks[i] = NULL;
			goto fehler;
		}
		ret = clk_prepare_enable(clks[i]);
		if (ret) {
			clk_put(clks[i]);
			clks[i] = NULL;
			goto fehler;
		}
		pr_info("aoc_takt: %s an (%lu Hz)\n", __clk_get_name(clks[i]),
			clk_get_rate(clks[i]));
		msleep(200);
	}
	of_node_put(args.np);

	if (lesen >= 1)
		dump("AP-AoC-Mailbox", 0x176a0000);
	if (lesen >= 2)
		dump("Mailbox 0x17630000", 0x17630000);

	return 0;

fehler:
	of_node_put(args.np);
	while (--i >= 0) {
		clk_disable_unprepare(clks[i]);
		clk_put(clks[i]);
	}
	pr_info("aoc_takt: Fehler %d\n", ret);
	return ret;
}

static void __exit aoc_takt_exit(void)
{
	int i;

	for (i = ARRAY_SIZE(ids) - 1; i >= 0; i--) {
		clk_disable_unprepare(clks[i]);
		clk_put(clks[i]);
	}
}

module_init(aoc_takt_init);
module_exit(aoc_takt_exit);
MODULE_DESCRIPTION("AoC-Spike: AoC-Takte im APM-Block einschalten");
MODULE_LICENSE("GPL");
