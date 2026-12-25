// No device paths touched. Invoke only the admission decision with a virtual clock.
#include "handoff.h"
#include "admission342.h"
#include <assert.h>
int main(void){
 static struct shared sh;
 struct live*l=&sh.l;
 l->sensors=SEC;l->avail=524288;l->battery=90;l->temp=260;l->peak=54000;
 for(int i=0;i<6;i++)l->zone[i]=40000;
 assert(!deny342(&sh,SEC));
 assert(deny342(&sh,3*SEC)==2);
 for(int i=0;i<4;i++){
  l->zone[i]=NA;assert(deny342(&sh,SEC)&1);l->zone[i]=40000;
 }
 l->temp=NA;assert(deny342(&sh,SEC)&1);l->temp=260;
 l->peak=55000;assert(deny342(&sh,SEC)==4);
 l->peak=70000;l->limited=1;assert(deny342(&sh,SEC)==12);
 l->peak=41000;l->limited=0;l->battery=20;assert(deny342(&sh,SEC)==16);
 l->battery=95;l->avail--;assert(deny342(&sh,SEC)==32);
 l->avail++;l->reason=GUI;assert(deny342(&sh,SEC)==64);
 l->reason=0;sh.logger_dead=1;assert(deny342(&sh,SEC)==128);
 sh.logger_dead=0;sh.kmsg_error=1;assert(deny342(&sh,SEC)==128);
 sh.kmsg_error=0;l->g.fault=1;assert(deny342(&sh,SEC)==256);
 puts("PASS supervisor desktop admission, emergency, sensors, logger, memory, GPU/MMU");
}
