// SPDX-License-Identifier: GPL-2.0
/*
 * dvfsrate – Diagnosemodul Pixel 6: einen beliebigen ACPM-DVFS-Takt lesen und
 * setzen (Mainline-Treiber clk-acpm, Knoten /firmware/power-management).
 * Indizes: 0 mif, 1 int, 2-4 cpucl0-2, 5 g3d, 6 g3dl2, 7 tpu, 8 intcam,
 * 9 tnr, 10 cam, 11 mfc, 12 disp, 13 bo. Nur zum Testen.
 *
 *   insmod dvfsrate.ko                  alle lesen
 *   insmod dvfsrate.ko id=10 khz=465000 CAM setzen
 *
 * Das Modul bleibt nicht geladen (init liefert -EAGAIN), der Takt bleibt.
 */
#include <linux/clk.h>
#include <linux/clk-provider.h>
#include <linux/module.h>
#include <linux/of.h>

static int id = -1;
static unsigned int khz;
module_param(id, int, 0444);
module_param(khz, uint, 0444);

static const char * const namen[] = {
	"mif", "int", "cpucl0", "cpucl1", "cpucl2", "g3d", "g3dl2", "tpu",
	"intcam", "tnr", "cam", "mfc", "disp", "bo",
};

static void eins(struct device_node *np, unsigned int i, unsigned int neu)
{
	struct of_phandle_args spec = { .np = np, .args_count = 1, .args = { i } };
	struct clk *clk = of_clk_get_from_provider(&spec);
	unsigned long alt;
	int ret = 0;

	if (IS_ERR(clk)) {
		pr_info("dvfsrate: %s: Takt nicht gefunden (%ld)\n", namen[i], PTR_ERR(clk));
		return;
	}
	alt = clk_get_rate(clk);
	if (neu)
		ret = clk_set_rate(clk, (unsigned long)neu * 1000);
	pr_info("dvfsrate: %s %lu kHz -> %lu kHz (ret %d)\n", namen[i], alt / 1000,
		clk_get_rate(clk) / 1000, ret);
	clk_put(clk);
}

static int __init dvfsrate_init(void)
{
	struct device_node *np = of_find_node_by_path("/firmware/power-management");
	unsigned int i;

	if (!np)
		return -ENODEV;
	if (id >= 0 && id < ARRAY_SIZE(namen))
		eins(np, id, khz);
	else
		for (i = 0; i < ARRAY_SIZE(namen); i++)
			eins(np, i, 0);
	of_node_put(np);
	return -EAGAIN;
}
module_init(dvfsrate_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Pixel 6: ACPM-DVFS-Takt lesen und setzen (Diagnose)");
