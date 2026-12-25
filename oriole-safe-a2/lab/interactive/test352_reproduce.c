#include "test352_io.h"
#ifndef ORIGINAL352
#error Pass the unchanged NI-03.5.1 production header via ORIGINAL352
#endif
#include ORIGINAL352
int main(void){
 (void)observe341;(void)transition35;
 for(int delayed=0;delayed<2;delayed++){
  reset352();struct cluster35 c[3]={{0}};
  for(int j=0;j<3;j++){assert(!init35(&c[j],j));assert(!apply35(&c[j],0));}
  clock352=52070000;for(int j=0;j<3;j++)assert(!apply35(&c[j],1));
  clock352=60420000;
  for(int j=0;j<3;j++){model352[j].delay=delayed?500000:0;assert(!apply35(&c[j],0));}
  for(int j=0;j<3;j++){
   printf("baseline rising policy%d result=%d cached=%d request=%d\n",ids352[j],c[j].frequency_diag.result,c[j].current,c[j].frequency_diag.requested);
   assert(c[j].frequency_diag.result==(delayed?7:0));
  }
  clock352=60930000;for(int j=0;j<3;j++)settle352(j);
  clock352=63960000;unsigned errors=0;
  for(int j=0;j<3;j++){int error=apply35(&c[j],0);errors|=error<<(j*7);printf("baseline delay=%d policy%d result=%d cached=%d actual=%d error=%d\n",delayed,ids352[j],c[j].frequency_diag.result,c[j].current,model352[j].actual,error);}
  assert(errors==(delayed?132104u:0u));printf("BASELINE errors=%u\n",errors);
 }
}
