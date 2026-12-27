#define main unused_supervisor_entry351
#include "supervisor.c"
#undef main
#include <assert.h>
static struct cap391 sample(struct shared*s,uint64_t now){
 return (struct cap391){s->heat35[0]*1000,now,s->cap351,s->pending352};
}
#define capfresh351(s,t) confirmed391(sample(s,t))
#define pendingfresh352(s,t) pending391(sample(s,t))
int main(void){
 pid_t child=fork();
 assert(child>=0);
 if(!child){for(;;)pause();}
 assert(!lost_supervisor(child));
 assert(!kill(child,SIGKILL));
 for(int i=0;i<1000&&!lost_supervisor(child);i++)usleep(1000);
 assert(lost_supervisor(child));
 puts("PASS pre-exec supervisor loss selects local return");
 static struct shared s;
 s.cap351=1;s.heat35[0]=1000000;
 assert(capfresh351(&s,2000000000));
 assert(!capfresh351(&s,999999999));
 assert(!capfresh351(&s,3000000000));
 s.cap351=0;assert(!capfresh351(&s,2000000000));
 s.pending352=1;assert(pendingfresh352(&s,2000000000));
 assert(!pendingfresh352(&s,3000000000));
 s.pending352=4;assert(!pendingfresh352(&s,2000000000));
 s.pending352=1;s.cap351=-1;assert(!pendingfresh352(&s,2000000000));
 s.pending352=0;

 for(int status=0;status<3;status++){
  s.l.reason=0;s.cap351=1;
  child351(&s,123,status==0?0:status==1?(7<<8):SIGTERM,1000000000,1);
  assert(s.cap351==-1&&s.l.reason==SENSOR&&s.life351_pid==123&&s.life351_at==1000000);
  assert(s.life351_signal==(status==2?SIGTERM:0));
  assert(s.life351_status==(status==2?-1:status==1?7:0));
 }
 s.ready341=40;s.gpu32=2;
 assert(!critical351(&s,456,0,123,456));
 s.ready341=39;assert(critical351(&s,456,0,123,456));
 s.ready341=40;assert(critical351(&s,456,7<<8,123,456));
 assert(critical351(&s,123,0,123,456));
 s.gpu32=1;s.ready341=99;assert(!critical351(&s,456,0,123,456));
 s.ready341=100;assert(!critical351(&s,456,0,123,456));
 s.l.reason=0;s.cap351=1;
 child351(&s,123,SIGKILL,1000000000,0);
 assert(s.cap351==1&&s.l.reason==0&&s.life351_signal==SIGKILL);
 puts("PASS actual supervisor exit decoder: unexpected thermal/startup exit0, exit7, SIGTERM; noncritical SIGKILL records without false CPUFreq denial");
}
