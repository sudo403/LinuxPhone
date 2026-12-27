#include "ni04/limits.h"
#pragma once
#include <dirent.h>
#include "thermal35.h"
#include "thread35.h"
#include "ni04/tasks.h"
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
#ifndef THERMAL351
#define THERMAL351 "/sys/class/thermal"
#endif
/* Only watch35 can initiate this test. Keep it synchronous between two
 * policy observations. Never write scaling_max_freq to restore a ceiling. */
#ifndef TMU04
#define TMU04 "/newroot/sys/bus/platform/drivers/gs101-acpm-tmu"
#endif
static int vote04(const struct cluster35 *c) {
  char buf[48], path[300], governor[32];
  if (c->pending_max || c->requested_max != (NI04_NATIVE_OWNER ? 0 : c->current) ||
      val35(c->id, "scaling_max_freq") != c->current ||
      !read35(c->id, "scaling_governor", governor, sizeof governor) ||
      strcmp(governor, "schedutil"))
    return -1;
  DIR *dir = opendir(TMU04);
  if (!dir)
    return -1;
  int ok = 0;
  struct dirent *e;
  while ((e = readdir(dir))) {
    if (e->d_name[0] == '.' || !strcmp(e->d_name, "module"))
      continue;
    snprintf(path, sizeof path, "%s/ni04_cold", e->d_name);
    int fd = openat(dirfd(dir), path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
      continue;
    int n = snprintf(buf, sizeof buf, "%d %d\n", c->id, c->current);
    ok = write(fd, buf, n) == n;
    if (close(fd))
      ok = 0;
    break;
  }
  closedir(dir);
  // The last kernel call also relinquishes the three bootstrap votes.
  if (NI04_NATIVE_OWNER && c->id == 6)
    return ok ? 0 : -1;
  return ok && val35(c->id, "scaling_max_freq") == c->current ? 0 : -1;
}

// Use the existing PID 1 publication and independent power sample. No host ACK.
static int ready04(struct shared *s) {
  struct live *l = &s->l;
  uint64_t beat = s->guard391[0], sensors = l->sensors, now = mono_ns();
  if (!beat || beat > now/1000 || now/1000-beat > 1500000 ||
      !sensors || sensors > now || now-sensors > 1500000000ULL ||
      l->reason || l->limited || s->mask341 || s->cap351 != 1 ||
      s->pending352 || s->finish.phase != RUNNING392 || s->handoff != 2 ||
      l->battery <= 20 || l->battery > 100 || l->temp < 0 || l->temp >= NI04_BAT_COLD)
    return 0;
  for (int i = 0; i < 6; i++)
    if (l->zone[i] <= 0 || l->zone[i] >= NI04_COLD)
      return 0;
  return 1;
}

static int released04(struct shared *s, struct cluster35 c[3]) {
  // A queued QoS update can lag the sysfs store. Never override another vote.
  static const int stock[] = NI04_STOCK, boot[][4] = NI04_LEGACY;
  uint64_t end = mono_ns() + 150000000ULL;
  do {
    int done = 1;
    for (int i = 0; i < 3; i++) {
      if (observe04(&c[i], i))
        return 0;
      if (c[i].current == stock[i])
        continue;
      if (c[i].current != boot[i][0])
        return 0;
      done = 0;
    }
    if (done)
      return ready04(s);
    usleep(2000);
  } while (mono_ns() < end);
  return 0;
}

static void watch35(struct shared *s) {
  cpu_set_t cp;
  CPU_ZERO(&cp);
  for (int i = 0; i < 4; i++)
    CPU_SET(i, &cp);
  if (sched_setaffinity(0, sizeof cp, &cp)) {
    s->return351_source=4;s->cap351=-1;request(&s->l,SENSOR);return;
  }
  (void)setpriority(PRIO_PROCESS, 0, 5);
  struct cluster35 c[3] = {0};
  int err[3] = {0}, bad = 0;
  struct write351 details[3]={{0}};
  for (int i = 0; i < 3; i++) {
    bad |= err[i] = init35(&c[i], i);
    if(err[i]){c[i].transition_state=FAILED352;c[i].validation_failure_reason=read_errno351?POLICY_UNAVAILABLE352:err[i]==2?GOVERNOR_CHANGED352:INVALID_VALUE352;}
    if(err[i])details[i]=(struct write351){.at=mono_ns()/1000,.operation=3,.readback_errno=read_errno351,.result=8};
  }
  if (bad)
    for (int i = 0; i < 3; i++)
      err[i] |= 64;
  const char *names[] = {"big-thermal", "mid-thermal", "little-thermal",
                         "g3d-thermal"};
  char z[4][100] = {{0}}, path[160], b[512];
  for (int i = 0; i < 32; i++) {
    snprintf(path, sizeof path, THERMAL351 "/thermal_zone%d/type", i);
    if (!line341(path, b, sizeof b))
      continue;
    b[strcspn(b, "\n")] = 0;
    for (int j = 0; j < 4; j++)
      if (!strcmp(names[j], b))
        snprintf(z[j], sizeof z[j], THERMAL351 "/thermal_zone%d/temp",
                 i);
  }
  struct heat35 h = {0};
  struct live *l = &s->l;
  uint64_t tail = 0, taskat = 0, lasttask = 0;
  int prev = -1, pass = -1, lastTouch = l->contacts;
  static const int trips[][3] = NI04_TRIPS;
  unsigned seq = 0, cold = 0;
  int64_t ring[80][20] = {{0}};
  for (; (!l->reason||(l->reason==CONFIRM&&s->finish.phase==RETURNING392)) && s->handoff == 2;) {
    int phase=enter392(&s->finish);
    if(phase==EMERGENCY_STOP392)break;
    int finishing=phase==FINALIZING392;
    int returning=phase==RETURNING392;
    int complete=1;
    uint64_t sensor_us=l->sensors/1000;
    uint64_t now = mono_ns() / 1000;
    int64_t v[64] = {0}, *row = ring[seq % 80];
    int peak = -1, invalid = !sensor_us || sensor_us>now || now-sensor_us>1500000 ||
                             l->battery < 0 || l->battery > 100;
    for (int i = 0; i < 4; i++) {
      int t = z[i][0] ? number341(z[i]) : NA;
      row[1 + i] = t;
      if (t <= 0 || t > 200000)
        invalid = 1;
      if (i < 3 && t > peak)
        peak = t;
    }
    int other = l->zone[4] > l->zone[5] ? l->zone[4] : l->zone[5];
    static const int guard[] = NI04_ZONE_GUARDS;
    int stop = (NI04_NATIVE_OWNER && cold < 3 && peak >= NI04_GUARD) ||
               l->zone[4] >= guard[4] || l->zone[5] >= guard[5];
    for (int i = 0; i < 4; i++)
      stop |= row[1+i] >= guard[i];
    int k = transition35(&h, peak, row[4], l->temp, other, invalid,
                         l->limited || (NI04_NATIVE_OWNER && stop), now);
    int errors = 0, gov = 0, pending = 0;
    for (int i = 0; i < 3; i++) {
      if (!err[i] && (NI04_NATIVE_OWNER || finishing || returning || k != prev || seq % 16 == 0 || c[i].pending_max || c[i].requested_max!=(c[i].cap[k]<c[i].external_max?c[i].cap[k]:c[i].external_max))) {
        memset(&last351,0,sizeof last351);
        int old=c[i].current;
        err[i] = NI04_NATIVE_OWNER ? observe04(&c[i], i) :
                                     apply392(&c[i], k,&s->finish);
        if(returning&&(c[i].pending_max||c[i].current!=old))complete=0;
        details[i]=(err[i]&32)?c[i].governor_diag:c[i].frequency_diag;
      }
      errors |= err[i] << (i * 7);
      pending += c[i].pending_max!=0;
      if (!err[i] && (c[i].changed || !strcmp(c[i].orig, "schedutil")))
        gov |= 1 << i;
    }
    // Do not wait for a one-second heartbeat on an emergency trip.
    if (!invalid && h.peak >= NI04_EMERGENCY)
      request(l, SOC_HOT);
    else if (s->gpu32 && (stop || (NI04_NATIVE_OWNER && k == CRITICAL35)))
      request(l, SENSOR);
    if(l->reason&&l->reason!=CONFIRM){
      abort392(&s->finish,SENSOR392);return;
    }
    if(returning&&(invalid||errors||!complete||l->limited||stop||l->temp>= NI04_BAT)){
      abort392(&s->finish,invalid?SENSOR392:POLICY392);request(l,SENSOR);return;
    }
    if(!returning&&(finishing||seq%4==0||errors||k!=prev||pending||s->pending352!=pending)){
     int64_t batch[3][32], extension[3][32];
     for(int i=0;i<3;i++){
      char detected[64]={0},actualgov[32]={0};
      read35(c[i].id,"related_cpus",detected,sizeof detected);
      read35(c[i].id,"scaling_governor",actualgov,sizeof actualgov);
      unsigned cpumask=0;char *cp=detected,*token;
      while((token=strsep(&cp," "))){char *end;long cpu=strtol(token,&end,10);if(*token&&!*end&&cpu>=0&&cpu<8)cpumask|=1u<<cpu;}
      int64_t d[32]={now,c[i].id,c[i].min,c[i].max,c[i].requested_max,
        NI04_NATIVE_OWNER ? c[i].observed_max : val35(c[i].id,"scaling_max_freq"),
        val35(c[i].id,"scaling_cur_freq"),
        err[i],details[i].operation,details[i].open_errno,details[i].write_errno,
        details[i].write_bytes,details[i].close_errno,details[i].readback_errno,details[i].actual,
        details[i].result,c[i].sched,c[i].changed,k,gov,errors,
        val35(c[i].id,"cpuinfo_min_freq"),val35(c[i].id,"cpuinfo_max_freq"),details[i].at,cpumask,!strcmp(c[i].orig,"schedutil")?2:!strcmp(c[i].orig,"ondemand")?1:0,2,!strcmp(actualgov,"schedutil")?2:!strcmp(actualgov,"ondemand")?1:0,c[i].frequency_diag.result,c[i].governor_diag.result,seq,0};
      int64_t x[32]={now,c[i].id,c[i].previous_confirmed_max,c[i].current,c[i].requested_max,
        c[i].observed_max,c[i].effective_max,c[i].external_max,c[i].pending_max,c[i].direction,
        c[i].transition_state,0,
        c[i].readback_attempts,c[i].first_readback,c[i].final_readback,c[i].validation_expected,
        c[i].validation_actual,c[i].validation_failure_reason,c[i].transition_started_us,
        c[i].transition_deadline_us,c[i].last_confirmed_us,c[i].last_validation_us,
        c[i].cancel_max,c[i].cancel_errno,c[i].last_request.at,c[i].last_request.result,c[i].pending_from,c[i].superseded_max,
        c[i].transition_duration_us,c[i].transition_completed_us,0,0};
      memcpy(batch[i],d,sizeof d);memcpy(extension[i],x,sizeof x);
     }
     // Snapshot sensor clock before sampling publication time, after ALL I/O.
     sensor_us=l->sensors/1000;now=mono_ns()/1000;
     for(int i=0;i<3;i++){
      int64_t *d=batch[i],*x=extension[i];
      d[0]=x[0]=now;d[31]=sensor_us;
      x[11]=c[i].pending_max?elapsed036(now,c[i].transition_started_us):c[i].transition_duration_us;
      x[30]=elapsed036(now,c[i].transition_completed_us);
      x[31]=x[11]<0||x[30]<0||sensor_us>now||c[i].last_validation_us>now||c[i].last_request.at>now;
      if(d[5]!=c[i].current||d[4]!=(NI04_NATIVE_OWNER?0:c[i].current)||d[27]!=2||x[31]||d[6]<0||
         x[5]!=c[i].current||!sensor_us||now-sensor_us>1500000)complete=0;
      unsigned generation=atomic_load(&s->seq351[i]);
      atomic_store(&s->seq351[i],generation+1);
      for(int j=0;j<32;j++){atomic_store(&s->policy351[i][j],d[j]);atomic_store(&s->policy352[i][j],x[j]);}
      atomic_store(&s->seq351[i],generation+2);
     }
    }
    if(returning){
      usleep(20000);
      continue;
    }
    s->pending352=pending;
    s->cap351=errors?-1:pending?0:1;
    if(finishing&&(errors||invalid||l->limited)){
      abort392(&s->finish,errors?POLICY392:SENSOR392);request(l,SENSOR);return;
    }
    if(errors){s->return351_source=4;request(l,SENSOR);}
    if ((s->power351 || s->gpu32 == 1) && cold < 3 && seq >= 12 &&
        seq % 4 == 2 && s->finish.phase == RUNNING392 && !l->reason &&
        !invalid && !l->limited && !s->mask341 && !l->g.fault && l->avail >= 524288 &&
        l->battery > 20 && l->temp >= 0 && l->temp < NI04_BAT_COLD &&
        l->zone[4] > 0 && l->zone[5] > 0 && l->peak < NI04_COLD &&
        h.peak < NI04_COLD && row[4] < trips[3][0] && l->zone[3] < trips[3][0] && k <= WARM35 && gov == 7 && s->cap351 == 1) {
      if ((NI04_NATIVE_OWNER && !ready04(s)) || vote04(&c[cold]) ||
          (NI04_NATIVE_OWNER && cold == 2 && !released04(s, c))) {
        s->return351_source = 4;
        s->cap351 = -1;
        request(l, SENSOR);
        return;
      }
      s->cold04 = ++cold;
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
      busy44(v, now, starts44);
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
    for (int i = 1; i < 20; i++)
      s->heat35[i] = a[i];
    s->heat35[0]=a[0];
    if(finishing&&!l->reason)publish392(&s->finish,now,complete&&!pending&&gov==7);
    prev = k;
    seq++;
    struct timespec t = {0, finishing&&pending?25000000:250000000};
    while (nanosleep(&t, &t) && errno == EINTR) {
    }
  }
}
