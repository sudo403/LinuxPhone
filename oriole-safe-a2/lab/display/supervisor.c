// One authoritative clock. No display, tty, kmsg or gadget I/O in PID 1.
#include "diag.h"
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <linux/capability.h>
#include <unistd.h>

extern uint64_t verify_timer_guards(void);
extern void finish_timer(uint64_t) __attribute__((noreturn));
extern void note(const char *);
extern void stop(const char *) __attribute__((noreturn));
_Static_assert(ATOMIC_INT_LOCK_FREE == 2,"shared state requires lock-free int");
static void capture(struct shared *s) {
    char b[16384];
    int fd=open("/dev/kmsg",O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0){s->kmsg_error=errno;return;}
    unsigned n=0;
    while (mono_ns()<s->deadline_ns) {
        ssize_t r=read(fd,b,sizeof b);
        if(r>0) {
            if ((size_t)r>KMSG_SIZE-n){s->kmsg_error=ENOSPC;break;}
            memcpy(s->kmsg+n,b,(size_t)r);
            n+=(unsigned)r;
            s->kmsg_len=n; // publish complete records, oldest messages first
        } else if (r<0 && errno==EPIPE) s->kmsg_error=EPIPE;
        else if (r<0 && errno==EINTR) continue;
        else if (r<0 && errno==EAGAIN) usleep(100000);
        else {s->kmsg_error=r<0?errno:EIO;break;}
    }
    close(fd);
}
static pid_t spawn(struct shared *s,void (*work)(struct shared *),_Atomic int *dead){
    pid_t p=fork();
    if(p<0){*dead=1;return -1;}
    if(!p){
        // Workers cannot request a system restart or acquire new privileges.
        struct __user_cap_header_struct h={_LINUX_CAPABILITY_VERSION_3,0};
        struct __user_cap_data_struct caps[2]={{0}};
        if(prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||syscall(__NR_capget,&h,caps))_exit(120);
        unsigned mask=~(1u<<(CAP_SYS_BOOT%32));
        caps[CAP_SYS_BOOT/32].effective &= mask;
        caps[CAP_SYS_BOOT/32].permitted &= mask;
        caps[CAP_SYS_BOOT/32].inheritable &= mask;
        if(syscall(__NR_capset,&h,caps))_exit(121);
        signal(SIGPIPE,SIG_IGN);
        work(s);
        _exit(0);
    }
    return p;
}
static void record(struct shared *s,uint64_t now,uint64_t end){
    unsigned i=s->heartbeat;
    if(i>=DURATION+1)return;
    char usb[11]={0};
    for(int j=1;j<=10;j++)usb[j-1]='0'+(s->usb[j]&3);
    int n=snprintf(s->hb[i],sizeof s->hb[i],
        "NURA " BUILD_ID " PID=1 beat=%u uptime_ms=%llu remaining_ms=%llu screen=%d usb=%s dead=%d%d%d kmsg=%u\n",
        i+1,(unsigned long long)(now/1000000),(unsigned long long)((end-now)/1000000),
        (int)s->screen,usb,(int)s->screen_dead,(int)s->usb_dead,(int)s->logger_dead,(unsigned)s->kmsg_len);
    if(n<=0||(size_t)n>=sizeof s->hb[i])return;
    s->heartbeat=i+1;
    note(s->hb[i]); // only the QEMU fixture has a console trace
}
int main(void){
    const uint64_t start=verify_timer_guards(), end=start+DURATION*1000000000ull;
    struct shared *s=mmap(NULL,sizeof *s,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    pid_t p[3]={-1,-1,-1};
    if(s!=MAP_FAILED){
        s->start_ns=start;
        s->deadline_ns=end;
        s->drm_cards=s->kms_connectors=-1;
        if(mount("devtmpfs","/dev","devtmpfs",MS_NOEXEC|MS_NOSUID,"mode=0755")<0){
            s->screen_error=s->usb_error=s->kmsg_error=errno;
            s->screen_dead=s->usb_dead=s->logger_dead=1;
            s->screen=FAILED;
            note("NURA devtmpfs failed\n");
        } else if(mono_ns()<end) {
            p[0]=spawn(s,capture,&s->logger_dead);
            p[1]=spawn(s,screen_worker,&s->screen_dead);
            p[2]=spawn(s,usb_worker,&s->usb_dead);
        }
    } else note("NURA shared allocation failed\n");
    for(;;){
        uint64_t now=mono_ns();
        if(!now)stop("clock");
        if(now>=end)break;
        if(s!=MAP_FAILED){
            int status;
            pid_t pid;
            while((pid=waitpid(-1,&status,WNOHANG))>0){
                if(pid==p[0])s->logger_dead=1;
                if(pid==p[1]){s->screen_dead=1;s->screen=FAILED;}
                if(pid==p[2])s->usb_dead=1;
            }
            record(s,now,end);
        }
        uint64_t wake=now+1000000000ull;
        if(wake>end)wake=end;
        struct timespec t={(time_t)(wake/1000000000ull),(long)(wake%1000000000ull)};
        int e;
        do e=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,NULL); while(e==EINTR);
        if(e)stop("sleep");
    }
    // No wait for blocked workers during shutdown.
    finish_timer(end);
}
