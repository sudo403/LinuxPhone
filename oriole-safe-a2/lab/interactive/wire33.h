#pragma once
#include "gpu33.h"
#ifndef FILES33
#define FILES33 "/newroot" ROOT33_GPU
#endif
// One bounded validation set per RAM boot. No client-supplied paths or sizes.
struct tx33 {
 uint64_t start,poll,replay;
 unsigned mark,next,frames,part[4],repeat,terminal;
};
static int packet33(char*out,unsigned id,unsigned part,const void*data,size_t size){
 unsigned crc=crc33(data,size)^(id<<16)^part;
 int n=snprintf(out,64,"\nG33 %u %u %08x ",id,part,crc);
 const unsigned char*p=data;
 const char hex[]="0123456789abcdef";
 for(size_t i=0;i<size;i++){out[n++]=hex[p[i]>>4];out[n++]=hex[p[i]&15];}
 out[n++]='\n';return n;
}
static int read33(char kind,unsigned index,void*buf,size_t bytes,unsigned offset){
 int dir=open(FILES33,O_RDONLY|O_CLOEXEC|O_DIRECTORY|O_NOFOLLOW);
 if(dir<0)return 0;
 char path[24];snprintf(path,sizeof path,kind=='f'?"f%u":"s%02u",index);
 int fd=openat(dir,path,O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);close(dir);
 if(fd<0)return 0;
 struct stat st;
 int ok=!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_nlink==1&&
    st.st_size==(off_t)(kind=='f'?FRAME33:sizeof(struct record33))&&
    pread(fd,buf,bytes,offset)==(ssize_t)bytes;
 close(fd);return ok;
}
static int send33(struct tx33*t,char*out,size_t cap,uint64_t now){
 if(cap<2*BLOCK33+80||now<t->poll||t->repeat>=2)return 0;
 if(t->start&&now-t->start>=9000000000ULL)return 0;
 if(t->mark<64){
  unsigned char buf[168];
  int fd=open(FILES33 "/trace",O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
  if(fd>=0){
   struct stat st;
   int got=!fstat(fd,&st)&&S_ISREG(st.st_mode)&&st.st_nlink==1&&st.st_size<=64*168&&
     pread(fd,buf,sizeof buf,168*t->mark)==sizeof buf;
   close(fd);
   if(got){
    if(!t->start)t->start=now;
    return packet33(out,28,t->mark++,buf,sizeof buf);
   }
  }
 }
 struct record33 r;
 if(t->next<STEPS33&&read33('s',t->next,&r,sizeof r,0)&&r.test==t->next){
  if(!t->start)t->start=now;
  if(r.code || r.test==23)t->terminal=1;
  if(r.slot>=0&&r.slot<4&&(r.slot==0?r.code==57||r.code==64:r.test==10+r.slot))
   t->frames|=1u<<r.slot;
  return packet33(out,t->next++,0,&r,sizeof r);
 }
 // Failure image preempts remaining successful control frames.
 for(unsigned i=0;i<4;i++){
  if(!(t->frames&(1u<<i))||t->part[i]>=FRAME33/BLOCK33)continue;
  unsigned char data[BLOCK33];
  if(read33('f',i,data,sizeof data,t->part[i]*BLOCK33))
    return packet33(out,STEPS33+i,t->part[i]++,data,sizeof data);
 }
 t->poll=now+20000000ULL;
 // Replay after a completed sequence or quiet period. No waiting for host ACK.
 if(t->next&&(t->terminal||now-t->start>6500000000ULL)){
  if(!t->replay)t->replay=now+250000000ULL;
  if(now>=t->replay){
   t->repeat++;t->mark=t->next=t->frames=0;t->replay=0;
   for(int i=0;i<4;i++)t->part[i]=0;
  }
 }
 return 0;
}
