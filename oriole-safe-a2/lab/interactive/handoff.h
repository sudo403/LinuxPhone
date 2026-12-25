// Caller already validated the board, module lock, backing size and SHA-256.
#pragma once
#define _GNU_SOURCE 1
#include <errno.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <linux/fs.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>
#define ROOT03 "/newroot"
#define RUN03 ROOT03 "/run/nura"
#define BACK03 "/backing/nura.sqfs"
#define SAFE03 (MS_NODEV|MS_NOSUID|MS_NOEXEC)
#include "live31.h"
static struct shared *ctx31;
static int phase31=RX31;
#define CHECK03(x) do {if ((x)<0) {int saved=errno;return FAIL31(ctx31,phase31,#x[0]=='m'?"Mount":"Syscall",saved);}} while(0)
#define STAGE31(p) do {phase31=p;if(gate31(ctx31,p))return -1;EMIT31(ctx31,p);}while(0)
static int put03(const char *path,const char *text) {
 int f=open(path,O_WRONLY|O_CLOEXEC|O_NOFOLLOW|O_CREAT|O_EXCL,0600);
 CHECK03(f);
 ssize_t n=write(f,text,strlen(text));
 if(n!=(ssize_t)strlen(text)){int er=n<0?errno:EIO;close(f);return FAIL31(ctx31,phase31,"ConfigWrite",er);}
 CHECK03(close(f));
 return 0;
}
static inline int handoff03(const char *mode,const char *pin,const char *key) {
 STAGE31(LOOP31);
 CHECK03(mount(NULL,"/backing",NULL,MS_REMOUNT|MS_RDONLY|SAFE03,NULL));
 int file=open(BACK03,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
 CHECK03(file);
 int loop=open("/dev/loop0",O_RDONLY|O_CLOEXEC);
 CHECK03(loop);
 struct loop_config spec={.fd=file,.info.lo_flags=LO_FLAGS_READ_ONLY};
 CHECK03(ioctl(loop,LOOP_CONFIGURE,&spec));
 int ro=0;
 CHECK03(ioctl(loop,BLKROGET, &ro));
 if(ro!=1)return FAIL31(ctx31,phase31,"LoopWritable",0);
 close(file);close(loop);
 STAGE31(SQ31);
 CHECK03(mkdir("/lower",0700));
 CHECK03(mount("/dev/loop0","/lower","squashfs",MS_RDONLY|MS_NODEV,NULL));
 STAGE31(OV31);
 CHECK03(mkdir("/upper",0700));
 CHECK03(mount("tmpfs","/upper","tmpfs",MS_NODEV,"size=1536m,mode=0700,noswap"));
 CHECK03(mkdir("/upper/data",0755));
 CHECK03(mkdir("/upper/work",0700));
 CHECK03(mkdir(ROOT03,0755));
 CHECK03(mount("overlay",ROOT03,"overlay",MS_NODEV,"lowerdir=/lower,upperdir=/upper/data,workdir=/upper/work"));
 CHECK03(access(ROOT03 "/usr/lib/systemd/systemd",X_OK));
 CHECK03(mount("tmpfs",ROOT03 "/run","tmpfs",MS_NOSUID|MS_NODEV,"size=256m,mode=0755,noswap"));
 CHECK03(mkdir(RUN03,0755));
 CHECK03(put03(RUN03 "/mode",mode));
 CHECK03(put03(RUN03 "/pin",pin));
 if (*key) CHECK03(put03(RUN03 "/authorized_keys",key));
 CHECK03(mount("/dev",ROOT03 "/dev",NULL,MS_BIND,NULL));
 // Separate VFS views for udev coldplug and systemd. The observer retains RO mounts.
 CHECK03(mount("proc",ROOT03 "/proc","proc",SAFE03,NULL));
 CHECK03(mount("sysfs",ROOT03 "/sys","sysfs",SAFE03,NULL));
 if(access("/sys/kernel/config/usb_gadget/oriole/UDC",F_OK)==0){
  CHECK03(mount("/sys/kernel/config",ROOT03 "/sys/kernel/config",NULL,MS_BIND,NULL));
  CHECK03(mount(NULL,ROOT03 "/sys/kernel/config",NULL,MS_BIND|MS_REMOUNT|SAFE03|MS_RDONLY,NULL));
 }
 struct statvfs st; CHECK03(statvfs(ROOT03 "/sys",&st)); if(st.f_flag&ST_RDONLY)return FAIL31(ctx31,phase31,"SysReadonly",0);
 return 0;
}
static inline int enter03(void) {
 phase31=INIT31;
 CHECK03(unshare(CLONE_NEWNS));
 CHECK03(mount(NULL,"/",NULL,MS_REC|MS_PRIVATE,NULL));
 CHECK03(chdir(ROOT03));
 CHECK03(mount(".","/",NULL,MS_MOVE,NULL));
 CHECK03(chroot("."));
 CHECK03(chdir("/"));
 char *argv[]={"/usr/lib/systemd/systemd",NULL,NULL};
 // PID 1 enters a private RAM namespace. Never restrict the independent supervisor.
 char mode[16]={0};
 int fd=open("/run/nura/mode",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
 CHECK03(fd);
 ssize_t n=read(fd,mode,sizeof mode-1);
 CHECK03(close(fd));
 if(n<=0)return FAIL31(ctx31,INIT31,"Mode",EIO);
 if(!strcmp(mode,"power")||!strcmp(mode,"probe")||!strcmp(mode,"display")){
  cpu_set_t little;
  CPU_ZERO(&little);
  for(int j=0;j<4;j++)CPU_SET(j,&little);
  CHECK03(sched_setaffinity(0,sizeof little,&little));
  CHECK03(mkdir("/run/systemd",0755));
  CHECK03(mkdir("/run/systemd/system",0755));
  CHECK03(mkdir("/run/systemd/system/systemd-udevd.service.d",0755));
  CHECK03(put03("/run/systemd/system/systemd-udevd.service.d/nura.conf",
    "[Unit]\nAfter=systemd-journald.service\n[Service]\nCPUAffinity=0-3\nExecStart=\nExecStart=/usr/lib/systemd/systemd-udevd --children-max=2\n"));
  // Only the gated display variant needs a primary node for TEST_ONLY.
  if(!strcmp(mode,"display")){
   CHECK03(mkdir("/run/systemd/system/nura-diagnostic.service.d",0755));
   CHECK03(put03("/run/systemd/system/nura-diagnostic.service.d/display.conf",
     "[Service]\nSupplementaryGroups=video\n"));
  }
  argv[1]="--unit=nura-probe.target";
 }else{
  // Only PID 1 and system services inherit this mask. The interactive units
  // set an explicit full mask within a temporary user.slice cpuset.
  cpu_set_t base;
  CPU_ZERO(&base);
  for(int j=0;j<4;j++)CPU_SET(j,&base);
  CHECK03(sched_setaffinity(0,sizeof base,&base));
  CHECK03(mkdir("/run/systemd",0755));
  CHECK03(mkdir("/run/systemd/system",0755));
  if(strcmp(mode,"software")&&strcmp(mode,"gpu")){
   CHECK03(symlink("/dev/null","/run/systemd/system/NetworkManager.service"));
   CHECK03(symlink("/dev/null","/run/systemd/system/dbus-org.freedesktop.NetworkManager.service"));
  }
  argv[1]="--unit=nura-desktop.target";
 }
 char *env[]={"PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin","LANG=C.UTF-8","SYSTEMD_LOG_TARGET=kmsg",NULL};
 execve(argv[0],argv,env);
 return FAIL31(ctx31,INIT31,"Exec",errno);
}
