// Compiled only for qemu-system-aarch64. No phone images reference this file.
#include "handoff.h"
#include <sys/random.h>
#include <stdlib.h>
static int guest(void) {
 CHECK03(mount("devtmpfs","/dev","devtmpfs",MS_NOSUID|MS_NOEXEC,NULL));
 CHECK03(mount("proc","/proc","proc",SAFE03,NULL));
 CHECK03(mount("sysfs","/sys","sysfs",SAFE03,NULL));
 CHECK03(mount(NULL,"/sys",NULL,SAFE03|MS_REMOUNT|MS_BIND|MS_RDONLY,NULL));
 int m=open("/proc/sys/kernel/modules_disabled",O_WRONLY);CHECK03(m);CHECK03(write(m,"1",1));close(m);
 CHECK03(mkdir("/backing",0700));
 CHECK03(mount("tmpfs","/backing","tmpfs",SAFE03,"mode=0700,size=2048m,noswap"));
 int f=open("/dev/vda",O_RDONLY);
 CHECK03(f);
 int d=open(BACK03,O_WRONLY|O_CREAT|O_EXCL,0600);
 CHECK03(d);
 static char b[262144];
 ssize_t n;
 while((n=read(f,b,sizeof b))>0)if(write(d,b,n)!=n)return -1;
 CHECK03(n);
 close(f);close(d);
 unsigned v;
 if(getrandom(&v,sizeof v,0)!=sizeof v)return -1;
 char p[8];
 snprintf(p,sizeof p,"%06u",v%1000000);
 static struct shared fixture;
 ctx31=&fixture; fixture.l.sensors=mono_ns(); fixture.l.temp=220; fixture.l.battery=90; fixture.l.peak=36000; fixture.l.avail=3000000;
 CHECK03(handoff03("offline",p,""));
 puts("VM03 mounted RAM SquashFS + overlay");
 fflush(stdout);
 return enter03();
}
int main(void){guest();perror("vm03");for(;;)pause();}
