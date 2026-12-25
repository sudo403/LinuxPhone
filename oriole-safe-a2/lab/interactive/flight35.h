#pragma once
#include "thermal35.h"
#include "thread35.h"
#define GPU35 "/sys/class/devfreq/1c500000.gpu/"
static int64_t worker35(int pid) {
  char path[88], buf[640];
  if (pid <= 0)
    return -1;
  snprintf(path, sizeof path, "/proc/%d/stat", pid);
  if (!line341(path, buf, sizeof buf))
    return -1;
  char *p = strrchr(buf, ')');
  if (!p || p[1] != ' ')
    return -1;
  p += 2;
  int64_t total = 0;
  for (int j = 3; j <= 15; j++) {
    char *w = strsep(&p, " ");
    if (!w)
      return -1;
    if (j >= 14)
      total += atoll(w);
  }
  return total;
}
static void budget35(struct shared *s, uint64_t now) {
  char b[1024], *p, *w;
  static const int mhz[] = {151, 202, 251, 302, 351, 400,
                            471, 510, 572, 701, 762, 848};
  int mask = 0;
  if (line341(GPU35 "available_frequencies", b, sizeof b)) {
    p = b;
    while ((w = strsep(&p, " ")))
      for (int j = 0; j < 12; j++)
        if (atoll(w) == mhz[j] * 1000000LL)
          mask |= 1 << j;
  }
  for (int i = 0; i < 5; i++)
    s->budget35[i + 1] = worker35(s->workers35[i]);
  s->budget35[6] = mask;
  s->budget35[7] = number341(GPU35 "min_freq");
  s->budget35[8] = number341(GPU35 "max_freq");
  s->budget35[9] = line341(GPU35 "device/power/runtime_status", b, sizeof b)
                       ? (!strncmp(b, "active", 6)      ? 1
                          : !strncmp(b, "suspended", 9) ? 0
                                                        : -1)
                       : -1;
  s->budget35[10] = s->l.p.busy_ns;
  s->budget35[11] = s->l.p.jobs;
  s->budget35[12] = s->l.avail;
  s->budget35[13] = s->l.mv;
  s->budget35[14] = s->l.ma;
  s->budget35[15] = s->l.p.cooling;
  s->budget35[16] = s->l.gfreq;
  s->budget35[17] = s->l.p.busy;
  s->budget35[18] = s->l.temp;
  s->budget35[19] = sysconf(_SC_CLK_TCK);
  s->budget35[0] = now;
}
static void watch35(struct shared *s) {
  cpu_set_t cp;
  CPU_ZERO(&cp);
  for (int i = 0; i < 4; i++)
    CPU_SET(i, &cp);
  if (sched_setaffinity(0, sizeof cp, &cp))
    return;
  (void)setpriority(PRIO_PROCESS, 0, 5);
  struct cluster35 c[3] = {0};
  int err[3] = {0}, bad = 0;
  for (int i = 0; i < 3; i++)
    bad |= err[i] = init35(&c[i], i);
  if (bad)
    for (int i = 0; i < 3; i++)
      err[i] |= 64;
  const char *names[] = {"big-thermal", "mid-thermal", "little-thermal",
                         "g3d-thermal"};
  char z[4][100] = {{0}}, path[160], b[512];
  for (int i = 0; i < 32; i++) {
    snprintf(path, sizeof path, "/sys/class/thermal/thermal_zone%d/type", i);
    if (!line341(path, b, sizeof b))
      continue;
    b[strcspn(b, "\n")] = 0;
    for (int j = 0; j < 4; j++)
      if (!strcmp(names[j], b))
        snprintf(z[j], sizeof z[j], "/sys/class/thermal/thermal_zone%d/temp",
                 i);
  }
  struct heat35 h = {0};
  struct live *l = &s->l;
  uint64_t tail = 0, taskat = 0, lasttask = 0;
  int prev = -1, pass = -1, lastTouch = l->contacts;
  unsigned seq = 0;
  int64_t ring[80][20] = {{0}};
  for (; !l->reason && s->handoff == 2;) {
    uint64_t now = mono_ns() / 1000;
    int64_t v[64] = {0}, *row = ring[seq % 80];
    int peak = -1, invalid = now > l->sensors / 1000 + 1500000 ||
                             l->battery < 0 || l->battery > 100;
    for (int i = 0; i < 4; i++) {
      int t = z[i][0] ? number341(z[i]) : NA;
      row[1 + i] = t;
      if (t < 0 || t > 200000)
        invalid = 1;
      if (i < 3 && t > peak)
        peak = t;
    }
    int other = l->zone[4] > l->zone[5] ? l->zone[4] : l->zone[5];
    int k = transition35(&h, peak, row[4], l->temp, other, invalid, l->limited,
                         now);
    int errors = 0, gov = 0;
    for (int i = 0; i < 3; i++) {
      if (!err[i] && (k != prev || seq % 16 == 0))
        err[i] = apply35(&c[i], k);
      errors |= err[i] << (i * 7);
      if (!err[i] && (c[i].changed || !strcmp(c[i].orig, "schedutil")))
        gov |= 1 << i;
    }
    int fd = open(RUN03 "/.thermal35",
                  O_WRONLY | O_CLOEXEC | O_CREAT | O_NOFOLLOW | O_TRUNC, 0644);
    if (fd >= 0) {
      int ok = dprintf(fd, "%llu %d %d %d %d\n", (unsigned long long)now, k,
                       h.why, errors, h.rate) > 0;
      if (!close(fd) && ok)
        rename(RUN03 "/.thermal35", RUN03 "/thermal35");
    }
    for (int i = 10; i < 26; i++)
      v[i] = -1;
    cores341(v);
    row[0] = now;
    row[5] = v[18];
    row[6] = v[22];
    row[7] = v[24];
    row[8] = number341(GPU35 "cur_freq");
    row[9] = k;
    row[10] = h.rate;
    row[11] = h.why;
    int load = 0;
    for (int i = 0; i < 8; i++) {
      row[12 + i] = v[10 + i];
      if (v[10 + i] > 0)
        load += v[10 + i];
    }
    long long frame[20] = {0};
    int good = sample32(UX32 "frame", frame, 20) && frame[0] > 0 &&
               (uint64_t)frame[0] <= now && now - frame[0] < 2000000;
    int lag = good && frame[3] > 0 && (frame[6] > 33000 || frame[7] > 100000);
    int inter = l->contacts != lastTouch || l->active;
    lastTouch = l->contacts;
    int mode = k                      ? 4
               : inter                ? 1
               : load >= 300          ? 3
               : good && frame[3] > 1 ? 2
                                      : 0;
    if (h.rate >= 6000 || lag || (k > prev && k > 0))
      tail = now + 4000000;
    // Single writer. Copy the pre-trigger window once, then stream the tail.
    if (seq % 4 == 0 || tail >= now || k != prev) {
      unsigned first = seq;
      if (tail >= now && !s->burst35)
        first = seq > 79 ? seq - 79 : 0;
      for (unsigned j = first; j <= seq; j++) {
        unsigned a = s->in35;
        if (a - s->out35 >= 192) {
          s->lost35++;
          break;
        }
        memcpy(s->ring35[a % 192], ring[j % 80], sizeof ring[0]);
        s->in35 = a + 1;
      }
    }
    s->burst35 = tail >= now;
    if (now >= taskat || ((k > prev && k > 0) && now - lasttask >= 500000)) {
      lasttask = now;
      budget35(s, now);
      tasks341(v, pass--);
      threads35(v);
      taskat = now + (k >= 2 ? 8000000 : k ? 4000000 : 2000000);
      for (int j = 0; j < 12; j++)
        s->top35[j] = v[32 + j];
      for (int j = 0; j < 6; j++)
        s->top35[12 + j] = v[50 + j];
      s->top35[18] = v[3];
      s->top35[19] = now;
    }
    int64_t a[] = {now,
                   k,
                   h.why,
                   errors,
                   h.rate,
                   mode,
                   c[0].current,
                   c[1].current,
                   c[2].current,
                   gov,
                   cost341(),
                   s->lost35,
                   sysconf(_SC_CLK_TCK),
                   l->contacts,
                   l->temp,
                   peak,
                   row[4],
                   l->limited,
                   l->reason,
                   invalid};
    for (int i = 0; i < 20; i++)
      s->heat35[i] = a[i];
    // Do not wait for a one-second heartbeat on an emergency trip.
    if (!invalid && h.peak >= 90000)
      request(l, SOC_HOT);
    else if (!invalid && h.peak >= 70000 && s->gpu32)
      request(l, SENSOR);
    prev = k;
    seq++;
    struct timespec t = {0, 250000000};
    while (nanosleep(&t, &t) && errno == EINTR) {
    }
  }
}
