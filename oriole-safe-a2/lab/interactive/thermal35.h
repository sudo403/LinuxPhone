#include "ni04/limits.h"
// The supervisor's read-only /sys is unchanged. Only the desktop's CPUFreq
// knobs for the three validated GS101 policies may be written by this worker.
#pragma once
#include "ni039/finish392.h"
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
  // In the native build the caller supplies the independent zone guard.
  // Preserve the rate as telemetry, never as a CPUFreq request.
  if (NI04_NATIVE_OWNER) {
    h->why = ((!!invalid) << 4) | ((!!limited) << 5) | ((batt >= NI04_BAT) << 2);
    h->cool = 0;
    h->level = h->why ? CRITICAL35 : NORMAL35;
    return h->level;
  }
  int why = (cpu >= 45000) | ((gpu >= 45000) << 1) | ((batt >= 380) << 2) |
            ((rate >= 6000) << 3) | ((!!invalid) << 4) | ((!!limited) << 5) |
            ((other >= 45000) << 6);
  int want = invalid || limited || p >= NI04_GUARD || batt >= NI04_BAT ? 3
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
enum state352 { CONFIRMED352, PENDING352, EXTERNAL352, FAILED352 };
enum reason352 { OK352, MIN_CHANGED352, MAX_ABOVE_CONFIRMED352, MAX_ABOVE_REQUEST352,
 MAX_BELOW_MINIMUM352, EXTERNAL_LIMIT352, PENDING_TRANSITION352, READBACK_TIMEOUT352,
 GOVERNOR_CHANGED352, INVALID_VALUE352, POLICY_UNAVAILABLE352, WRITE_ERROR352 };
#define TIMEOUT352 1000000ULL
// Invalid chronology stays visible; never wrap unsigned time or clamp to zero.
static int64_t elapsed036(uint64_t end,uint64_t start){
 if(!start)return 0;
 if(end<start || end-start>INT64_MAX)return -1;
 return (int64_t)(end-start);
}
struct cluster35 {
  int previous_confirmed_max,requested_max,observed_max,pending_max,effective_max;
  int direction,transition_state,readback_attempts,first_readback,final_readback;
  int validation_expected,validation_actual,validation_failure_reason;
  int pending_from,superseded_max,cancel_max,cancel_errno;
  uint64_t transition_started_us,transition_deadline_us,last_confirmed_us,last_validation_us;
  int64_t transition_duration_us;
  uint64_t transition_completed_us;
  struct write351 last_request;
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
static int write352(int id,const char *name,const char *text) {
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
  d->result=9;return 1; // Accepted request; not a confirmed policy value.
}
static int set35(int id,const char *name,const char *text){
 if(!write352(id,name,text))return 0;
 char path[192];snprintf(path,sizeof path,POLICY35 "/policy%d/%s",id,name);
 struct write351*d=&last351;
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
      if(actual==d->requested){d->result=0;return 1;}
    }else if(!strcmp(d->readback,text)){d->result=0;return 1;}
    if(attempt<20)SLEEP351(5000);
  }
  d->result=6;return 0;
}
static int init35(struct cluster35 *c, int j) {
  static const int ids[] = {0, 4, 6},
                   limits[3][4] = NI04_LEGACY;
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
  static const int stock[] = NI04_STOCK;
  int highest = 0;
  it = b;
  while ((word = strsep(&it, " "))) {
    if (!*word)
      continue;
    char *end;
    long khz = strtol(word, &end, 10);
    if (*end || khz <= 0 || khz > 10000000)
      return 4;
    if (khz > highest)
      highest = khz;
    if (NI04_NATIVE_OWNER)
      continue;
    for (int k = 0; k < 4; k++)
      if (khz >= c->min && khz <= c->max && khz <= limits[j][k] &&
          khz > c->cap[k])
        c->cap[k] = khz;
  }
  c->effective_max=c->observed_max=c->previous_confirmed_max=c->current;
  c->last_confirmed_us=mono_ns()/1000;
  if (NI04_NATIVE_OWNER) {
    c->requested_max=0;
    return highest==stock[j] && c->max<=stock[j] && c->sched &&
           !strcmp(c->orig,"schedutil") ? 0 : 4;
  }
  c->requested_max=c->current;
  return c->cap[3] ? 0 : 4;
}
// Cancel only our outstanding request, toward a previously safe lower value.
// Return is fail-closed regardless of cancellation success; no upward rollback.
#include "ni04/native.h"
static int fail352(struct cluster35*c,int reason,int error,uint64_t now){
 c->validation_failure_reason=reason;c->transition_state=FAILED352;
 if(c->last_request.result==9){c->last_request.result=reason==READBACK_TIMEOUT352?6:8;c->last_request.actual=c->observed_max;}
 c->frequency_diag.operation=3;c->frequency_diag.at=now;
 c->frequency_diag.result=reason==READBACK_TIMEOUT352?6:8;
 c->frequency_diag.actual=c->observed_max;
 if(c->pending_max){
  int safe=c->current;
  if(c->observed_max>=c->min&&c->observed_max<safe)safe=c->observed_max;
  if(c->cap[3]<safe)safe=c->cap[3];
  if(safe>=c->min){
   char text[32];snprintf(text,sizeof text,"%d",safe);c->cancel_max=safe;
   if(!write352(c->id,"scaling_max_freq",text))
    c->cancel_errno=last351.open_errno?last351.open_errno:last351.write_errno?last351.write_errno:last351.close_errno?last351.close_errno:EIO;
  }
 }
 c->pending_max=0;return error;
}
static void confirmed352(struct cluster35*c,int actual,uint64_t now){
 if(c->pending_max){c->transition_duration_us=elapsed036(now,c->transition_started_us);c->transition_completed_us=now;}
 c->current=c->effective_max=actual;c->pending_max=0;c->last_confirmed_us=now;
 c->transition_state=CONFIRMED352;c->validation_failure_reason=OK352;
 c->last_request.result=0;c->last_request.actual=actual;
 c->frequency_diag.result=0;c->frequency_diag.actual=actual;
}
static int start352(struct cluster35*c,int target,int observed,uint64_t now){
 c->superseded_max=c->pending_max;c->previous_confirmed_max=c->current;
 c->requested_max=c->pending_max=target;c->pending_from=observed;
 c->direction=target>observed?1:target<observed?-1:0;
 c->transition_started_us=now;c->transition_deadline_us=now+TIMEOUT352;
 c->transition_duration_us=0;c->transition_completed_us=0;
 c->readback_attempts=0;c->first_readback=-1;c->final_readback=-1;
 c->validation_expected=target;c->validation_actual=observed;
 char text[32];snprintf(text,sizeof text,"%d",target);
 if(!write352(c->id,"scaling_max_freq",text)){
  c->frequency_diag=c->last_request=last351;c->pending_max=0;
  return fail352(c,WRITE_ERROR352,16,now);
 }
 c->last_request=last351;c->transition_state=PENDING352;
 c->validation_failure_reason=PENDING_TRANSITION352;return 0;
}
static int observe352(struct cluster35*c,int actual,uint64_t now){
 c->observed_max=c->final_readback=c->validation_actual=actual;
 if(c->readback_attempts++==0)c->first_readback=actual;
 if(now>c->transition_deadline_us)return fail352(c,READBACK_TIMEOUT352,16,now);
 if(actual==c->pending_max){confirmed352(c,actual,now);return 0;}
 // Only precisely known previous/requested values are tolerated while waiting.
 // A lower old read during an increase is NOT evidence of a new external limit.
 if(actual<c->pending_max&&actual!=c->pending_from){
  if(actual<c->current&&actual<c->external_max)c->external_max=actual;
  return fail352(c,actual>c->current?MAX_ABOVE_CONFIRMED352:EXTERNAL_LIMIT352,8,now);
 }
 if(actual>c->pending_max&&actual!=c->pending_from&&actual!=c->superseded_max)
  return fail352(c,MAX_ABOVE_REQUEST352,8,now);
 if(now>=c->transition_deadline_us)return fail352(c,READBACK_TIMEOUT352,16,now);
 c->transition_state=PENDING352;c->validation_failure_reason=PENDING_TRANSITION352;
 c->frequency_diag.result=9;c->frequency_diag.actual=actual;return 0;
}
static int apply392(struct cluster35*c,int k,struct finish392 *f){
 uint64_t now=mono_ns()/1000;
 c->last_validation_us=now;c->frequency_diag=(struct write351){.operation=3,.at=now};
 if(c->transition_state==FAILED352)return 8;
 int actual=val35(c->id,"scaling_max_freq"),maxerr=read_errno351;
 int minimum=val35(c->id,"scaling_min_freq"),minerr=read_errno351;
 now=mono_ns()/1000;c->last_validation_us=now;
 c->observed_max=c->validation_actual=actual;
 c->validation_expected=c->pending_max?c->pending_max:c->current;
 if(actual<0||minimum<0){
  c->frequency_diag.readback_errno=actual<0?maxerr:minerr;
  return fail352(c,c->frequency_diag.readback_errno==EINVAL?INVALID_VALUE352:POLICY_UNAVAILABLE352,8,now);
 }
 if(minimum!=c->min)return fail352(c,MIN_CHANGED352,8,now);
 if(actual<minimum)return fail352(c,MAX_BELOW_MINIMUM352,8,now);
 if(!c->sched)return fail352(c,GOVERNOR_CHANGED352,32,now);
 char gov[32];
 if(!c->changed&&strcmp(c->orig,"schedutil")){
  if(!set35(c->id,"scaling_governor","schedutil")){
   c->governor_diag=last351;return fail352(c,GOVERNOR_CHANGED352,32,now);
  }
  c->governor_diag=last351;c->changed=1;
 }
 if(!read35(c->id,"scaling_governor",gov,sizeof gov)||strcmp(gov,"schedutil")){
  c->governor_diag=(struct write351){.operation=3,.at=now,.readback_errno=read_errno351,.result=8};
  return fail352(c,GOVERNOR_CHANGED352,32,now);
 }
 now=mono_ns()/1000;c->last_validation_us=now;
 int target=c->cap[k]<c->external_max?c->cap[k]:c->external_max;
 if(target<c->min)return fail352(c,MAX_BELOW_MINIMUM352,8,now);
 if(c->pending_max){
  if(target<c->pending_max){
   // More restrictive thermal demand supersedes our accepted increase immediately.
   if(actual!=c->pending_from&&actual!=c->pending_max)
    return fail352(c,MAX_ABOVE_REQUEST352,8,now);
   int rc=start352(c,target,actual,now);if(rc)return rc;
  }
  return observe352(c,actual,now);
 }
 if(actual>c->current)return fail352(c,MAX_ABOVE_CONFIRMED352,8,now);
 if(actual<c->current){
  c->external_max=actual<c->external_max?actual:c->external_max;
  c->previous_confirmed_max=c->current;c->current=c->effective_max=actual;
  c->transition_state=EXTERNAL352;c->validation_failure_reason=EXTERNAL_LIMIT352;
  c->last_confirmed_us=now;
  target=c->cap[k]<c->external_max?c->cap[k]:c->external_max;
 }
 target=ceiling392(target,c->pending_max,actual,f&&f->phase!=RUNNING392);
 if(target==actual){
  c->requested_max=target;c->frequency_diag.actual=actual;c->frequency_diag.result=0;
  c->last_confirmed_us=now;return 0;
 }
 int rc=start352(c,target,actual,now);if(rc)return rc;
 // One immediate read; subsequent observations are separate thermal iterations.
 int readback=val35(c->id,"scaling_max_freq");
 if(readback<0){c->frequency_diag.readback_errno=read_errno351;return fail352(c,POLICY_UNAVAILABLE352,8,now);}
 now=mono_ns()/1000;c->last_validation_us=now;
 return observe352(c,readback,now);
}

static inline int apply35(struct cluster35*c,int k){return apply392(c,k,NULL);}
