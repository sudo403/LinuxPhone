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
static int reply31=-1;
// /upper is outside the desktop chroot. Expose only an empty, read-only
// directory on that tmpfs for statvfs, never the overlay data or work dirs.
static int upper_stats36(void){
 CHECK03(mkdir("/upper/stats",0700));
 CHECK03(mkdir(RUN03 "/upper-stats",0700));
 CHECK03(mount("/upper/stats",RUN03 "/upper-stats",NULL,MS_BIND,NULL));
 CHECK03(mount(NULL,RUN03 "/upper-stats",NULL,MS_REMOUNT|MS_BIND|MS_RDONLY|SAFE03,NULL));
 return 0;
}
static int transfer03(struct shared*s){
 char id[37]={0},buf[256],mode[12]={0},pin[8]={0},key[100]={0},prev[128]={0};
 ctx31=s;
 AvbSHA256Ctx stream;avb_sha256_init(&stream);
 uint64_t first=0,activity=0;
 int file=-1,f=-1;
 int src=open("/proc/sys/kernel/random/boot_id",O_RDONLY|O_CLOEXEC);
 CHECK03(src);
 ssize_t digits=read(src,id,36);
 if(digits!=36)return FAIL31(s,RX31,"BootID",digits<0?errno:EIO);
 close(src);
 size_t pos=0;
 while(!s->l.reason && mono_ns()<s->start_ns+960*SEC){
  reply31=-1;
  if(f>=0)close(f);
  if(activity&&mono_ns()>activity+60*SEC)return FAIL31(s,RX31,"Idle",ETIMEDOUT);
  usleep(100000);
  if(!s->delivery)continue;
  f=open("/dev/ttyGS1",O_RDWR|O_NONBLOCK|O_NOCTTY|O_CLOEXEC|O_NOFOLLOW);
  struct termios t;
  if(f<0||tcgetattr(f,&t))continue;
  cfmakeraw(&t);t.c_cflag|=CLOCAL|CREAD;
  if(tcsetattr(f,TCSANOW,&t)||line03(f,buf,sizeof buf)||strcmp(buf,"HELLO"))continue;
  snprintf(buf,sizeof buf,"NURA3 %s %zu %s %zu\n",ROOT_HASH,(size_t)ROOT_SIZE,id,pos);
  if(io03(f,buf,strlen(buf),1,2000)||line03(f,buf,sizeof buf))continue;
  reply31=f;
  char enc[69],extra;
  if(sscanf(buf,"%11s %7s %68s%c",mode,pin,enc,&extra)!=3)return FAIL31(s,RX31,"Session",0);
  if(!strcmp(mode,"thermA")||!strcmp(mode,"thermB")||!strcmp(mode,"thermC")||
     !strcmp(mode,"thermD")||!strcmp(mode,"thermG"))strcpy(mode,"power");
  else if(!strcmp(mode,"devfreq"))strcpy(mode,"probe");
  else if(!strcmp(mode,"daily")){strcpy(mode,"goff");s->bounded39=5;}
  else if(!strcmp(mode,"netprobe")){strcpy(mode,"gpu");s->bounded39=180;}
  if(
     (strcmp(mode,"power")&&strcmp(mode,"software")&&strcmp(mode,"offline")&&strcmp(mode,"gpu")&&strcmp(mode,"goff")&&strcmp(mode,"probe")&&strcmp(mode,"display")&&strcmp(mode,"safe"))||
     strlen(pin)!=6||strspn(pin,"0123456789")!=6||
     (strcmp(mode,"software")&&strcmp(mode,"gpu")&&strcmp(enc,"-"))||
     (strcmp(enc,"-")&&(strlen(enc)!=68||strspn(enc,"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")!=68))||
     strlen(buf)>=sizeof prev||(*prev&&strcmp(buf,prev)))return FAIL31(s,RX31,"Session",0);
  s->power351=!strcmp(mode,"power");
  s->gpu32=(!strcmp(mode,"power")||!strcmp(mode,"probe")||!strcmp(mode,"display"))?2:(!strcmp(mode,"gpu")||!strcmp(mode,"goff"));
  strcpy(prev,buf);
  if(strcmp(enc,"-"))snprintf(key,sizeof key,"ssh-ed25519 %s\n",enc);
  if(file<0){
   if(gate31(s,RX31))return -1;
   if(s->l.avail<ROOT_SIZE/1024+1048576)return FAIL31(s,RX31,"LowRAM",0);
   first=activity=mono_ns();EMIT31(s,RX31);
   CHECK03(mkdir("/backing",0700));
   CHECK03(mount("tmpfs","/backing","tmpfs",SAFE03,"mode=0700,size=2048m,noswap"));
   file=open(BACK03,O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC,0600);CHECK03(file);
  }
  while(pos<ROOT_SIZE){
   snprintf(buf,sizeof buf,"NEXT %zu\n",pos);
   size_t n=ROOT_SIZE-pos;if(n>sizeof data)n=sizeof data;
   if(io03(f,buf,strlen(buf),1,2000)||io03(f,data,n,0,8000))break;
   if(gate31(s,RX31))return -1;
   if(mono_ns()>=s->start_ns+960*SEC)return FAIL31(s,RX31,"Timeout",ETIMEDOUT);
   ssize_t written=write(file,data,n);
   if(written!=(ssize_t)n)return FAIL31(s,RX31,"Store",written<0?errno:EIO);
   avb_sha256_update(&stream,data,n); // only committed, complete blocks
   int old=s->progress;
   activity=mono_ns();pos+=n;s->received31=pos;s->progress=1+(99ULL*pos/ROOT_SIZE);
   s->rate31=(pos/1024)*SEC/(mono_ns()-first+1);
   if(old/5!=s->progress/5)EMIT31(s,RX31);
  }
  if(pos==ROOT_SIZE)break;
 }
 if(!first&&!s->l.reason)return FAIL31(s,RX31,"NoSession",ETIMEDOUT);
 if(pos!=ROOT_SIZE)return FAIL31(s,RX31,s->l.reason?"Emergency":"Timeout",s->l.reason?0:ETIMEDOUT);
 phase31=SHA31;s->progress=0;EMIT31(s,SHA31);
 unsigned char *wire=avb_sha256_final(&stream);
 for(int i=0;i<32;i++)snprintf(buf+2*i,3,"%02x",wire[i]);
 if(strcmp(buf,ROOT_HASH))return FAIL31(s,SHA31,"WireHash",0);
 off_t end=lseek(file,0,SEEK_END);CHECK03(end);
 if(end!=ROOT_SIZE)return FAIL31(s,SHA31,"Size",0);
 CHECK03(lseek(file,0,SEEK_SET));
 AvbSHA256Ctx ctx;avb_sha256_init(&ctx);
 size_t count=0;
 while(count<ROOT_SIZE){
  if(gate31(s,SHA31))return -1;
  size_t n=ROOT_SIZE-count;
  if(n>262144)n=262144;
  ssize_t r=read(file,data,n);
  if(r<=0)return FAIL31(s,SHA31,"Readback",r<0?errno:EIO);
  avb_sha256_update(&ctx,data,r);count+=r;
  int old=s->progress;s->progress=100ULL*count/ROOT_SIZE;
  if(old/5!=s->progress/5)EMIT31(s,SHA31);
  usleep(4000);
 }
 CHECK03(close(file));
 unsigned char *digest=avb_sha256_final(&ctx);
 for(int i=0;i<32;i++)snprintf(buf+2*i,3,"%02x",digest[i]);
 if(strcmp(buf,ROOT_HASH))return FAIL31(s,SHA31,"DiskHash",0);
 CHECK03(handoff03(mode,pin,key));
 char *sep=strchr(prev,' ');
 if(!sep)return FAIL31(s,INIT31,"Trial",EINVAL);
 *sep=0;
 CHECK03(put03(RUN03 "/trial39",prev));
 CHECK03(chmod(RUN03 "/trial39",0644));
 if(!s->power351 && s->gpu32!=2)CHECK03(upper_stats36());
 if(gate31(s,INIT31))return -1;
 EMIT31(s,INIT31);
 // The ACM00 journal also confirms handoff if the last ACM02 ACK is lost.
 (void)io03(f,"OK\n",3,1,3000);
 close(f);
 return 0;
}
void receive03(struct shared*s){
 if(transfer03(s)){
  if(reply31>=0)(void)io03(reply31,"ERROR\n",6,1,500);
  s->progress=-1;return;
 }
 usleep(700000);
 if(!gate31(s,INIT31))s->handoff=1;
}
