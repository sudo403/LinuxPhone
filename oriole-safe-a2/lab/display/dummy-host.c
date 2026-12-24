// TEST ONLY: guest-side host of a software loopback. Never package this file.
#define usb_worker gadget_test
#include "usb.c"
#undef usb_worker
#include <stdlib.h>
static void receiver(void){
    sleep(6);
    int fd=open("/dev/ttyACM0",O_RDONLY|O_NOCTTY|O_NONBLOCK|O_CLOEXEC);
    if(fd<0 || raw_output(fd)<0){dprintf(1,"LOOPBACK open errno=%d\n",errno);_exit(1);}
    char text[8192];
    unsigned len=0,beats=0,seen=0,last=0;
    unsigned long long prev=0;
    for(int i=0;i<2000;i++){
        ssize_t n=read(fd,text+len,sizeof(text)-1-len);
        if(n<=0){usleep(10000);continue;}
        len+=(unsigned)n;
        text[len]=0;
        char *start=text,*p;
        while((p=strchr(start,'\n'))){
            *p=0;
            unsigned idx;
            unsigned long long up;
            if(sscanf(start,"NURA " BUILD_ID " PID=1 beat=%u uptime_ms=%llu",&idx,&up)==2 && idx>last && up>prev){
                beats++;last=idx;prev=up;
                dprintf(1,"LOOPBACK RX beat=%u uptime_ms=%llu\n",idx,up);
            }
            if(strstr(start,"Linux version " KRELEASE))seen|=1;
            if(strstr(start,"ORIOLE RAM ONLY " BUILD_ID))seen|=2;
            if(strstr(start,"ORIOLE SNAPSHOT " BUILD_ID))seen|=4;
            if(strstr(start,"ORIOLE RENDER seq=") && strstr(start,"driver=1"))seen|=8;
            if(strstr(start,"ORIOLE PREVIEW seq="))seen|=16;
            start=p+1;
        }
        len-=(unsigned)(start-text);
        memmove(text,start,len);
        if(len==sizeof(text)-1)len=0;
        if(beats>=3 && seen==31){
            dprintf(1,"LOOPBACK PASS late reader, Linux version, snapshot, RAM identity, three PID 1 beats, render and preview\n");
            _exit(0);
        }
    }
    dprintf(1,"LOOPBACK timeout seen=%u beats=%u\n",seen,beats);
    _exit(2);
}
void usb_worker(struct shared *s){
    if(!fork())receiver();
    gadget_test(s);
}
