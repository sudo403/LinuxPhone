// SPDX-License-Identifier: GPL-2.0
/*
 * slcipc – Diagnosemodul Pixel 6 (S.2.3): einen Befehl an das SLC-Plugin der
 * ACPM-Firmware schicken, im Format von Androids slc_acpm.c
 * (cmd[0] = 0, cmd[1] = arg, cmd[2] = Befehl, cmd[3] = arg1; Antwort in cmd[1]).
 * Kanal 10 wie Androids DT (slc-acpm, acpm-ipc-channel = <10>).
 * Befehle: PT_ENABLE 0xd001, PT_DISABLE 0xd002, PT_CHECK 0xd003,
 * PT_MUTATE 0xd004, PT_VERSION 0xd005.
 *
 *   insmod slcipc.ko                              PT_VERSION
 *   insmod slcipc.ko bef=0xd001 arg=0x1020f arg1=1  PT_ENABLE (prio | vptid<<8 | pbha<<16)
 *
 * acpm_do_xfer() ist nicht exportiert; die Adresse kommt über eine kprobe.
 * Das Modul bleibt nicht geladen (init liefert -EAGAIN). Nur zum Testen.
 */
#include <linux/firmware/samsung/exynos-acpm-protocol.h>
#include <linux/kprobes.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>

struct acpm_xfer {
	const u32 *txd;
	u32 *rxd;
	size_t txcnt;
	size_t rxcnt;
	unsigned int acpm_chan_id;
};

static unsigned int kanal = 10, bef = 0xd005, arg, arg1;
module_param(kanal, uint, 0444);
module_param(bef, uint, 0444);
module_param(arg, uint, 0444);
module_param(arg1, uint, 0444);

static int __init slcipc_init(void)
{
	struct device_node *np = of_find_node_by_path("/firmware/power-management");
	struct kprobe kp = { .symbol_name = "acpm_do_xfer" };
	int (*xfer_fn)(struct acpm_handle *, const struct acpm_xfer *);
	struct platform_device *pdev;
	struct acpm_handle *h;
	struct acpm_xfer x;
	u32 cmd[4] = { 0, arg, bef, arg1 };
	int ret;

	if (!np)
		return -ENODEV;
	ret = register_kprobe(&kp);
	if (ret) {
		pr_info("slcipc: acpm_do_xfer nicht gefunden (%d)\n", ret);
		goto aus;
	}
	xfer_fn = (void *)kp.addr;
	unregister_kprobe(&kp);

	pdev = platform_device_register_simple("slcipc", -1, NULL, 0);
	if (IS_ERR(pdev)) {
		ret = PTR_ERR(pdev);
		goto aus;
	}
	h = devm_acpm_get_by_node(&pdev->dev, np);
	if (IS_ERR(h)) {
		pr_info("slcipc: kein ACPM-Handle (%ld)\n", PTR_ERR(h));
	} else {
		x.txd = cmd; x.txcnt = ARRAY_SIZE(cmd);
		x.rxd = cmd; x.rxcnt = ARRAY_SIZE(cmd);
		x.acpm_chan_id = kanal;
		ret = xfer_fn(h, &x);
		pr_info("slcipc: Kanal %u Befehl 0x%x arg 0x%x arg1 0x%x -> ret %d, Antwort %08x %08x %08x %08x\n",
			kanal, bef, arg, arg1, ret, cmd[0], cmd[1], cmd[2], cmd[3]);
	}
	platform_device_unregister(pdev);
	ret = -EAGAIN;
aus:
	of_node_put(np);
	return ret;
}
module_init(slcipc_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Pixel 6: Befehl an das SLC-Plugin der ACPM-Firmware (Diagnose)");
