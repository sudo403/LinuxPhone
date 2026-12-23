/* Vergleicht drivers/power/supply/max77759_msc.c mit Googles msc_logic() an simulierten Ladeverläufen. */
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "ersatz.h"
#include "max77759_msc.h"

/* --- Googles Seite: nur die benutzten Felder --- */
typedef int64_t ktime_t;
struct gbms_chg_profile {
	int temp_nb_limits, volt_nb_limits, aafv_nb_limits;
	int temp_limits[10], volt_limits[5], topoff_limits[10];
	int *cccm_limits;
	u32 aafv_cycles[16], aafv_offsets[16], aafv_offset;
	int fv_uv_resolution, fv_uv_margin_dpct, fv_dc_ratio, cv_range_accuracy, cv_otv_margin, cv_debounce_cnt;
	int cv_update_interval, cv_tier_ov_cnt, cv_tier_switch_cnt;
};
#define GBMS_CCCM_LIMITS(p, ti, vi) (((ti) >= 0 && (vi) >= 0 && (vi) < (p)->volt_nb_limits) ? (p)->cccm_limits[(ti) * (p)->volt_nb_limits + (vi)] : 0)
enum { POWER_SUPPLY_CHARGE_TYPE_UNKNOWN, POWER_SUPPLY_CHARGE_TYPE_NONE, POWER_SUPPLY_CHARGE_TYPE_TRICKLE,
       POWER_SUPPLY_CHARGE_TYPE_FAST, POWER_SUPPLY_CHARGE_TYPE_TAPER_EXT };
enum { GM_NONE = 100, GM_SEED, GM_DSG, GM_LAST, GM_VSWITCH, GM_VOVER, GM_PULLBACK, GM_FAST, GM_TYPE, GM_DLY, GM_STEADY,
       GM_TIERCNTING, GM_RAISE, GM_WAIT, GM_RSTC, GM_NEXT, GM_NYET, GM_DONE };
enum { UNSER_JEITA = MSC_JEITA };
static const int zu_google[] = { GM_NONE, GM_SEED, GM_DSG, GM_LAST, GM_VSWITCH, GM_VOVER, GM_PULLBACK, GM_FAST, GM_TYPE, GM_DLY,
	GM_STEADY, GM_TIERCNTING, GM_RAISE, GM_WAIT, GM_RSTC, GM_NEXT, GM_NYET, GM_DONE, -1 };
#define MSC_DEFAULT_UPDATE_INTERVAL 30000
#define GBMS_CS_FLAG_DIRECT_CHG 1
#define VOTABLE_MSC_LAST ""
#define BATT_PRLOG_ALWAYS 0
#define BATT_PRLOG_DEBUG 0
#define BATT_PRLOG_LAST_LOG_COUNT 10
#define batt_prlog(...) do { } while (0)
#define batt_prlog_level(x) ((void)(x), 0)
#define gbms_info(...) do { } while (0)
#define pr_debug(...) do { } while (0)
#define mutex_lock(x) do { } while (0)
#define mutex_unlock(x) do { } while (0)
#define __pm_stay_awake(x) do { } while (0)
#define __pm_relax(x) do { } while (0)
#define gvotable_election_get_handle(x) 0
#define gvotable_cast_int_vote(...) do { } while (0)
#define gbms_chg_stats_tier(...) do { } while (0)
#define batt_chg_stats_update(...) do { } while (0)
#define batt_chg_vbat2tier(x) (0)
#define batt_needs_more_power(a, b) false
#define get_boot_sec() 0
struct power_supply { int x; };
enum { POWER_SUPPLY_PROP_CURRENT_NOW, POWER_SUPPLY_PROP_VOLTAGE_NOW };
static int g_temp, g_vbatt, g_ibatt;
#define GPSY_GET_INT_PROP(p, w, e) (*(e) = 0, g_ibatt)
#define GPSY_GET_PROP(p, w) (g_vbatt)
struct batt_drv {
	struct gbms_chg_profile chg_profile;
	struct power_supply *fg_psy;
	union { struct { int chg_type, vchrg, flags; } f; } chg_state;
	int vbatt_idx, fv_uv, temp_idx, profile_vbatt_idx, cc_max, cc_max_pullback, msc_state, msc_irdrop_state;
	int checked_cv_cnt, checked_ov_cnt, checked_tier_switch_cnt, jeita_stop_charging, msc_update_interval, topoff, last_log_cnt;
	bool dc_irdrop, allow_higher_fv, pullback_current, hold_taper_ws, need_mp;
	u32 cv_max_temp;
	void *taper_ws, *msc_last_votable;
	struct { int last_update, max_charge_voltage, tier_stats[4]; } ce_data;
	int stats_lock;
};
static int gbatt_get_raw_temp(struct batt_drv *b, int *t) { *t = g_temp; return 0; }
/* batt_reset_chg_drv_state(), nur die Felder von msc_logic() */
static void batt_reset_chg_drv_state(struct batt_drv *b)
{
	b->temp_idx = b->vbatt_idx = b->profile_vbatt_idx = -1;
	b->fv_uv = -1; b->cc_max = -1; b->cc_max_pullback = -1; b->msc_update_interval = -1; b->jeita_stop_charging = -1;
	b->msc_state = -1; b->msc_irdrop_state = -1;
	b->checked_cv_cnt = b->checked_ov_cnt = b->checked_tier_switch_cnt = 0;
}
#define MSC_NONE GM_NONE
#define MSC_SEED GM_SEED
#define MSC_DSG GM_DSG
#define MSC_LAST GM_LAST
#define MSC_VSWITCH GM_VSWITCH
#define MSC_VOVER GM_VOVER
#define MSC_PULLBACK GM_PULLBACK
#define MSC_FAST GM_FAST
#define MSC_TYPE GM_TYPE
#define MSC_DLY GM_DLY
#define MSC_STEADY GM_STEADY
#define MSC_TIERCNTING GM_TIERCNTING
#define MSC_RAISE GM_RAISE
#define MSC_WAIT GM_WAIT
#define MSC_RSTC GM_RSTC
#define MSC_NEXT GM_NEXT
#define MSC_NYET GM_NYET
#define MSC_DONE GM_DONE
#define MSC_HEALTH 200
#define MSC_HEALTH_PAUSE 201
#define MSC_HEALTH_ALWAYS_ON 202
static int msc_logic(struct batt_drv *batt_drv);
#include "google.inc"

static u32 zufall_st = 1;
static u32 zufall(void) { zufall_st ^= zufall_st << 13; zufall_st ^= zufall_st >> 17; zufall_st ^= zufall_st << 5; return zufall_st; }
static int zw(int a, int b) { return a + (int)(zufall() % (u32)(b - a + 1)); }

int main(int argc, char **argv)
{
	const int laeufe = argc > 1 ? atoi(argv[1]) : 20000;
	struct max77759_msc m;
	struct batt_drv b;
	long schritte = 0, gesehen[20] = { 0 }, innen[20] = { 0 };
	int lauf, ti, vi;

	if (max77759_msc_profil_lesen(NULL, &m.p))
		return puts("Profil nicht lesbar"), 1;
	printf("Tabelle (mA):\n");
	for (ti = 0; ti < m.p.temp_n - 1; ti++) {
		printf("  %4.1f-%4.1f C:", m.p.temp[ti] / 10.0, m.p.temp[ti + 1] / 10.0);
		for (vi = 0; vi < m.p.volt_n; vi++)
			printf(" %5d", m.p.cc[ti][vi] / 1000);
		puts("");
	}
	for (lauf = 0; lauf < laeufe; lauf++) {
		static int cc[60];
		const int zyklen = zw(0, 1100);
		/* einfacher Akku: Leerlaufspannung, Innenwiderstand, Quelle mit Höchststrom */
		double ocv = zw(3300, 4440) * 1000.0, r = zw(20, 120) / 1000.0, temp = zw(-30, 580), quelle = zw(100, 4000) * 1000.0;
		const double tempgang = zw(-20, 20) / 10.0, laden = zw(1, 60) * 10.0;
		int n = zw(50, 400), i;

		memset(&b, 0, sizeof(b));
		b.chg_profile.temp_nb_limits = m.p.temp_n; b.chg_profile.volt_nb_limits = m.p.volt_n;
		memcpy(b.chg_profile.temp_limits, m.p.temp, sizeof(m.p.temp));
		memcpy(b.chg_profile.volt_limits, m.p.volt, sizeof(m.p.volt));
		for (ti = 0; ti < m.p.temp_n - 1; ti++)
			for (vi = 0; vi < m.p.volt_n; vi++)
				cc[ti * m.p.volt_n + vi] = m.p.cc[ti][vi];
		b.chg_profile.cccm_limits = cc;
		b.chg_profile.aafv_nb_limits = m.p.aafv_n;
		memcpy(b.chg_profile.aafv_cycles, m.p.aafv_zyklen, sizeof(m.p.aafv_zyklen));
		memcpy(b.chg_profile.aafv_offsets, m.p.aafv_mv, sizeof(m.p.aafv_mv));
		b.chg_profile.aafv_offset = gbms_aafv_get_offset(&b.chg_profile, zyklen) * 1000;
		b.chg_profile.fv_uv_resolution = m.p.fv_schritt; b.chg_profile.fv_uv_margin_dpct = m.p.fv_spielraum_dpct;
		b.chg_profile.cv_range_accuracy = m.p.cv_naehe; b.chg_profile.cv_otv_margin = m.p.cv_ueber;
		b.chg_profile.cv_debounce_cnt = m.p.cv_entprellen; b.chg_profile.cv_update_interval = 2000;
		b.chg_profile.cv_tier_ov_cnt = m.p.cv_ov_zahl; b.chg_profile.cv_tier_switch_cnt = m.p.cv_wechsel_zahl;
		b.cv_max_temp = 100000;
		batt_reset_chg_drv_state(&b);
		max77759_msc_neu(&m, max77759_msc_aafv(&m.p, zyklen));
		if (m.aafv_uv != (int)b.chg_profile.aafv_offset)
			return printf("Alterung: %d statt %u bei %d Zyklen\n", m.aafv_uv, b.chg_profile.aafv_offset, zyklen), 1;

		for (i = 0; i < n; i++) {
			const int fv = m.fv_uv > 0 ? m.fv_uv : 0, strom = m.cc_ua;
			enum max77759_msc_art art = MSC_ART_KEINE;
			double ib = -zw(0, 900) * 1000.0;		/* Last des Handys */
			bool stopp_g;

			if (strom > 0 && fv > 0) {
				const double max_cv = (fv - ocv) / r;

				ib += quelle;
				if (ib > strom) ib = strom;
				art = MSC_ART_SCHNELL;
				if (ib > max_cv) { ib = max_cv; art = MSC_ART_AUSLAUF; if (ib < 250000) art = MSC_ART_KEINE; }
				if (ocv < 3000000) art = MSC_ART_VORLADEN;
			}
			if (zw(0, 40) == 0) art = zw(0, 3);		/* Überraschungen vom Chip */
			if (zw(0, 60) == 0) ocv += zw(-60, 60) * 1000;
			if (zw(0, 30) == 0 && strom) ib = strom;
			ocv += ib * laden / 4000000.0;
			temp += tempgang * zw(0, 10) / 10.0;
			g_temp = temp; g_vbatt = ocv + ib * r + zw(-4, 4) * 1000; g_ibatt = -ib;

			b.chg_state.f.vchrg = g_vbatt / 1000;
			b.chg_state.f.chg_type = art == MSC_ART_SCHNELL ? POWER_SUPPLY_CHARGE_TYPE_FAST :
				art == MSC_ART_AUSLAUF ? POWER_SUPPLY_CHARGE_TYPE_TAPER_EXT :
				art == MSC_ART_VORLADEN ? POWER_SUPPLY_CHARGE_TYPE_TRICKLE : POWER_SUPPLY_CHARGE_TYPE_NONE;
			msc_logic(&b);
			max77759_msc_schritt(&m, g_temp, g_vbatt, g_ibatt, art);
			schritte++; gesehen[m.zustand]++;
			if (b.msc_irdrop_state >= 100 && b.msc_irdrop_state < 120 && m.zustand != UNSER_JEITA) innen[b.msc_irdrop_state - 100]++;

			stopp_g = b.jeita_stop_charging != 0;
			if (stopp_g != ((int)m.zustand == UNSER_JEITA) ||
			    (!stopp_g && (b.fv_uv != m.fv_uv || b.cc_max != m.cc_ua || b.vbatt_idx != m.vbatt_idx ||
			     b.temp_idx != m.temp_idx || b.msc_update_interval != m.warte_ms || b.msc_state != zu_google[m.zustand] ||
			     b.checked_cv_cnt != m.cv_zahl || b.checked_ov_cnt != m.ov_zahl || b.checked_tier_switch_cnt != m.wechsel_zahl))) {
				printf("ABWEICHUNG Lauf %d Schritt %d: T %d V %d I %d Art %d\n  Google fv %d cc %d v%d t%d %d ms Zustand %d Zaehler %d/%d/%d Stopp %d\n  wir    fv %d cc %d v%d t%d %d ms Zustand %d Zaehler %d/%d/%d\n",
				       lauf, i, g_temp, g_vbatt, g_ibatt, art, b.fv_uv, b.cc_max, b.vbatt_idx, b.temp_idx, b.msc_update_interval,
				       b.msc_state, b.checked_cv_cnt, b.checked_ov_cnt, b.checked_tier_switch_cnt, stopp_g,
				       m.fv_uv, m.cc_ua, m.vbatt_idx, m.temp_idx, m.warte_ms, zu_google[m.zustand], m.cv_zahl, m.ov_zahl, m.wechsel_zahl);
				return 1;
			}
		}
	}
	printf("gleich: %d Verläufe, %ld Schritte\nZustände:", laeufe, schritte);
#undef MSC_NONE
	for (vi = 0; vi < 19; vi++)
		printf(" %s %ld", max77759_msc_name(vi), gesehen[vi]);
	printf("\nZweige der Spannungsregelung (Google, zuletzt durchlaufen):");
	for (vi = 0; vi < 19; vi++)
		if (innen[vi]) printf(" %s %ld", max77759_msc_name(vi), innen[vi]);
	puts("");
	return 0;
}
