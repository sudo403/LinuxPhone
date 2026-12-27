#include "ni04/limits.h"
#pragma once
// Independent of the user session. Mask bits are additive. Invalid/stale
// sensors and emergencies never become a valid window.
static unsigned deny342(struct shared*s,uint64_t now){
 struct live*l=&s->l;
 unsigned denied=0;
 if(!valid31(l)||l->temp< -400||l->battery>100||l->peak<0)denied|=1;
 if(!l->sensors||l->sensors>now||now-l->sensors>1500000000ULL)denied|=2;
 if(l->peak>=NI04_COLD)denied|=4;
 if(l->limited)denied|=8;
 if(l->temp>=NI04_BAT_GRAPHICS||l->battery<=20)denied|=16;
 if(l->avail<524288)denied|=32;
 if(l->reason)denied|=64;
 // Transport and kmsg faults are reported separately.
 if(l->g.fault)denied|=256;
 return denied;
}
static void admission342(struct shared*s,uint64_t now){
 struct live*l=&s->l;
 unsigned mask=deny342(s,now);
 static uint64_t last;
 static unsigned previous;
 if(last==l->sensors&&previous==mask)return;
 int fd=open(RUN03 "/.admission",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC,0644);
 if(fd<0)return;
 char b[256];
 int n=snprintf(b,sizeof b,"%llu %u %d %d %d %d %d %d %d\n",
    (unsigned long long)(l->sensors/1000),mask,l->peak,l->zone[0],l->zone[3],
    l->limited,l->avail,l->temp,l->battery);
 int ok=n>0&&n<(int)sizeof b&&write(fd,b,n)==n;
 if(!close(fd)&&ok&&!rename(RUN03 "/.admission",RUN03 "/admission")){
  previous=mask;last=l->sensors;
 }
}
