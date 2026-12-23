// SPDX-License-Identifier: GPL-2.0
/*
 * tmutemp – Diagnosemodul Pixel 6: Temperaturen der SoC-Zonen über die
 * ACPM-Firmware lesen (TMU-Kanal 9 wie Androids acpm_tmu; Zonen wie
 * gs101.dtsi: 0 BIG, 1 MID, 2 LITTLE, 3 G3D, 4 ISP, 5 TPU). Nur zum Testen.
 *
 *   insmod tmutemp.ko            alle Zonen lesen
 *   insmod tmutemp.ko init=1     vorher ACPM_TMU_INIT senden
 *   insmod tmutemp.ko an=1       vorher je Zone tz_control(an)
 *   insmod tmutemp.ko resume=1   vorher ACPM_TMU_RESUME senden (nach deep)
 *
 * Das Modul bleibt nicht geladen (init liefert -EAGAIN).
 */
#include <linux/firmware/samsung/exynos-acpm-protocol.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>

#define TMU_KANAL 9

static int init;
static int an;
static int resume;
module_param(init, int, 0444);
module_param(an, int, 0444);
module_param(resume, int, 0444);

static const char * const zonen[] = { "BIG", "MID", "LITTLE", "G3D", "ISP", "TPU" };

static int __init tmutemp_init(void)
{
	struct device_node *np = of_find_node_by_path("/firmware/power-management");
	struct platform_device *pdev;
	struct acpm_handle *h;
	unsigned int i;
	int ret, temp;

	if (!np)
		return -ENODEV;
	pdev = platform_device_register_simple("tmutemp", -1, NULL, 0);
	if (IS_ERR(pdev)) {
		of_node_put(np);
		return PTR_ERR(pdev);
	}
	h = devm_acpm_get_by_node(&pdev->dev, np);
	of_node_put(np);
	if (IS_ERR(h)) {
		pr_info("tmutemp: kein ACPM-Handle (%ld)\n", PTR_ERR(h));
		goto out;
	}
	if (init) {
		ret = h->ops->tmu.init(h, TMU_KANAL);
		pr_info("tmutemp: ACPM_TMU_INIT ret %d\n", ret);
	}
	if (resume) {
		ret = h->ops->tmu.resume(h, TMU_KANAL);
		pr_info("tmutemp: ACPM_TMU_RESUME ret %d\n", ret);
	}
	for (i = 0; i < ARRAY_SIZE(zonen); i++) {
		if (an) {
			ret = h->ops->tmu.tz_control(h, TMU_KANAL, i, true);
			pr_info("tmutemp: %s tz_control(an) ret %d\n", zonen[i], ret);
		}
		temp = -1;
		ret = h->ops->tmu.read_temp(h, TMU_KANAL, i, &temp);
		pr_info("tmutemp: %s (%u) %d °C (ret %d)\n", zonen[i], i, temp, ret);
	}
out:
	platform_device_unregister(pdev);
	return -EAGAIN;
}
module_init(tmutemp_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Pixel 6: SoC-Temperaturen über ACPM lesen (Diagnose)");
