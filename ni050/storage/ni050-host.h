/* SPDX-License-Identifier: GPL-2.0-only */
/* Single GS101 controller, one synchronous operation at a time. */
#if IS_ENABLED(CONFIG_SCSI_UFS_BSG) || IS_ENABLED(CONFIG_CHR_DEV_SG) || \
    IS_ENABLED(CONFIG_BLK_DEV_SD) || IS_ENABLED(CONFIG_BLK_DEV_BSG) || \
    IS_ENABLED(CONFIG_RPMB) || IS_ENABLED(CONFIG_SCSI_UFS_CRYPTO)
#error Incompatible userspace or storage interface for NI050
#endif
enum ni_stage { NI_COLD, NI_LINK, NI_NOP, NI_INIT, NI_DESC, NI_SCAN, NI_END };
static enum ni_stage ni_stage;
static bool ni_stopped;
static unsigned ni_lun = NI_LUS, ni_bs;
static u64 ni_blocks, ni_lba;

static void ni_stop(const char *why)
{
	WRITE_ONCE(ni_stopped, true);
	pr_err_ratelimited("NI050 STOP %s\n", why);
}

static bool ni_dev_ok(const struct utp_upiu_req *p)
{
	const struct utp_upiu_query *q = &p->qr;
	enum ni_stage stage = READ_ONCE(ni_stage);

	if (READ_ONCE(ni_stopped) || p->header.data_segment_length ||
	    p->header.ehs_length || p->header.lun || p->header.flags)
		return false;
	if (stage == NI_NOP)
		return p->header.transaction_code == UPIU_TRANSACTION_NOP_OUT;
	if (stage != NI_INIT && stage != NI_DESC)
		return false;
	return p->header.transaction_code == UPIU_TRANSACTION_QUERY_REQ &&
	       !q->value && !q->reserved_osf && !q->reserved[0] && !q->reserved[1] &&
	       ni_query(q->opcode, q->idn, q->index, q->selector,
			p->header.query_function, be16_to_cpu(q->length), stage == NI_INIT);
}

static int ni_read_one(void *ctx, u64 n, u8 *buf)
{
	struct scsi_device *sdev = ctx;
	u8 c[16] = { [0] = READ_16, [13] = 1 };
	int resid = -1, rc;
	struct scsi_sense_hdr sense = {};
	const struct scsi_exec_args args = { .resid = &resid, .sshdr = &sense };

	if (READ_ONCE(ni_stopped))
		return -EIO;
	put_unaligned_be64(n, c + 2);
	WRITE_ONCE(ni_lba, n);
	rc = scsi_execute_cmd(sdev, c, REQ_OP_DRV_IN, buf, ni_bs, HZ * 2, 0, &args);
	/* An INQUIRY does not consume a power-on Unit Attention. Only a
	 * rejected first header request with zero bytes transferred may
	 * consume one extra command. Never change CDB, LU or DMA direction.
	 */
	if (n == 1 && rc == SAM_STAT_CHECK_CONDITION && resid == ni_bs &&
	    (sense.response_code == 0x70 || sense.response_code == 0x72) &&
	    sense.sense_key == UNIT_ATTENTION && sense.asc == 0x29 &&
	    !sense.ascq && !READ_ONCE(ni_stopped)) {
		pr_info("NI052 UA power-on LU %u\n", ni_lun);
		resid = -1;
		rc = scsi_execute_cmd(sdev, c, REQ_OP_DRV_IN, buf, ni_bs,
				      HZ * 2, 0, &args);
	}
	if (rc)
		pr_info("NI052 READ failed %d %d %x %x %x %x\n", rc, resid,
			sense.response_code, sense.sense_key, sense.asc, sense.ascq);
	WRITE_ONCE(ni_lba, 0);
	if (rc || resid || READ_ONCE(ni_stopped))
		return -EIO;
	return 0;
}

static int ni_inventory(struct ufs_hba *hba)
{
	u8 d[QUERY_DESC_MAX_SIZE] = {};
	struct ni_table *t;
	unsigned lun, i, count;
	u64 blocks[NI_LUS], pinned[3 * NI_LUS];
	u32 bs[NI_LUS], boot[NI_LUS];
	const char *map = "nura,verified-gpt-geometry";
	int rc;

	WRITE_ONCE(ni_stage, NI_DESC);
	rc = ufshcd_read_desc_param(hba, QUERY_DESC_IDN_DEVICE, 0, 0, d, sizeof(d));
	if (rc || d[0] < 26 || d[1] != QUERY_DESC_IDN_DEVICE)
		return -EIO;

	count = d[DEVICE_DESC_PARAM_NUM_LU];
	pr_info("NI050 UFS %04x %04x %u\n", get_unaligned_be16(d + DEVICE_DESC_PARAM_MANF_ID),
		get_unaligned_be16(d + DEVICE_DESC_PARAM_SPEC_VER), count);
	if (!count || count > NI_LUS)
		return -ERANGE;
	hba->dev_info.max_lu_supported = count;
	hba->luns_avail = count;
	for (lun = 0; lun < count; lun++) {
		unsigned shift;

		memset(d, 0, sizeof(d));
		WRITE_ONCE(ni_stage, NI_DESC);
		rc = ufshcd_read_desc_param(hba, QUERY_DESC_IDN_UNIT, lun, 0, d, sizeof(d));
		if (rc || d[0] < 19 || d[1] != QUERY_DESC_IDN_UNIT ||
		    d[UNIT_DESC_PARAM_UNIT_INDEX] != lun || d[UNIT_DESC_PARAM_LU_ENABLE] != 1)
			return -EIO;
		shift = d[UNIT_DESC_PARAM_LOGICAL_BLK_SIZE];
		if (shift < 9 || shift > 12)
			return -ERANGE;
		bs[lun] = 1u << shift;
		blocks[lun] = get_unaligned_be64(d + UNIT_DESC_PARAM_LOGICAL_BLK_COUNT);
		boot[lun] = d[UNIT_DESC_PARAM_BOOT_LUN_ID];
		if (!ni_geometry(blocks[lun], bs[lun]) || boot[lun] > 2)
			return -ERANGE;
		pr_info("NI050 GEOMETRY %u %u %llu %u\n",
			lun, bs[lun], blocks[lun], boot[lun]);
	}
	/* Descriptor-only until every LU is independently identified. Never
	 * derive authorization for an end-of-disk read from the disk itself.
	 */
	if (device_property_count_u64(hba->dev, map) != 3 * (int)count ||
	    device_property_read_u64_array(hba->dev, map, pinned, 3 * count)) {
		pr_info("NI050 BLOCKED geometry only\n");
		return -EPERM;
	}
	for (lun = 0; lun < count; lun++)
		if (pinned[3 * lun] != bs[lun] || pinned[3 * lun + 1] != blocks[lun] ||
		    pinned[3 * lun + 2] != boot[lun])
			return -ERANGE;
	for (lun = 0; lun < count; lun++) {
		struct scsi_device *sdev;
		const char *error;
		unsigned parts = 0;

		if (READ_ONCE(ni_stopped))
			return -EIO;
		ni_bs = bs[lun];
		ni_blocks = blocks[lun];
		pr_info("NI050 LU %u %u %llu\n", lun, ni_bs, ni_blocks);
		WRITE_ONCE(ni_lun, lun);
		WRITE_ONCE(ni_stage, NI_SCAN);
		sdev = __scsi_add_device(hba->host, 0, 0, lun, NULL);
		if (IS_ERR(sdev))
			return PTR_ERR(sdev);
		/* Sanitize model to a single bounded token, never VPD. */
		if (sdev->model[0]) {
			char model[17] = {};

			for (i = 0; i < 16 && sdev->model[i]; i++) {
				u8 c = sdev->model[i];

				model[i] = ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
					    (c >= 'a' && c <= 'z')) ? c : '_';
			}
			pr_info("NI050 MODEL %u %s\n", lun, model);
		}
		t = kzalloc(sizeof(*t), GFP_KERNEL);
		if (!t) {
			scsi_device_put(sdev);
			return -ENOMEM;
		}
		error = ni_parse(t, ni_blocks, ni_bs, ni_read_one, sdev);
		WRITE_ONCE(ni_lun, NI_LUS);
		scsi_device_put(sdev);
		if (error) {
			pr_err("NI050 INVALID %u %s\n", lun, error);
			kfree_sensitive(t);
			return -EINVAL;
		}
		pr_info("NI050 GPT %u %llu %llu\n", lun, ni_le64(t->h[0] + 40),
			ni_le64(t->h[0] + 48));
		for (i = 0; i < NI_COUNT; i++) {
			u8 *p = t->entries + i * NI_ENTRY;

			if (ni_le64(p + 32)) {
				parts++;
				pr_info("NI050 PART %u %u %llu %llu %s\n", lun, i + 1,
					ni_le64(p + 32), ni_le64(p + 40), ni_name(p));
			}
		}
		kfree_sensitive(t);
		if (READ_ONCE(ni_stopped))
			return -EIO;
		pr_info("NI050 END %u %u\n", lun, parts);
	}
	return 0;
}
