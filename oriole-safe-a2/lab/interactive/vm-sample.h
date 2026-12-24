// VM only. Retain the initial namespace for out-of-band measurements.
#include <dirent.h>
#include <signal.h>
#include <stdlib.h>
static void sample_guest(void) {
 if(fork()!=0)return;
#ifdef VM_FALLBACK_TEST
 const int first=90, limit=2;
#else
 const int first=300, limit=0;
#endif
 int elapsed=0,killed=0,last=-1;
 while(1) {
  FILE*f=fopen("/proc/meminfo","r");
  char line[256];
  printf("NI03 sample %d ready=%d fallback=%d ",elapsed,!access(RUN03 "/ready",F_OK),!access(RUN03 "/fallback",F_OK));
  while(f&&fgets(line,sizeof line,f)){
    if(!strncmp(line,"MemTotal:",9)||!strncmp(line,"MemAvailable:",13)||!strncmp(line,"Shmem:",6)||!strncmp(line,"SwapTotal:",10)){
      line[strcspn(line,"\n")]=0;printf("%s ",line);
    }
  }
  if(f)fclose(f);
  const char *paths[]={"status","frame","tasks","lat"};for(int i=0;i<4;i++){snprintf(line,sizeof line,RUN03 "/ux/%s",paths[i]);f=fopen(line,"r");if(f){if(fgets(line,sizeof line,f))printf(" %s=%s",paths[i],line);fclose(f);}}
  DIR*d=opendir("/proc");
  struct dirent*e;
  while(d&&(e=readdir(d))){
    int pid=atoi(e->d_name);if(pid<=1)continue;
    snprintf(line,sizeof line,"/proc/%d/comm",pid);
    f=fopen(line,"r");if(!f)continue;
    if(fgets(line,sizeof line,f)){
      line[strcspn(line,"\n")]=0;
      if(!strcmp(line,"phoc")||!strcmp(line,"phosh")||!strcmp(line,"squeekboard"))printf("%s=%d ",line,pid);
      if(!strcmp(line,"phoc")&&elapsed>=first&&killed<limit&&pid!=last&&!access(RUN03 "/ready",F_OK)){
        printf("VM-only stop Phoc pid %d rc=%d ",pid,kill(pid,SIGKILL));last=pid;killed++;
      }
    }
    fclose(f);
  }
  if(d)closedir(d);
  puts("");fflush(stdout);sleep(30);elapsed+=30;
 }
}
