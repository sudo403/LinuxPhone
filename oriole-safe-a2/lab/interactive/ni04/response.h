/* SPDX-License-Identifier: GPL-2.0-only */
/* The zone mutex serializes updates. No new thresholds, timer or sensor read. */
#pragma once
struct ni44_response {
	unsigned long since;
	int falling;
};

/* Require one passive sampling interval before relaxing a cooling vote.
 * Never delay a temperature rise. A level low plateau must also release
 * a vote if the first falling edge was suppressed. Units are milliseconds. */
static inline int ni44_trend(struct ni44_response *s, unsigned long now,
			     unsigned long interval, int previous, int temp,
			     int threshold)
{
	if (temp >= threshold && temp > previous) {
		s->falling = 0;
		return 1;
	}
	if (!s->falling) {
		if (temp >= threshold && temp >= previous)
			return 0;
		s->since = now;
		s->falling = 1;
		return 0;
	}
	if (now - s->since < interval)
		return 0;
	s->falling = 0;
	return -1;
}
