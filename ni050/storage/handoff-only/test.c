/* Only this mock declares the platform and register API to the candidate. */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define BIT(n) (1u << (n))
struct ufs_hba { uint32_t sentinel; };
struct platform_device { uint32_t sentinel; };
struct regmap { uint32_t sentinel; };
struct exynos_ufs {
	struct ufs_hba *hba;
	struct regmap *sysreg;
	unsigned iocc_offset, iocc_mask, iocc_val;
};

static struct regmap map = { 3 };
static struct ufs_hba hba = { 7 };
static struct platform_device platform = { 13 };
static unsigned registers[4], reads, failures, count, idle, busy, iocc, invalid;

static int regmap_read(struct regmap *m, unsigned offset, unsigned *val)
{
	assert(m == &map && reads == 0 && offset == 0x710);
	reads++;
	if (failures)
		return -ETIMEDOUT;
	*val = registers[0];
	return 0;
}

static unsigned ufshcd_readl(struct ufs_hba *h, unsigned offset)
{
	static const unsigned addr[] = { 0, 0x34, 0x58, 0x78 };
	assert(h == &hba && reads >= 1 && reads <= 3 && addr[reads] == offset);
	return registers[reads++];
}

/* No clock, DMA, pinctrl, power, MMIO write, reset or UFS core entry points. */
#include "candidate.inc"

static void check(struct exynos_ufs *ufs, int result, unsigned expected_reads)
{
	unsigned saved[4];
	struct exynos_ufs before;
	if (ufs)
		memcpy(&before, ufs, sizeof(before));
	memcpy(saved, registers, sizeof(saved));
	reads = 0;
	assert(exynos_ufs_probe(&platform) == -EPERM && reads == 0);
	assert(exynos_ufs_probe(NULL) == -EPERM && reads == 0);
	const int rc = gs101_ufs_drv_init(ufs);
	assert(rc < 0 && rc == result && reads == expected_reads);
	assert(map.sentinel == 3 && hba.sentinel == 7 && platform.sentinel == 13);
	assert(memcmp(saved, registers, sizeof(saved)) == 0);
	assert(!ufs || memcmp(&before, ufs, sizeof(before)) == 0);
	switch (rc) {
	case -ECANCELED: idle++; break;
	case -EBUSY: busy++; break;
	case -EIO: iocc++; break;
	case -EINVAL: invalid++; break;
	default: assert(0);
	}
	count++;
}

int main(void)
{
	const struct exynos_ufs good = { &hba, &map, 0x710, 3, 3 };
	struct exynos_ufs u = good;
	check(NULL, -EINVAL, 0);
	u.hba = NULL;
	check(&u, -EINVAL, 0);
	u = good;
	u.sysreg = NULL;
	check(&u, -EINVAL, 0);
	u = good;
	u.iocc_offset = 0x714;
	check(&u, -EINVAL, 0);
	for (unsigned n = 0; n <= 4; n++) {
		if (n == 3)
			continue;
		u = good;
		u.iocc_mask = u.iocc_val = n;
		check(&u, -EINVAL, 0);
		u = good;
		u.iocc_val = n;
		check(&u, -EINVAL, 0);
	}
	u = good;
	registers[0] = 3;
	failures = 1;
	check(&u, -EIO, 1);
	failures = 0;

	/* All low IOCC bytes with high bits toggled, 4^3 HCI combinations. */
	static const unsigned states[] = { 0, 1, 0x80000000u, UINT32_MAX };
	for (unsigned n = 0; n < 512; n++) {
		registers[0] = n < 256 ? n : (0xffffff00u | (n & 255));
		for (unsigned m = 0; m < 64; m++) {
			registers[1] = states[m % 4];
			registers[2] = states[(m / 4) % 4];
			registers[3] = states[m / 16];
			if ((n & 3) != 3)
				check(&u, -EIO, 1);
			else if (m & 3)
				check(&u, -EBUSY, 2);
			else if (m & 12)
				check(&u, -EBUSY, 3);
			else if (m & 48)
				check(&u, -EBUSY, 4);
			else
				check(&u, -ECANCELED, 4);
		}
	}
	assert(count == 32781 && idle == 128 && busy == 8064 &&
	       iocc == 24577 && invalid == 12);
	printf("{\"cases\":%u,\"EINVAL\":%u,\"EIO\":%u,\"EBUSY\":%u,"
	       "\"ECANCELED\":%u,\"probe_EPERM\":%u}\n",
	       count, invalid, iocc, busy, idle, 2 * count);
}
