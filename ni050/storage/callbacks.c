// SPDX-License-Identifier: GPL-2.0-only
/* Only fixtures live here. callbacks.inc contains actual kernel function bodies. */
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
typedef uint32_t u32;
typedef uint8_t u8;

enum failure {
	OK, HCE_PRE, HCE_READY, HCE_POST, NO_RX, NO_TX, TABLES, PHY_INIT,
	ISOLATION, CLOCKS, CAL0, CAL1, LINK_FAIL, ABSENT, NEGOTIATION, POST_FAIL, CASES
};
enum { CFG_PRE_INIT, CFG_POST_INIT, CFG_PRE_PWR_HS, CFG_POST_PWR_HS, CFG_TAG_MAX };
enum { PRE_CHANGE, POST_CHANGE, PA_AVAILRXDATALANES, PA_AVAILTXDATALANES };
enum ni_stage { NI_COLD, NI_LINK, NI_NOP, NI_INIT, NI_DESC, NI_SCAN, NI_DONE };
static enum ni_stage ni_stage;
static bool ni_stopped;
static struct {
	enum failure fault;
	int hce, links, operational, resets, uic, starts, logs;
	int clocks, isolated, samples, exits, writes;
} sim;

struct samsung_ufs_phy_cfg { int id; };
struct phy;
struct samsung_ufs_phy {
	int lane_cnt, ufs_phy_state, reg_pma;
	const struct samsung_ufs_phy_cfg * const *cfgs;
	const struct ops {
		int (*wait_for_cal)(struct phy *, u8);
		int (*wait_for_cdr)(struct phy *, u8);
	} *drvdata;
};
struct phy {
	struct { int bus_width; } attrs;
	struct samsung_ufs_phy state;
	int power_count;
};
struct exynos_ufs {
	struct phy *phy;
	struct ufs_hba *hba;
	int avail_ln_rx, avail_ln_tx, opts;
	struct variant { int (*pre_link)(struct exynos_ufs *); } *drv_data;
};
struct ufs_hba {
	int quirks;
	struct exynos_ufs *ufs;
	struct { int wb_enabled, wb_buf_flush_enabled, rtc_type, rtc_time_baseline; } dev_info;
};
struct uic_command { u32 command, argument1, argument2, argument3; bool cmd_active; };

#define dev_err(...) ((void)++sim.logs)
#define unlikely(x) (x)
#define WARN(x,...) assert(!(x))
#define get_samsung_ufs_phy(p) (&(p)->state)
#define PHY_PMA_TRSV_ADDR(r,i) (((r) + (i)*0x200) * 4)
#define TRSV_REG338 0x338
#define LN0_MON_RX_CAL_DONE 8
#define for_each_phy_cfg(cfg) for (; (cfg)->id; (cfg)++)
#define for_each_phy_lane(phy,i) for (i=0; i<(phy)->lane_cnt; i++)
#define samsung_ufs_phy_config(...) ((void)++sim.writes)
#define samsung_ufs_phy_ctrl_isol(phy,b) (sim.isolated=(b), !(b) && sim.fault==ISOLATION ? -EIO : 0)
#define clk_bulk_prepare_enable(...) (sim.fault==CLOCKS ? -EIO : (sim.clocks++,0))
#define clk_bulk_disable_unprepare(...) ((void)--sim.clocks)

static u32 sample(unsigned addr, unsigned delay, unsigned budget)
{
	assert(delay == 40 && budget == 4000);
	assert(addr == 0xce0u + 0x800u * sim.samples);
	int channel = sim.samples++;
	return sim.fault == (channel ? CAL1 : CAL0) ? 0 : 8;
}
#define readl_poll_timeout(addr,v,cond,delay,budget) \
	((v) = sample(addr, delay, budget), (cond) ? 0 : -ETIMEDOUT)

#define ufshcd_get_variant(h) ((h)->ufs)
#define UIC_ARG_MIB(x) (x)
#define ufshcd_dme_get(h,attr,p) ((void)(h), *(p) = ((attr)==PA_AVAILRXDATALANES ? \
	sim.fault==NO_RX : sim.fault==NO_TX) ? 1 : 2, 0)
#define phy_set_bus_width(p,w) ((p)->attrs.bus_width=(w))
#define phy_init(p) (sim.fault==PHY_INIT ? -EINVAL : samsung_ufs_phy_init(p))
#define phy_power_on(p) samsung_ufs_phy_power_on(p)
#define phy_power_off(p) assert(false)
#define phy_exit(p) ((void)++sim.exits)
#define EXYNOS_UFS_OPT_SKIP_CONFIG_PHY_ATTR 1
#define exynos_ufs_config_intr(...) ((void)0)
#define exynos_ufs_set_unipro_pclk_div(...) ((void)0)
#define exynos_ufs_setup_clocks(...) ((void)0)
#define exynos_ufs_config_unipro(...) ((void)0)
#define exynos_ufs_config_phy_time_attr(...) assert(false)
#define exynos_ufs_config_phy_cap_attr(...) assert(false)
#define ufshcd_is_hba_active(h) false
#define ufshcd_hba_stop(h) assert(false)
#define ufshcd_set_link_off(h) ((void)0)
#define ufshcd_vops_hce_enable_notify(h,s) ((void)(h), ++sim.hce, \
	sim.fault==((s)==PRE_CHANGE ? HCE_PRE : HCE_POST) ? -EIO : 0)
#define ufshcd_hba_start(h) ((void)++sim.starts)
#define ufshcd_delay_us(...) ((void)0)
#define ufshcd_wait_for_register(...) (sim.fault==HCE_READY ? -ETIMEDOUT : 0)
#define ufshcd_enable_intr(...) ((void)0)
#define UFSHCD_QUIRK_PERFORM_LINK_STARTUP_ONCE 1
#define UFSHCD_QUIRK_BROKEN_LCC 2
#define ufshcd_is_ufs_dev_active(h) true
#define ufshcd_vops_link_startup_notify(h,s) ((s)==PRE_CHANGE ? exynos_ufs_pre_link(h) : \
	(sim.fault==POST_FAIL ? -EIO : 0))
#define ufshcd_dme_link_startup(h) (++sim.links, sim.fault==LINK_FAIL ? -EIO : 0)
#define ufshcd_is_device_present(h) (sim.fault!=ABSENT)
#define ufshcd_update_evt_hist(...) ((void)0)
#define ufshcd_hba_enable(h) (assert(false), 0)
#define ufshcd_init_pwr_info(h) ((void)0)
#define ufshcd_print_pwr_info(h) ((void)0)
#define ufshcd_disable_device_tx_lcc(h) (assert(false), 0)
#define ufshcd_validate_link_params(h) (sim.fault==NEGOTIATION ? -ENOLINK : 0)
#define ufshcd_readl(...) ((void)0)
#define ufshcd_make_hba_operational(h) (++sim.operational, 0)
#define ni_stop(why) (ni_stopped=true)
#define cmpxchg(p,o,n) ({ __typeof__(*(p)) v = *(p); if (v==(o)) *(p)=(n); v; })
#define WRITE_ONCE(x,y) ((x)=(y))
#define READ_ONCE(x) (x)
#define ufshcd_vops_device_reset(h) (++sim.resets, -EOPNOTSUPP)
#define ufshcd_set_ufs_dev_active(h) ((void)0)
#define ufshcd_is_wb_allowed(h) false
#define UFS_RTC_RELATIVE 1
#define lockdep_assert_held(...) ((void)0)
#define pr_info_ratelimited(...) ((void)0)
#define ufshcd_ready_for_uic_cmd(h) ((void)(h),true)
#define init_completion(...) ((void)0)
#define ufshcd_dispatch_uic_cmd(...) ((void)++sim.uic)

/* No DMA. Count entry to the block layer, returning the simulated OCS. */
struct utp_upiu_query { unsigned opcode,idn,index,selector,length,value,reserved_osf,reserved[2]; };
struct utp_upiu_req {
	struct { unsigned data_segment_length,ehs_length,lun,flags,transaction_code,query_function; } header;
	struct utp_upiu_query qr;
};
struct request { int timeout; };
struct desc { struct { int ocs; } header; };
struct ufshcd_lrb { struct utp_upiu_req *ucd_req_ptr; struct desc *utr_descriptor_ptr; };
struct scsi_cmnd { struct request req; struct ufshcd_lrb lrb; };
static unsigned submissions;
#define NI_LUS 4u
#define UPIU_TRANSACTION_NOP_OUT 0
#define UPIU_TRANSACTION_QUERY_REQ 0x16
#define be16_to_cpu(n) (n)
#define scsi_cmd_priv(cmd) (&(cmd)->lrb)
#define scsi_cmd_to_rq(cmd) (&(cmd)->req)
#define msecs_to_jiffies(ms) (ms)
#define blk_execute_rq(rq,first) (submissions++,0)
#define BLK_STS_OK 0
#define blk_status_to_errno(sts) (-(sts))
typedef int blk_status_t;

#include "callbacks.inc"

static int pre_link(struct exynos_ufs *ufs)
{
	assert(ufs->avail_ln_rx == 2 && ufs->avail_ln_tx == 2);
	return sim.fault == TABLES ? -EIO : 0;
}

static void test(enum failure fault)
{
	const struct samsung_ufs_phy_cfg list[] = {{1}, {0}};
	const struct samsung_ufs_phy_cfg *cfgs[4] = {list};
	const struct ops ops = {.wait_for_cal = gs101_phy_wait_for_calibration};
	struct phy phy = {.state = {.cfgs = cfgs, .drvdata = &ops}};
	struct variant v = {.pre_link = pre_link};
	struct exynos_ufs ufs = {.phy = &phy, .opts = 1, .drv_data = &v};
	struct ufs_hba host = {.ufs = &ufs};
	struct uic_command get = {.command = 1, .argument1 = 0x15400000};

	memset(&sim, 0, sizeof(sim));
	sim.fault = fault;
	ufs.hba = &host;
	ni_stage = NI_COLD;
	ni_stopped = false;
	ufshcd_device_reset(&host);
	assert(ni_stage == NI_LINK && sim.resets == 1);
	int rc = ufshcd_hba_execute_hce(&host);
	if (!rc)
		rc = ufshcd_link_startup(&host);
	assert((rc == 0) == (fault == OK));
	assert(sim.operational == (fault == OK));
	assert(sim.starts == (fault != HCE_PRE));
	assert(sim.hce == ((fault == HCE_PRE || fault == HCE_READY) ? 1 : 2));
	assert(sim.links == (fault == OK || fault >= LINK_FAIL));
	if (fault == CAL0 || fault == CAL1) {
		assert(sim.samples == (fault == CAL0 ? 1 : 2));
		assert(!sim.clocks && sim.isolated && sim.exits == 1 && sim.logs >= 2);
		assert(phy.state.ufs_phy_state == CFG_PRE_INIT);
	}
	if (fault == CLOCKS || fault == ISOLATION)
		assert(sim.isolated && sim.exits == 1 && !sim.clocks && !sim.samples);
	if (!rc) {
		assert(sim.samples == 2 && sim.writes == 2 && sim.clocks == 1);
		assert(phy.state.ufs_phy_state == CFG_POST_INIT);
		assert(!__ufshcd_send_uic_cmd(&host, &get));
		assert(sim.uic == 1 && get.cmd_active);
		ni_stage = NI_DONE;
		assert(__ufshcd_send_uic_cmd(&host, &get) == -EPERM && ni_stopped);
	}
	ufshcd_device_reset(&host);
	assert(ni_stopped && sim.resets == 1);
	assert(__ufshcd_send_uic_cmd(&host, &get) == -EPERM);
	assert(sim.uic == (fault == OK));
}

static void test_reserved(void)
{
	struct desc desc = {};
	struct utp_upiu_req u = {};
	struct scsi_cmnd cmd = {.lrb = {&u, &desc}};
	struct ufs_hba h = {};

	ni_stage = NI_NOP;
	ni_stopped = false;
	assert(!ufshcd_issue_dev_cmd(&h, &cmd, 0, 50));
	assert(submissions == 1);
	u.header.transaction_code = UPIU_TRANSACTION_QUERY_REQ;
	u.header.query_function = 0x81;
	u.qr.idn = 1;
	u.qr.opcode = 6;
	ni_stage = NI_INIT;
	assert(!ufshcd_issue_dev_cmd(&h, &cmd, 0, 50));
	u.header.query_function = 1;
	u.qr.opcode = 5;
	assert(!ufshcd_issue_dev_cmd(&h, &cmd, 0, 50));
	ni_stage = NI_DESC;
	u.qr.opcode = 1;
	u.qr.idn = 2;
	u.qr.length = 255;
	assert(!ufshcd_issue_dev_cmd(&h, &cmd, 0, 50));
	assert(submissions == 4);
	u.qr.index = 0xc4;
	assert(ufshcd_issue_dev_cmd(&h, &cmd, 0, 50) == -EPERM && ni_stopped);
	u.qr.index = 0;
	assert(ufshcd_issue_dev_cmd(&h, &cmd, 0, 50) == -EPERM);
	assert(submissions == 4);
}

int main(void)
{
	assert(!DME_LINKSTARTUP_RETRIES);
	for (int i = 0; i < CASES; i++)
		test(i);
	test_reserved();
	printf("%d HCE/PHY/link scenarios, reset, UIC, reserved UPIU and STOP guards passed\n", CASES);
	return 0;
}
