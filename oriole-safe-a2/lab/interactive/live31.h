#include "ni04/limits.h"
#pragma once
#include "diag.h"
#include <fcntl.h>
#include <errno.h>
#include <stdio.h>
#include <unistd.h>
enum phase31 { IDLE31, RX31, SHA31, COOL31, LOOP31, SQ31, OV31, INIT31, COMP31, PHOSH31, UP31 };
static const char *const names31[]={"Idle","Receiving rootfs","Verifying SHA-256","Waiting for cooling","Preparing loop device","Mounting SquashFS","Preparing OverlayFS","Starting systemd","Starting compositor","Starting Phosh","Desktop ready"};
static const char *const short31[]={"Idle","Receive","SHA256","Cooling","Loop","SquashFS","OverlayFS","Systemd","Compositor","Phosh","Desktop"};
static inline int event31(struct shared*s,int stage,const char*why,int err,const char*fn,int line){
 if(!s)return -1;
 if(s->fault31)return -1;
 unsigned i=s->count31++;
 if(i>=EVENTS31-1){
  if(!why)return 0; // reserve final entry for a terminal fault
  i=EVENTS31-1;
 }
 struct event31 *e=&s->events31[i];
 if(e->ready)return -1;
 uint64_t now=mono_ns();
 struct live*l=&s->l;
 const char*state=why?"ERROR":stage==COOL31?"COOLING":stage==SHA31?"VERIFYING":stage==UP31?"READY":"PROGRESS";
 e->pct=s->progress;e->bytes=s->received31;e->at=now/1000000;e->ram=l->avail>0?l->avail:0;
 snprintf(e->fn,sizeof e->fn,"%s",fn);
 e->stage=stage;e->error=err;e->line=line;
 snprintf(e->why,sizeof e->why,"%s",why?why:"ok");
 snprintf(e->text,sizeof e->text,"NI031 %s stage=%s code=%s_%d fn=%s errno=%d soc_mC=%d batt_dC=%d limited=%d reason=%d ram_KiB=%d bytes=%u mono_ms=%llu pct=%d rate_KiBs=%u",
 state,short31[stage],e->why,line,fn,err,l->peak,l->temp,l->limited,l->reason,l->avail,s->received31,(unsigned long long)(now/1000000),s->progress,s->rate31);
 int k=open("/dev/kmsg",O_WRONLY|O_NONBLOCK|O_CLOEXEC);
 if(k>=0){dprintf(k,"%s\n",e->text);close(k);}
 e->ready=1;s->latest31=i+1;
 if(why){s->fault31=i+1;s->progress=-1;return -1;}
 return 0;
}
#define EMIT31(s,p) event31(s,p,NULL,0,__func__,__LINE__)
#define FAIL31(s,p,w,e) event31(s,p,w,e,__func__,__LINE__)
static inline int valid31(struct live*l){
 if(l->temp==NA||l->battery==NA||l->peak==NA)return 0;
 for(int i=0;i<4;i++)if(l->zone[i]==NA)return 0;
 return 1;
}
static inline int gate31(struct shared*s,int stage){
 uint64_t begin=mono_ns(),last=0;unsigned cool=0;int waiting=0;
 struct live*l=&s->l;
 for(;;){
  uint64_t stamp=l->sensors,now=mono_ns();
  if(l->reason||l->peak>= NI04_EMERGENCY||l->temp>= NI04_BAT_EMERGENCY||(l->battery!=NA&&l->battery<=15))
    return FAIL31(s,stage,"Emergency",0);
  if(!valid31(l)||!stamp||stamp>now||now-stamp>3*SEC)return FAIL31(s,stage,"Sensors",0);
  if(l->avail<524288)return FAIL31(s,stage,"LowRAM",0);
  int hot=l->limited||l->temp>= NI04_BAT||l->peak>= NI04_GUARD;
  if(!waiting&&!hot)return 0;
  if(!waiting){EMIT31(s,COOL31);waiting=1;}
  if(now-begin>=45*SEC)return FAIL31(s,COOL31,"CoolTimeout",ETIMEDOUT);
  if(hot||l->temp>=NI04_BAT_GRAPHICS||l->peak>NI04_GRAPHICS-1000)cool=0;
  else if(stamp!=last&&++cool>=3){EMIT31(s,stage);return 0;}
  last=stamp;
  usleep(100000);
 }
}
