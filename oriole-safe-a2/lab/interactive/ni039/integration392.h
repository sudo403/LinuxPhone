// Inside test351_interaction's isolated fixture. Exercise the production
// thermal worker and shared publication, including emergencies while closing.
{
 int scenario=seconds-5;
 uint64_t end392=mono_ns()+2*SEC;
 while(!s->heat35[0]&&mono_ns()<end392)usleep(1000);
 assert(s->cap351==1&&!s->l.reason);
 begin392(&s->finish,mono_ns()/1000);
 if(scenario==1)fixture_put("thermal/thermal_zone0/temp","71000");
 if(scenario==2)fixture_put("thermal/thermal_zone0/temp","missing");
 if(scenario==3)assert(kill(thermal,SIGKILL)==0);
 int result=0;
 while(!s->l.reason&&mono_ns()<end392){
  s->l.sensors=mono_ns();
  result=commit392(&s->finish,mono_ns()/1000,s->cap351==1&&!s->pending352&&
                   s->heat35[0]==s->finish.batch);
  if(result)break;
  usleep(1000);
 }
 int status;
 if(scenario==1||scenario==2){
  assert(s->l.reason==SENSOR&&s->finish.phase==EMERGENCY_STOP392&&!result);
 }else if(scenario==3){
  assert(result<0&&s->finish.failure==DEADLINE392);
 }else{
  assert(result==1&&s->finish.phase==RETURNING392);
  for(int i=0;i<3;i++){
   assert(s->policy351[i][0]==(int64_t)s->finish.batch&&s->policy351[i][27]==2);
   assert(s->policy351[i][4]==s->policy351[i][5]&&!s->policy352[i][8]);
  }
  request(&s->l,CONFIRM);
  if(scenario==4){
   fixture_put("thermal/thermal_zone0/temp","71000");
   while(s->l.reason==CONFIRM&&mono_ns()<end392)usleep(1000);
   assert(s->l.reason==SENSOR);
  }else s->handoff=0;
 }
 assert(waitpid(thermal,&status,0)==thermal);
 assert(scenario==3?WIFSIGNALED(status):WIFEXITED(status)&&!WEXITSTATUS(status));
 printf("PASS shared thermal worker scenario %d\n",scenario);
 return 0;
}
