// Read-only, best-effort observer. No proc strings or command lines leave this worker.
#pragma once
#include <dirent.h>
#include <sched.h>
#include <sys/resource.h>
#include <stdlib.h>
#include "perf32.h"
struct ticks341 { long pid; long long start,ticks; };
static int line341(const char *path,char *buf,size_t cap){
 int fd=open(path,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return 0;
 ssize_t n=read(fd,buf,cap-1);close(fd);
 if(n<1)return 0;
 buf[n]=0;
 return 1;
}
static int number341(const char *path){
 char b[64];int x;
 return line341(path,b,sizeof b)&&sscanf(b,"%d",&x)==1?x:NA;
}
static int unit341(long pid){
 static const char *const units[]={"/init.scope","/systemd-journald.service",
   "/systemd-udevd.service","/nura-diagnostic.service","/systemd-udev-load-credentials.service",
   "/nura-desktop.service","/systemd-logind.service","/systemd-udev-trigger.service",
   "/nura-hardware.service","/dbus-broker.service","/systemd-tmpfiles-setup.service",
   "/systemd-sysusers.service","/user@10000.service","/nura-watch.service","/nura-pin.service","/session-"};
 char path[96],b[512];
 snprintf(path,sizeof path,"/proc/%ld/cgroup",pid);
 if(line341(path,b,sizeof b))for(unsigned j=0;j<sizeof units/sizeof *units;j++)
  if(strstr(b,units[j]))return j+1;
 return 0;
}
static long long starts44[3];
static void tasks341(int64_t *v,int pass){
 static const char *const names[]={"init","systemd","systemd-journal","systemd-udevd",
  "(udev-worker)","udevadm","nura-diagnostic","nura-probe","timeout","sleep","systemd-cat","bash","kworker",
  "phoc","phosh","squeekboard","dbus-broker","systemd-logind","nura-shell","nura-session","systemd-tmpfile",
  "systemd-sysuser","nura-watch","gsettings","(sd-executor)","kgx","firefox","gdbus","systemctl","nura-pin"};
 static struct ticks341 sets[2][256];
 static int size;
 struct ticks341 *prev=sets[!(pass&1)],*cur=sets[pass&1];
 DIR*d=opendir("/proc");if(!d){v[3]=1;return;}
 // On GS101 hundreds of early kernel threads can precede every service.
 // Keep PID 1 and the last 255 entries, always flag an incomplete window.
 long ids[256]={1};
 int count=0,scanned=0;
 struct dirent*e;
 while((e=readdir(d))){
  long pid=atol(e->d_name);
  if(pid<=1)continue;
  ids[1+scanned++%255]=pid;
  if(scanned>255)v[3]=1;
  if(scanned>=4096)break;
 }
 closedir(d);
 for(int z=0;z<256&&ids[z];z++){
  long pid=ids[z];
  char path[96],b[768];
  snprintf(path,sizeof path,"/proc/%ld/stat",pid);
  if(!line341(path,b,sizeof b))continue;
  char *name=strchr(b,'('),*end=strrchr(b,')');
  if(!name||!end||end<=name||end[1]!=' ')continue;
  *end=0;name++;
  char *p=end+2,*word;
  long long ticks=0,start=0;
  for(int k=3;k<=22;k++){
   word=strsep(&p," ");if(!word)break;
   if(k==14||k==15)ticks+=atoll(word);
   if(k==22)start=atoll(word);
  }
  if(!word)continue;
  const char*tracked[]={"phoc","phosh","squeekboard","systemd"};
  for(int k=0;k<4;k++)if(!strcmp(name,tracked[k])&&pid>1){
   cpu_set_t set;
   if(!sched_getaffinity(pid,sizeof set,&set)){
    for(int cpu=0;cpu<8;cpu++)if(CPU_ISSET(cpu,&set))v[57+k]|=1<<cpu;
   }
  }
  cur[count++]=(struct ticks341){pid,start,ticks};
  if(!pass||pass==-1)continue;
  long long delta=ticks;int matched=0;
  for(int i=0;i<size;i++)if(prev[i].pid==pid&&prev[i].start==start){delta-=prev[i].ticks;matched=1;break;}
  if(!matched&&pass<0)continue;
  for(int k=32;k<44;k+=4)if(delta>v[k+1]){
   memmove(v+k+4,v+k,(40-k)*sizeof *v);
   for(int j=2;j>(k-32)/4;j--)starts44[j]=starts44[j-1];
   starts44[(k-32)/4]=start;
   v[k]=pid;v[k+1]=delta;v[k+2]=0;v[k+3]=unit341(pid);
   for(unsigned j=0;j<sizeof names/sizeof *names;j++)
    if(!strcmp(name,names[j])||(j==12&&!strncmp(name,"kworker/",8)))v[k+2]=j+1;
   break;
  }
 }
 size=count;v[2]=count;
}
static void cores341(int64_t*v){
 static unsigned long long old[8],idle[8];
 char b[2048],*p=b,*line;
 if(!line341("/proc/stat",b,sizeof b))return;
 while((line=strsep(&p,"\n"))){
  unsigned i;
  unsigned long long a,c,d,h,w,f,g,s;
  if(sscanf(line,"cpu%u %llu %llu %llu %llu %llu %llu %llu %llu",&i,&a,&c,&d,&h,&w,&f,&g,&s)!=9||i>=8)continue;
  unsigned long long total=a+c+d+h+w+f+g+s;
  if(old[i]&&total>old[i]&&h+w>=idle[i]&&h+w-idle[i]<=total-old[i])
   v[10+i]=100-100*(h+w-idle[i])/(total-old[i]);
  old[i]=total;idle[i]=h+w;
  char path[128];
  snprintf(path,sizeof path,"/sys/devices/system/cpu/cpu%u/cpufreq/scaling_cur_freq",i);
  int khz=number341(path);if(khz>0)v[18+i]=khz/1000;
 }
}
static uint64_t cost341(void){
 struct timespec ts={0};
 clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&ts);
 return ts.tv_sec*1000000ULL+ts.tv_nsec/1000;
}
static void observe341(struct shared*s){
 cpu_set_t set;CPU_ZERO(&set);
 for(int i=0;i<4;i++)CPU_SET(i,&set);
 if(sched_setaffinity(0,sizeof set,&set))return;
 (void)setpriority(PRIO_PROCESS,0,10);
 const char*names[]={"big-thermal","mid-thermal","little-thermal","g3d-thermal","isp-thermal","tpu-thermal"};
 char zones[6][100]={{0}},path[128],buf[128];
 uint64_t begin=mono_ns();
 for(int j=0;j<32;j++){
  snprintf(path,sizeof path,"/sys/class/thermal/thermal_zone%d/type",j);
  if(!line341(path,buf,sizeof buf))continue;
  buf[strcspn(buf,"\n")]=0;
  for(int k=0;k<6;k++)if(!strcmp(buf,names[k]))
   snprintf(zones[k],sizeof zones[k],"/sys/class/thermal/thermal_zone%d/temp",j);
 }
 snprintf(path,sizeof path,"/sys/class/drm/renderD%d/device/nura_jobs",s->l.node);
 uint64_t proc_cost=0;
 int passes=0;
 unsigned finished=0;
 int restored=0;
 for(unsigned i=0;i<(s->gpu32==2?40u:100u);i++){
  uint64_t target=begin+(i<40?i*250000000ULL:(i<60?i-30:30+2*(i-60))*SEC);
  struct timespec t={target/SEC,target%SEC};
  while(clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,NULL)==EINTR){}
  uint64_t now=mono_ns();
  if(now>target+(i<40?250000000ULL:SEC))break;
  int light=cost341()>550000;
  int up=!access("/newroot/run/nura/unrestricted",F_OK);
  int64_t*v=s->samples341[i];
  v[0]=now/1000;
  long long state=-1;
  sample32(UX32 "status",&state,1);
  v[4]=state==10?2:state>=0?3:access(UX32 "phase",F_OK)==0?1:0;
  v[5]=s->mask341;v[6]=s->l.sensors/1000;
  long long jobs,busy;
  v[7]=v[8]=-1;
  if(line341(path,buf,sizeof buf)&&sscanf(buf,"%lld %lld",&jobs,&busy)==2){v[7]=jobs;v[8]=busy;}
  v[9]=state;
  for(int k=10;k<26;k++)v[k]=-1;
  if(!light){
   cores341(v);
   for(int k=0;k<6;k++)v[26+k]=zones[k][0]?number341(zones[k]):NA;
  }else{
   for(int k=0;k<8;k++){v[10+k]=s->l.load[k];v[18+k]=s->l.freq[k];}
   for(int k=0;k<6;k++)v[26+k]=s->l.zone[k];
  }
  // Shed proc scans first on slow CPUs. Never catch up after a missed window.
  if((up&&!restored)||(!light&&proc_cost<12000+3000*i)){
   uint64_t before=cost341();
   tasks341(v,passes++);
   proc_cost+=cost341()-before;
  }else v[3]=1;
  v[44]=sysconf(_SC_CLK_TCK);
  v[45]=(mono_ns()-now)/1000;v[46]=s->l.limited;v[47]=s->l.reason;
  v[48]=s->l.avail;v[49]=s->l.temp;
  long long phase=0,window[5]={0};
  if(s->gpu32!=2){
   sample32(UX32 "phase",&phase,1);
   if(phase<1||phase>7)phase=access("/newroot/run/nura/hardware-ready",F_OK)==0?2:1;
   sample32(UX32 "stability",window,5);
   v[55]=access("/newroot/run/nura/ready",F_OK)==0;
   if(v[55])phase=8;
   if(v[55]&&!finished)finished=i+3;
  }
  v[50]=phase;v[51]=window[0];v[52]=window[1];
  v[53]=s->phoc342;v[54]=s->phosh342;v[56]=s->l.g.fault;
  v[61]=window[2];v[62]=s->stop342;
  v[63]=up|(light<<1);
  restored=up;
  v[1]=cost341();
  s->ready341=i+1;
  if(i>=39&&finished&&i>=finished)break;
 }
}
