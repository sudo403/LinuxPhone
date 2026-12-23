// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 4 (Wegwerf): AoC-Firmware über den GSA laden und starten,
 * ohne Trusty – Ablauf wie gm-aoc aoc_fw_callback (aoc.c:469–670):
 *   aoc_req = 1, SSMT-Bypass (aoc_v1.c aoc_configure_ssmt), Body (aoc.bin ab
 *   4 KiB) an den Carveout-Anfang 0x94000000, Auth-Kopf (4 KiB) in kohärentem
 *   Speicher, GSA-Mailbox 90 LOAD_AOC_FW_IMG (hdr lo/hi, body lo/hi),
 *   Parameterblock an Carveout + ipc_offset (= superbin.image_size),
 *   GSA-Mailbox 91 AOC_CMD START (statt Trusty-hwmgr), dann warten, ob der AoC
 *   den Parameterblock durch seinen Kontrollblock (Magic) ersetzt.
 * Parameter bis: 0 = Trockenlauf (nur lesen), 2 = laden + starten.
 * Nach LOAD ist der Body gesperrt (gsa_aoc.h) – nie wieder anfassen; ohne
 * Trusty kein UNLOAD, also gilt das bis zum Neustart.
 */
#include <linux/delay.h>
#include <linux/dma-mapping.h>
#include <linux/firmware.h>
#include <linux/io.h>
#include <linux/jiffies.h>
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/random.h>

#define GSA_MBOX	0x17c90000
#define INTCR0		0x24
#define INTMR0		0x28
#define INTSR0		0x2c
#define INTGR1		0x40
#define INTSR1		0x4c
#define SR(n)		(0x80 + (n) * 4)

#define AOC_REQ		0x175d0000
#define SSMT_AOC	0x1a060000
#define SSMT_NS_READ_PID(n)	(0x4000 + 4 * (n))
#define SSMT_NS_WRITE_PID(n)	(0x4200 + 4 * (n))
#define CARVEOUT	0x94000000UL
#define CARVEOUT_SIZE	0x03000000UL
#define AOC_SICHT(pa)	((pa) - CARVEOUT + 0x98000000UL)	/* AOC_BINARY_DRAM_BASE */
#define AUTH_HDR	4096
#define PARAM_MAGIC	0x0a0cda7a

static int bis;
module_param(bis, int, 0444);
MODULE_PARM_DESC(bis, "0 = Trockenlauf, 2 = laden und starten");

static void __iomem *mb;

static int gsa(u32 cmd, const u32 *args, u32 argc, u32 *wert, unsigned int ms)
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

	ende = jiffies + msecs_to_jiffies(ms);
	while (!(readl(mb + INTSR0) & 1)) {
		if (time_after(jiffies, ende)) {
			pr_info("aoc_start: GSA %u: keine Antwort nach %u ms (INTSR1 %08x)\n",
				cmd, ms, readl(mb + INTSR1));
			writel(readl(mb + INTMR0) | 1, mb + INTMR0);
			return -ETIMEDOUT;
		}
		usleep_range(200, 400);
	}
	rcmd = readl(mb + SR(0));
	err = readl(mb + SR(1));
	n = readl(mb + SR(2));
	if (n && wert)
		*wert = readl(mb + SR(3));
	pr_info("aoc_start: GSA %u: cmd %08x err %u argc %u wert %08x\n",
		cmd, rcmd, err, n, n ? readl(mb + SR(3)) : 0);
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) | 1, mb + INTMR0);

	return rcmd == (cmd | BIT(31)) ? -(int)err : -EIO;
}

static int aoc_zustand(u32 *z)
{
	static const u32 get_state[] = { 0 };

	return gsa(91, get_state, 1, z, 500);
}

static void dump(const char *was, void __iomem *p)
{
	pr_info("aoc_start: %s: %08x %08x %08x %08x %08x %08x %08x %08x\n", was,
		readl(p), readl(p + 4), readl(p + 8), readl(p + 12),
		readl(p + 16), readl(p + 20), readl(p + 24), readl(p + 28));
}

static int __init aoc_start_init(void)
{
	struct platform_device *pdev;
	const struct firmware *fw = NULL;
	void __iomem *req = NULL, *ssmt = NULL, *co = NULL, *ipc;
	void *hdr = NULL;
	dma_addr_t hdr_da = 0;
	u32 image_size, z = 0xff, args[4];
	unsigned long ende;
	int ret, i;

	pdev = platform_device_register_simple("aoc-spike", -1, NULL, 0);
	if (IS_ERR(pdev))
		return PTR_ERR(pdev);
	ret = dma_coerce_mask_and_coherent(&pdev->dev, DMA_BIT_MASK(36));
	if (ret)
		goto aus;

	mb = ioremap(GSA_MBOX, 0x1000);
	req = ioremap(AOC_REQ, 0x1000);
	ssmt = ioremap(SSMT_AOC, 0x5000);
	co = ioremap_wc(CARVEOUT, CARVEOUT_SIZE);
	if (!mb || !req || !ssmt || !co) {
		ret = -ENOMEM;
		goto aus;
	}
	writel(0xffff, mb + INTMR0);

	ret = request_firmware(&fw, "aoc.bin", &pdev->dev);
	if (ret) {
		pr_info("aoc_start: aoc.bin fehlt: %d\n", ret);
		goto aus;
	}
	if (fw->size < 0x1100 || *(u32 *)(fw->data + 0x400) != 0x00434f41 ||
	    *(u32 *)(fw->data + 0x1000) != 0xaabbccdd) {
		pr_info("aoc_start: aoc.bin ungültig\n");
		ret = -EINVAL;
		goto aus;
	}
	image_size = *(u32 *)(fw->data + 0x100c);
	pr_info("aoc_start: aoc.bin %zu Byte, gen %u, image_size/ipc_offset 0x%x, Version \"%s\"\n",
		fw->size, *(u32 *)(fw->data + 0x404), image_size,
		(const char *)fw->data + 0x1030);
	if (image_size >= CARVEOUT_SIZE - SZ_8M ||
	    fw->size - AUTH_HDR > image_size) {
		ret = -EINVAL;
		goto aus;
	}
	ipc = co + image_size;

	pr_info("aoc_start: aoc_req %08x Quittung %08x, SSMT R0 %08x W0 %08x R32 %08x\n",
		readl(req), readl(req + 0x40), readl(ssmt + SSMT_NS_READ_PID(0)),
		readl(ssmt + SSMT_NS_WRITE_PID(0)), readl(ssmt + SSMT_NS_READ_PID(32)));
	ret = aoc_zustand(&z);
	if (ret)
		goto aus;
	pr_info("aoc_start: AoC-Zustand vorher %u (0 inaktiv, 1 geladen, 2 läuft)\n", z);
	if (z == 0)
		dump("Carveout-Anfang", co);
	dump("IPC-Bereich", ipc);

	if (bis < 2)
		goto aus;

	writel(1, req);
	for (i = 0; i < 20 && !readl(req + 0x40); i++)
		msleep(100);
	pr_info("aoc_start: aoc_req 1, Quittung %08x nach %d × 100 ms\n",
		readl(req + 0x40), i);

	for (i = 0; i <= 32; i++) {
		if (i == 31)
			continue;
		writel_relaxed(0x80000000, ssmt + SSMT_NS_READ_PID(i));
		writel_relaxed(0x80000000, ssmt + SSMT_NS_WRITE_PID(i));
	}
	wmb();

	if (z == 0) {
		memcpy_toio(co, fw->data + AUTH_HDR, fw->size - AUTH_HDR);
		wmb();
		hdr = dma_alloc_coherent(&pdev->dev, AUTH_HDR, &hdr_da, GFP_KERNEL);
		if (!hdr) {
			ret = -ENOMEM;
			goto aus;
		}
		memcpy(hdr, fw->data, AUTH_HDR);
		wmb();
		args[0] = lower_32_bits(hdr_da);
		args[1] = upper_32_bits(hdr_da);
		args[2] = lower_32_bits(CARVEOUT);
		args[3] = upper_32_bits(CARVEOUT);
		pr_info("aoc_start: LOAD: Kopf %pad, Body 0x%lx\n", &hdr_da, CARVEOUT);
		ret = gsa(90, args, 4, NULL, 20000);
		if (ret)
			goto aus;
		aoc_zustand(&z);
	}

	if (z == 1) {
		static const u32 start[] = { 1 };	/* GSA_AOC_START */
		const u32 p[][2] = {
			{ 0x1001, 0x20302 },	/* BoardID (Stock-dtbo „o6“) */
			{ 0x1002, 0x10000 },	/* BoardRevision */
			{ 0x1003, 0 },		/* SRAMRepaired */
			{ 0x1005, CARVEOUT },	/* CarveoutAddress */
			{ 0x1006, CARVEOUT_SIZE },
			{ 0x1007, AOC_SICHT(0x96c00000UL) }, { 0x1008, SZ_4M },	/* Sensor */
			{ 0x100c, AOC_SICHT(0x96bfc000UL) }, { 0x100d, SZ_16K },	/* Playback */
			{ 0x100e, AOC_SICHT(0x96bec000UL) }, { 0x100f, SZ_64K },	/* Capture */
			{ 0x1009, 0 }, { 0x100a, 0 }, { 0x100b, 0 }, { 0x1010, 0 },
			{ 0x1011, get_random_u32() },
			{ 0x1012, 0x11 },	/* ChipRevision */
			{ 0x1013, 0x01 },	/* ChipType */
			{ 0x1014, 0 },		/* GnssType */
			{ 0x1015, 0 },		/* VolteReleaseMif */
			{ 0x1016, 0x09845000 },	/* ChipProductId */
			{ 0x1017, 0 },		/* WifiChip */
		};
		u32 __iomem *d = ipc;

		writel_relaxed(PARAM_MAGIC, d++);
		writel_relaxed(ARRAY_SIZE(p), d++);
		writel_relaxed(12 + ARRAY_SIZE(p) * 12, d++);
		for (i = 0; i < ARRAY_SIZE(p); i++) {
			writel_relaxed(p[i][0], d++);
			writel_relaxed(4, d++);
			writel_relaxed(p[i][1], d++);
		}
		wmb();
		dump("Parameterblock", ipc);

		ret = gsa(91, start, 1, &z, 5000);
		pr_info("aoc_start: START: ret %d, Zustand %u\n", ret, z);
		if (ret)
			goto aus;
	}

	ende = jiffies + msecs_to_jiffies(10000);
	while (readl(ipc) == PARAM_MAGIC && time_before(jiffies, ende))
		msleep(100);
	dump("IPC nach Start", ipc);
	dump("IPC +0x20", ipc + 0x20);
	aoc_zustand(&z);
	pr_info("aoc_start: AoC-Zustand nachher %u, aoc_req Quittung %08x\n",
		z, readl(req + 0x40));

aus:
	if (hdr)
		dma_free_coherent(&pdev->dev, AUTH_HDR, hdr, hdr_da);
	release_firmware(fw);
	if (co)
		iounmap(co);
	if (ssmt)
		iounmap(ssmt);
	if (req)
		iounmap(req);
	if (mb)
		iounmap(mb);
	platform_device_unregister(pdev);
	pr_info("aoc_start: Ende (ret %d)\n", ret);

	return 0;
}

static void __exit aoc_start_exit(void)
{
}

module_init(aoc_start_init);
module_exit(aoc_start_exit);
MODULE_DESCRIPTION("AoC-Spike: AoC-Firmware über GSA laden und starten");
MODULE_LICENSE("GPL");
