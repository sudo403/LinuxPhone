#include "handoff.h"
#include "diag.h"
#include "root03.h"
#include "avb_sha.h"
#include <termios.h>
#include <poll.h>
void* avb_memcpy(void*d,const void*s,size_t n){return memcpy(d,s,n);}
void* avb_memset(void*d,int c,size_t n){return memset(d,c,n);}
static unsigned char data[1048576];
static int io03(int f,void *buf,size_t n,int tx,int timeout){
 unsigned char *p=buf;
 while(n){
  struct pollfd fd={f,tx?POLLOUT:POLLIN,0};
  if(poll(&fd,1,timeout)<=0||!(fd.revents&fd.events))return -1;
  ssize_t m=tx?write(f,p,n):read(f,p,n);
  if(m<=0)return -1;
  p+=m;n-=m;
 }
 return 0;
}
static int line03(int f,char *s,size_t n){
 for(size_t i=0;i<n-1;i++){
  if(io03(f,s+i,1,0,4000)||!s[i])return -1;
  if(s[i]=='\n'){s[i]=0;return 0;}
 }
 return -1;
}
static int transfer03(struct shared*s){
 char id[37]={0},buf[256],mode[12]={0},pin[8]={0},key[100]={0},prev[128]={0};
 int file=-1,f=-1;
 int src=open("/proc/sys/kernel/random/boot_id",O_RDONLY|O_CLOEXEC);
 if(src<0||read(src,id,36)!=36)return -1;
 close(src);
 size_t pos=0;
 while(!s->l.reason && mono_ns()<s->start_ns+960*SEC){
  if(f>=0)close(f);
  usleep(100000);
  if(!s->delivery)continue;
  f=open("/dev/ttyGS1",O_RDWR|O_NONBLOCK|O_NOCTTY|O_CLOEXEC|O_NOFOLLOW);
  struct termios t;
  if(f<0||tcgetattr(f,&t))continue;
  cfmakeraw(&t);t.c_cflag|=CLOCAL|CREAD;
  if(tcsetattr(f,TCSANOW,&t)||line03(f,buf,sizeof buf)||strcmp(buf,"HELLO"))continue;
  snprintf(buf,sizeof buf,"NURA3 %s %zu %s %zu\n",ROOT_HASH,(size_t)ROOT_SIZE,id,pos);
  if(io03(f,buf,strlen(buf),1,2000)||line03(f,buf,sizeof buf))continue;
  char enc[69],extra;
  if(sscanf(buf,"%11s %7s %68s%c",mode,pin,enc,&extra)!=3||
     (strcmp(mode,"software")&&strcmp(mode,"offline")&&strcmp(mode,"gpu"))||
     strlen(pin)!=6||strspn(pin,"0123456789")!=6||
     (strcmp(enc,"-")&&(strlen(enc)!=68||strspn(enc,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")!=68))||
     strlen(buf)>=sizeof prev||(*prev&&strcmp(buf,prev)))return -1;
  strcpy(prev,buf);
  if(strcmp(enc,"-"))snprintf(key,sizeof key,"ssh-ed25519 %s\n",enc);
  if(file<0){
   if(s->l.avail<ROOT_SIZE/1024+1048576||s->l.limited)return -1;
   CHECK03(mkdir("/backing",0700));
   CHECK03(mount("tmpfs","/backing","tmpfs",SAFE03,"mode=0700,size=2048m,noswap"));
   file=open(BACK03,O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0600);CHECK03(file);
  }
  while(pos<ROOT_SIZE){
   snprintf(buf,sizeof buf,"NEXT %zu\n",pos);
   size_t n=ROOT_SIZE-pos;if(n>sizeof data)n=sizeof data;
   if(io03(f,buf,strlen(buf),1,2000)||io03(f,data,n,0,8000))break;
   if(s->l.avail<524288||s->l.reason||write(file,data,n)!=(ssize_t)n)return -1;
   pos+=n;s->progress=1+(99ULL*pos/ROOT_SIZE);
  }
  if(pos==ROOT_SIZE)break;
 }
 if(pos!=ROOT_SIZE||lseek(file,0,SEEK_END)!=ROOT_SIZE||lseek(file,0,SEEK_SET))return -1;
 AvbSHA256Ctx ctx;avb_sha256_init(&ctx);
 ssize_t n;
 while((n=read(file,data,sizeof data))>0)avb_sha256_update(&ctx,data,n);
 close(file);
 if(n)return -1;
 unsigned char *digest=avb_sha256_final(&ctx);
 for(int i=0;i<32;i++)snprintf(buf+2*i,3,"%02x",digest[i]);
 if(strcmp(buf,ROOT_HASH)||s->l.limited||s->l.reason)return -1;
 CHECK03(handoff03(mode,pin,key));
 if(io03(f,"OK\n",3,1,3000))return -1;
 close(f);
 return 0;
}
void receive03(struct shared*s){
 if(transfer03(s)){s->progress=-1;return;}
 s->handoff=1;
}
