// Synthetic sysfs and independent clocks. No device paths are opened.
#include "test352_io.h"
#include "thermal35.h"
static struct cluster35 c[3];
static struct finish392 f;
static void setup(int warm){
 reset352();memset(c,0,sizeof c);memset(&f,0,sizeof f);
 for(int i=0;i<3;i++){
  assert(!init35(&c[i],i));assert(!apply392(&c[i],warm,&f));
  assert(c[i].current==budgets352[i][warm]);
 }
}
static int tick(int level){
 int pending=0;
 assert(enter392(&f)==FINALIZING392);
 for(int i=0;i<3;i++){
  if(apply392(&c[i],level,&f)){abort392(&f,POLICY392);return -1;}
  pending+=!!c[i].pending_max;
 }
 publish392(&f,clock352,!pending);
 return pending;
}
int main(void){
 // The production read-only path must follow a QoS release, even on X1.
 reset352();
 for(int j=0;j<3;j++){
   struct cluster35 observed={0};
   struct policy352 *p=&model352[j];
   p->gov=2;
   assert(!init35(&observed,j));
   for(int i=0;i<3;i++){
     p->actual=i==1?p->min:p->original;
     assert(!observe04(&observed,j));
     assert(!observed.requested_max&&observed.current==p->actual&&!p->max_writes);
   }
   p->actual++;
   assert(observe04(&observed,j)&&!p->max_writes);
 }
 (void)observe341;(void)transition35;
 for(int up=0;up<2;up++)for(int offset=0;offset<=250000;offset+=10000){
  for(int lag=0;lag<=1100000;lag+=50000){
   setup(up);clock352=63798000;
   for(int i=0;i<3;i++){
    model352[i].delay=lag;assert(!apply392(&c[i],!up,&f));
   }
   clock352=63799000;
   if(lag)for(int i=0;i<3;i++)assert(c[i].pending_max);
   begin392(&f,63942000);clock352=63942001+offset;
   int result;
   while((result=tick(!up))>0){assert(!commit392(&f,clock352,1));clock352+=25000;}
   if(result<0){assert(clock352>=64798000&&f.phase==EMERGENCY_STOP392);continue;}
   assert(commit392(&f,clock352,1)==1&&f.phase==RETURNING392);
   for(int i=0;i<3;i++)assert(c[i].current==budgets352[i][!up]);
  }
 }
 setup(1);clock352=63798000;
 for(int i=0;i<3;i++){model352[i].delay=250000;assert(!apply392(&c[i],0,&f));}
 clock352=63799000;for(int i=0;i<3;i++)assert(c[i].pending_max);
 begin392(&f,63942000);clock352=64048000;
 assert(!tick(0)&&commit392(&f,clock352,1)==1);
 setup(1);begin392(&f,clock352);clock352+=250000;
 assert(!tick(0));for(int i=0;i<3;i++)assert(c[i].current==budgets352[i][1]);
 assert(!commit392(&f,clock352,0));
 assert(enter392(&f)==FINALIZING392&&!commit392(&f,clock352,1));
 model352[0].external=1098000;clock352+=25000;assert(!tick(0)&&c[0].current==1098000);
 assert(!tick(3)&&c[0].current==738000);
 setup(1);model352[0].delay=500000;assert(!apply392(&c[0],0,&f));
 begin392(&f,clock352);clock352+=20000;
 assert(tick(2)>0&&c[0].pending_max==1098000);
 setup(0);begin392(&f,clock352);assert(commit392(&f,clock352+1250000,0)<0);
 for(int why=CHORD;why<=LOW_RAM;why++)for(int phase=1;phase<=4;phase++){
  struct live l={0};f.phase=phase;
  if(phase==RETURNING392)request(&l,CONFIRM);
  request(&l,why);request(&l,CONFIRM);assert(l.reason==why);
  abort392(&f,SENSOR392);publish392(&f,clock352+1,1);
  assert(f.phase==EMERGENCY_STOP392&&!commit392(&f,clock352+2,1));
 }
 puts("PASS 1196 QoS interleavings, 63.798/63.799/63.942, hold, supersede, external, worker deadline, emergency precedence");
}
