// SPDX-License-Identifier: GPL-2.0-only
/* POSIX test double. Compile the kernel inventory and parser as-is. */
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include "ni050-disk.h"

#define IS_ENABLED(x) 0
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, y) ((x) = (y))
#define UPIU_TRANSACTION_NOP_OUT 0
#define UPIU_TRANSACTION_QUERY_REQ 0x16
#define QUERY_DESC_MAX_SIZE 255
#define QUERY_DESC_IDN_DEVICE 0
#define QUERY_DESC_IDN_UNIT 2
#define DEVICE_DESC_PARAM_NUM_LU 6
#define DEVICE_DESC_PARAM_MANF_ID 24
#define DEVICE_DESC_PARAM_SPEC_VER 16
#define UNIT_DESC_PARAM_BOOT_LUN_ID 4
#define UNIT_DESC_PARAM_UNIT_INDEX 2
#define UNIT_DESC_PARAM_LU_ENABLE 3
#define UNIT_DESC_PARAM_LOGICAL_BLK_SIZE 10
#define UNIT_DESC_PARAM_LOGICAL_BLK_COUNT 11
#define GFP_KERNEL 0
#define READ_16 0x88
#define HZ 100
#define REQ_OP_DRV_IN 1
#define IS_ERR(x) (!(x))
#define PTR_ERR(x) (-EIO)
#define kzalloc(s,f) calloc(1,s)
#define kfree_sensitive(x) free(x)
#define pr_info printf
#define pr_err printf
#define pr_err_ratelimited printf
#define be16_to_cpu(n) (n)

struct scsi_device { char model[17]; };
#define SAM_STAT_CHECK_CONDITION 2
#define UNIT_ATTENTION 6
struct scsi_sense_hdr { u8 response_code, sense_key, asc, ascq; };
struct scsi_exec_args { int *resid; struct scsi_sense_hdr *sshdr; };
struct ufs_hba {
	void *host, *dev;
	struct { unsigned max_lu_supported; } dev_info;
	unsigned luns_avail;
};
struct utp_upiu_query { unsigned opcode,idn,index,selector,length,value,reserved_osf,reserved[2]; };
struct utp_upiu_req {
	struct { unsigned data_segment_length,ehs_length,lun,flags,transaction_code,query_function; } header;
	struct utp_upiu_query qr;
};
static u64 get_unaligned_be64(const u8 *src)
{
	u64 out = 0;
	for (int i = 0; i < 8; i++)
		out = (out << 8) | src[i];
	return out;
}

static unsigned get_unaligned_be16(const u8 *src) { return src[0] * 256u + src[1]; }
static void put_unaligned_be64(u64 n, u8 *dst)
{
	for (int i = 7; i >= 0; i--, n >>= 8)
		dst[i] = n & 255;
}

static int ufshcd_read_desc_param(struct ufs_hba *, unsigned, unsigned, unsigned, u8 *, unsigned);
static int scsi_execute_cmd(struct scsi_device *, const u8 *, int, void *, unsigned,
			    int, int, const struct scsi_exec_args *);
static struct scsi_device *__scsi_add_device(void *, int, int, unsigned, void *);
static void scsi_device_put(struct scsi_device *s) { assert(s); }
static int device_property_count_u64(void *, const char *);
static int device_property_read_u64_array(void *, const char *, u64 *, unsigned);
/* Match kernel sign comparison diagnostics in the unchanged embedded source.
 * resid is int. ni_bs is constrained to [512,4096] before ni_read_one.
 * Negative resid converted to unsigned cannot equal those valid sizes.
 */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wsign-compare"
#include "ni050-host.h"
#pragma GCC diagnostic pop

static int fd;
static unsigned shift, reads, attempts;
static u64 disk_blocks;
static const char *mode;
static struct scsi_device dev = {"VIRTUAL"};
static bool fault(const char *s) { return !strcmp(mode, s); }

static unsigned units(void)
{
	return fault("four") || fault("wrong_last") || fault("last_disabled") ? 4 : 1;
}

static int device_property_count_u64(void *d, const char *key)
{
	assert(!d && !strcmp(key, "nura,verified-gpt-geometry"));
	return fault("no_map") ? -EINVAL : fault("short_map") ? 2 : (int)units() * 3;
}

static int device_property_read_u64_array(void *d, const char *key, u64 *a, unsigned n)
{
	assert(device_property_count_u64(d, key) == (int)n);
	for (unsigned i = 0; i < n; i += 3) {
		a[i] = (1u << shift) + fault("wrong_bs");
		a[i + 1] = disk_blocks + (i == 9 && fault("wrong_last"));
		a[i + 2] = fault("wrong_boot");
	}
	return fault("map_error") ? -EINVAL : 0;
}

static int ufshcd_read_desc_param(struct ufs_hba *h, unsigned id, unsigned idx, unsigned off,
				  u8 *p, unsigned len)
{
	struct utp_upiu_req r = {.header = {.transaction_code = 0x16, .query_function = 1},
				 .qr = {.opcode = 1, .idn = id, .index = idx, .length = len}};
	assert(h && !off && ni_dev_ok(&r));
	p[0] = 32;
	p[1] = id;
	if (!id) {
		p[6] = fault("extra_lu") ? 5 : units();
		p[16] = 3;
		p[17] = 16;
	} else {
		p[2] = idx;
		p[3] = !fault("disabled") && !(idx == 3 && fault("last_disabled"));
		p[4] = fault("invalid_boot") ? 3 : 0;
		p[10] = shift;
		put_unaligned_be64(fault("overflow") ? UINT64_MAX : disk_blocks, p+11);
	}
	return fault("descriptor") ? -EIO : 0;
}

static struct scsi_device *__scsi_add_device(void *host, int a, int b, unsigned lun, void *p)
{
	u8 c[6] = {0x12,0,0,0,36,0};
	assert(!host && !a && !b && !p && ni_stage == NI_SCAN);
	assert(ni_cdb(c, 6, true, 36, lun, ni_lun, ni_lba, ni_bs, ni_blocks));
	return fault("scan") ? NULL : &dev;
}

static int scsi_execute_cmd(struct scsi_device *s, const u8 *c, int dir, void *dst,
			    unsigned bs, int timeout, int retries, const struct scsi_exec_args *a)
{
	u64 n = get_unaligned_be64(c + 2);
	assert(s == &dev && timeout == 2 * HZ && !retries && ni_stage == NI_SCAN);
	assert(ni_cdb(c, 16, dir == REQ_OP_DRV_IN, bs, ni_lun, ni_lun, ni_lba, ni_bs, ni_blocks));
	reads++;
	if ((!strncmp(mode, "ua_", 3) && !fault("ua_late") && reads == 1) ||
	    (fault("ua_twice") && reads == 2) || (fault("ua_late") && reads == 2)) {
		*a->sshdr = (struct scsi_sense_hdr) {
			.response_code = fault("ua_deferred") ? 0x71 : fault("ua_descriptor") ? 0x72 : 0x70,
			.sense_key = fault("ua_key") ? 3 : UNIT_ATTENTION,
			.asc = fault("ua_asc") ? 0x28 : 0x29,
			.ascq = fault("ua_ascq") ? 1 : 0
		};
		*a->resid = fault("ua_negative") ? -1 : fault("ua_zero") ? 0 :
			    fault("ua_partial") ? (int)bs - 1 : fault("ua_over") ? (int)bs + 1 : (int)bs;
		if (fault("ua_stop"))
			ni_stop("injected");
		return fault("ua_host") ? 0x10002 : SAM_STAT_CHECK_CONDITION;
	}
	if (reads == 2 && fault("timeout")) {
		ni_stop("timeout");
		return -ETIMEDOUT;
	}
	if (reads == 3 && fault("array_io"))
		return -EIO;
	*a->resid = fault("short");
	return pread(fd, dst, bs, (ni_lun * disk_blocks + n) * bs) == bs ? 0 : -EIO;
}

static void policy(void)
{
	struct utp_upiu_req r = {.header = {.transaction_code = 0x16, .query_function = 1},
				 .qr = {.opcode = 1, .idn = 2, .length = 255}};
	assert(ni_uic(0x16, 0, 0, 0));
	assert(ni_uic(1, 0x15200000, 0, 0));
	assert(ni_uic(2, 0x00120004, 0, 16));
	assert(!ni_uic(2, 0x00120003, 0, 16));
	assert(!ni_uic(2, 0xff000000, 0, 0));
	assert(!ni_uic(4, 0x30000000, 0, 0));
	assert(!ni_uic(2, 0x30000000, 1, 0));
	assert(!ni_uic(2, 0x30000000, 0, 1));
	assert(!ni_uic(0x14, 0, 0, 0));
	ni_stage = NI_DESC;
	assert(ni_dev_ok(&r));
	r.qr.index = 0xc4;
	assert(!ni_dev_ok(&r)); /* RPMB */
	r.qr.index = 0;
	r.qr.idn = 5;
	assert(!ni_dev_ok(&r)); /* string */
	r.qr.idn = 2;
	r.header.data_segment_length = 1;
	assert(!ni_dev_ok(&r));
	assert(!ni_query(1,2,1,1,1,255,false));
	assert(!ni_query(1,2,1,0,1,254,false));
	for (unsigned op = 0; op <= 255; op++) {
		u8 c[16] = {[0]=op,[9]=1,[13]=1};
		u8 inq[6] = {op,0,0,0,36,0};
		assert(ni_cdb(c,16,true,512,0,0,1,512,4096) == (op == 0x88));
		assert(!ni_cdb(c,16,false,512,0,0,1,512,4096));
		assert(!ni_cdb(c,16,true,512,0xc4,0,1,512,4096));
		assert(!ni_cdb(c,16,true,512,0,1,1,512,4096));
		assert(!ni_cdb(c,16,true,512,0,0,2,512,4096));
		assert(!ni_cdb(c,16,true,256,0,0,1,512,4096));
		c[9] = 40;
		assert(!ni_cdb(c,16,true,512,0,0,40,512,4096));
		assert(ni_cdb(inq,6,true,36,0,0,0,512,4096) == (op == 0x12));
		inq[1] = 1;
		assert(!ni_cdb(inq,6,true,36,0,0,0,512,4096));
		for (unsigned id = 0; id <= 255; id++) {
			assert(ni_query(op,id,0,0,1,255,false) == (op == 1 && (id == 0 || id == 2)));
			assert(ni_query(op,id,0,0,1,0,true) == (op == 5 && id == 1));
			assert(ni_query(op,id,0,0,0x81,0,true) == (op == 6 && id == 1));
		}
	}
	ni_stage = NI_COLD;
}

static int boot(void)
{
	struct ufs_hba h = {};
	struct utp_upiu_req r = {};
	if (attempts++ || ni_stopped || ni_stage != NI_COLD)
		return -EPERM;
	ni_stage = NI_LINK;
	if (fault("calibration") || fault("link")) {
		ni_stop(mode);
		return -EIO;
	}
	ni_stage = NI_NOP;
	assert(ni_dev_ok(&r));
	ni_stage = NI_INIT;
	r.header.transaction_code = 0x16;
	r.header.query_function = 0x81;
	r.qr.idn = 1;
	r.qr.opcode = 6;
	assert(ni_dev_ok(&r));
	r.header.query_function = 1;
	r.qr.opcode = 5;
	assert(ni_dev_ok(&r));
	if (fault("init"))
		return -ETIMEDOUT;
	int rc = ni_inventory(&h);
	ni_stage = NI_END;
	assert(!ni_dev_ok(&r));
	return rc;
}

int main(int argc, char **argv)
{
	struct stat st;
	char *end;
	if (argc != 4 || lstat(argv[1], &st) || !S_ISREG(st.st_mode))
		return 2;
	fd = open(argv[1], O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode))
		return 2;
	unsigned long bs = strtoul(argv[2], &end, 10);
	if (*end || bs < 512 || bs > 4096 || bs & (bs - 1) || st.st_size % bs)
		return 2;
	shift = __builtin_ctzl(bs);
	mode = argv[3];
	disk_blocks = st.st_size / bs / (fault("four") ? 4 : 1);
	policy();
	int rc = boot();
	unsigned saved = reads;
	assert(boot() == -EPERM && reads == saved);
	if (rc)
		ni_stop("inventory");
	else
		printf("NI050 COMPLETE\n");
	fprintf(stderr, "reads=%u\n", reads);
	close(fd);
	return !!rc;
}
