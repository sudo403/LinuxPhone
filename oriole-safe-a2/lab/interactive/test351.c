#define _GNU_SOURCE
#include "diag.h"
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <stdio.h>
#include "startup341.h"
static int fault,writing,reads,sleeps;static char pending[32];
static int o351(const char *p,int flags){
 if(strstr(p,"scaling_max_freq")&&(flags&O_WRONLY)&&fault==1){errno=EROFS;return -1;}
 int fd=open(p,flags);if(fd>=0)writing=(flags&O_WRONLY)!=0;return fd;
}
static ssize_t w351(int fd,const void *p,size_t n){
 if(fault==2){errno=EACCES;return -1;}
 if(fault==3)return n-1;
 if(fault>=6){memcpy(pending,p,n);pending[n]=0;return n;}
 assert(!ftruncate(fd,0));return write(fd,p,n);
}
static int c351(int fd){int r=close(fd);if(writing&&fault==4){errno=EIO;return -1;}return r;}
static ssize_t r351(int fd,void *p,size_t n){
 if(fault==5){errno=EIO;return -1;}
 if(fault>=6){
  const char *text=fault==6?"2802000":fault==7?"851000":fault==8?"500000":++reads<4?"2802000":pending;
  return snprintf(p,n,"%s\n",text);
 }
 return read(fd,p,n);
}
static int sleep351(unsigned us){assert(us==5000);sleeps++;return 0;}
#define OPEN351 o351
#define WRITE351 w351
#define CLOSE351 c351
#define READ351 r351
#define SLEEP351 sleep351
#define POLICY35 "./fake"
#include "thermal35.h"
static void attr(int id,const char *key,const char *value){char p[192];snprintf(p,sizeof p,"fake/policy%d/%s",id,key);FILE*f=fopen(p,"w");assert(f);fprintf(f,"%s\n",value);assert(!fclose(f));}
static void setup(int j){
 int id=(int[]){0,4,6}[j];char p[80];snprintf(p,sizeof p,"fake/policy%d",id);mkdir(p,0700);
 attr(id,"related_cpus",(const char*[]){"0 1 2 3","4 5","6 7"}[j]);
 attr(id,"scaling_governor","ondemand");attr(id,"scaling_available_governors","ondemand schedutil");
 attr(id,"scaling_available_frequencies","500000 851000 1106000 1277000 1745000 2802000");
 attr(id,"scaling_min_freq","500000");attr(id,"scaling_max_freq","2802000");
}
int main(void){
 (void)observe341;mkdir("fake",0700);
 for(int j=0;j<3;j++)setup(j);
 assert((264208&127)==16&&((264208>>7)&127)==16&&((264208>>14)&127)==16);
 for(int f=1;f<=9;f++){
  fault=f;reads=sleeps=0;
  int ok=set35(0,"scaling_max_freq","1106000");
  if(f<=6)assert(!ok);else assert(ok);
  if(f==1)assert(last351.open_errno==EROFS);
  if(f==2)assert(last351.write_errno==EACCES);
  if(f==3)assert(last351.write_bytes==6&&last351.result==3);
  if(f==4)assert(last351.close_errno==EIO);
  if(f==5)assert(last351.readback_errno==EIO);
  if(f==6)assert(last351.result==6&&sleeps==20);
  if(f==7||f==8)assert(last351.result==7);
  if(f==9)assert(reads==4&&sleeps==3&&last351.actual==1106000);
 }
 fault=0;
 struct cluster35 c[3]={{0}};
 for(int j=0;j<3;j++){setup(j);assert(!init35(&c[j],j));}
 assert(!apply35(&c[0],1));
 fault=1;assert(apply35(&c[1],1)==16);fault=0;
 // Partial transaction leaves the successful cap lower, not restored upward.
 assert(c[0].current==c[0].cap[1]);assert(val35(0,"scaling_max_freq")==c[0].cap[1]);
 attr(0,"scaling_max_freq","500000");assert(!apply35(&c[0],0));assert(c[0].current==500000);
 setup(0);attr(0,"scaling_available_governors","ondemand");c[0]=(struct cluster35){0};assert(!init35(&c[0],0));assert(apply35(&c[0],1)==32);
 attr(4,"related_cpus","0 4");c[1]=(struct cluster35){0};assert(init35(&c[1],1)==1);
 assert(!set35(0,"missing","1")&&last351.open_errno==ENOENT);
 setup(0);c[0]=(struct cluster35){0};assert(!init35(&c[0],0));
 assert(!unlink("fake/policy0/scaling_max_freq"));
 assert(apply35(&c[0],0)==8&&c[0].frequency_diag.readback_errno==ENOENT);
 c[0]=(struct cluster35){0};assert(init35(&c[0],0)==2&&read_errno351==ENOENT);
 setup(0);assert(!unlink("fake/policy0/scaling_min_freq"));
 c[0]=(struct cluster35){0};assert(init35(&c[0],0)==2&&read_errno351==ENOENT);
 setup(0);c[0]=(struct cluster35){0};assert(!init35(&c[0],0));c[0].changed=1;
 assert(!unlink("fake/policy0/scaling_governor"));
 assert(apply35(&c[0],0)==32&&c[0].governor_diag.readback_errno==ENOENT);
 struct heat35 h={0};
 assert(transition35(&h,35000,34000,250,33000,0,0,1000000)==0);
 assert(transition35(&h,46000,34000,250,33000,0,0,2000000)>=1);
 assert(transition35(&h,55000,34000,250,33000,0,0,3000000)==2);
 assert(transition35(&h,71000,34000,250,33000,0,0,4000000)==3);
 assert(transition35(&h,35000,34000,250,33000,1,0,5000000)==3);
 puts("PASS NI351: errno/open/write/short/close/read, 100ms timeout, async readback, lower rounding/external ceiling, partial transaction, missing governor/topology/attribute, thermal levels");
}
