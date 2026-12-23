/* VM only: stream the preloaded file through a fresh pseudo-terminal to the
 * same receiver ELF used by the phone. No disk, USB or network backend. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
static void send_all(int fd,const char *buf,size_t len) {
    while (len) {
        ssize_t n=write(fd,buf,len);
        if(n<=0) exit(20);
        buf+=n;len-=n;
    }
}
static void expect(int fd,const char *s) {
    char line[512]; int at=0;
    for(;;) {
        if(read(fd,line+at,1)!=1) exit(24);
        if(line[at++]=='\n') {
            line[at]=0; dprintf(2,"PTY: %s",line);
            if(strstr(line,s)) return;
            at=0;
        }
        if(at>=511) exit(25);
    }
}
int main(int argc, char**argv) {
    if(argc!=5) return 1;
    int m=open("/dev/ptmx",O_RDWR|O_NOCTTY|O_CLOEXEC),zero=0,n;
    if(m<0 || ioctl(m,TIOCSPTLCK,&zero) || ioctl(m,TIOCGPTN,&n)) return 3;
    char path[100],buf[65536]; snprintf(path,sizeof path,"/dev/pts/%d",n);
    int s=open(path,O_RDWR|O_NOCTTY|O_CLOEXEC);
    if(s<0) return 4;
    pid_t p=fork();
    if(!p) {
        execl("/bin/oriole-xfer","oriole-xfer",path,"receive",argv[1],argv[2],argv[3],argv[4],(char*)0);
        _exit(5);
    }
    if(p<0) return 6;
    alarm(240);
    expect(m,"READY live1");
    dprintf(m,"SEND live1 %s %s %s\n",argv[1],argv[2],argv[4]);
    expect(m,"GO live1");
    int file=open("/vm-stream",O_RDONLY);
    if(file<0) return 7;
    ssize_t got;
    while((got=read(file,buf,sizeof buf))>0) send_all(m,buf,got);
    if(got<0) return 8;
    send_all(m,"END live1\n",10);
    expect(m,"RX COMPLETE");
    int status;
    if(waitpid(p,&status,0)!=p || !WIFEXITED(status)) return 10;
    close(file);
    if(unlink("/vm-stream")) return 11;
    return WEXITSTATUS(status);
}
