/* SPDX-License-Identifier: GPL-2.0-only */
/* Shared verbatim between the dedicated probe kernel and the virtual reader. */
#ifndef NI050_DISK_H
#define NI050_DISK_H
#ifndef __KERNEL__
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef unsigned long long u64;
#endif
#define NI_COUNT 128u
#define NI_ENTRY 128u
#define NI_ARRAY (NI_COUNT * NI_ENTRY)
#define NI_MAX_BS 4096u
#define NI_LUS 4u

/* GS101 only: allow listed local UniPro attributes during one link startup.
 * Constants follow include/ufs/unipro.h and drivers/ufs/host/ufs-exynos.h.
 */
static inline bool ni_uic(u32 op, u32 arg, u32 kind, u32 value)
{
	unsigned id = arg >> 16;
	unsigned sel = arg & 0xffff;

	if (kind)
		return false;
	if (op == 0x16) /* DME_LINK_STARTUP */
		return !arg && !value;
	if (op == 1) /* DME_GET */
		return !sel && !value && (id == 0x1520 || id == 0x1540 ||
			id == 0x1561 || id == 0x1581 || id == 0x4020 || id == 0x402);
	if (op != 2) /* DME_SET normal, never peer or static */
		return false;
	switch (id) {
	case 0xaa: case 0xab: case 0xac: case 0xad:
		return sel < 2 && value <= 255;
	case 0xa9: return sel < 2 && value == 2;
	case 0x04: return sel < 2 && value == 1;
	case 0x7f: return sel < 2 && !value;
	case 0x12: case 0x1b: case 0x1c: case 0x1d:
		return (sel == 4 || sel == 5) && value <= 255;
	case 0x11: return (sel == 4 || sel == 5) && !value;
	case 0x2f: return (sel == 4 || sel == 5) && value == 0x69;
	case 0x84: return (sel == 4 || sel == 5) && value == 1;
	case 0x25: return (sel == 4 || sel == 5) && value == 0xf6;
	}
	if (sel)
		return false;
	switch (id) {
	case 0x155e: case 0x3000: case 0x4022: case 0x4023: return !value;
	case 0x3001: case 0x4021: return value == 1;
	case 0x4020: case 0x9529: return value <= 1;
	case 0x4025: return value == 6;
	case 0x200: return !value || value == 0x40;
	case 0x1564: return value == 0xff;
	case 0x15a4: return value == 0x3e8;
	case 0x956a: return value == 0x90913c1c;
	case 0x956d: return value == 0xe01c115f;
	case 0xa006: return value == 0x8000;
	default: return false;
	}
}

static inline bool ni_query(unsigned op, unsigned id, unsigned idx,
			    unsigned sel, unsigned fn, unsigned len, bool init)
{
	if (sel)
		return false;
	if (init)
		return !len && !idx && id == 1 &&
		       ((op == 6 && fn == 0x81) || (op == 5 && fn == 1));
	return op == 1 && fn == 1 && len == 255 &&
	       ((!id && !idx) || (id == 2 && idx < NI_LUS));
}

static inline bool ni_geometry(u64 blocks, unsigned bs)
{
	return bs >= 512 && bs <= NI_MAX_BS && !(bs & (bs - 1)) &&
	       blocks <= ~(u64)0 / bs && blocks > 3 + 2 * (NI_ARRAY / bs);
}

static inline bool ni_cdb(const u8 *c, unsigned len, bool from_disk,
			  unsigned bytes, u64 lun, unsigned wanted,
			  u64 lba, unsigned bs, u64 blocks)
{
	unsigned i;
	u64 n = 0;

	if (!from_disk || lun != wanted || lun >= NI_LUS)
		return false;
	if (len == 6 && c[0] == 0x12) /* no VPD or serial */
		return !lba && !c[1] && !c[2] && !c[3] && !c[5] &&
		       bytes >= 36 && bytes == c[4];
	if (len != 16 || c[0] != 0x88 || !lba || c[1] || c[10] || c[11] ||
	    c[12] || c[13] != 1 || c[14] || c[15] || bytes != bs ||
	    !ni_geometry(blocks, bs))
		return false;
	for (i = 2; i < 10; i++)
		n = n << 8 | c[i];
	return n == lba && n < blocks &&
	       (n <= 1 + NI_ARRAY / bs || n >= blocks - 1 - NI_ARRAY / bs);
}

static inline u32 ni_le32(const u8 *p)
{
	return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}

static inline u64 ni_le64(const u8 *p)
{
	return ni_le32(p) | (u64)ni_le32(p + 4) << 32;
}

static inline u32 ni_crc(const u8 *p, unsigned len)
{
	u32 v = ~0u;
	unsigned b;

	while (len--) {
		v ^= *p++;
		for (b = 0; b < 8; b++)
			v = (v >> 1) ^ ((v & 1) ? 0xedb88320u : 0);
	}
	return ~v;
}

struct ni_table {
	u8 h[2][NI_MAX_BS];
	u8 entries[NI_ARRAY], spare[NI_ARRAY];
};

static const char *ni_parse(struct ni_table *t, u64 blocks, unsigned bs,
			    int (*read_one)(void *, u64, u8 *), void *ctx)
{
	static const u8 zero[NI_ENTRY];
	unsigned i, j, side, n;
	u64 first, last;
	u8 *a = t->h[0], *b = t->h[1];

	if (!ni_geometry(blocks, bs))
		return "geometry";
	n = NI_ARRAY / bs;
	/* Never follow on-media pointers. Read both fixed headers before arrays. */
	for (side = 0; side <= 1; side++) {
		u8 *h = t->h[side];
		u32 crc;

		if (read_one(ctx, side ? blocks - 1 : 1, h))
			return "header_io";
		if (memcmp(h, "EFI PART", 8) || ni_le32(h + 8) != 65536 ||
		    ni_le32(h + 12) != 92 || ni_le32(h + 20))
			return "header";
		crc = ni_le32(h + 16);
		memset(h + 16, 0, 4);
		if (ni_crc(h, 92) != crc)
			return side ? "backup_header_crc" : "primary_header_crc";
		if (ni_le64(h + 24) != (side ? blocks - 1 : 1) ||
		    ni_le64(h + 32) != (side ? 1 : blocks - 1) ||
		    ni_le64(h + 72) != (side ? blocks - n - 1 : 2) ||
		    ni_le32(h + 80) != NI_COUNT || ni_le32(h + 84) != NI_ENTRY ||
		    !memcmp(h + 56, zero, 16))
			return "noncanonical";
	}
	if (memcmp(a + 40, b + 40, 32) || memcmp(a + 88, b + 88, 4))
		return "headers_disagree";
	first = ni_le64(a + 40);
	last = ni_le64(a + 48);
	if (first < n + 2 || first > last || last >= blocks - n - 1)
		return "usable";
	for (side = 0; side <= 1; side++) {
		u8 *p = side ? t->spare : t->entries;
		u64 base = side ? blocks - n - 1 : 2;

		for (i = 0; i < n; i++)
			if (read_one(ctx, base + i, p + bs * i))
				return "array_io";
		if (ni_crc(p, NI_ARRAY) != ni_le32(a + 88))
			return side ? "backup_array_crc" : "primary_array_crc";
	}
	if (memcmp(t->entries, t->spare, NI_ARRAY))
		return "arrays_disagree";
	for (i = 0; i < NI_COUNT; i++) {
		u8 *p = t->entries + i * NI_ENTRY;
		u64 lo = ni_le64(p + 32), hi = ni_le64(p + 40);

		if (!memcmp(p, zero, NI_ENTRY))
			continue;
		if (!memcmp(p, zero, 16) || !memcmp(p + 16, zero, 16))
			return "entry";
		if (lo > hi || lo < first || hi > last)
			return "range";
		for (j = 0; j < i; j++) {
			u8 *q = t->entries + j * NI_ENTRY;

			if (!ni_le64(q + 32))
				continue;
			if (!memcmp(q + 16, p + 16, 16))
				return "duplicate_id";
			if (lo <= ni_le64(q + 40) && ni_le64(q + 32) <= hi)
				return "overlap";
		}
	}
	return NULL;
}

/* Return only known public labels, never GUIDs or arbitrary strings. */
static const char *ni_name(const u8 *entry)
{
	static const char * const names[] = {
		"persist", "klog", "misc", "frp", "efs", "efs_backup",
		"modem_userdata", "metadata", "fips", "super", "userdata",
		"devinfo", "mfg_data",
#define NI_PAIR(x) #x "_a", #x "_b"
		NI_PAIR(dtbo), NI_PAIR(vendor_boot), NI_PAIR(modem), NI_PAIR(boot),
		NI_PAIR(vbmeta), NI_PAIR(vbmeta_system), NI_PAIR(vbmeta_vendor),
		NI_PAIR(pvmfw), NI_PAIR(bl1), NI_PAIR(pbl), NI_PAIR(bl2),
		NI_PAIR(dram_train), NI_PAIR(abl), NI_PAIR(bl31), NI_PAIR(tzsw),
		NI_PAIR(gsa), NI_PAIR(ldfw), NI_PAIR(dpm)
#undef NI_PAIR
	};
	const u8 *p = entry + 56;
	unsigned i, j;

	for (i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
		for (j = 0; j < 36 && !p[2*j + 1] && p[2*j] == names[i][j]; j++)
			if (!p[2*j])
				return names[i];
	}
	return "unknown";
}
#endif
