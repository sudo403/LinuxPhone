#include "ni04/limits.h"
// Read only the attributes exported by the tested GS101 kernel.
#include "diag.h"
#include <dirent.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define FG "/sys/class/power_supply/max170xx_battery/"
#define CH "/sys/class/power_supply/max77759-charger/"
static int get(const char *p, char *s, size_t n) {
  FILE *f = fopen(p, "r");
  if (!f)
    return 0;
  int ok = fgets(s, n, f) != NULL;
  fclose(f);
  if (ok)
    s[strcspn(s, "\n")] = 0;
  return ok;
}
static int number(const char *p, long min, long max, int scale) {
  char b[64], *end;
  if (!get(p, b, sizeof b))
    return NA;
  long n = strtol(b, &end, 10);
  return !*b || *end || n < min || n > max ? NA : n / scale;
}
#include "pm.h"
static void system_stats(struct live *l) {
  static unsigned long long total[8], idle[8];
  char b[512], path[256];
  FILE *f = fopen("/proc/stat", "r");
  if (f) {
    unsigned i;
    unsigned long long u, n, k, r, w, q, d, t;
    while (fgets(b, sizeof b, f)) {
      if (sscanf(b, "cpu%u %llu %llu %llu %llu %llu %llu %llu %llu", &i, &u, &n,
                 &k, &r, &w, &q, &d, &t) != 9 ||
          i > 7)
        continue;
      unsigned long long sum = u + n + k + r + w + q + d + t,
                         delta = sum - total[i], off = r + w - idle[i];
      l->load[i] =
          delta && off <= delta ? (int)((delta - off) * 100 / delta) : NA;
      total[i] = sum;
      idle[i] = r + w;
      snprintf(path, sizeof path,
               "/sys/devices/system/cpu/cpu%u/cpufreq/scaling_cur_freq", i);
      l->freq[i] = number(path, 1, 10000000, 1000);
    }
    fclose(f);
  }
  f = fopen("/proc/meminfo", "r");
  if (f) {
    int v;
    while (fgets(b, sizeof b, f)) {
      if (sscanf(b, "MemAvailable: %d", &v) == 1)
        l->avail = v;
      if (sscanf(b, "MemFree: %d", &v) == 1)
        l->free = v;
      if (sscanf(b, "MemTotal: %d", &v) == 1)
        l->total = v;
    }
    fclose(f);
  }
  int node = -1;
  for (int i = 128; i < 136; i++) {
    snprintf(path, sizeof path, "/sys/class/drm/renderD%d/device/driver", i);
    ssize_t n = readlink(path, b, sizeof b - 1);
    if (n > 0) {
      b[n] = 0;
      if (strstr(b, "/panfrost")) {
        node = i;
        break;
      }
    }
  }
  l->node = node;
  l->gpu = node >= 128;
  l->gfreq = number("/sys/class/devfreq/1c500000.gpu/cur_freq", 1, 3000000000L,
                    1000000);
}
int policy(struct live *l) {
  // Experiment boundaries drawn from oriole charging tiers and passive trips.
  if (l->temp >= NI04_BAT_EMERGENCY)
    return BATTERY_HOT;
  if (l->peak >= NI04_EMERGENCY)
    return SOC_HOT;
  if (l->battery != NA && l->battery <= 15)
    return EMPTY;
  if (l->avail > 0 && l->avail < 65536)
    return LOW_RAM;
  static const int guard[] = NI04_ZONE_GUARDS;
  l->limited =
      l->temp == NA || l->battery == NA || l->temp >= NI04_BAT ||
      (!NI04_NATIVE_OWNER && l->peak >= NI04_GUARD);
  for (int i = 0; i < 6; i++)
    if (l->zone[i] >= guard[i] || (NI04_NATIVE_OWNER && l->zone[i] <= 0))
      l->limited = 1;
  for (int i = 0; i < 4; i++)
    if (l->zone[i] == NA)
      l->limited = 1;
  return NONE;
}
static void sample(struct live *l, struct zone_snapshot *snapshot) {
  char path[512], b[128];
  l->temp = number(FG "temp", -400, 1000, 1);
  l->mv = number(FG "voltage_now", 2000000, 4700000, 1000);
  l->ma = number(FG "current_now", -20000000, 20000000, 1000);
  l->battery = number(FG "capacity", 0, 100, 1);
  l->online = number(CH "online", 0, 1, 1);
  l->charging = !get(CH "status", b, sizeof b) ? NA
                : !strcmp(b, "Charging")       ? 1
                : !strcmp(b, "Full")           ? 2
                : !strcmp(b, "Discharging")    ? 3
                : !strcmp(b, "Not charging")   ? 0
                                               : NA;
  memset(snapshot, 0, sizeof *snapshot);
  int z[6] = {NA, NA, NA, NA, NA, NA}, peak = NA;
  DIR *d = opendir("/sys/class/thermal");
  if (d) {
    struct dirent *e;
    while ((e = readdir(d))) {
      if (strncmp(e->d_name, "thermal_zone", 12))
        continue;
      snprintf(path, sizeof path, "/sys/class/thermal/%s/type", e->d_name);
      if (!get(path, b, sizeof b))
        continue;
      for (int i = 0; i < 6; i++)
        if (!strcmp(zone_names[i], b)) {
          snprintf(path, sizeof path, "/sys/class/thermal/%s/temp", e->d_name);
          z[i] = number(path, -40000, 200000, 1);
          // Only reuse this reading for logging, never for another policy pass.
          if (strlen(e->d_name) < sizeof snapshot->node[i])
            strcpy(snapshot->node[i], e->d_name);
          if (z[i] > peak)
            peak = z[i];
        }
    }
    closedir(d);
  }
  for (int i = 0; i < 6; i++)
    l->zone[i] = z[i];
  l->peak = peak;
}
static unsigned mask341(struct live*l){
    // Preserve policy() exactly. Expose its inputs, including simultaneous causes.
    static const int guard[] = NI04_ZONE_GUARDS;
    unsigned mask=(l->temp==NA)|((l->battery==NA)<<1)|((l->temp>= NI04_BAT)<<2);
    for(int k=0;k<6;k++){
      if(k<4&&l->zone[k]==NA)mask|=1u<<(3+k);
      if(l->zone[k]>=guard[k])mask|=1u<<(7+k);
    }
    return mask;
}
void power_worker(struct shared *s) {
  struct live *l = &s->l;
  unsigned known = 0, miss = 0;
  for (;;) {
    uint64_t next = mono_ns() + SEC;
    struct zone_snapshot snapshot;
    sample(l, &snapshot);
    int reason = policy(l);
    if (s->cold04 != 3 && l->peak >= NI04_GUARD)
      l->limited = 1;
    if (reason)
      request(l, reason);
    s->mask341=mask341(l);
    unsigned seen = (l->temp != NA) | ((l->battery != NA) << 1);
    for (int i = 0; i < 4; i++)
      seen |= (l->zone[i] != NA) << (2 + i);
    known |= seen;
    if (known != seen) {
      if (++miss >= 3)
        request(l, SENSOR);
    } else
      miss = 0;
    system_stats(l);
    if (!extra_power(l, &snapshot) && s->cold04 == 3)
      request(l, SENSOR);
    l->sensors = mono_ns();
    struct timespec until = {next / SEC, next % SEC};
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &until, NULL) ==
           EINTR) {
    }
  }
}
