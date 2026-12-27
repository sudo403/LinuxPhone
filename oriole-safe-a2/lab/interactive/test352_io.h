// Deterministic sysfs/QoS model. Only production CPUFreq code is under test.
#pragma once
#define _GNU_SOURCE 1
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
// Historical writer tests only. Production uses the generated read-only mode.
#include "ni04/limits.h"
#undef NI04_NATIVE_OWNER
#define NI04_NATIVE_OWNER 0
#include "diag.h"
#include "startup341.h"
static uint64_t clock352=51760000;
static struct policy352 {int actual,min,original,request,external;uint64_t due,delay;int gov,max_writes;} model352[3];
static struct fd352 {int policy;char attr[64];} fd352[64];
static int opened352,read_error352,write_error352;
static int ids352[]={0,4,6};
static const int budgets352[3][4]={{1803000,1328000,1098000,738000},{1999000,1491000,1197000,799000},{1745000,1277000,851000,500000}};
static void reset352(void){
 clock352=51760000;opened352=read_error352=write_error352=0;
 for(int j=0;j<3;j++)model352[j]=(struct policy352){.actual=(int[]){1803000,2253000,2802000}[j],.original=(int[]){1803000,2253000,2802000}[j],.min=(int[]){300000,400000,500000}[j],.gov=1};
}
static void settle352(int j){struct policy352*p=&model352[j];if(p->due&&clock352>=p->due){p->actual=p->request;p->due=0;}if(p->external&&p->actual>p->external)p->actual=p->external;}
static int io_open352(const char*path,int flags,...){
 (void)flags;int id;char attr[64];const char*p=strstr(path,"/policy");
 if(!p||sscanf(p,"/policy%d/%63s",&id,attr)!=2){errno=ENOENT;return -1;}
 int j=0;while(j<3&&ids352[j]!=id)j++;if(j==3){errno=ENOENT;return -1;}
 int fd=3+(opened352++%61);fd352[fd].policy=j;snprintf(fd352[fd].attr,64,"%s",attr);return fd;
}
static ssize_t io_read352(int fd,void*out,size_t n){
 if(read_error352){errno=EIO;return -1;}assert(fd>=3&&fd<64);int j=fd352[fd].policy;
 settle352(j);struct policy352*p=&model352[j];const char*a=fd352[fd].attr;char b[2048];
 if(!strcmp(a,"related_cpus"))snprintf(b,sizeof b,"%s\n",(const char*[]){"0 1 2 3","4 5","6 7"}[j]);
 else if(!strcmp(a,"scaling_max_freq"))snprintf(b,sizeof b,"%d\n",p->actual);
 else if(!strcmp(a,"scaling_min_freq"))snprintf(b,sizeof b,"%d\n",p->min);
 else if(!strcmp(a,"scaling_governor"))snprintf(b,sizeof b,"%s\n",p->gov==2?"schedutil":"ondemand");
 else if(!strcmp(a,"scaling_available_governors"))snprintf(b,sizeof b,"ondemand schedutil\n");
 else if(!strcmp(a,"scaling_available_frequencies"))snprintf(b,sizeof b,"%d %d %d %d %d %d\n",p->min,budgets352[j][3],budgets352[j][2],budgets352[j][1],budgets352[j][0],p->original);
 else if(!strcmp(a,"cpuinfo_min_freq"))snprintf(b,sizeof b,"%d\n",p->min);
 else if(!strcmp(a,"cpuinfo_max_freq"))snprintf(b,sizeof b,"%d\n",p->original);
 else if(!strcmp(a,"scaling_cur_freq"))snprintf(b,sizeof b,"%d\n",p->min);
 else{errno=ENOENT;return -1;}
 size_t len=strlen(b);if(len>n)len=n;memcpy(out,b,len);return len;
}
static ssize_t io_write352(int fd,const void*text,size_t n){
 if(write_error352){errno=EACCES;return -1;}int j=fd352[fd].policy;struct policy352*p=&model352[j];char b[64];assert(n<sizeof b);memcpy(b,text,n);b[n]=0;
 if(!strcmp(fd352[fd].attr,"scaling_max_freq")){p->max_writes++;p->request=atoi(b);if(p->delay)p->due=clock352+p->delay;else{p->actual=p->request;p->due=0;}}
 else if(!strcmp(fd352[fd].attr,"scaling_governor"))p->gov=!strcmp(b,"schedutil")?2:1;
 else{errno=EACCES;return -1;}return n;
}
static int io_close352(int fd){(void)fd;return 0;}
static int io_sleep352(unsigned us){clock352+=us;return 0;}
#define mono_ns() (clock352*1000ULL)
#define open io_open352
#define read io_read352
#define write io_write352
#define close io_close352
#define usleep io_sleep352
