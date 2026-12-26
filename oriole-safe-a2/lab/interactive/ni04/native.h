#pragma once
#include "limits.h"

// Read-only path for a native handover. A lower kernel QoS constraint may
// appear and disappear between two reads. Neither event grants a write.
static inline int observe04(struct cluster35 *c, int j) {
  static const int ids[] = {0, 4, 6}, stock[] = NI04_STOCK;
  char governor[32];
  if (j < 0 || j >= 3 || c->id != ids[j] || c->pending_max || c->changed ||
      c->transition_state == FAILED352)
    return 8;
  int ceiling = val35(c->id, "cpuinfo_max_freq");
  int actual = val35(c->id, "scaling_max_freq");
  int minimum = val35(c->id, "scaling_min_freq");
  if (ceiling != stock[j] || minimum != c->min || minimum <= 0 ||
      actual < minimum || actual > ceiling ||
      !read35(c->id, "scaling_governor", governor, sizeof governor) ||
      strcmp(governor, "schedutil")) {
    c->transition_state = FAILED352;
    return 8;
  }
  c->frequency_diag = (struct write351){.operation=3, .actual=actual,
                                         .at=mono_ns()/1000};
  c->previous_confirmed_max = c->current;
  c->requested_max = 0; // no userspace request
  c->max = c->validation_expected = ceiling;
  c->external_max = c->current = c->observed_max = c->effective_max =
      c->validation_actual = actual;
  c->transition_state = actual < ceiling ? EXTERNAL352 : CONFIRMED352;
  c->validation_failure_reason = actual < ceiling ? EXTERNAL_LIMIT352 : OK352;
  c->last_confirmed_us = c->last_validation_us = c->frequency_diag.at;
  return 0;
}
