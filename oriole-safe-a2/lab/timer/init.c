// AArch64 Linux PID 1, no libc, no dynamically loaded code or child process.
// Plain RESTART once. Never use RESTART2 or a reboot target string.
#include <asm/unistd.h>
#include <linux/reboot.h>
#include <linux/mount.h>
#include <linux/fcntl.h>
#include <linux/errno.h>
#if SECONDS != 7 && SECONDS != 27 && SECONDS != 43
#error Fixed probe only
#endif
#define DT "/sys/firmware/devicetree/base"
#define PMU DT "/soc@0/system-controller@17460000"
#define SAFE (MS_NOEXEC|MS_NOSUID|MS_NODEV)
typedef unsigned long U;
struct ts { long sec,ns; };
enum { MONOTONIC=1, ABSOLUTE=1 };
static inline long call(long nr,long a,long b,long c,long d,long e) {
    register long n asm("x8")=nr, x asm("x0")=a, y asm("x1")=b, z asm("x2")=c;
    register long w asm("x3")=d, v asm("x4")=e;
    asm volatile("svc 0":"+r"(x):"r"(n),"r"(y),"r"(z),"r"(w),"r"(v):"memory","cc");
    return x;
}
#define SC(n,a,b,c,d,e) call(__NR_##n,(long)(a),(long)(b),(long)(c),(long)(d),(long)(e))
#define open_ro(p) SC(openat,AT_FDCWD,p,O_RDONLY|O_NOFOLLOW,0,0)
#define closefd(fd) SC(close,fd,0,0,0,0)
static int virt;
static char buf[4096] __attribute__((aligned(8)));
static void note(const char *s) {
    // Timing output only for the synthetic virt fixture. No hardware console I/O.
    if(!virt) return;
    U n=0;
    while(s[n]) ++n;
    SC(write,1,s,n,0,0);
}
static void stamp(const char *label,struct ts t) {
    if(!virt)return;
    char s[22]; s[21]=0; s[20]='\n';
    U value=t.sec*1000000000UL+t.ns;
    for(int i=19;i>=0;--i){s[i]='0'+value%10;value/=10;}
    note(label); note(s);
}
__attribute__((noreturn)) static void stop(const char *why) {
    note("TIMER STOP ");note(why);note("\n");
    const struct ts delay={3600,0};
    for(;;) SC(clock_nanosleep,MONOTONIC,0,&delay,0,0);
}
static int prefix(const char *p,const char *s) {
    while(*s) if(*s++!=*p++)return 0;
    return 1;
}
static long readfile(const char *path) {
    long fd=open_ro(path),n=0;
    if(fd<0)return -1;
    while(n<(long)sizeof(buf)){
        long k=SC(read,fd,buf+n,sizeof(buf)-n,0,0);
        if(k==-EINTR)continue;
        if(k<0){n=-1;break;}
        if(!k)break;
        n+=k;
    }
    closefd(fd);
    return n==(long)sizeof(buf)?-1:n;
}
static int equal(const char *p,const char *s,long size) {
    if(readfile(p)!=size)return 0;
    for(long i=0;i<size;i++)if(buf[i]!=s[i])return 0;
    return 1;
}
#define text_is(path,s) equal(path,s,sizeof(s)-1)
#define dt_is(path,s) equal(DT path,s,sizeof(s))
static int compatible(const char *s) {
    long n=readfile(DT "/compatible");
    if(n<=0||buf[n-1])return 0;
    for(long i=0;i<n;){
        long j=0;
        while(s[j] && s[j]==buf[i+j])j++;
        if(!s[j]&&!buf[i+j])return 1;
        while(buf[i++]){}
    }
    return 0;
}
struct entry { U ino,offset; unsigned short size; unsigned char type; char name[]; };
static void devices(const char *path,int hosts) {
    long fd=open_ro(path);
    if(fd==-ENOENT && hosts)return;
    if(fd<0) stop("storage-scan");
    for(;;){
        long n=SC(getdents64,fd,buf,sizeof(buf),0,0);
        if(!n) break;
        if(n<0)stop("getdents");
        for(long k=0;k<n;){
            struct entry *x=(void*)(buf+k);
            if(n-k<20||x->size<20||x->size>n-k)stop("dirent");
            const char *s=x->name;
            if(hosts?prefix(s,"host"):(prefix(s,"sd")||prefix(s,"ufs")||prefix(s,"mmcblk")))
                stop("unexpected-storage");
            k+=x->size;
        }
    }
    closefd(fd);
}
static void storage(void){
    devices("/sys/class/block",0);
    devices("/sys/class/scsi_host",1);
    long n=readfile("/proc/swaps");
    if(n<=0||buf[n-1]!='\n')stop("swap");
    for(long i=0;i<n-1;i++)if(buf[i]=='\n')stop("swap");
}
__attribute__((noreturn)) void _start(void){
    struct ts start,now;
    if(SC(clock_gettime,MONOTONIC,&start,0,0,0))stop("clock");
    if(SC(getpid,0,0,0,0,0)!=1)stop("pid");
    if(SC(mount,"proc","/proc","proc",SAFE,0))stop("proc");
    if(SC(mount,"sysfs","/sys","sysfs",SAFE|MS_RDONLY,0))stop("sys");
    virt=compatible("linux,dummy-virt");
    stamp("TIMER entry_ns ",start);
    if(!text_is("/proc/sys/kernel/osrelease","7.3.10-gs101-a2-diagnostic\n"))stop("release");
    if(!text_is("/sys/module/module/parameters/sig_enforce","Y\n"))stop("signature");
    long fd=SC(openat,AT_FDCWD,"/proc/sys/kernel/modules_disabled",O_WRONLY|O_NOFOLLOW,0,0);
    if(fd<0||SC(write,fd,"1\n",2,0,0)!=2)stop("module-lock");
    closefd(fd);
    if(!text_is("/proc/sys/kernel/modules_disabled","1\n")||readfile("/proc/modules")!=0)
        stop("modules");
    if(SC(mount,0,"/proc",0,SAFE|MS_REMOUNT|MS_RDONLY,0))stop("proc-ro");
    if(!text_is("/first.vendor",PROOF "\n"))stop("vendor-fragment");
    if(!compatible("google,gs101-oriole"))stop("board");
    if(!dt_is("/soc@0/ufs@14700000/status","disabled")||
       !dt_is("/soc@0/phy@14704000/status","disabled")||
       !dt_is("/regulator-1/status","disabled"))stop("tree");
    if(!dt_is("/chosen/oriole,first-boot","oriole-20304-10000"))stop("overlay");
    // The normal mode must not map to either reboot-mode provider.
    if(open_ro(DT "/reboot-mode/mode-normal")!=-ENOENT||
       open_ro(PMU "/reboot-mode/mode-normal")!=-ENOENT)stop("normal-mode");
    storage();
    note("TIMER guards OK\n");
    struct ts end={start.sec+SECONDS,start.ns};
    long rc;
    do {rc=SC(clock_nanosleep,MONOTONIC,ABSOLUTE,&end,0,0);}
    while(rc==-EINTR);
    if(rc)stop("sleep");
    storage();
    if(SC(clock_gettime,MONOTONIC,&now,0,0,0)||
       now.sec<end.sec||(now.sec==end.sec&&now.ns<end.ns))stop("deadline");
    stamp("TIMER request_ns ",now);
    SC(reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART,0,0);
    stop("reboot-returned");
}
