#pragma once
#include <sys/ioctl.h>
// One fixed receipt, no commands. Only accepted after the host has had the
// complete closing frame, never before a local return decision.
static inline int ack392(struct stream*w,struct shared*s,int fd,uint64_t now){
 if(!w->offered||s->finish.phase!=RETURNING392||s->l.reason!=CONFIRM)return 0;
 if(now/1000>=s->finish.committed+1000000){
  abort392(&s->finish,ACM392);return 0;
 }
 if(!s->finish.receipt){
  char expected[64];
  int len=snprintf(expected,sizeof expected,"ACK392 %llu\n",(unsigned long long)s->finish.batch);
  ssize_t n=read(fd,w->reply+w->used,(size_t)len-w->used);
  if(n>0){
   w->used+=n;
   if(memcmp(w->reply,expected,w->used)){abort392(&s->finish,ACM392);return 0;}
   if(w->used==(size_t)len){
    s->finish.receipt=now/1000;
    return snprintf(w->data,sizeof w->data,"R392 %llu %llu\n",
       (unsigned long long)s->finish.batch,(unsigned long long)s->finish.receipt);
   }
  }
 }else{
  int pending=-1;
  if(!ioctl(fd,TIOCOUTQ,&pending)&&!pending)s->finish.tx=now/1000;
 }
 return 0;
}
static inline int windows392(struct stream*w){
 if(w->windows>=96)return 0;
 int fd=open(UX32 "windows392",O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
 if(fd<0)return 0;
 struct stat st;long long v[23];
 int ok=!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_nlink==1&&st.st_size>0&&
   st.st_size<=(off_t)(96*sizeof v)&&st.st_size%sizeof v==0&&
   pread(fd,v,sizeof v,w->windows*sizeof v)==sizeof v&&v[0]==w->windows;
 close(fd);if(!ok)return 0;
 int n=snprintf(w->data,sizeof w->data,"W392");
 for(int j=0;j<23;j++)n+=snprintf(w->data+n,sizeof w->data-n," %lld",v[j]);
 w->data[n++]='\n';w->windows++;return n;
}
