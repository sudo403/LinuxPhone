#include "../usb.c"
#include <stdlib.h>
#include <sys/ioctl.h>
int main(int argc, char **argv){
 if(argc!=2)return 2;
 int fd=atoi(argv[1]),id;
 if(fd<3||ioctl(fd,TIOCGPTN,&id)!=0)return 2;
 if(fcntl(fd,F_SETFL,O_NONBLOCK)||raw_output(fd))return 2;
 struct link_state u={.id="01234567-1234-4567-89ab-001122334455",.tty="PTY",.udc="fixture",.state="configured"};
 struct stream w={0};
 static struct shared s;
 s.handoff=2; s.cap351=1; s.gpu32=2; s.life351_at=1; s.life351_source=1; s.life351_pid=12;
 s.heartbeat=1;
 memset(s.kmsg,'k',sizeof(s.kmsg));s.kmsg_len=KMSG_SIZE;
 uint64_t start=mono_ns(),now=start;
 int stopped=0;
 while(now-start<1000*MS){
  if(!stopped&&now-start>=750*MS){
   s.return351_source=1; s.l.reason=CONFIRM; s.heartbeat++; stopped=1;
  }
  int v=pump(&w,&s,&u,fd,now);
  if(v<0)return 3;
  if(!v)usleep(10000);
  now=mono_ns();
 }
 fprintf(stderr,"total=%llu pending=%zu\n",(unsigned long long)w.total,w.len-w.pos);
 return 0;
}
