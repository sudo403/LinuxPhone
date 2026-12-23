// Host-only PTY protocol fixture. The gadget creation path is never called.
#include "usb.c"
#include <assert.h>
#include <stdlib.h>
#include <sys/ioctl.h>

int main(int argc,char **argv){
    if(argc!=3)return 2;
    int fd=atoi(argv[1]),ms=atoi(argv[2]),number;
    // Refuse any fd except a pseudoterminal master.
    if(fd<3 || ioctl(fd,TIOCGPTN,&number)<0 || ms<500 || ms>15000)return 2;
    if(fcntl(fd,F_SETFL,O_NONBLOCK)<0 || raw_output(fd)<0)return 3;
    struct link_state u={.id="01234567-1234-4567-89ab-001122334455",
        .tty="PTY",.udc="fixture",.state="configured"};
    struct stream w={0};
    detail(&u,"ATTR fixture=ok\n");
    static struct shared s;
    s.screen=FAILED;s.screen_dead=1;s.screen_error=ENODEV;
    for(int i=1;i<=9;i++)s.usb[i]=READY;
    const char marker[]="6,0,123,-;FIRST-BOOT-MARKER\n";
    memset(s.kmsg,'k',sizeof(s.kmsg));
    memcpy(s.kmsg,marker,sizeof(marker)-1);
    s.kmsg_len=KMSG_SIZE;
    uint64_t start=mono_ns(),now=start;
    int busy=0;
    while(now<start+(uint64_t)ms*MS){
        unsigned beat=(now-start)/(500*MS)+1;
        if(beat>s.heartbeat){
            snprintf(s.hb[beat-1],sizeof(s.hb[0]),"NURA " BUILD_ID " PID=1 beat=%u uptime_ms=%u remaining_ms=%u screen=3 usb=2222222220 dead=100 kmsg=4194304\n",
                     beat,beat*500,45000-beat*500);
            s.heartbeat=beat;
        }
        int r=pump(&w,&s,&u,fd,now);
        if(r<0){printf("link lost errno=%d\n",errno);return 4;}
        if(!r){busy++;usleep(10000);}
        now=mono_ns();
    }
    printf("PTY backpressure/idle polls=%d sent=%llu bytes, status10=%d\n",
           busy,(unsigned long long)w.total,s.usb[10]);
    assert(s.usb[10]==UNKNOWN);
    s.heartbeat=DURATION+2;w.pos=w.len=0;
    assert(pump(&w,&s,&u,fd,now)<0 && errno==EOVERFLOW);
    s.heartbeat=0;s.kmsg_len=KMSG_SIZE+1;
    assert(pump(&w,&s,&u,fd,now)<0 && errno==EOVERFLOW);
    return 0;
}
