// Run real watch35 + startup observer + ACM encoder together against RAM fixtures.
// No gadget creation, mount operation or physical interface is called.
#include "usb.c"
#include "startup341.h"
#include <assert.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <sched.h>
#undef RUN03
#define RUN03 "./run"
#define POLICY35 "./fake"
#define TMU04 "./tmu"
#define THERMAL351 "./thermal"
static ssize_t fixture_write351(int fd,const void*p,size_t n){if(ftruncate(fd,0))return -1;return write(fd,p,n);}
#define WRITE351 fixture_write351
#ifdef NATIVE_FIXTURE04
// Test translation unit only. No CLI or build switch in the physical init.
#include "ni04/limits.h"
#undef NI04_NATIVE_OWNER
#define NI04_NATIVE_OWNER 1
#endif
#include "flight35.h"
static void fixture_put(const char*path,const char*text){FILE*f=fopen(path,"w");assert(f);fprintf(f,"%s\n",text);assert(!fclose(f));}
int main(int argc,char**argv){
 int seconds=argc==2?atoi(argv[1]):60;assert(seconds>=5&&seconds<=180);
 mkdir("fake",0700);mkdir("thermal",0700);mkdir("run",0700);
 for(int j=0;j<3;j++){
  int id=(int[]){0,4,6}[j];char d[192],p[256];snprintf(d,sizeof d,"fake/policy%d",id);mkdir(d,0700);
  const char*keys[]={"related_cpus","scaling_governor","scaling_available_governors","scaling_min_freq","scaling_max_freq","scaling_available_frequencies","scaling_cur_freq","cpuinfo_min_freq","cpuinfo_max_freq"};
  const char*values[]={(const char*[]){"0 1 2 3","4 5","6 7"}[j],"ondemand","ondemand schedutil","500000","2802000","500000 851000 1106000 1277000 1745000 2802000","851000","500000","2802000"};
#ifdef NATIVE_FIXTURE04
  values[1]="schedutil";
  values[4]=values[8]=((const char*[]){"1803000","2253000","2802000"})[j];
  values[5]=((const char*[]){"500000 1803000","500000 2253000","500000 2802000"})[j];
#endif
  for(int k=0;k<9;k++){snprintf(p,sizeof p,"%s/%s",d,keys[k]);fixture_put(p,values[k]);}
 }
 for(int j=0;j<4;j++){
  char d[192],p[256];snprintf(d,sizeof d,"thermal/thermal_zone%d",j);mkdir(d,0700);
  snprintf(p,sizeof p,"%s/type",d);fixture_put(p,(const char*[]){"big-thermal","mid-thermal","little-thermal","g3d-thermal"}[j]);
  snprintf(p,sizeof p,"%s/temp",d);fixture_put(p,"35000");
 }
 struct shared*s=mmap(NULL,sizeof *s,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);assert(s!=MAP_FAILED);
 s->handoff=2;s->gpu32=2;s->start_ns=mono_ns();s->l.temp=250;s->l.battery=90;s->l.avail=6000000;s->l.peak=35000;s->l.zone[4]=s->l.zone[5]=33000;s->l.p.jobs=43;
#ifdef DESKTOP04
 s->gpu32=1;
 mkdir("tmu",0700);mkdir("tmu/device",0700);
 fixture_put("tmu/device/ni04_cold","");
#endif
 for(int j=0;j<5;j++)s->workers35[j]=getpid();
 s->l.sensors=mono_ns();
 pid_t thermal=fork();assert(thermal>=0);if(!thermal){watch35(s);_exit(0);}
#ifdef FINISH_TEST392
 #include "ni039/integration392.h"
#endif
#ifdef DESKTOP04
 unsigned done=0;
 uint64_t deadline=mono_ns()+10*SEC;
 while(done<3&&mono_ns()<deadline){
  s->l.sensors=mono_ns();
  if(s->cold04!=done){
   assert(s->cold04==done+1);
   int cpu,limit;
   FILE*f=fopen("tmu/device/ni04_cold","r");
   assert(f&&fscanf(f,"%d%d",&cpu,&limit)==2);fclose(f);
   assert(cpu==((int[]){0,4,6})[done] && limit==val35(cpu,"scaling_max_freq"));
   done++;
  }
  assert(!s->l.reason);usleep(10000);
 }
 assert(done==3 && s->cold04==3 && s->cap351==1);
#ifdef NATIVE_FIXTURE04
 static const int stock[]=NI04_STOCK;
 for(int i=0;i<3;i++){
   assert(s->policy351[i][4]==0 && s->policy351[i][5]==stock[i]);
   assert(s->policy351[i][8]==3 && !s->policy351[i][11]);
 }
 struct heat35 h={0};
 assert(transition35(&h,35000,35000,300,35000,0,0,1000000)==NORMAL35);
 assert(transition35(&h,40000,35000,300,35000,0,0,1250000)==NORMAL35);
 assert(h.rate==20000 && !h.why);
 assert(transition35(&h,70000,35000,300,35000,0,0,1500000)==NORMAL35);
 assert(transition35(&h,70000,35000,300,35000,0,1,1750000)==CRITICAL35);
 assert(transition35(&h,35000,35000,420,35000,0,0,2000000)==CRITICAL35);
 assert(transition35(&h,35000,35000,300,35000,1,0,2250000)==CRITICAL35);
#endif
 int status;
 s->l.reason=CONFIRM;
 assert(waitpid(thermal,&status,0)==thermal&&WIFEXITED(status)&&!WEXITSTATUS(status));
 puts("PASS watch35 desktop requests 0/4/6 in RAM");
 return 0;
#else
 pid_t observer=fork();assert(observer>=0);if(!observer){observe341(s);_exit(0);}
 int fd=open("wire",O_WRONLY|O_CREAT|O_EXCL|O_NONBLOCK,0600);assert(fd>=0);
 struct stream tx={0};struct link_state link={.id="00000000-0000-4000-8000-000000000000",.tty="fixture",.udc="fixture",.state="configured"};
 uint64_t start=mono_ns();unsigned maxqueued=0,prev=0;
 while(mono_ns()<start+(uint64_t)seconds*SEC){
  uint64_t now=mono_ns();s->l.sensors=now;s->l.input=now;
  s->heartbeat=(now-start)/SEC+1;
  for(int i=0;i<12;i++)assert(pump(&tx,s,&link,fd,now)>=0);
  unsigned in=s->in35,out=s->out35;assert(in>=out&&in-out<=192);if(in-out>maxqueued)maxqueued=in-out;
  if(out!=prev){for(unsigned i=prev;i<out;i++){assert(s->ring35[i%192][0]>0);}prev=out;}
  assert(!s->l.reason);usleep(10000);
 }
 assert(s->cap351==1&&s->ready341>0&&s->in35>=15);
 s->l.reason=CONFIRM;s->life351_source=7;s->life351_at=mono_ns()/1000;
 for(int i=0;i<30;i++)assert(pump(&tx,s,&link,fd,mono_ns())>=0);
 int status;assert(waitpid(thermal,&status,0)==thermal&&WIFEXITED(status)&&WEXITSTATUS(status)==0);
 assert(waitpid(observer,&status,0)==observer&&WIFEXITED(status)&&WEXITSTATUS(status)==0);
 close(fd);
 printf("PASS actual watch35/observe341/ACM %ds: flight=%u consumed=%u lost=%u queue_max=%u startup=%u shared=%zu bytes\n",seconds,s->in35,s->out35,s->lost35,maxqueued,s->ready341,sizeof *s);
 return 0;
#endif
}
