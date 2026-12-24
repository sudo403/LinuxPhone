// No hardware. Execute production policy and mount sequence with controlled system calls.
#define _GNU_SOURCE 1
#include "power.c"
#include <assert.h>
#include <sys/mount.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <linux/fs.h>
static struct shared sh;
static uint64_t fake;
static int mode,step;
static int profile[]={36000,66000,70000,72000,49000,40000,35000};
static void tick(void){
 struct live*l=&sh.l;
 l->peak=l->zone[0]=profile[step];l->sensors=fake;
 assert(!policy(l));
}
static int advance(unsigned us){
 fake+=us*1000ULL;
 if(fake%SEC==0){
  if(!mode&&step<6)step++;
  tick();
 }
 return 0;
}
#define mono_ns() fake
#define usleep(x) advance(x)
#include "live31.h"
static int target;
static int mock_mount(const char*type){
 if(type&&((target==SQ31&&!strcmp(type,"squashfs"))||(target==OV31&&!strcmp(type,"overlay")))){errno=EINVAL;return -1;}
 return 0;
}
static int control(unsigned long cmd,void*p){
 if(cmd==BLKROGET)*(int*)p=1;
 if(target==LOOP31){errno=EBUSY;return -1;}
 return 0;
}
#define ioctl(f,c,p) control(c,p)
#define open(...) 10
#define close(f) 0
#define mount(a,b,c,d,e) mock_mount(c)
#define mkdir(a,b) 0
#include "handoff.h"
static void reset31(void){
 memset(&sh,0,sizeof sh);ctx31=&sh;mode=0;step=0;fake=23*SEC;
 sh.l.temp=219;sh.l.battery=96;sh.l.avail=6868400;
 for(int i=0;i<6;i++)sh.l.zone[i]=35000;
 tick();
}
static void error31(const char*name){
 assert(sh.fault31&&strstr(sh.events31[sh.fault31-1].text,name));
}
int main(void){
 reset31();
 assert(!gate31(&sh,RX31));advance(1000000);assert(!gate31(&sh,SHA31));
 advance(1000000);assert(sh.l.limited);
 sh.received31=675749888;
 assert(!gate31(&sh,SHA31)&&step==6&&fake==29*SEC&&sh.received31==675749888);
 assert(sh.events31[0].stage==COOL31&&sh.events31[1].stage==SHA31);
 reset31();step=3;mode=1;tick();assert(gate31(&sh,SHA31)<0&&fake==68*SEC);error31("CoolTimeout");
 reset31();sh.l.zone[3]=NA;assert(gate31(&sh,SHA31)<0);error31("Sensors");
 reset31();fake+=4*SEC;assert(gate31(&sh,SHA31)<0);error31("Sensors");
 reset31();sh.l.avail=524287;assert(gate31(&sh,OV31)<0);error31("LowRAM");
 reset31();sh.l.peak=90000;assert(gate31(&sh,SHA31)<0);error31("Emergency");
 reset31();sh.l.temp=460;assert(gate31(&sh,SHA31)<0);error31("Emergency");
 for(target=LOOP31;target<=OV31;target++){
  reset31();assert(handoff03("offline","","")<0);assert(sh.fault31);
  struct event31*e=&sh.events31[sh.fault31-1];
  assert(e->stage==target&&e->error==(target==LOOP31?EBUSY:EINVAL));puts(e->text);
 }
 puts("PASS profile 36/66/70/72/49/40/35, sustained heat, sensors, RAM, emergency, loop, SquashFS, overlay");
}
