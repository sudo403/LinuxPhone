// Only a parent-supplied pseudoterminal. No gadget, sysfs or physical boot.
#include "../usb.c"
#include <assert.h>
#include <sys/ioctl.h>
static struct shared state;
int main(int argc,char**argv){
 assert(argc==3);
 int fd=atoi(argv[1]),mode=atoi(argv[2]),id;
 assert(fd>2&&!ioctl(fd,TIOCGPTN,&id));
 assert(!fcntl(fd,F_SETFL,O_NONBLOCK));
 struct stream tx={0};
 struct link_state link={.id="00000000-0000-4000-8000-000000000000",.tty="fixture",.udc="fixture",.state="configured"};
 struct shared*s=&state;
 uint64_t start=mono_ns(),batch=start/1000-100;
 s->finish.phase=RETURNING392;
 s->finish.requested=batch-100;
 s->finish.batch=batch;
 s->finish.committed=batch+10;
 s->finish.finalbeat=s->heartbeat=1;
 s->l.reason=CONFIRM;s->handoff=2;s->cap351=1;s->return351_source=1;s->life351_at=batch;
 for(int i=0;i<3;i++){
   s->policy351[i][0]=s->policy352[i][0]=batch;
   s->policy351[i][1]=s->policy352[i][1]=i==0?0:i==1?4:6;
 }
 while(!s->finish.tx&&s->finish.phase==RETURNING392&&mono_ns()-start<SEC){
  int rc=pump(&tx,s,&link,fd,mono_ns());assert(rc>=0);
  if(!rc)usleep(1000);
 }
 assert(tx.offered);
 if(!mode)assert(s->finish.receipt&&s->finish.tx);
 else if(mode==1)assert(!s->finish.receipt&&!s->finish.tx);
 else assert(s->finish.phase==EMERGENCY_STOP392&&s->finish.failure==ACM392);
 return 0;
}
