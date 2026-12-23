// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Phase B (Wegwerf): AoC starten wie Android – LOAD über die
 * GSA-Mailbox (Kdo 90, wie im Spike bewährt), START aber über Trusty-IPC an
 * den Dienst com.android.trusty.gsa.hwmgr.aoc (HWMGR_CMD_STATE_CMD, cmd=START).
 * Der hwmgr-START programmiert die AoC-SysMMU (IOMMU-Tabelle der signierten
 * Firmware) und holt den AoC sauber aus dem Reset – das fehlte dem reinen
 * Mailbox-Weg (Kdo 91 → „Zustand 4", kein Kontrollblock).
 *
 * tipc-Logik nach GPL gsa_tz.c; Nachrichtenformat nach hwmgr-ipc.h.
 * Parameter bis: 0 = nur GET_STATE über tipc (Verbindungstest), 2 = laden+starten.
 */
#include <linux/completion.h>
#include <linux/delay.h>
#include <linux/dma-mapping.h>
#include <linux/firmware.h>
#include <linux/io.h>
#include <linux/jiffies.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/platform_device.h>
#include <linux/random.h>
#include <linux/trusty/trusty_ipc.h>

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
#define AOC_SICHT(pa)	((pa) - CARVEOUT + 0x98000000UL)
#define AUTH_HDR	4096
#define PARAM_MAGIC	0x0a0cda7a
#define AOC_MAGIC	0xa0c00a0c

#define HWMGR_PORT	"com.android.trusty.gsa.hwmgr.aoc"
#define HWMGR_CMD_RESP		(1U << 31)
#define HWMGR_CMD_STATE_CMD	1
#define GSA_AOC_GET_STATE	0
#define GSA_AOC_START		1

static int bis;
module_param(bis, int, 0444);
MODULE_PARM_DESC(bis, "0 = nur tipc GET_STATE, 2 = laden und starten");

/* ---- Trusty-IPC-Kanal (nach gsa_tz.c) --------------------------------- */
struct tzc {
	struct tipc_chan *chan;
	struct mutex rsp_lock;
	struct completion comp;
	void *rsp_buf;
	size_t rsp_size;
	int rsp_res;
};

static struct tipc_msg_buf *tzc_handle_msg(void *data, struct tipc_msg_buf *rx)
{
	struct tzc *c = data;
	size_t len = mb_avail_data(rx);

	mutex_lock(&c->rsp_lock);
	if (c->rsp_buf && len <= c->rsp_size) {
		memcpy(c->rsp_buf, mb_get_data(rx, len), len);
		c->rsp_res = len;
	} else {
		c->rsp_res = -EMSGSIZE;
	}
	mutex_unlock(&c->rsp_lock);
	complete(&c->comp);
	return rx;
}

static void tzc_handle_event(void *data, int event)
{
	complete(&((struct tzc *)data)->comp);
}

static const struct tipc_chan_ops tzc_ops = {
	.handle_msg = tzc_handle_msg,
	.handle_event = tzc_handle_event,
};

static int tzc_connect(struct tzc *c)
{
	int rc;

	mutex_init(&c->rsp_lock);
	init_completion(&c->comp);
	c->chan = tipc_create_channel(NULL, &tzc_ops, c);
	if (IS_ERR(c->chan))
		return PTR_ERR(c->chan);
	reinit_completion(&c->comp);
	rc = tipc_chan_connect(c->chan, HWMGR_PORT);
	if (rc < 0)
		goto err;
	rc = wait_for_completion_timeout(&c->comp, msecs_to_jiffies(5000));
	if (rc <= 0) {
		rc = rc ? rc : -ETIMEDOUT;
		goto err;
	}
	return 0;
err:
	tipc_chan_shutdown(c->chan);
	tipc_chan_destroy(c->chan);
	c->chan = NULL;
	return rc;
}

static int tzc_xchg(struct tzc *c, const void *req, size_t rl, void *rsp, size_t rs)
{
	struct tipc_msg_buf *tx;
	int rc;

	tx = tipc_chan_get_txbuf_timeout(c->chan, 10000);
	if (IS_ERR(tx))
		return PTR_ERR(tx);
	memcpy(mb_put_data(tx, rl), req, rl);
	mutex_lock(&c->rsp_lock);
	c->rsp_buf = rsp; c->rsp_size = rs; c->rsp_res = -ENOMSG;
	mutex_unlock(&c->rsp_lock);
	reinit_completion(&c->comp);
	rc = tipc_chan_queue_msg(c->chan, tx);
	if (rc < 0) {
		tipc_chan_put_txbuf(c->chan, tx);
		goto out;
	}
	rc = wait_for_completion_timeout(&c->comp, msecs_to_jiffies(10000));
	rc = (rc <= 0) ? (rc ? rc : -ETIMEDOUT) : c->rsp_res;
out:
	mutex_lock(&c->rsp_lock);
	c->rsp_buf = NULL; c->rsp_size = 0;
	mutex_unlock(&c->rsp_lock);
	return rc;
}

static void tzc_close(struct tzc *c)
{
	if (c->chan) {
		tipc_chan_shutdown(c->chan);
		tipc_chan_destroy(c->chan);
		c->chan = NULL;
	}
}

/* hwmgr STATE_CMD; gibt den AoC-Zustand zurück oder < 0 */
static int hwmgr_state_cmd(struct tzc *c, u32 cmd)
{
	u32 req[2] = { HWMGR_CMD_STATE_CMD, cmd };
	u32 rsp[3] = { 0 };
	int rc = tzc_xchg(c, req, sizeof(req), rsp, sizeof(rsp));

	if (rc < 0)
		return rc;
	if (rc != sizeof(rsp) || rsp[0] != (HWMGR_CMD_STATE_CMD | HWMGR_CMD_RESP)) {
		pr_info("aoc_start2: hwmgr Antwort unerwartet (rc %d, cmd %08x)\n", rc, rsp[0]);
		return -EIO;
	}
	if (rsp[1]) {
		pr_info("aoc_start2: hwmgr err %u\n", rsp[1]);
		return -EIO;
	}
	return rsp[2];
}

/* ---- GSA-Mailbox LOAD (Kdo 90, wie Spike) ----------------------------- */
static void __iomem *mb;

static int gsa_mbox(u32 cmd, const u32 *args, u32 argc, unsigned int ms)
{
	unsigned long ende;
	u32 i, rcmd, err;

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
			writel(readl(mb + INTMR0) | 1, mb + INTMR0);
			return -ETIMEDOUT;
		}
		usleep_range(200, 400);
	}
	rcmd = readl(mb + SR(0));
	err = readl(mb + SR(1));
	writel(1, mb + INTCR0);
	writel(readl(mb + INTMR0) | 1, mb + INTMR0);
	pr_info("aoc_start2: GSA-MB %u: cmd %08x err %u\n", cmd, rcmd, err);
	return rcmd == (cmd | BIT(31)) ? -(int)err : -EIO;
}

static int __init aoc_start2_init(void)
{
	struct platform_device *pdev;
	const struct firmware *fw = NULL;
	void __iomem *req = NULL, *ssmt = NULL, *co = NULL, *ipc;
	void *hdr = NULL;
	dma_addr_t hdr_da = 0;
	u32 image_size, args[4];
	unsigned long ende;
	struct tzc c = { 0 };
	int ret, i, z;

	pdev = platform_device_register_simple("aoc-spike2", -1, NULL, 0);
	if (IS_ERR(pdev))
		return PTR_ERR(pdev);
	ret = dma_coerce_mask_and_coherent(&pdev->dev, DMA_BIT_MASK(36));
	if (ret)
		goto aus;

	/* tipc-Verbindung + AoC-Zustand */
	ret = tzc_connect(&c);
	if (ret) {
		pr_info("aoc_start2: tipc-Verbindung zu hwmgr.aoc fehlgeschlagen: %d\n", ret);
		goto aus;
	}
	pr_info("aoc_start2: tipc zu %s verbunden\n", HWMGR_PORT);
	z = hwmgr_state_cmd(&c, GSA_AOC_GET_STATE);
	pr_info("aoc_start2: AoC-Zustand vorher: %d (0 inaktiv, 1 geladen, 2 läuft)\n", z);
	if (bis < 2 || z < 0)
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
	if (ret)
		goto aus;
	if (fw->size < 0x1100 || *(u32 *)(fw->data + 0x400) != 0x00434f41 ||
	    *(u32 *)(fw->data + 0x1000) != 0xaabbccdd) {
		ret = -EINVAL;
		goto aus;
	}
	image_size = *(u32 *)(fw->data + 0x100c);
	ipc = co + image_size;
	pr_info("aoc_start2: aoc.bin %zu B, ipc_offset 0x%x, Version \"%s\"\n",
		fw->size, image_size, (const char *)fw->data + 0x1030);

	if (z == 0) {
		/* aoc_req an */
		writel(1, req);
		for (i = 0; i < 20 && !readl(req + 0x40); i++)
			msleep(100);
		pr_info("aoc_start2: aoc_req Quittung %08x nach %d\n", readl(req + 0x40), i);

		/* SSMT-Bypass */
		for (i = 0; i <= 32; i++) {
			if (i == 31)
				continue;
			writel_relaxed(0x80000000, ssmt + SSMT_NS_READ_PID(i));
			writel_relaxed(0x80000000, ssmt + SSMT_NS_WRITE_PID(i));
		}
		wmb();

		/* Body an den Carveout, Auth-Kopf kohärent */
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
		ret = gsa_mbox(90, args, 4, 20000);	/* LOAD */
		if (ret)
			goto aus;

		/* Parameterblock an ipc_offset */
		{
			const u32 p[][2] = {
				{ 0x1001, 0x20302 }, { 0x1002, 0x10000 }, { 0x1003, 0 },
				{ 0x1005, CARVEOUT }, { 0x1006, CARVEOUT_SIZE },
				{ 0x1007, AOC_SICHT(0x96c00000UL) }, { 0x1008, SZ_4M },
				{ 0x100c, AOC_SICHT(0x96bfc000UL) }, { 0x100d, SZ_16K },
				{ 0x100e, AOC_SICHT(0x96bec000UL) }, { 0x100f, SZ_64K },
				{ 0x1009, 0 }, { 0x100a, 0 }, { 0x100b, 0 }, { 0x1010, 0 },
				{ 0x1011, get_random_u32() }, { 0x1012, 0x11 },
				{ 0x1013, 0x01 }, { 0x1014, 0 }, { 0x1015, 0 },
				{ 0x1016, 0x09845000 }, { 0x1017, 0 },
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
		}
	}

	/* START über Trusty-hwmgr (programmiert SysMMU + Reset-Freigabe) */
	z = hwmgr_state_cmd(&c, GSA_AOC_START);
	pr_info("aoc_start2: hwmgr START -> Zustand %d\n", z);
	if (z < 0) {
		ret = z;
		goto aus;
	}

	/* auf Kontrollblock warten */
	ende = jiffies + msecs_to_jiffies(10000);
	while (readl(ipc) == PARAM_MAGIC && time_before(jiffies, ende))
		msleep(100);
	pr_info("aoc_start2: IPC %08x %08x %08x %08x%s\n",
		readl(ipc), readl(ipc + 4), readl(ipc + 8), readl(ipc + 12),
		readl(ipc) == AOC_MAGIC ? "  ← AoC-Magic, AoC läuft!" : "");

aus:
	tzc_close(&c);
	if (hdr)
		dma_free_coherent(&pdev->dev, AUTH_HDR, hdr, hdr_da);
	release_firmware(fw);
	if (co) iounmap(co);
	if (ssmt) iounmap(ssmt);
	if (req) iounmap(req);
	if (mb) iounmap(mb);
	platform_device_unregister(pdev);
	pr_info("aoc_start2: Ende (ret %d)\n", ret);
	return 0;
}

static void __exit aoc_start2_exit(void) { }

module_init(aoc_start2_init);
module_exit(aoc_start2_exit);
MODULE_DESCRIPTION("AoC-Spike Phase B: AoC-Start über Trusty-hwmgr");
MODULE_LICENSE("GPL");
