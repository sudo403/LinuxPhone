// One authoritative clock. No display, tty, kmsg or gadget I/O in PID 1.
#include "handoff.h"
#include "diag.h"
#ifdef NI052_RADIO
#include "record52.h"
#endif
#include "perf32.h"
#include "startup341.h"
#include "admission342.h"
#include "flight35.h"
extern void receive03(struct shared*);
#include <errno.h>
#include <dirent.h>
#include <fcntl.h>
#include <linux/capability.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

extern uint64_t verify_timer_guards(void);
extern void finish_timer(uint64_t) __attribute__((noreturn));
extern void note(const char *);
extern void stop(const char *) __attribute__((noreturn));
_Static_assert(ATOMIC_INT_LOCK_FREE == 2,
               "shared state requires lock-free int");
static void capture(struct shared *s) {
  char b[16384];
  int fd = open("/dev/kmsg", O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
  if (fd < 0) {
    s->kmsg_error = errno;
    return;
  }
  unsigned n = 0;
  while (mono_ns() < s->deadline_ns) {
    ssize_t r = read(fd, b, sizeof b - 1);
    if (r > 0) {
      b[r] = 0;
      if ((strstr(b, "panfrost") || strstr(b, "1c500000.gpu") || strstr(b,"arm-smmu") || strstr(b,"sysmmu")) &&
          (strstr(b, "fault") || strstr(b, "Fault") || strstr(b, "FAULT") ||
           strstr(b,"Unhandled context") || strstr(b, "timeout") || strstr(b, "hang")))
      {
        s->l.g.fault = 1;
        if(s->gpu32&&s->handoff==2)request(&s->l,GUI);
      }
#ifdef NI052_RADIO
      int fault52=0;
      r=record52(b,sizeof b,&fault52);
      if(fault52) s->l.g.fault=1;
      if(!r) continue;
#endif
      // Keep monitoring the GPU even when the bounded raw-log store fills.
      if (s->kmsg_error == ENOSPC || (size_t)r > KMSG_SIZE - n) {
        s->kmsg_error = ENOSPC;
        continue;
      }
      memcpy(s->kmsg + n, b, (size_t)r);
      n += (unsigned)r;
      s->kmsg_len = n; // publish complete records, oldest messages first
    } else if (r < 0 && errno == EPIPE)
      s->kmsg_error = EPIPE;
    else if (r < 0 && errno == EINTR)
      continue;
    else if (r < 0 && errno == EAGAIN)
      usleep(100000);
    else {
      s->kmsg_error = r < 0 ? errno : EIO;
      break;
    }
  }
  close(fd);
}
static pid_t spawn(struct shared *s, void (*work)(struct shared *),
                   _Atomic int *dead) {
  pid_t p = fork();
  if (p < 0) {
    *dead = 1;
    return -1;
  }
  if (!p) {
    // Workers cannot request a system restart or acquire new privileges.
    struct __user_cap_header_struct h = {_LINUX_CAPABILITY_VERSION_3, 0};
    struct __user_cap_data_struct caps[2] = {{0}};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        syscall(__NR_capget, &h, caps))
      _exit(120);
    unsigned mask = ~(1u << (CAP_SYS_BOOT % 32));
    caps[CAP_SYS_BOOT / 32].effective &= mask;
    caps[CAP_SYS_BOOT / 32].permitted &= mask;
    caps[CAP_SYS_BOOT / 32].inheritable &= mask;
    if (syscall(__NR_capset, &h, caps))
      _exit(121);
    signal(SIGPIPE, SIG_IGN);
    work(s);
    _exit(0);
  }
  return p;
}

#include "ni039/guard391.h"
#include "ni039/beat51.h"
// Publish only already collected data. A 1 Hz heartbeat can otherwise be
// nearly two sensor periods old immediately before its next refresh.
static void gate392(struct shared*s,struct cap391 c){
  static uint64_t stamp,sample;
  static int permit;
  if(s->gpu32!=2||s->power351)return;
  struct live*l=&s->l;
  uint64_t sensors=l->sensors;
  int allow=s->finish.phase==RUNNING392&&!s->mask341&&!c.pending&&
    !denial391(s,c,sensors,l->limited,l->temp,l->peak)&&
    s->heat35[1]<THROTTLE35&&!s->heat35[19]&&!s->lost35;
  if(sensors==stamp&&c.sample==sample&&permit==allow)return;
  int g=open(RUN03 "/.gate392",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC,0644);
  if(g<0){request(l,SENSOR);return;}
  int cpu=l->zone[0];for(int i=1;i<3;i++)if(l->zone[i]>cpu)cpu=l->zone[i];
  int n=dprintf(g,"%llu %d %d %d %d %d\n",(unsigned long long)(sensors/1000),
                cpu,l->zone[3],l->temp,l->p.cooling,allow);
  if(close(g)||n<=0||rename(RUN03 "/.gate392",RUN03 "/gate392"))request(l,SENSOR);
  stamp=sensors;sample=c.sample;permit=allow;
}
static void beat(struct shared *s, uint64_t now) {
  char b[256];
  snprintf(b, sizeof b,
           "NURA NI-03 SUP=1 beat=%u uptime_ms=%llu free_kb=%d screen=%d "
           "respawns=%d reason=%d\n",
           s->heartbeat+1, (unsigned long long)(now / 1000000), s->l.avail,
           s->screen, s->l.respawns, s->l.reason);
  note(b);
  if(s->handoff==2){
    struct live *l=&s->l;
    uint64_t sensors=l->sensors;
    int limited=l->limited,temp=l->temp,peak=l->peak;
    struct cap391 c=readcap391(s);
    unsigned mask=denial391(s,c,sensors,limited,temp,peak);
    int fd=open(RUN03 "/.metrics",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC,0644);
    int ok=0;
    if(fd>=0){
      int n=dprintf(fd,"%llu %d %d %d %d %d %d %d\n",(unsigned long long)(c.now/1000),!mask,temp,peak,l->p.busy,l->p.mw,l->gfreq,limited);
      ok=close(fd)==0 && n>0 && !rename(RUN03 "/.metrics",RUN03 "/metrics");
    }
    if(!ok){mask|=1024;request(l,SENSOR);}
    // Preserve the last admission decision across the final shutdown beat.
    if(!l->reason || !ok){
      s->guard_seq391++;
      s->guard391[0]=c.now/1000;
      s->guard391[1]=c.sample/1000;
      s->guard391[2]=sensors/1000;
      s->guard391[3]=mask;
      s->guard391[4]=now/1000;
      s->guard391[5]=c.pending;
      s->guard_seq391++;
    }
  }
  ++s->heartbeat;
}
static int running31(const char*name){
 DIR*d=opendir("/proc");if(!d)return 0;
 struct dirent*e;int found=0;
 while(!found&&(e=readdir(d))){
  if(e->d_name[0]<'1'||e->d_name[0]>'9')continue;
  char b[320];snprintf(b,sizeof b,"/proc/%s/comm",e->d_name);
  FILE*f=fopen(b,"r");
  if(f){if(fgets(b,sizeof b,f)&&!strcmp(b,name))found=1;fclose(f);}
 }
 closedir(d);return found;
}
// Startup observation is intentionally finite: a complete zero-exit is normal.
static int critical351(struct shared*s,pid_t pid,int status,pid_t thermal,pid_t observer){
  if(pid==thermal)return 1;
  // The startup observer publishes diagnostics only on the desktop.
  if(s->gpu32==1)return 0;
  return pid==observer&&(!WIFEXITED(status)||WEXITSTATUS(status)!=0||
    s->ready341<(s->gpu32==2?40u:100u));
}
// One production exit decoder, shared by deterministic host regressions.
static void child351(struct shared*s,pid_t pid,int status,uint64_t now,int critical){
  s->life351_pid=pid;s->life351_status=WIFEXITED(status)?WEXITSTATUS(status):-1;
  s->life351_signal=WIFSIGNALED(status)?WTERMSIG(status):0;
  s->life351_source=1;s->life351_at=now/1000;
  if(critical){s->return351_source=5;s->cap351=-1;request(&s->l,SENSOR);}
}
// Until exec, initramfs PID 1 retains the independent reboot path.
static int lost_supervisor(pid_t pid) {
  pid_t got = waitpid(pid, NULL, WNOHANG);
  return got == pid || (got < 0 && errno == ECHILD);
}
int main(void) {
  uint64_t start = verify_timer_guards(), next = start;
  struct publication51 publication = {0};
  struct shared *s = mmap(NULL, sizeof *s, PROT_READ | PROT_WRITE,
                          MAP_SHARED | MAP_ANONYMOUS, -1, 0);
  if (s == MAP_FAILED ||
      mount("devtmpfs", "/dev", "devtmpfs", MS_NOEXEC | MS_NOSUID, "mode=0755"))
    finish_timer(start);
#ifdef NI052_RADIO
  extern void radio52_report(void);
  radio52_report();
#endif
  ctx31=s;
  s->start_ns = start;
  s->deadline_ns = UINT64_MAX;
  s->drm_cards = s->kms_connectors = -1;
  struct live *l = &s->l;
  l->gui = l->input = l->sensors = start;
  l->limited = 1;
  l->g.target = 30;
  for (int i = 0; i < 8; i++)
    l->p.fg[i] = l->p.idle[i] = NA;
  l->p.loss10 = NA;
  l->p.jobs = -1;
  l->p.rem = l->p.full = l->p.design = l->p.counter = l->p.input_limit =
      l->p.target_ma = l->p.target_mv = NA;
  l->p.cooling = l->p.busy = l->p.mw = l->p.aafv = l->p.avg[0] = l->p.avg[1] =
      l->p.avg[2] = NA;
  l->temp = l->peak = l->mv = l->ma = l->battery = l->online = l->charging = NA;
  for (int i = 0; i < 6; i++)
    l->zone[i] = NA;
  _Atomic int failed = 0;
  // Keep original initramfs, sensors and reboot capability outside systemd's
  // mount namespace. PID 1 alone will enter the validated desktop root.
  pid_t supervisor=fork();
  if(supervisor<0) finish_timer(start);
  if(supervisor>0) {
    for(;;) {
      if(lost_supervisor(supervisor))finish_timer(start);
      if(s->handoff==2) {
        note("NI03 systemd handoff\n");
        if(enter03()<0){s->handoff=4;for(;;){if(lost_supervisor(supervisor))finish_timer(start);sleep(1);}}
      }
      usleep(50000);
    }
  }
  int oom=open("/proc/self/oom_score_adj",O_WRONLY);
  if(oom>=0){(void)write(oom,"-1000",5);close(oom);}
  pid_t log = spawn(s, capture, &s->logger_dead);
  pid_t inp = spawn(s, input_worker, &failed),
        power = spawn(s, power_worker, &failed);
  pid_t gui = spawn(s, screen_worker, &s->screen_dead),
        usb = spawn(s, usb_worker, &s->usb_dead);
  int workers35[]={getpid(),log,inp,power,usb};
  memcpy(s->workers35,workers35,sizeof workers35);
  if (failed || gui <= 0)
    request(l, SENSOR);
  _Atomic int transfer_failed=0;
  pid_t receiver=spawn(s,receive03,&transfer_failed);
  if(receiver<0)FAIL31(s,RX31,"Spawn",errno);
  int comp31=0,phosh31=0;
  pid_t thermal351=-1,observer351=-1;
  uint64_t killed = 0, entered=0;
  int ready=0;
  while (!l->reason) {
    int status;
    pid_t pid;
    uint64_t now = mono_ns();
    if (!now)
      stop("clock");
    while ((pid = waitpid(-1, &status, WNOHANG)) > 0) {
      child351(s,pid,status,now,critical351(s,pid,status,thermal351,observer351));
      if(pid==receiver&&!s->handoff&&!s->fault31)FAIL31(s,RX31,"Worker",0);
      if (pid == log)
        s->logger_dead = 1;
      if (pid == usb)
        s->usb_dead = 1;
      if (pid == power)
        request(l, SENSOR);
      if (pid == inp)
        request(l, NO_INPUT);
      if (pid == gui) {
        if(s->handoff==1){
          gui=-1;killed=0;s->screen=WAITING;
          l->fps10=l->cost=l->g.backend=0;
          entered=now;s->life351_source=3;s->life351_at=now/1000;s->handoff=2;
          {
            _Atomic int unavailable=0;
            observer351=spawn(s,observe341,&unavailable);
            thermal351=spawn(s,watch35,&unavailable);
            s->thermal351_pid=thermal351;s->observer351_pid=observer351;
            if(thermal351<0||(s->gpu32!=1&&(unavailable||observer351<0)))request(l,SENSOR);
          }
          continue;
        }
        s->screen_dead = 1;
        killed = 0;
        if (l->respawns >= 2) {
          request(l, GUI);
          break;
        }
        l->respawns++;
        l->g.backend = l->g.mode = l->g.verified = l->g.bench = 0;
        l->g.state = 3;
        l->gui = now;
        l->out = l->in;
        s->screen_dead = 0;
        gui = spawn(s, screen_worker, &s->screen_dead);
        if (gui <= 0)
          request(l, GUI);
        note("NURA GUI respawn\n");
      }
    }
    if(pid<0&&errno!=ECHILD&&errno!=EINTR){s->life351_source=2;s->return351_source=6;request(l,SENSOR);}
    if(s->handoff==1 && gui>0 && !killed){kill(gui,SIGKILL);killed=now;}
    if(s->handoff==4){
      s->handoff=3;l->gui=now;
      gui=spawn(s,screen_worker,&s->screen_dead);
      if(gui<=0)request(l,GUI);
    }
    if(s->handoff==2) {
      struct cap391 caps=readcap391(s);
      gate392(s,caps);
      if (s->cold04 == 3) {
        // The supervisor independently enforces the last power sample even if Phoc stalls.
        uint64_t stamp=l->sensors, check=mono_ns();
        if (l->peak>=NI04_EMERGENCY) request(l,SOC_HOT);
        if (l->temp>=NI04_BAT_EMERGENCY) request(l,BATTERY_HOT);
        if (!stamp || stamp>check || check-stamp>1500000000ULL ||
            l->limited || s->mask341 || l->temp>=NI04_BAT)
          request(l,SENSOR);
      }
      if(now>entered+3*SEC&&!confirmed391(caps)&&!pending391(caps)){s->return351_source=4;s->cap351=-1;request(l,SENSOR);}
      l->out=l->in;
      if(!ready && s->gpu32!=2){
        admission342(s,now);
        long long why=0;
        if(sample32(UX32 "thermal-stop",&why,1)||sample32(RUN03 "/thermal-stop",&why,1)){
          s->stop342=why>0&&why<=2047?(int)why:1;
          FAIL31(s,INIT31,"ThermalAdmission",ETIMEDOUT);request(l,SENSOR);
        }
        if(!access(RUN03 "/restore-error",F_OK)){
          FAIL31(s,INIT31,"Affinity",EIO);request(l,GUI);
        }
      }
      if(s->gpu32 && (!access(UX32 "fatal",F_OK) || l->g.fault ||
                       now>l->sensors+3*SEC))request(l,SENSOR);
      if(s->gpu32==2&&now>entered+40*SEC)request(l,GUI);
      if(s->gpu32&&now>=next){
        static uint64_t since,last;
        long long state=-1,frame[20];
        sample32(UX32 "status",&state,1);
        if(l->g.fault||state==77||state==78||state>=124){
          if(s->power351 && state==77){FAIL31(s,INIT31,"ProbeAdmission",0);request(l,SENSOR);}
          else {FAIL31(s,COMP31,"GpuStop",0);request(l,GUI);}
        }
        if(state==10||state==0){
          if(!since)since=now;
          if(state==10&&now>since+(s->power351?30:14)*SEC)request(l,GUI);
          if(l->limited)request(l,SENSOR);
          if(sample32(UX32 "frame",frame,20)&&frame[0]>0&&(uint64_t)frame[0]<=now/1000)last=frame[0]*1000ULL;
          if((last&&now>last+20*SEC)||(!last&&now>since+65*SEC)){
            FAIL31(s,COMP31,"Stalled",ETIMEDOUT);request(l,GUI);
          }
        }
        if(state>=0&&state!=10&&state!=0)request(l,GUI);
        if(s->gpu32==2&&state==0){
          static uint64_t completed;
          if(!completed)completed=now;
          if(now>completed+5*SEC){begin392(&s->finish,now/1000);}
        }
      }
      if(!ready&&now>=next){
        if(!comp31&&running31("phoc\n")){EMIT31(s,COMP31);comp31=1;s->phoc342=1;}
        if(!phosh31&&running31("phosh\n")){EMIT31(s,PHOSH31);phosh31=1;s->phosh342=1;}
        if(!access(RUN03 "/ready",F_OK)){EMIT31(s,UP31);ready=1;}
      }
      if(ready&&s->bounded39){
        static uint64_t ready39;
        if(!ready39)ready39=now;
        if(l->limited||now>l->sensors+1500000000ULL)request(l,SENSOR);
        if(now-ready39>=(uint64_t)s->bounded39*SEC)begin392(&s->finish,now/1000);
      }
      if(ready&&!s->bounded39&&s->gpu32==1){
        long long intent=0;
        if(sample32(UX32 "return39",&intent,1)&&intent>0&&(uint64_t)intent<=now/1000)
          begin392(&s->finish,now/1000);
      }
      if(!access(RUN03 "/fallback",F_OK)) {
        FAIL31(s,phosh31?PHOSH31:COMP31,"Fallback",0);
        s->handoff=3;s->progress=-1;l->gui=now;
        l->g.backend=l->g.mode=l->g.verified=l->g.bench=0;
        gui=spawn(s,screen_worker,&s->screen_dead);
        if(gui<=0)request(l,GUI);
      } else if(!ready && now>entered+420*SEC){FAIL31(s,phosh31?PHOSH31:COMP31,"DesktopTimeout",ETIMEDOUT);request(l,GUI);}
    }
    if (now > l->sensors + 8 * SEC)
      request(l, SENSOR);
    if (now > l->input + 8 * SEC)
      request(l, NO_INPUT);
    if (gui > 0 && !killed && now > l->gui + 6 * SEC) {
      killed = now;
      kill(gui, SIGKILL);
    }
    if (killed && now > killed + 3 * SEC)
      request(l, GUI);
    if(!l->reason&&s->finish.phase!=RUNNING392){
      struct cap391 c=readcap391(s);
      uint64_t sensors=l->sensors,check=mono_ns();
      if(!sensors||check<sensors||check-sensors>1500000000ULL||l->limited||s->mask341||
         l->g.fault){
        abort392(&s->finish,SENSOR392);request(l,SENSOR);
      }else{
        int rc=commit392(&s->finish,check/1000,confirmed391(c)&&!c.pending&&
                         c.sample/1000==s->finish.batch);
        if(rc<0)request(l,SENSOR);
        if(rc>0){s->return351_source=1;request(l,CONFIRM);}
      }
    }
    if(l->reason)break;
    if (now >= next)
      next = now + SEC;  // UI readiness and process checks only
    uint64_t sampled = l->sensors;
    if (s->handoff == 2 && now > sampled && now - sampled > 1500000000ULL)
      request(l, SENSOR);
    if (publish51(&publication, now, sampled))
      beat(s, now);
    usleep(s->finish.phase==RUNNING392?50000:2000);
  }
  // A fault never waits for readback, serial I/O, a log flush or an ACK.
  if(l->reason!=CONFIRM||s->finish.phase!=RETURNING392){
    abort392(&s->finish,WORKER392);
    finish_timer(start);
  }
  beat(s,mono_ns());
  s->finish.finalbeat=s->heartbeat;
  while(l->reason==CONFIRM&&s->finish.phase==RETURNING392&&!s->finish.tx){
    int status;
    pid_t pid=waitpid(-1,&status,WNOHANG);
    if(pid>0&&(pid==thermal351||pid==power||pid==inp||
       critical351(s,pid,status,thermal351,observer351))){
      abort392(&s->finish,WORKER392);request(l,SENSOR);break;
    }
    uint64_t sensors=l->sensors,now=mono_ns();
    if(!sensors||now<sensors||now-sensors>1500000000ULL||l->limited||s->mask341||
       s->l.g.fault){abort392(&s->finish,SENSOR392);break;}
    // One-way best effort only. Missing telemetry cannot veto local return.
    if(pid==usb||s->usb_dead||now/1000>=s->finish.committed+150000)break;
    usleep(2000);
  }
  finish_timer(start);
}
