// SPDX-License-Identifier: GPL-2.0
/*
 * Verschlüsselung V1 (Wegwerf): antwortet der Titan M2 über den GSA?
 * Ablauf wie Androids gsa_gsc.c (gsc_nos_call): GSA-Mailbox-Befehl 65
 * (GSA_MB_CMD_GSC_NOS_CALL) mit 8 Argumenten: App, Parameter, Adresse/Länge
 * der Anfrage, Adresse/Größe der Antwort (gleicher DMA-Puffer). Antwort:
 * SR0 = 65 | 1 << 31, SR1 = Fehler, SR2 = argc, SR3 = NOS-Status, SR4 = Länge.
 * Mailbox per Abfrage wie tools/aoc-spike/gsa_probe.c.
 *
 * NUR lesende Nugget-Parameter (app_nugget.h): 0x0000 VERSION, 0x0007
 * LONG_VERSION, 0x0006 DEVICE_ID. Andere Werte lehnt das Modul ab
 * (0x0001 FLASH_BLOCK, 0x0002 REBOOT, 0x0005 NUKE_FROM_ORBIT ... nie!).
 */
#include <linux/delay.h>
#include <linux/dma-mapping.h>
#include <linux/io.h>
#include <linux/jiffies.h>
#include <linux/module.h>
#include <linux/platform_device.h>

#define GSA_MBOX	0x17c90000
#define INTCR0		0x24
#define INTMR0		0x28
#define INTSR0		0x2c
#define INTGR1		0x40
#define INTSR1		0x4c
#define SR(n)		(0x80 + (n) * 4)

#define GSA_MB_CMD_GSC_NOS_CALL	65
#define APP_ID_NUGGET		0x00
#define APP_ID_WEAVER		0x03	/* Protobuf-Weaver; Methode 0 = GetConfig (REA nos_app_weaver.so) */
#define BUF_SZ			2048

static void __iomem *mb;

static int befehl(u32 cmd, const u32 *args, u32 argc, u32 *rsp, u32 rspmax)
{
	unsigned long ende;
	u32 i, rcmd, err, n;

	writel(0xffff, mb + INTMR0);
	writel(cmd, mb + SR(0));
	writel(argc, mb + SR(1));
	for (i = 0; i < argc; i++)
		writel(args[i], mb + SR(i + 2));
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) & ~1u, mb + INTMR0);
	writel(1, mb + INTGR1);

	ende = jiffies + msecs_to_jiffies(3000);
	while (!(readl(mb + INTSR0) & 1)) {
		if (time_after(jiffies, ende)) {
			pr_info("gsc_probe: Befehl %u: keine Antwort (INTSR1 %08x)\n",
				cmd, readl(mb + INTSR1));
			writel(readl(mb + INTMR0) | 1, mb + INTMR0);
			return -ETIMEDOUT;
		}
		usleep_range(200, 400);
	}
	rcmd = readl(mb + SR(0));
	err = readl(mb + SR(1));
	n = readl(mb + SR(2));
	for (i = 0; i < n && i < rspmax; i++)
		rsp[i] = readl(mb + SR(i + 3));
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) | 1, mb + INTMR0);
	pr_info("gsc_probe: Befehl %u: Antwort cmd %08x err %u argc %u\n", cmd, rcmd, err, n);
	if (rcmd != (cmd | BIT(31)))
		return -EIO;
	return err ? -(int)err : (int)n;
}

static int nos_lesen(char *buf, dma_addr_t da, u8 app, u16 param)
{
	u32 req[8], rsp[2] = { 0, 0 };
	int ret;

	/* nur lesende Aufrufe: Nugget VERSION/DEVICE_ID/LONG_VERSION, Weaver GetConfig */
	if (!(app == APP_ID_NUGGET && (param == 0x0000 || param == 0x0006 || param == 0x0007)) &&
	    !(app == APP_ID_WEAVER && param == 0))
		return -EPERM;
	memset(buf, 0, BUF_SZ);
	req[0] = app;
	req[1] = param;
	req[2] = lower_32_bits(da);
	req[3] = upper_32_bits(da);
	req[4] = 0;			/* keine Anfragedaten */
	req[5] = lower_32_bits(da);
	req[6] = upper_32_bits(da);
	req[7] = app == APP_ID_WEAVER ? 64 : BUF_SZ - 1;
	ret = befehl(GSA_MB_CMD_GSC_NOS_CALL, req, 8, rsp, 2);
	if (ret < 0)
		return ret;
	pr_info("gsc_probe: App %u Parameter 0x%04x: NOS-Status 0x%08x, Länge %u\n",
		app, param, rsp[0], rsp[1]);
	if (rsp[0] == 0 && rsp[1] < BUF_SZ) {
		if (app == APP_ID_WEAVER || param == 0x0006)
			print_hex_dump(KERN_INFO, "gsc_probe: ", DUMP_PREFIX_OFFSET, 16, 1,
				       buf, rsp[1], false);
		else
			pr_info("gsc_probe: %.*s\n", (int)rsp[1], buf);
	}
	return 0;
}

static int __init gsc_probe_init(void)
{
	struct platform_device *pdev;
	dma_addr_t da;
	char *buf;
	int ret;

	pdev = platform_device_register_simple("gsc-probe", -1, NULL, 0);
	if (IS_ERR(pdev))
		return PTR_ERR(pdev);
	ret = dma_coerce_mask_and_coherent(&pdev->dev, DMA_BIT_MASK(36));
	if (ret)
		goto aus;
	buf = dma_alloc_coherent(&pdev->dev, BUF_SZ, &da, GFP_KERNEL);
	if (!buf) {
		ret = -ENOMEM;
		goto aus;
	}
	mb = ioremap(GSA_MBOX, 0x1000);
	if (!mb) {
		ret = -ENOMEM;
		goto frei;
	}
	pr_info("gsc_probe: Puffer %pad\n", &da);
	ret = nos_lesen(buf, da, APP_ID_NUGGET, 0x0000);	/* VERSION */
	if (!ret)
		nos_lesen(buf, da, APP_ID_WEAVER, 0);		/* Weaver.GetConfig */
	iounmap(mb);
frei:
	dma_free_coherent(&pdev->dev, BUF_SZ, buf, da);
aus:
	platform_device_unregister(pdev);
	return ret < 0 ? ret : 0;
}

static void __exit gsc_probe_exit(void)
{
}

module_init(gsc_probe_init);
module_exit(gsc_probe_exit);
MODULE_DESCRIPTION("Verschlüsselung V1: Titan-M2-Version über GSA-Mailbox 65 (nur lesend)");
MODULE_LICENSE("GPL");
