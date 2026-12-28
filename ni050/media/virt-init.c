// SPDX-License-Identifier: GPL-2.0-only
// Never provide the driver loader with an actual board tree.
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/syscall.h>
#include <unistd.h>

static int load(const char *path) {
    int fd = open(path,O_CLOEXEC|O_RDONLY|O_NOFOLLOW);
    if (fd < 0) return -errno;
    int ret = syscall(__NR_finit_module,fd,"",0) ? -errno : 0;
    close(fd);
    return ret;
}
int main(void) {
    if (getpid()!=1 || mount("proc","/proc","proc",0,NULL) ||
        mount("sysfs","/sys","sysfs",0,NULL)) return 1;
    char dt[72]={0};
    int fd=open("/sys/firmware/devicetree/base/compatible",O_RDONLY);
    if(fd<0) return 1;
    ssize_t length=read(fd,dt,sizeof dt-1);
    if(close(fd)||length<1||strcmp(dt,"linux,dummy-virt")) return 1;
    FILE *order=fopen("/order","r");
    if(!order) return 1;
    char name[128];
    int count=0;
    while(fscanf(order,"%127s",name)==1){
        int rc=load(name);
        printf("MEDIA %s rc=%d\n",name,rc);
        if(rc && rc!=-ENODEV){fclose(order);return 1;}
        count++;
    }
    int failed=ferror(order);
    if(fclose(order)||failed||!count)return 1;
    // Lock the loader after the manifest. Check the kernel enforces the lock.
    fd=open("/proc/sys/kernel/modules_disabled",O_WRONLY);
    if(fd<0)return 1;
    length=write(fd,"1",1);
    if(close(fd)||length!=1||load("/modules/imx355.ko")!=-EPERM)return 1;
    printf("MEDIA locked %d\n",count);
    fflush(stdout);
    reboot(RB_POWER_OFF);
    return 1;
}
