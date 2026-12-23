// SPDX-License-Identifier: GPL-2.0
/*
 * sramschreib – Diagnosemodul Pixel 6: ein Wort im APM-SRAM (0x02039000,
 * Firmware-Adresse = Offset) vom Kernel aus lesen und schreiben. Klärt, ob
 * der AP dort überhaupt schreiben darf (über /dev/mem setzt jeder
 * Schreibzugriff das Handy zurück, Befund 2026-11-13). Nur zum Testen.
 *
 *   insmod sramschreib.ko adr=0x264e4            nur lesen
 *   insmod sramschreib.ko adr=0x264e4 wert=1 s=1 schreiben
 *
 * Nie unter 0x5250 (geschützter Teil). Das Modul bleibt nicht geladen.
 */
#include <linux/io.h>
#include <linux/module.h>

static unsigned int adr, wert, s;
module_param(adr, uint, 0444);
module_param(wert, uint, 0444);
module_param(s, uint, 0444);

static int __init sramschreib_init(void)
{
	void __iomem *p;

	if (adr < 0x5250 || adr >= 0x40000 || (adr & 3))
		return -EINVAL;
	p = ioremap(0x02039000 + adr, 4);
	if (!p)
		return -ENOMEM;
	pr_info("sramschreib: 0x%x = 0x%08x\n", adr, readl(p));
	if (s) {
		pr_info("sramschreib: schreibe 0x%08x\n", wert);
		writel(wert, p);
		pr_info("sramschreib: 0x%x = 0x%08x danach\n", adr, readl(p));
	}
	iounmap(p);
	return -EAGAIN;
}
module_init(sramschreib_init);
MODULE_DESCRIPTION("Pixel 6: Wort im APM-SRAM lesen/schreiben (Diagnose)");
MODULE_LICENSE("GPL");
