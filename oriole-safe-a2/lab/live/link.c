/* A single fixed, bounded object. No remote path, shell or command protocol. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>
#include <string.h>
#include <termios.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/stat.h>
#include <signal.h>
#include <sys/prctl.h>
static const char *tty;
static int port=-1;
static int64_t now(void) {
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) exit(23);
    return t.tv_sec*1000LL+t.tv_nsec/1000000;
}
static int connect_tty(void) {
    if(port>=0) return 0;
    port=open(tty,O_RDWR|O_NOCTTY|O_NONBLOCK|O_CLOEXEC);
    if(port<0) return -1;
    struct termios t;
    if(tcgetattr(port,&t)) goto bad;
    cfmakeraw(&t);
    t.c_cflag|=CLOCAL|CREAD;
    t.c_cflag&=~CRTSCTS;
    if(!tcsetattr(port,TCSANOW,&t)) return 0;
bad:
    close(port); port=-1; return -1;
}
static int sendbuf(const char *p,size_t len,int ms) {
    if(connect_tty()) return -1;
    int64_t end=now()+ms;
    while(len) {
        int64_t left=end-now();
        struct pollfd f={port,POLLOUT,0};
        if(left<=0 || poll(&f,1,(int)left)<=0 || !(f.revents&POLLOUT)) goto lost;
        ssize_t n=write(port,p,len);
        if(n<0 && (errno==EAGAIN || errno==EINTR)) continue;
        if(n<=0) goto lost;
        p+=n; len-=(size_t)n;
    }
    return 0;
lost:
    close(port);port=-1;return -1;
}
static void note(const char *msg) {
    char s[512];
    int n=snprintf(s,sizeof s,"\nORIOLE %s\n",msg);
    if(n>0 && n<(int)sizeof s) sendbuf(s,n,500);
}
static int stream(int fd,int kernel) {
    char buf[16384];
    while(1) {
        ssize_t n=read(fd,buf,sizeof buf);
        if(n<0 && errno==EINTR) continue;
        if(kernel && n<0 && errno==EPIPE) {note("KMSG OVERRUN");continue;}
        if(n<=0) return n<0?11:0;
        if(sendbuf(buf,(size_t)n,2000)) return 12;
    }
}
static int receive(const char *sz,const char *sha,const char *out,const char *boot) {
    char buf[65536],msg[300],request[260];
    long bytes=strtol(sz,NULL,10);
    if(bytes<4096 || bytes>1073741824 || strlen(sha)!=64 || strlen(boot)!=36) return 1;
    snprintf(msg,sizeof msg,"READY live1 %s %s %s",sz,sha,boot);
    int len=snprintf(request,sizeof request,"SEND live1 %s %s %s\n",sz,sha,boot);
    if(len<=0 || len>=(int)sizeof request) return 2;
    int got=0;
    int64_t end=now()+180000;
    while(got<len) {
        if(now()>=end) return 3;
        if(!got) note(msg);
        if(port<0) {usleep(300000);continue;}
        struct pollfd p={port,POLLIN,0};
        int r=poll(&p,1,1000);
        if(r==0 && !got) continue;
        if(r<=0 || !(p.revents&POLLIN)) {
            if(got) return 4;
            close(port);port=-1;usleep(200000);continue;
        }
        ssize_t n=read(port,buf,(size_t)(len-got));
        if(n<=0 || memcmp(buf,request+got,(size_t)n)) return 5;
        got+=(int)n;
    }
    int fd=open(out,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0400);
    if(fd<0) return 6;
    note("GO live1");
    long total=0,next=32L<<20;
    end=now()+600000;
    while(total<bytes) {
        struct pollfd p={port,POLLIN,0};
        if(now()>=end || poll(&p,1,20000)<=0 || !(p.revents&POLLIN)) return 7;
        size_t take=(size_t)(bytes-total);
        ssize_t n=read(port,buf,take<sizeof buf?take:sizeof buf);
        if(n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if(n<=0 || write(fd,buf,(size_t)n)!=n) return 8;
        total+=n;
        if(total>=next) {
            snprintf(msg,sizeof msg,"RX %ld",total);note(msg);
            next+=32L<<20;
        }
    }
    if(close(fd)) return 9;
    const char trailer[]="END live1\n";
    for(size_t k=0;k<sizeof trailer-1;k++) {
        struct pollfd p={port,POLLIN,0};
        if(poll(&p,1,5000)<=0 || read(port,buf,1)!=1 || buf[0]!=trailer[k]) return 10;
    }
    note("RX COMPLETE");
    return 0;
}
int main(int argc,char **argv) {
    if(argc<3) return 64;
    tty=argv[1]; signal(SIGPIPE,SIG_IGN);
    if(argc==7 && !strcmp(argv[2],"receive")) return receive(argv[3],argv[4],argv[5],argv[6]);
    if(argc==3 && !strcmp(argv[2],"printk")) {if(prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid()==1) return 15;return stream(open("/dev/kmsg",O_RDONLY|O_CLOEXEC),1);}
    if(argc==3 && !strcmp(argv[2],"pipe")) return stream(STDIN_FILENO,0);
    if(argc==4 && !strcmp(argv[2],"note")) {note(argv[3]);return 0;}
    return 64;
}
