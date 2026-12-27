// All data originate in the kernel. No PM controls or EEPROM raw nodes.
#include "emit.h"
static int energy_mean(const int *a, unsigned pos, int n) {
  long sum = 0;
  for (int j = 1; j <= n; j++) {
    int v = a[(pos + 60 - j) % 60];
    if (v == NA)
      return NA;
    sum += v;
  }
  return sum / n;
}
static void fuel(struct power02 *p) {
  char b[192];
  int f[16];
  int ok = get("/sys/bus/i2c/devices/5-0036/nura_fg", b, sizeof b) &&
           sscanf(b, "%d %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d",
                  f, f + 1, f + 2, f + 3, f + 4, f + 5, f + 6, f + 7,
                  f + 8, f + 9, f + 10, f + 11, f + 12, f + 13, f + 14,
                  f + 15) == 16;
  for (int i = 0; i < 16; i++)
    p->fg[i] = !ok || (i && f[i] < 0) ? NA : f[i];
  p->aafv = number(CH "device/nura_aafv_mv", 0, 500, 1);
  p->rem = number(FG "charge_now", 0, 10000000, 1000);
  p->full = number(FG "charge_full", 1, 10000000, 1000);
  p->design = number(FG "charge_full_design", 1, 10000000, 1000);
  p->counter = number(FG "charge_counter", -10000000, 10000000, 1000);
  p->input_limit = number(CH "input_current_limit", 0, 12000000, 1000);
  p->target_ma = number(CH "constant_charge_current_max", 0, 4000000, 1000);
  p->target_mv = number(CH "constant_charge_voltage_max", 3800, 4500, 1);
}
static const char *const zone_names[6] = {
  "big-thermal", "mid-thermal", "little-thermal",
  "g3d-thermal", "isp-thermal", "tpu-thermal"
};
struct zone_snapshot { char node[6][64]; };

// Local to power_worker and to this one iteration. Preserve NA on failed
// reads. Reassigned, unknown and additional zones get their own reading.
static int logged_temp(const struct live *l, const struct zone_snapshot *snapshot,
                       const char *node, const char *name, const char *path) {
  for (int i = 0; i < 6; i++)
    if (snapshot->node[i][0] && !strcmp(node, snapshot->node[i]) &&
        !strcmp(name, zone_names[i]))
      return l->zone[i];
  return number(path, -40000, 200000, 1);
}

static int extra_power(struct live *l, const struct zone_snapshot *snapshot) {
  struct power02 *p = &l->p;
  static unsigned samples, at;
  static uint64_t last;
  static int history[60], current[60];
  static long long last_busy = -1;
  static long long old[8][16];
  uint64_t now = mono_ns(), dt = now - last;
  int ma = l->ma, mv = l->mv;
  int v = ma == NA || mv == NA ? NA : ma * mv / 1000;
  p->mw = v;
  if (!last || dt > 1500000000ULL) {
    for (int i = 0; i < 60; i++)
      current[i] = history[i] = NA;
    at = 0;
  }
  history[at] = v;
  current[at] = l->online == 0 && l->charging == 3 && ma < 0 ? ma : NA;
  at = (at + 1) % 60;
  p->avg[0] = energy_mean(history, at, 10);
  p->avg[1] = energy_mean(history, at, 30);
  p->avg[2] = energy_mean(history, at, 60);
  char b[512], path[512], name[64];
  long long jobs = -1, busy = -1;
  snprintf(path, sizeof path, "/sys/class/drm/renderD%d/device/nura_jobs",
           l->node);
  if (l->gpu && get(path, b, sizeof b) &&
      sscanf(b, "%lld %lld", &jobs, &busy) != 2)
    jobs = busy = -1;
  p->jobs = jobs;
  p->busy = last_busy >= 0 && busy >= last_busy && dt > 0 &&
                    (uint64_t)(busy - last_busy) <= dt
                ? (int)((busy - last_busy) * 100 / dt)
                : NA;
  p->busy_ns=busy;
  p->delta_ns=last_busy>=0&&busy>=last_busy?busy-last_busy:-1;
  last_busy = busy;
  int detail = samples++ % 10 == 0;
  for (int i = 0; i < 8; i++) {
    long long total = 0;
    int count = 0, valid = last != 0;
    for (int j = 0; j < 16; j++) {
      snprintf(path, sizeof path,
               "/sys/devices/system/cpu/cpu%d/cpuidle/state%d/time", i, j);
      long long us;
      if (!get(path, b, sizeof b) || sscanf(b, "%lld", &us) != 1 || us < 0)
        break;
      if (us < old[i][j])
        valid = 0;
      total += us - old[i][j];
      old[i][j] = us;
      count++;
      if (detail)
        emit02(&p->log, "IDLE cpu=%d state=%d us=%lld", i, j, us);
    }
    p->idle[i] =
        valid && count && dt && total >= 0 && (uint64_t)total <= dt / 1000
            ? (int)((uint64_t)total * 100000 / dt)
            : NA;
  }
  last = now;
  // Read counters only. No extra TMU conversions or dependency on USB.
  static char status[384];
  if (!status[0]) {
    const char *driver = "/sys/bus/platform/drivers/gs101-acpm-tmu";
    DIR *bus = opendir(driver);
    if (bus) {
      struct dirent *entry;
      while ((entry = readdir(bus))) {
        if (entry->d_name[0] == '.') continue;
        snprintf(path,sizeof path,"%s/%s/ni04_status",driver,entry->d_name);
        if (strlen(path) < sizeof status && !access(path,R_OK)) {
          strcpy(status,path);
          break;
        }
      }
      closedir(bus);
    }
  }
  int errors = -1;
  if (status[0]) {
    int valid = get(status,b,sizeof b);
    if (valid)
      sscanf(b, "%*u %d", &errors);
    emit02(&p->log,"THERMAL TMU us=%llu counts=%s",(unsigned long long)(now/1000),
           valid ? b : "unknown");
  }
  int cooling = NA;
  DIR *d = opendir("/sys/class/thermal");
  if (d) {
    struct dirent *e;
    while ((e = readdir(d))) {
      int zone = !strncmp(e->d_name, "thermal_zone", 12);
      if (!zone && strncmp(e->d_name, "cooling_device", 14))
        continue;
      snprintf(path, sizeof path, "/sys/class/thermal/%s/type", e->d_name);
      if (!get(path, name, sizeof name))
        continue;
      snprintf(path, sizeof path, "/sys/class/thermal/%s/%s", e->d_name,
               zone ? "temp" : "cur_state");
      int n = zone ? logged_temp(l, snapshot, e->d_name, name, path)
                   : number(path, 0, 1000000, 1);
      if (!zone && n != NA)
        cooling = n ? 1 : cooling == 1 ? 1 : 0;
      if (zone) {
        emit02(&p->log, "THERMAL %s type=%s mC=%d", e->d_name, name, n);
        if (samples % 10 == 5) {
          snprintf(path, sizeof path, "/sys/class/thermal/%s/policy", e->d_name);
          emit02(&p->log, "THERMAL %s type=%s governor=%s us=%llu", e->d_name,
                 name, get(path,b,sizeof b) ? b : "unknown", (unsigned long long)(now/1000));
        }
      } else {
        emit02(&p->log, "THERMAL %s type=%s state=%d us=%llu", e->d_name,
               name, n, (unsigned long long)(now/1000));
      }
    }
    closedir(d);
  }
  p->cooling = cooling;
  fuel(p);
  int draw = energy_mean(current, at, 60), full = p->full;
  p->loss10 = draw != NA && full >= 1000 && full <= 5000 && p->fg[0] == 1 &&
                      p->fg[2] == 7 && p->fg[3] == 7 && p->fg[4] >= 0 &&
                      !(p->fg[4] & 2) && p->fg[6] == 1 && p->fg[7] == 0x2d00
                  ? -1000 * draw / full
                  : NA;
  if (detail)
    emit02(&p->log, "PM estimated_loss_tenths_per_hour=%d", p->loss10);
  emit02(&p->log,
         "PM fg=%d brid=%d dt=%d chip=%d status=%d raw=%d gmsr=%d task=%d "
         "aafv_mv=%d rem_mah=%d full_mah=%d design_mah=%d counter_mah=%d "
         "input_ma=%d target_ma=%d target_mv=%d jobs=%lld lost=%u "
         "cnhs_present=%d overflow=%d offset=%d cycles=%d plausible=%d "
         "boot_repsoc_q8=%d boot_caprep_raw=%d boot_capnom_raw=%d "
         "reported_soc=%d health10=%d",
         p->fg[0], p->fg[1], p->fg[2], p->fg[3], p->fg[4], p->fg[5], p->fg[6],
         p->fg[7], p->aafv, p->rem, p->full, p->design, p->counter,
         p->input_limit, p->target_ma, p->target_mv, jobs, p->log.lost,
         p->fg[8], p->fg[9], p->fg[10], p->fg[11], p->fg[12], p->fg[13],
         p->fg[14], p->fg[15], l->battery,
         p->design > 0 && full > 0 ? (full * 1000 + p->design / 2) / p->design : NA);
  if (detail) {
    const char *paths[] = {
        "/sys/devices/system/cpu/cpuidle/current_governor",
        "/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor",
        "/sys/class/devfreq/1c500000.gpu/governor",
        "/sys/class/devfreq/1c500000.gpu/device/power/runtime_status",
        "/sys/power/state",
        "/sys/power/wakeup_count"};
    for (unsigned i = 0; i < sizeof paths / sizeof *paths; i++)
      emit02(&p->log, "PM %s=%s", paths[i],
             get(paths[i], b, sizeof b) ? b : "N/A");
  }
  return errors == 0;
}
