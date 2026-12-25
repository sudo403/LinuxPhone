// VM only. Retain the initial namespace for out-of-band measurements.
#include <dirent.h>
#include <signal.h>
#include <stdlib.h>
#include "startup341.h"
static void sample_guest(struct shared*s) {
 if(fork()==0){
  observe341(s);
  for(unsigned i=0;i<s->ready341;i++){
   printf("VM STARTUP");
   for(int j=0;j<64;j++)printf(" %lld",(long long)s->samples341[i][j]);
   puts("");
  }
  fflush(stdout);_exit(0);
 }
 // VM fixture only. The physical supervisor supplies fresh metrics on Pixel.
 if(fork()==0){
  for(;;){
   struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
   FILE*f=fopen(RUN03 "/mock","w");
   if(f){
    fprintf(f,"%lld 1 220 36000 0 0 0 0\n",(long long)t.tv_sec*1000000+t.tv_nsec/1000);
    fclose(f);rename(RUN03 "/mock",RUN03 "/metrics");
   }
   f=fopen(RUN03 "/adm-mock","w");
   if(f){
    fprintf(f,"%lld 0 36000 36000 34000 0 3000000 220 90\n",(long long)t.tv_sec*1000000+t.tv_nsec/1000);
    fclose(f);rename(RUN03 "/adm-mock",RUN03 "/admission");
   }
   sleep(1);
  }
 }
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
  const char *paths[]={"status","frame","tasks","lat","kms","motion"};for(int i=0;i<6;i++){snprintf(line,sizeof line,RUN03 "/ux/%s",paths[i]);f=fopen(line,"r");if(f){if(fgets(line,sizeof line,f))printf(" %s=%s",paths[i],line);fclose(f);}}
  DIR*d=opendir("/proc");
  struct dirent*e;
  while(d&&(e=readdir(d))){
    int pid=atoi(e->d_name);if(pid<=1)continue;
    snprintf(line,sizeof line,"/proc/%d/comm",pid);
    f=fopen(line,"r");if(!f)continue;
    if(fgets(line,sizeof line,f)){
      line[strcspn(line,"\n")]=0;
      if(!strcmp(line,"systemd")||!strcmp(line,"phoc")||!strcmp(line,"phosh")||!strcmp(line,"squeekboard")||!strcmp(line,"kgx")||!strcmp(line,"firefox")||!strcmp(line,"nura-session")){
       char fn[64],row[512];
       snprintf(fn,sizeof fn,"/proc/%d/status",pid);
       FILE*st=fopen(fn,"r");
       while(st&&fgets(row,sizeof row,st))if(!strncmp(row,"Cpus_allowed_list:",18))printf(" VM-CPU %s %s",line,row+18);
       if(st)fclose(st);
      }
      if(!strcmp(line,"phoc")||!strcmp(line,"phosh")||!strcmp(line,"squeekboard"))printf("%s=%d ",line,pid);
      if(!strcmp(line,"phoc")&&elapsed>=first&&killed<limit&&pid!=last&&!access(RUN03 "/ready",F_OK)){
        printf("VM-only stop Phoc pid %d rc=%d ",pid,kill(pid,SIGKILL));last=pid;killed++;
      }
    }
    fclose(f);
  }
  if(d)closedir(d);
  puts("");fflush(stdout);sleep(10);elapsed+=10;
 }
}
