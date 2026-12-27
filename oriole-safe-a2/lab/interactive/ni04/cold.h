// SPDX-License-Identifier: GPL-2.0
/* One short-lived consumer of an existing actor. No edits to sensor trips,
 * no emulation, no writes to cur_state, no restoration of a saved limit.
 * Caller owns a live physical zone and rechecks binding before dereference. */
#include "ni04-limits.h"
struct ni04_vote {
	struct thermal_cooling_device *actor;
	unsigned long level;
	int sample;
};

static bool ni04_bind(struct thermal_zone_device *tz, const struct thermal_trip *trip,
		      struct thermal_cooling_device *c, struct cooling_spec *spec)
{
	struct ni04_vote *v = thermal_zone_device_priv(tz);

	if (v->actor != c || !v->level || v->level > c->max_state)
		return false;
	spec->lower = spec->upper = v->level;
	return true;
}

static int ni04_sample(struct thermal_zone_device *tz, int *temp)
{
	struct ni04_vote *v = thermal_zone_device_priv(tz);

	*temp = v->sample;
	return 0;
}

static struct thermal_zone_device *ni04_add(struct thermal_zone_device *source,
					   struct ni04_vote *v)
{
	static const struct thermal_zone_device_ops ops = {
		.should_bind = ni04_bind, .get_temp = ni04_sample,
	};
	static const struct thermal_trip trip = {
		.type = THERMAL_TRIP_ACTIVE, .temperature = 1000,
	};
	struct thermal_zone_params params = {
		.no_hwmon = true, .governor_name = "step_wise",
	};
	int ret = thermal_zone_get_temp(source, &v->sample);

	if (ret || v->sample <= trip.temperature || v->sample >= NI04_COLD)
		return ERR_PTR(ret ?: -ERANGE);
	/* Take one fresh reading before registration to avoid nested tz locks. */
	return thermal_zone_device_register_with_trips("ni04-cold", &trip, 1, v,
						       &ops, &params, 0, 0);
}

static bool ni04_bound(struct thermal_zone_device *tz, struct ni04_vote *v)
{
	struct thermal_trip_desc *td;
	struct thermal_instance *ti;

	lockdep_assert_held(&tz->lock);
	for_each_trip_desc(tz, td)
		list_for_each_entry(ti, &td->thermal_instances, trip_node)
			if (ti->cdev == v->actor)
				return true;
	return false;
}

static void ni04_drop(struct thermal_zone_device *source, struct ni04_vote *v,
		      struct thermal_zone_device *probe)
{
	thermal_zone_device_unregister(probe);
	guard(thermal_zone)(source);
	if (ni04_bound(source, v))
		thermal_cdev_update_nocheck(v->actor);
}
