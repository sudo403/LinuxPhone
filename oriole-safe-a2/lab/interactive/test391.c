// Forced interleaving of a worker and a supervisor. No transports or real clocks.
#include "diag.h"
#include <assert.h>
#include <stdio.h>
static uint64_t clock391;
static uint64_t testclock(void){return clock391;}
#define mono_ns testclock
#include "ni039/guard391.h"
#undef mono_ns
static struct shared s;
int main(void){
  s.cap351=1;s.l.avail=6800000;s.l.battery=96;
  for(int i=1;i<=10000;i++){
    uint64_t start=73000000000ULL;
    s.heat35[0]=start/1000-250000;
    assert(confirmed391((struct cap391){s.heat35[0]*1000,start,1,0}));
    s.heat35[0]=start/1000+i;
    clock391=start+1000*i+1000;
    // Prior beat compared this publication with the clock sampled at loop entry.
    assert(!confirmed391((struct cap391){s.heat35[0]*1000,start,1,0}));
    struct cap391 c=readcap391(&s);
    assert(confirmed391(c));
    s.gpu32=1;
    for(int j=0;j<=3;j++){
      s.cold04=j;
      assert(denial391(&s,c,start,0,325,41000)==(j!=3));
    }
    s.logger_dead=1;s.usb_dead=1;s.kmsg_error=1;
    assert(!denial391(&s,c,start,0,325,41000));
    assert(denial391(&s,c,start,1,325,41000)==8);
    s.logger_dead=s.usb_dead=s.kmsg_error=0;
    s.gpu32=0;
    assert(!denial391(&s,c,start,0,325,41000));
    assert(denial391(&s,c,start,1,325,41000)==8);
    assert(denial391(&s,c,start,0,400,41000)==64);
    assert(denial391(&s,c,start,0,325,65000)==128);
    assert(denial391(&s,c,start-3000000000ULL,0,325,41000)==512);
    s.heat35[0]=clock391/1000+1;
    assert(!confirmed391(readcap391(&s)));
    s.heat35[0]=clock391/1000-1500001;
    assert(!confirmed391(readcap391(&s)));
    s.heat35[0]=clock391/1000-1500000;
    assert(confirmed391(readcap391(&s)));
    s.cap351=0;s.pending352=1;
    assert(pending391(readcap391(&s))&&!confirmed391(readcap391(&s)));
    s.cap351=-1;assert(!pending391(readcap391(&s)));
    s.cap351=1;s.pending352=0;
  }
  puts("PASS 10000 forced publication races, deadline/future/pending/limit guards");
}
