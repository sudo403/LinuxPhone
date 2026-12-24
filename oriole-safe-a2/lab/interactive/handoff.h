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
#define CHECK03(x) do {if ((x)<0) { int err=errno; int k=open("/dev/kmsg",O_WRONLY|O_CLOEXEC); if(k>=0){dprintf(k,"NI03 failure %s line %d errno %d\n",__func__,__LINE__,err);close(k);} errno=err;return -1; }} while(0)
static int put03(const char *path,const char *text) {
 int f=open(path,O_WRONLY|O_CLOEXEC|O_NOFOLLOW|O_CREAT|O_EXCL,0600);
 CHECK03(f);
 int ok=write(f,text,strlen(text))==(ssize_t)strlen(text);
 CHECK03(close(f));
 return ok?0:-1;
}
static inline int handoff03(const char *mode,const char *pin,const char *key) {
 CHECK03(mount(NULL,"/backing",NULL,MS_REMOUNT|MS_RDONLY|SAFE03,NULL));
 int file=open(BACK03,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
 CHECK03(file);
 int loop=open("/dev/loop0",O_RDONLY|O_CLOEXEC);
 CHECK03(loop);
 struct loop_config spec={.fd=file,.info.lo_flags=LO_FLAGS_READ_ONLY};
 CHECK03(ioctl(loop,LOOP_CONFIGURE,&spec));
 int ro=0;
 CHECK03(ioctl(loop,BLKROGET, &ro));
 if(ro!=1)return -1;
 close(file);close(loop);
 CHECK03(mkdir("/lower",0700));
 CHECK03(mount("/dev/loop0","/lower","squashfs",MS_RDONLY|MS_NODEV,NULL));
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
 struct statvfs st; CHECK03(statvfs(ROOT03 "/sys",&st)); if(st.f_flag&ST_RDONLY)return -1;
 return 0;
}
static inline int enter03(void) {
 CHECK03(unshare(CLONE_NEWNS));
 CHECK03(mount(NULL,"/",NULL,MS_REC|MS_PRIVATE,NULL));
 CHECK03(chdir(ROOT03));
 CHECK03(mount(".","/",NULL,MS_MOVE,NULL));
 CHECK03(chroot("."));
 CHECK03(chdir("/"));
 char *argv[]={"/usr/lib/systemd/systemd",NULL};
 char *env[]={"PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin","LANG=C.UTF-8","SYSTEMD_LOG_TARGET=kmsg",NULL};
 CHECK03(execve(argv[0],argv,env));
 return -1;
}
