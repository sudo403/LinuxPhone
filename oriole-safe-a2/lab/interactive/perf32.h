#pragma once
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <stdlib.h>
#define UX32 "/newroot/run/nura/ux/"
// Never forward arbitrary desktop messages or strings to the diagnostic port.
static inline int sample32(const char*path,long long*out,int count){
 int fd=open(path,O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return 0;
 char buf[640];struct stat st;
 ssize_t n=(!fstat(fd,&st)&&S_ISREG(st.st_mode))?read(fd,buf,sizeof buf-1):-1;
 close(fd);if(n<=0||buf[n-1]!='\n')return 0;
 buf[n]=0;char*p=buf;
 for(int i=0;i<count;i++){
  char*next;errno=0;long long v=strtoll(p,&next,10);
  if(next==p||errno)return 0;
  out[i]=v;p=next;
 }
 return *p=='\n'&&!p[1];
}
#include "ni039/metadata.h"
static inline int data32(char*buf,size_t cap,struct shared*s){
 if(s->handoff!=2||cap<3200)return 0;
 long long fields[32],rc=-1;
 sample32(UX32 "status",&rc,1);
 int n=snprintf(buf,cap,"N32 state %d %lld %lld %d %d %d %d %d\n",s->gpu32,rc,s->l.p.jobs,s->l.gfreq,s->l.p.busy,s->l.peak,s->l.avail,s->l.limited);
 n+=snprintf(buf+n,cap-n,"N32 counters %lld %lld %lld\n",s->l.p.jobs,s->l.p.busy_ns,s->l.p.delta_ns);
 n+=snprintf(buf+n,cap-n,"N32 limits %u %d %d %llu\n",s->mask341,s->l.limited,s->l.reason,(unsigned long long)(s->l.sensors/1000));
 long long stage=0,a[5]={0};
 if(s->gpu32!=2){
  sample32(UX32 "phase",&stage,1);
  if(stage<1||stage>7)stage=access("/newroot/run/nura/hardware-ready",F_OK)==0?2:1;
  if(access("/newroot/run/nura/ready",F_OK)==0)stage=8;
  sample32(UX32 "stability",a,5);
  n+=snprintf(buf+n,cap-n,"N32 boot %lld %lld %lld %lld %lld %lld %d %d %d %d\n",
     stage,a[0],a[1],a[2],a[3],a[4],s->stop342,s->phoc342,s->phosh342,s->l.g.fault);
 }
 const char*paths[]={UX32 "frame",UX32 "lat",UX32 "tasks",UX32 "proof",UX32 "layer",UX32 "sched",UX32 "worst",UX32 "pending",UX32 "kms",UX32 "motion"};
 const char*names[]={"frame","lat","tasks","proof","layer","sched","worst","pending","kms","motion"};
 int sizes[]={20,8,12,3,6,10,6,16,7,7};
 for(int i=0;i<10;i++)if(sample32(paths[i],fields,sizes[i])){
  n+=snprintf(buf+n,cap-n,"N32 %s",names[i]);
  for(int j=0;j<sizes[i];j++)n+=snprintf(buf+n,cap-n," %lld",fields[j]);
  n+=snprintf(buf+n,cap-n,"\n");
 }
 if(s->heat35[0]&&n>0&&(size_t)n+1440<cap){
  for(int i=0;i<3;i++){
   n+=snprintf(buf+n,cap-n,"N32 %s",i==2?"budget":i?"leaders":"thermal");
   for(int j=0;j<20;j++)n+=snprintf(buf+n,cap-n," %lld",(long long)(i==2?s->budget35[j]:i?s->top35[j]:s->heat35[j]));
   buf[n++]='\n';
  }
 }
 if(n>0&&(size_t)n+180<cap){
  unsigned seq=s->guard_seq391;
  if(seq && !(seq&1)){
   unsigned long long g[6];
   for(int i=0;i<6;i++)g[i]=s->guard391[i];
   if(seq==s->guard_seq391)
    n+=snprintf(buf+n,cap-n,"G391 %llu %llu %llu %llu %llu %llu\n",g[0],g[1],g[2],g[3],g[4],g[5]);
  }
 }
 if(n>0&&(size_t)n+4200<cap){
  if(sample32(UX32 "return39",fields,1))n+=snprintf(buf+n,cap-n,"N39 intent %lld\n",fields[0]);
  n+=append39(buf+n,cap-n);
  if(sample32(UX32 "scene39",fields,11)){
   n+=snprintf(buf+n,cap-n,"N39 scene");
   for(int j=0;j<11;j++)n+=snprintf(buf+n,cap-n," %lld",fields[j]);
   buf[n++]='\n';
  }
 }
 return n;
}
