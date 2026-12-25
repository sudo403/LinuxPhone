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
struct write351 {
  int operation, open_errno, write_errno, write_bytes, close_errno;
  int readback_errno, requested, actual, result;
  uint64_t at;
  char readback[64];
};
struct cluster35 {
  struct write351 frequency_diag,governor_diag;
  int id, max, min, current, external_max, cap[4], sched, changed;
  char orig[32];
};
static int read_errno351;
static int read35(int id, const char *name, char *out, int len) {
  char path[192];
  snprintf(path, sizeof path, POLICY35 "/policy%d/%s", id, name);
  read_errno351=0;
  int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
  if(fd<0){read_errno351=errno;return 0;}
  ssize_t n=read(fd,out,len-1);int er=n<0?errno:n==0?EIO:0;
  if(close(fd)&&!er)er=errno;
  if(er){read_errno351=er;return 0;}
  out[n]=0;
  out[strcspn(out,"\n")]=0;
  return 1;
}
static int val35(int id, const char *name) {
  char b[64], c;
  int n;
  if(!read35(id,name,b,sizeof b))return -1;
  if(sscanf(b,"%d%c",&n,&c)!=1||n<=0||n>10000000){read_errno351=EINVAL;return -1;}
  return n;
}
// CPUFreq QoS writes are asynchronous in the pinned kernel. Never rewrite on
// a readback timeout: observe the original request for at most 100 ms.
static struct write351 last351;
#ifndef OPEN351
#define OPEN351 open
#endif
#ifndef WRITE351
#define WRITE351 write
#endif
#ifndef CLOSE351
#define CLOSE351 close
#endif
#ifndef READ351
#define READ351 read
#endif
#ifndef SLEEP351
#define SLEEP351 usleep
#endif
static int set35(int id, const char *name, const char *text) {
  char path[192];
  struct write351 *d=&last351;
  memset(d,0,sizeof *d);
  d->at=mono_ns()/1000;
  d->operation=!strcmp(name,"scaling_max_freq")?1:2;
  d->requested=d->operation==1?atoi(text):0;
  d->actual=-1;
  snprintf(path,sizeof path,POLICY35 "/policy%d/%s",id,name);
  int fd=OPEN351(path,O_WRONLY|O_CLOEXEC|O_NOFOLLOW);
  if(fd<0){d->open_errno=errno;d->result=1;return 0;}
  ssize_t n=WRITE351(fd,text,strlen(text));
  d->write_bytes=(int)n;
  if(n<0)d->write_errno=errno;
  if(CLOSE351(fd))d->close_errno=errno;
  if(n!=(ssize_t)strlen(text)){d->result=n<0?2:3;return 0;}
  if(d->close_errno){d->result=4;return 0;}
  for(int attempt=0;attempt<21;attempt++){
    int rfd=OPEN351(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(rfd<0){d->readback_errno=errno;d->result=5;return 0;}
    ssize_t r=READ351(rfd,d->readback,sizeof d->readback-1);
    int er=r<0?errno:r==0?EIO:0;
    if(CLOSE351(rfd)&&!er)er=errno;
    if(er){d->readback_errno=er;d->result=5;return 0;}
    d->readback[r]=0;d->readback[strcspn(d->readback,"\n")]=0;
    if(d->operation==1){
      char end;int actual;
      if(sscanf(d->readback,"%d%c",&actual,&end)!=1||actual<=0){d->result=5;d->readback_errno=EINVAL;return 0;}
      d->actual=actual;
      if(actual<=d->requested){d->result=actual==d->requested?0:7;return 1;}
    }else if(!strcmp(d->readback,text)){d->result=0;return 1;}
    if(attempt<20)SLEEP351(5000);
  }
  d->result=6;return 0;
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
  c->external_max = c->current = c->max = val35(id, "scaling_max_freq");
  if(c->max<1)return 2;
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
  int actual=val35(c->id,"scaling_max_freq");
  int max_errno=read_errno351;
  int minimum=val35(c->id,"scaling_min_freq"), min_errno=read_errno351;
  // Retain stricter external limits. Relax only a value previously confirmed
  // as our own, bounded by the original and every observed external ceiling.
  // Partial failure never triggers an upward rollback.
  if(actual<minimum||minimum!=c->min||actual>c->current){
    c->frequency_diag=(struct write351){.at=mono_ns()/1000,.operation=3,.readback_errno=actual<0?max_errno:minimum<0?min_errno:0,.actual=actual,.result=8};
    return 8;
  }
  if(actual<c->current&&actual<c->external_max)c->external_max=actual;
  c->current=actual;
  int target=c->cap[k]<c->external_max?c->cap[k]:c->external_max;
  if(target<c->min)return 8;
  if(target!=actual){
    char b[32];snprintf(b,sizeof b,"%d",target);
    int ok=set35(c->id,"scaling_max_freq",b);
    c->frequency_diag=last351;
    c->current=val35(c->id,"scaling_max_freq");
    if(c->current<0){c->frequency_diag.readback_errno=read_errno351;c->frequency_diag.actual=-1;if(ok)c->frequency_diag.result=5;}
    else if(ok&&(c->current<c->min||c->current>target)){c->frequency_diag.actual=c->current;c->frequency_diag.result=8;}
    if(!ok||c->current<c->min||c->current>target)return 16;
    if(c->current<target&&c->current<c->external_max)c->external_max=c->current;
  }
  if(!c->sched)return 32;
  if(!c->changed&&strcmp(c->orig,"schedutil")){
    int ok=set35(c->id,"scaling_governor","schedutil");
    c->governor_diag=last351;
    if(!ok)return 32;
    c->changed=1;
  }
  char gov[32];
  if(!read35(c->id,"scaling_governor",gov,sizeof gov)){
    c->governor_diag=(struct write351){.at=mono_ns()/1000,.operation=3,.readback_errno=read_errno351,.result=5};return 32;
  }
  if(strcmp(gov,"schedutil")){c->governor_diag=(struct write351){.at=mono_ns()/1000,.operation=3,.result=8};return 32;}
  return 0;
}
