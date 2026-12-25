/* VM-only fixture. Compiles against a PRIVATE generated handoff.h copy. */
#include "handoff.h"
#include <stdlib.h>
static void copy_file(const char *from,const char *to) {
 int a=open(from,O_RDONLY),b=open(to,O_WRONLY|O_CREAT|O_EXCL,0600);
 if(a<0||b<0){perror("fixture copy");exit(1);}char buf[262144];ssize_t n;
 while((n=read(a,buf,sizeof buf))>0){ssize_t at=0;while(at<n){ssize_t k=write(b,buf+at,n-at);if(k<=0){perror("write");exit(1);}at+=k;}}
 if(n<0){perror("read");exit(1);}close(a);close(b);
}
static void mock_virtual_admission(void) {
 if(fork()!=0)return;
 for(;;){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);long long us=(long long)t.tv_sec*1000000+t.tv_nsec/1000;
  FILE*f=fopen(RUN03 "/metrics.new","w");if(f){fprintf(f,"%lld 1 220 36000 0 0 0 0\n",us);fclose(f);rename(RUN03 "/metrics.new",RUN03 "/metrics");}
  f=fopen(RUN03 "/admission.new","w");if(f){fprintf(f,"%lld 0 36000 36000 34000 0 3000000 220 90\n",us);fclose(f);rename(RUN03 "/admission.new",RUN03 "/admission");}sleep(1);
 }
}
static int guest(void) {
 CHECK03(mount("devtmpfs","/dev","devtmpfs",MS_NOSUID|MS_NOEXEC,NULL));
 CHECK03(mount("proc","/proc","proc",SAFE03,NULL));
 CHECK03(mount("sysfs","/sys","sysfs",SAFE03,NULL));
 CHECK03(mount(NULL,"/sys",NULL,SAFE03|MS_REMOUNT|MS_BIND|MS_RDONLY,NULL));
 int m=open("/proc/sys/kernel/modules_disabled",O_WRONLY);CHECK03(m);CHECK03(write(m,"1",1));close(m);
 CHECK03(mkdir("/backing",0700));
 CHECK03(mount("tmpfs","/backing","tmpfs",SAFE03,"mode=0700,size=2048m,noswap"));
 for(int i=0;i<100&&access("/dev/vdb1",F_OK);i++)usleep(100000);
 copy_file("/dev/vda",BACK03);
 static struct shared fixture;ctx31=&fixture;
 fixture.l.sensors=mono_ns();fixture.l.temp=220;fixture.l.battery=90;fixture.l.peak=36000;fixture.l.avail=3000000;
 for(int i=0;i<4;i++)fixture.l.zone[i]=36000;
 /* Synthetic PIN exists only in generated VM work files, never in this source. */
 CHECK03(handoff03("safe",VM_ONLY_PIN,""));
 copy_file("/fixture.sh",ROOT03 "/run/nura-persistent-fixture.sh");
 copy_file("/tree.apk",ROOT03 "/run/nura-fixture-tree.apk");
 if(unlink(ROOT03 "/etc/systemd/system/nura-persistent-fixture.service")<0 && errno!=ENOENT)return -1;
 CHECK03(put03(ROOT03 "/etc/systemd/system/nura-persistent-fixture.service",
  "[Unit]\nDescription=VM-only persistent fixture\nAfter=nura-watch.service\nRequires=nura-desktop.service\n[Service]\nType=oneshot\nExecStart=/bin/bash /run/nura-persistent-fixture.sh\nStandardOutput=journal+console\nStandardError=journal+console\nTimeoutStartSec=300\n"));
 if(mkdir(ROOT03 "/etc/systemd/system/nura-desktop.target.wants",0755)<0 && errno!=EEXIST)return -1;
 if(access(ROOT03 "/etc/systemd/system/nura-desktop.target.wants/nura-persistent-fixture.service",F_OK))CHECK03(symlink("../nura-persistent-fixture.service",ROOT03 "/etc/systemd/system/nura-desktop.target.wants/nura-persistent-fixture.service"));
 mock_virtual_admission();puts("FULLPERSIST current NI036 SquashFS + FILE-ext4 upper + systemd");fflush(stdout);
 /* Unit files live only in this FILE-backed fixture upper, never main root. */
 return enter03();
}
int main(void){guest();perror("full-persistent-init");for(;;)pause();}
