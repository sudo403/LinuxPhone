// The supervisor's read-only /sys is unchanged. Only the desktop's CPUFreq
// knobs for the three validated GS101 policies may be written by this worker.
#pragma once
#ifndef POLICY35
#define POLICY35 "/newroot/sys/devices/system/cpu/cpufreq"
#endif
enum { NORMAL35, WARM35, THROTTLE35, CRITICAL35 };
struct heat35 {
  int level, peak, why, rate;
  uint64_t then, cool;
};
static int transition35(struct heat35 *h, int cpu, int gpu, int batt, int other,
                        int invalid, int limited, uint64_t us) {
  int p = cpu > gpu ? cpu : gpu;
  if (other > p)
    p = other;
  invalid |= cpu < 0 || cpu > 200000 || gpu < 0 || gpu > 200000 ||
             batt < -400 || batt > 1000;
  int rate = 0;
  if (!invalid && h->then && us > h->then + 50000 && us - h->then <= 1500000)
    rate =
        (int)((long long)(p - h->peak) * 1000000 / (long long)(us - h->then));
  h->rate = rate;
  h->then = invalid ? 0 : us;
  h->peak = p;
  int why = (cpu >= 45000) | ((gpu >= 45000) << 1) | ((batt >= 380) << 2) |
            ((rate >= 6000) << 3) | ((!!invalid) << 4) | ((!!limited) << 5) |
            ((other >= 45000) << 6);
  int want = invalid || limited || p >= 70000 || batt >= 420 ? 3
             : p >= 55000 || batt >= 400 || rate >= 12000    ? 2
             : why                                           ? 1
                                                             : 0;
  if (want >= h->level) {
    h->level = want;
    h->why = why;
    h->cool = 0;
  } else {
    int margin = h->level == 3 ? 60000 : h->level == 2 ? 49000 : 40000;
    int maxb = h->level == 3 ? 400 : h->level == 2 ? 380 : 360;
    if (p >= margin || batt >= maxb || rate >= 3000)
      h->cool = 0;
    else if (!h->cool)
      h->cool = us;
    else if (us - h->cool >= 8000000) {
      h->level--;
      h->cool = 0;
      if (!h->level)
        h->why = 0;
    }
  }
  return h->level;
}
struct cluster35 {
  int id, max, min, current, cap[4], sched, changed;
  char orig[32];
};
static int read35(int id, const char *name, char *out, int len) {
  char path[192];
  snprintf(path, sizeof path, POLICY35 "/policy%d/%s", id, name);
  if (!line341(path, out, len))
    return 0;
  out[strcspn(out, "\n")] = 0;
  return 1;
}
static int val35(int id, const char *name) {
  char b[64], c;
  int n;
  return read35(id, name, b, sizeof b) && sscanf(b, "%d%c", &n, &c) == 1 &&
                 n > 0 && n <= 10000000
             ? n
             : -1;
}
static int set35(int id, const char *name, const char *text) {
  char path[192], b[64];
  snprintf(path, sizeof path, POLICY35 "/policy%d/%s", id, name);
  int fd = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW | O_TRUNC);
  if (fd < 0)
    return 0;
  size_t len = strlen(text);
  int ok = write(fd, text, len) == (ssize_t)len;
  return !close(fd) && ok && read35(id, name, b, sizeof b) && !strcmp(b, text);
}
static int init35(struct cluster35 *c, int j) {
  static const int ids[] = {0, 4, 6},
                   limits[3][4] = {{1804000, 1400000, 1100000, 900000},
                                   {2000000, 1550000, 1200000, 900000},
                                   {1800000, 1300000, 950000, 600000}};
  static const char *mask[] = {"0 1 2 3", "4 5", "6 7"};
  char b[2048], *it, *word;
  int id = c->id = ids[j];
  if (!read35(id, "related_cpus", b, sizeof b) || strcmp(b, mask[j]))
    return 1;
  c->current = c->max = val35(id, "scaling_max_freq");
  c->min = val35(id, "scaling_min_freq");
  if (c->min < 1 || c->max < c->min ||
      !read35(id, "scaling_governor", c->orig, sizeof c->orig) ||
      (strcmp(c->orig, "ondemand") && strcmp(c->orig, "schedutil")))
    return 2;
  if (!read35(id, "scaling_available_governors", b, sizeof b))
    return 2;
  it = b;
  while ((word = strsep(&it, " ")))
    if (!strcmp(word, "schedutil"))
      c->sched = 1;
  if (!read35(id, "scaling_available_frequencies", b, sizeof b))
    return 4;
  it = b;
  while ((word = strsep(&it, " "))) {
    if (!*word)
      continue;
    char *end;
    long khz = strtol(word, &end, 10);
    if (*end || khz <= 0 || khz > 10000000)
      return 4;
    for (int k = 0; k < 4; k++)
      if (khz >= c->min && khz <= c->max && khz <= limits[j][k] &&
          khz > c->cap[k])
        c->cap[k] = khz;
  }
  return c->cap[3] ? 0 : 4;
}
static int apply35(struct cluster35 *c, int k) {
  int target = c->cap[k];
  char b[64];
  // Never raise an externally lowered ceiling or touch the minimum.
  if (val35(c->id, "scaling_max_freq") != c->current || target < c->min ||
      target > c->max || val35(c->id, "scaling_min_freq") != c->min)
    return 8;
  if (target != c->current) {
    snprintf(b, sizeof b, "%d", target);
    if (!set35(c->id, "scaling_max_freq", b))
      return 16;
    c->current = target;
  }
  if (c->sched && !c->changed && strcmp(c->orig, "schedutil")) {
    if (!set35(c->id, "scaling_governor", "schedutil"))
      return 32;
    c->changed = 1;
  }
  return 0;
}
