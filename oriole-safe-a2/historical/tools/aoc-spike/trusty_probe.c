// SPDX-License-Identifier: GPL-2.0
/*
 * AoC-Spike Stufe 2 (Wegwerf): antwortet Trusty in der Secure World?
 * Nur lesend: SMC_FC_GET_VERSION_STR (Trusty-Fastcall, Entity 60 = Secure
 * Monitor, Fn 10) – Länge mit Index -1, dann Zeichen für Zeichen.
 * Nummern aus google-modules/trusty include/linux/trusty/smcall.h.
 */
#include <linux/arm-smccc.h>
#include <linux/module.h>

#define SMC_FC_GET_VERSION_STR	0xbc00000aU	/* fastcall | (60 << 24) | 10 */

static long fc32(u32 nr, u32 a1)
{
	struct arm_smccc_res res;

	arm_smccc_smc(nr, a1, 0, 0, 0, 0, 0, 0, &res);
	return (s32)res.a0;
}

static int __init trusty_probe_init(void)
{
	char s[257];
	long len, c;
	int i;

	len = fc32(SMC_FC_GET_VERSION_STR, (u32)-1);
	pr_info("trusty_probe: GET_VERSION_STR(-1) = %ld (0x%lx)\n", len, len);
	if (len <= 0 || len > 256)
		return 0;

	for (i = 0; i < len; i++) {
		c = fc32(SMC_FC_GET_VERSION_STR, i);
		if (c < 0) {
			pr_info("trusty_probe: Zeichen %d: Fehler %ld\n", i, c);
			break;
		}
		s[i] = c;
	}
	s[i] = '\0';
	pr_info("trusty_probe: Trusty-Version: \"%s\"\n", s);

	return 0;
}

static void __exit trusty_probe_exit(void)
{
}

module_init(trusty_probe_init);
module_exit(trusty_probe_exit);
MODULE_DESCRIPTION("AoC-Spike: Trusty-Versionsabfrage (nur lesend)");
MODULE_LICENSE("GPL");
