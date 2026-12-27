// SPDX-License-Identifier: GPL-2.0
// Linked into a diskless QEMU virt kernel only. Abstract test load and
// quantized cooling states, never GS101 power or measured temperatures.
#include <linux/init.h>
#include <linux/reboot.h>
#include "thermal_core.h"
#include "ni04-cold.h"

static int temp;
static unsigned long state;
static unsigned int calls;
static struct thermal_cooling_device *mock;

static bool match(struct thermal_zone_device *tz, const struct thermal_trip *t,
                  struct thermal_cooling_device *c, struct cooling_spec *spec)
{
	if (t->type == THERMAL_TRIP_CRITICAL)
		return false;
	if (t->type == THERMAL_TRIP_ACTIVE)
		spec->lower = spec->upper = 3;
	return c == mock;
}
static int read_temp(struct thermal_zone_device *tz, int *t)
{
	*t = temp;
	return 0;
}
static int maximum(struct thermal_cooling_device *c, unsigned long *v)
{
	*v = 3;
	return 0;
}
static int get(struct thermal_cooling_device *c, unsigned long *v)
{
	*v = state;
	return 0;
}
static int set(struct thermal_cooling_device *c, unsigned long v)
{
	state = v;
	return 0;
}
static int demand(struct thermal_cooling_device *c, u32 *p)
{
	calls++;
	*p = 4000;
	return 0;
}
static int decode(struct thermal_cooling_device *c, unsigned long v, u32 *p)
{
	*p = 4000 - 1000 * v;
	return 0;
}
static int encode(struct thermal_cooling_device *c, u32 p, unsigned long *v)
{
	*v = 4 - clamp(p / 1000, 1U, 4U);
	return 0;
}
static bool __init check_vote(struct thermal_zone_device *tz)
{
	struct ni04_vote a = { .actor = mock, .level = 1 };
	struct ni04_vote b = { .actor = mock, .level = 2 };
	struct thermal_zone_device *first, *second;
	bool ok;

	temp = NI04_COLD;
	if (!IS_ERR(ni04_add(tz, &a)))
		return false;
	temp = 38000;
	first = ni04_add(tz, &a);
	if (IS_ERR(first))
		return false;
	ok = !thermal_zone_device_enable(first) && state == 1;
	second = ni04_add(tz, &b);
	if (IS_ERR(second)) {
		ni04_drop(tz, &a, first);
		return false;
	}
	ok &= !thermal_zone_device_enable(second) && state == 2;
	ni04_drop(tz, &a, first);
	ok &= state == 2;
	ni04_drop(tz, &b, second);
	pr_info("N04 cold retained=%d released=%lu\n", ok, state);
	return ok && !state;
}

static int __init run_zone(bool ipa, int index)
{
	static const struct thermal_zone_device_ops ops = {
		.should_bind = match, .get_temp = read_temp,
	};
	static const int limits[][3] = NI04_TRIPS;
	const int *p = limits[index];
	const struct thermal_trip trips[] = {
		{ .type = THERMAL_TRIP_PASSIVE, .temperature = p[0], .hysteresis = 2000 },
		{ .type = THERMAL_TRIP_PASSIVE, .temperature = p[1], .hysteresis = 5000 },
		{ .type = THERMAL_TRIP_ACTIVE, .temperature = p[2], .hysteresis = 5000 },
	};
	struct thermal_zone_params params = { .sustainable_power = 2000 };
	struct thermal_cooling_device_ops actor = {
		.get_max_state = maximum, .get_cur_state = get, .set_cur_state = set,
	};
	struct thermal_zone_device *tz;
	char pa[] = "power_allocator";
	int points[] = { 38000, 40000, p[0]-1000, p[0]+1000, p[1], p[1]+8000, p[0]-4000, 39000 };
	int i, ret = -EINVAL;

	if (ipa) {
		actor.get_requested_power = demand;
		actor.power2state = encode;
		actor.state2power = decode;
	}
	temp = 35000;
	state = calls = 0;
	mock = thermal_cooling_device_register("ni04-test", NULL, &actor);
	if (IS_ERR(mock))
		return PTR_ERR(mock);
	tz = thermal_zone_device_register_with_trips(ipa ? "big-thermal" : "ni04-test", trips, ipa ? 2 : 1, NULL,
						     &ops, &params, 0, 0);
	if (IS_ERR(tz))
		goto out;
	if (thermal_zone_device_enable(tz) || (ipa && thermal_zone_device_set_policy(tz, pa)))
		goto unregister;
	if (ipa) {
		tz->tzp->k_po = tz->tzp->k_pu = 60 * 1024 / 1000;
		tz->tzp->k_i = 50 * 1024 / 1000;
		tz->tzp->integral_cutoff = 10000;
	}
	if (!check_vote(tz))
		goto unregister;
	for (i = 0; i < ARRAY_SIZE(points); i++) {
		temp = points[i];
		thermal_zone_device_update(tz, THERMAL_EVENT_UNSPECIFIED);
		pr_info("N04 %s T=%d state=%lu calls=%u\n", tz->governor->name, temp, state, calls);
		if ((i < 3 && state) || (i == 3 && (ipa ? !calls : !state)) ||
		    (i == 5 && (ipa ? !state : state != 3)) || (i == 7 && state))
			goto unregister;
	}
	ret = 0;
unregister:
	thermal_zone_device_unregister(tz);
out:
	thermal_cooling_device_unregister(mock);
	mock = NULL;
	return ret;
}
static int stops;
static void record_stop(struct thermal_zone_device *tz)
{
	stops++;
}

static int __init verify_guards(void)
{
	static const int guards[] = NI04_ZONE_GUARDS;
	static const struct thermal_zone_device_ops ops = {
		.get_temp = read_temp, .critical = record_stop, .hot = record_stop,
	};

	for (int i = 0; i < ARRAY_SIZE(guards); i++) {
		struct thermal_trip trips[] = {
			{ .type = THERMAL_TRIP_HOT, .temperature = 115000 },
			{ .type = THERMAL_TRIP_CRITICAL, .temperature = guards[i] },
		};
		struct thermal_zone_device *tz;
		int before = stops;

		temp = guards[i] - 1000;
		tz = thermal_zone_device_register_with_trips("test-guard", trips, 2, NULL,
							     &ops, NULL, 0, 0);
		if (IS_ERR(tz))
			return -ENODEV;
		thermal_zone_device_enable(tz);
		if (stops != before)
			return -EINVAL;
		temp = guards[i];
		thermal_zone_device_update(tz, THERMAL_EVENT_UNSPECIFIED);
		if (stops != before + 1)
			return -EINVAL;
		temp = 115000;
		thermal_zone_device_update(tz, THERMAL_EVENT_UNSPECIFIED);
		thermal_zone_device_unregister(tz);
		if (stops != before + 2)
			return -EINVAL;
	}
	pr_info("N04 critical+hot callbacks=%d\n", stops);
	return 0;
}

/* QEMU only. Feed sampled data, not an estimate of intervening IRQs. */
#include "ni44-response.h"
static unsigned long replay_ms;
static struct ni44_response replay;
static int test_trend(struct thermal_zone_device *tz, const struct thermal_trip *t,
                      enum thermal_trend *trend)
{
	int d = ni44_trend(&replay, replay_ms, 50, tz->last_temperature,
			   tz->temperature, trip_to_trip_desc(t)->threshold);

	*trend = d > 0 ? THERMAL_TREND_RAISING :
		 d < 0 ? THERMAL_TREND_DROPPING : THERMAL_TREND_STABLE;
	return 0;
}

static int __init replay_zone(bool updated)
{
	static const struct { int ms, mc; } points[] = {
#include "replay44.inc"
		{359000, 38000}, {359100, 38000}
	};
	struct thermal_zone_device_ops ops = { .should_bind = match, .get_temp = read_temp };
	struct thermal_trip trip = {
		.type = THERMAL_TRIP_PASSIVE, .temperature = 70000, .hysteresis = 2000,
	};
	struct thermal_cooling_device_ops actor = {
		.get_max_state = maximum, .get_cur_state = get, .set_cur_state = set,
	};
	struct thermal_zone_device *tz;
	int i, ret = -EINVAL;

	if (updated)
		ops.get_trend = test_trend;
	temp = 35000;
	state = calls = 0;
	mock = thermal_cooling_device_register("ni44-test", NULL, &actor);
	if (IS_ERR(mock))
		return PTR_ERR(mock);
	tz = thermal_zone_device_register_with_trips("ni44-test", &trip, 1, NULL,
						     &ops, NULL, 0, 0);
	if (IS_ERR(tz))
		goto out;
	if (thermal_zone_device_enable(tz))
		goto unregister;
	for (i = 0; i < ARRAY_SIZE(points); i++) {
		replay_ms = points[i].ms;
		temp = points[i].mc;
		thermal_zone_device_update(tz, THERMAL_EVENT_UNSPECIFIED);
		pr_info("N044 replay new=%d ms=%lu T=%d state=%lu\n",
			updated, replay_ms, temp, state);
		if ((temp == 60000 && !!state != updated) || (temp >= 70000 && !state))
			goto unregister;
	}
	if (!state)
		ret = 0;
unregister:
	thermal_zone_device_unregister(tz);
out:
	thermal_cooling_device_unregister(mock);
	mock = NULL;
	return ret;
}

static int __init ni04_vm(void)
{
	int sw = run_zone(false, 0) || replay_zone(false) || replay_zone(true);
	int pa = run_zone(true, 0) || verify_guards();

	pr_info("N04 VM %d %d\n", sw, pa);
	kernel_power_off();
	return 0;
}
late_initcall_sync(ni04_vm);
