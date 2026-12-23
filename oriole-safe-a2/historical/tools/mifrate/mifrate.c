// SPDX-License-Identifier: GPL-2.0
/*
 * mifrate – Diagnosemodul Pixel 6 (S.2.3): ACPM-DVFS-Takte MIF und INT lesen und
 * setzen (über den Mainline-Takttreiber clk-acpm, Knoten /firmware/power-management,
 * Indizes GS101_CLK_ACPM_DVFS_MIF = 0, _INT = 1). Nur zum Testen.
 *
 *   insmod mifrate.ko                   nur lesen
 *   insmod mifrate.ko mif=3172000       MIF in kHz setzen (Android: 421000 … 3172000)
 *   insmod mifrate.ko intr=100000       INT in kHz setzen (Android: 100000 … 533000)
 *
 * Das Modul bleibt nicht geladen (init liefert -EAGAIN), die Takte bleiben.
 */
#include <linux/clk.h>
#include <linux/clk-provider.h>
#include <linux/module.h>
#include <linux/of.h>

static unsigned int mif, intr;
module_param(mif, uint, 0444);
module_param(intr, uint, 0444);

static void eins(struct device_node *np, unsigned int id, const char *name, unsigned int khz)
{
	struct of_phandle_args spec = { .np = np, .args_count = 1, .args = { id } };
	struct clk *clk = of_clk_get_from_provider(&spec);
	unsigned long alt;
	int ret = 0;

	if (IS_ERR(clk)) {
		pr_info("mifrate: %s: Takt nicht gefunden (%ld)\n", name, PTR_ERR(clk));
		return;
	}
	alt = clk_get_rate(clk);
	if (khz)
		ret = clk_set_rate(clk, (unsigned long)khz * 1000);
	pr_info("mifrate: %s %lu kHz -> %lu kHz (ret %d)\n", name, alt / 1000,
		clk_get_rate(clk) / 1000, ret);
	clk_put(clk);
}

static int __init mifrate_init(void)
{
	struct device_node *np = of_find_node_by_path("/firmware/power-management");

	if (!np)
		return -ENODEV;
	eins(np, 0, "MIF", mif);
	eins(np, 1, "INT", intr);
	of_node_put(np);
	return -EAGAIN;
}
module_init(mifrate_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Pixel 6: ACPM-DVFS-Takte MIF/INT lesen und setzen (Diagnose)");
