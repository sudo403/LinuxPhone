// SPDX-License-Identifier: GPL-2.0
/*
 * eintdbg – Diagnose für Pixel 6 (S.1): Warum wecken die Tasten nicht aus s2idle?
 *
 * Liest beim Einschlafen (suspend_noirq) und direkt beim Aufwachen
 * (resume_noirq, bevor Linux die Interrupts wieder freigibt) die EINT-Register
 * der Weck-Bänke gpa0 (PMIC/RTC, weckt) und gpa10 (Power, weckt nicht) im
 * ALIVE-pinctrl sowie die GIC-Pending/Enable-Bits ihrer SPIs. Nur lesend.
 * Laden: insmod eintdbg.ko; Ausgabe im dmesg („eintdbg“).
 */
#include <linux/clk.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>

#define ALIVE_BASE	0x174d0000	/* pinctrl ALIVE (gpa0…gpa5, gpa9, gpa10) */
#define GICD_BASE	0x10400000

static void __iomem *alive, *gicd;
static struct clk *pclk;
static struct platform_device *pdev;

/* Bank: Name, GPIO-Offset, EINT-Offset, FLTCON-Offset, GIC-SPI des Pins (gpa0-6 PMIC, gpa10-1 Power) */
static const struct { const char *name; u32 pctl, eint, flt, spi; } banks[] = {
	{ "gpa0",  0x00, 0x00, 0x00,  6 },
	{ "gpa10", 0xe0, 0x1c, 0x30, 44 },
};

static void dump(const char *wann)
{
	int i, ret = clk_enable(pclk);

	if (ret) {
		pr_info("eintdbg %s: Takt nicht an (%d)\n", wann, ret);
		return;
	}
	for (i = 0; i < ARRAY_SIZE(banks); i++) {
		u32 spi = banks[i].spi + 32;	/* GIC-INTID */

		pr_info("eintdbg %s %-5s DAT %02x ECON %08x FLT %08x EMASK %02x EPEND %02x | GIC SPI%u pend %u en %u\n",
			wann, banks[i].name,
			readl(alive + banks[i].pctl + 0x4),
			readl(alive + 0x700 + banks[i].eint),
			readl(alive + 0x800 + banks[i].flt),
			readl(alive + 0x900 + banks[i].eint),
			readl(alive + 0xa00 + banks[i].eint),
			banks[i].spi,
			(readl(gicd + 0x200 + spi / 32 * 4) >> (spi % 32)) & 1,
			(readl(gicd + 0x100 + spi / 32 * 4) >> (spi % 32)) & 1);
	}
	clk_disable(pclk);
}

static int eintdbg_suspend_noirq(struct device *dev)
{
	dump("schlaf");
	return 0;
}

static int eintdbg_resume_noirq(struct device *dev)
{
	dump("wach  ");
	return 0;
}

static const struct dev_pm_ops eintdbg_pm = {
	NOIRQ_SYSTEM_SLEEP_PM_OPS(eintdbg_suspend_noirq, eintdbg_resume_noirq)
};

static struct platform_driver eintdbg_driver = {
	.driver = { .name = "eintdbg", .pm = &eintdbg_pm },
};

static int __init eintdbg_init(void)
{
	struct device_node *np;
	int ret;

	np = of_find_node_by_path("/soc@0/pinctrl@174d0000");
	if (!np)
		return -ENODEV;
	pclk = of_clk_get(np, 0);
	of_node_put(np);
	if (IS_ERR(pclk))
		return PTR_ERR(pclk);
	ret = clk_prepare(pclk);
	if (ret)
		goto err_clk;
	alive = ioremap(ALIVE_BASE, 0x1000);
	gicd = ioremap(GICD_BASE, 0x1000);
	if (!alive || !gicd) {
		ret = -ENOMEM;
		goto err_map;
	}
	ret = platform_driver_register(&eintdbg_driver);
	if (ret)
		goto err_map;
	pdev = platform_device_register_simple("eintdbg", -1, NULL, 0);
	if (IS_ERR(pdev)) {
		ret = PTR_ERR(pdev);
		goto err_drv;
	}
	dump("laden ");
	return 0;

err_drv:
	platform_driver_unregister(&eintdbg_driver);
err_map:
	if (alive)
		iounmap(alive);
	if (gicd)
		iounmap(gicd);
	clk_unprepare(pclk);
err_clk:
	clk_put(pclk);
	return ret;
}

static void __exit eintdbg_exit(void)
{
	platform_device_unregister(pdev);
	platform_driver_unregister(&eintdbg_driver);
	iounmap(gicd);
	iounmap(alive);
	clk_unprepare(pclk);
	clk_put(pclk);
}

module_init(eintdbg_init);
module_exit(eintdbg_exit);
MODULE_DESCRIPTION("Pixel 6: EINT/GIC-Zustand um s2idle (Diagnose S.1)");
MODULE_LICENSE("GPL");
