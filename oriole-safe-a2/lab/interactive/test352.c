#include "test352_io.h"
#include "thermal35.h"
static unsigned tick352(struct cluster35*c,int level){unsigned errors=0;for(int j=0;j<3;j++)errors|=apply35(&c[j],level)<<(7*j);return errors;}
static void ready352(struct cluster35*c){reset352();memset(c,0,3*sizeof *c);for(int j=0;j<3;j++){assert(!init35(&c[j],j));assert(c[j].cap[0]==budgets352[j][0]);assert(c[j].cap[3]==budgets352[j][3]);}assert(!tick352(c,0));}
static unsigned finish352(struct cluster35*c,int level,unsigned step){
 unsigned err=0;for(int t=0;t<1200;t++){
  err=tick352(c,level);if(err)return err;
  if(!c[0].pending_max&&!c[1].pending_max&&!c[2].pending_max)return 0;
  clock352+=step;
 }assert(!"finite test clock exceeded");return ~0u;
}
static void assert_level352(struct cluster35*c,int level){for(int j=0;j<3;j++){assert(!c[j].pending_max);assert(c[j].current==budgets352[j][level]);assert(c[j].observed_max==c[j].current);assert(c[j].transition_state==CONFIRMED352);}}
int main(void){
 (void)observe341;(void)transition35;
 struct cluster35 c[3];unsigned delays[]={0,1000,5000,20000,50000,100000,250000,500000};
 for(unsigned n=0;n<sizeof delays/sizeof *delays;n++){
  ready352(c);for(int j=0;j<3;j++)model352[j].delay=delays[n];
  assert(!finish352(c,1,1000));assert_level352(c,1);
  uint64_t before=clock352;assert(!tick352(c,0));assert(clock352==before);
  if(delays[n])for(int j=0;j<3;j++){assert(c[j].pending_max==budgets352[j][0]);assert(c[j].external_max==model352[j].original);assert(c[j].current==budgets352[j][1]);}
  assert(!finish352(c,0,1000));assert_level352(c,0);
  clock352+=4000000;assert(!tick352(c,0));assert_level352(c,0);
  printf("PASS NORMAL/WARM/NORMAL + seq48 validation delay_us=%u\n",delays[n]);
 }
 // Exact physical timeline, with observations on independent thermal ticks.
 ready352(c);clock352=52070000;assert(!tick352(c,1));clock352=60420000;
 for(int j=0;j<3;j++)model352[j].delay=500000;
 assert(!tick352(c,0));clock352=60930000;assert(!tick352(c,0));clock352=63960000;
 assert(!tick352(c,0));assert_level352(c,0);puts("PASS physical-shaped sequence: errors=0 (baseline errors=132104)");
 // Different delays and all four thermal budgets, then stepwise recovery.
 ready352(c);for(int j=0;j<3;j++)model352[j].delay=(j+1)*150000;
 for(int level=1;level<=3;level++){assert(!finish352(c,level,1000));assert_level352(c,level);}
 for(int level=2;level>=0;level--){assert(!finish352(c,level,1000));assert_level352(c,level);}
 // Stricter demand replaces an unfinished increase without waiting or sleeping.
 ready352(c);assert(!tick352(c,1));for(int j=0;j<3;j++)model352[j].delay=500000;
 assert(!tick352(c,0));clock352+=20000;assert(!tick352(c,2));
 for(int j=0;j<3;j++)assert(model352[j].request==budgets352[j][2]);
 assert(!finish352(c,2,1000));assert_level352(c,2);
 // Existing external caps are retained; an unrelated rise is not authorized.
 ready352(c);for(int j=0;j<3;j++)model352[j].external=budgets352[j][1];
 assert(!tick352(c,0));for(int j=0;j<3;j++){assert(c[j].external_max==budgets352[j][1]);assert(c[j].current==budgets352[j][1]);}
 for(int j=0;j<3;j++){model352[j].external=0;model352[j].actual=budgets352[j][0];}
 assert(tick352(c,0)==132104);for(int j=0;j<3;j++)assert(c[j].validation_failure_reason==MAX_ABOVE_CONFIRMED352);
 // A tightening during our pending increase is conservatively cancelled/denied.
 ready352(c);assert(!tick352(c,1));for(int j=0;j<3;j++)model352[j].delay=500000;
 assert(!tick352(c,0));for(int j=0;j<3;j++)model352[j].external=budgets352[j][2];
 clock352+=1000;assert(tick352(c,0)==132104);for(int j=0;j<3;j++){assert(c[j].validation_failure_reason==EXTERNAL_LIMIT352);assert(c[j].cancel_max<=budgets352[j][2]);}
 // An intermediate/above-request external rise fails, not a completion credit.
 ready352(c);assert(!tick352(c,1));for(int j=0;j<3;j++)model352[j].delay=500000;assert(!tick352(c,0));
 for(int j=0;j<3;j++)model352[j].actual=budgets352[j][0]+1000;
 assert(tick352(c,0)==132104);
 ready352(c);assert(!tick352(c,1));for(int j=0;j<3;j++)model352[j].delay=500000;assert(!tick352(c,0));
 for(int j=0;j<3;j++)model352[j].actual=(budgets352[j][0]+budgets352[j][1])/2;
 assert(tick352(c,0)==132104);for(int j=0;j<3;j++)assert(c[j].validation_failure_reason==MAX_ABOVE_CONFIRMED352);
 // An exact target seen only after the deadline is not proof of timely completion.
 ready352(c);assert(!tick352(c,1));for(int j=0;j<3;j++)model352[j].delay=1100000;
 assert(!tick352(c,0));clock352+=1250000;
 assert(tick352(c,0));for(int j=0;j<3;j++){assert(c[j].validation_failure_reason==READBACK_TIMEOUT352);assert(c[j].last_request.result==6);}
 // Exact confirmation at the inclusive deadline is valid.
 ready352(c);assert(!tick352(c,1));for(int j=0;j<3;j++)model352[j].delay=1000000;
 assert(!finish352(c,0,1000));assert_level352(c,0);
 // Deadline/no progress, governor, minimum, read and write failure.
 ready352(c);for(int j=0;j<3;j++)model352[j].delay=1500000;
 assert(finish352(c,1,1000));for(int j=0;j<3;j++)assert(c[j].validation_failure_reason==READBACK_TIMEOUT352);
 ready352(c);model352[0].gov=1;assert(tick352(c,0));assert(c[0].validation_failure_reason==GOVERNOR_CHANGED352);
 ready352(c);model352[0].min++;assert(tick352(c,0));assert(c[0].validation_failure_reason==MIN_CHANGED352);
 ready352(c);read_error352=1;assert(tick352(c,1));assert(c[0].frequency_diag.readback_errno==EIO);
 ready352(c);write_error352=1;assert(tick352(c,1));assert(c[0].last_request.write_errno==EACCES);
 // Deterministic long run. Simulated delays do not burn wall time or heat hardware.
 ready352(c);
 for(int cycle=0;cycle<1000;cycle++){
  int writes[3];for(int j=0;j<3;j++){writes[j]=model352[j].max_writes;model352[j].delay=delays[(cycle+j)%8];}
  assert(!finish352(c,1,1000));assert(!finish352(c,0,1000));
  clock352+=4000000;assert(!tick352(c,0));assert_level352(c,0);
  for(int j=0;j<3;j++)assert(model352[j].max_writes==writes[j]+2);
 }
 puts("PASS 25 transition scenarios, 1000 cycles, bounded timeout/cancel, external/governor/read/write protections; no real sysfs or device access");
}
