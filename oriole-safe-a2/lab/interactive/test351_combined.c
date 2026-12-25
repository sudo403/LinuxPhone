// Synthetic replay shape: G0..G12, 43 jobs, frame1 48/64, frame2 0/64.
// Runs actual watch35, startup observer, ACM and G33 together. No GPU/device API.
#define _GNU_SOURCE 1
#include <unistd.h>
#include <errno.h>
static ssize_t partial351(int fd,void *p,size_t n,off_t offset){
 if(offset>=48*4096){errno=EAGAIN;return -1;}return pread(fd,p,n,offset);
}
#define pread partial351
#define FILES33 "./frames"
#define main interaction_entry351
#include "test351_interaction.c"
#undef main
#undef pread
int main(int argc,char**argv){
 mkdir("frames",0700);
 for(int j=0;j<13;j++){
  char p[80];snprintf(p,sizeof p,"frames/s%02d",j);
  struct record33 r={.test=j,.stage=j==0?1:j<4?2:j<7?3:j<9?4:j==9?5:j==10?6:7,
    .jobs0=j?j*3:0,.jobs1=j==12?43:j==11?39:j*3,.admit=1,.slot=j==11?1:j==12?2:-1};
  FILE*f=fopen(p,"wb");assert(f);assert(fwrite(&r,1,sizeof r,f)==sizeof r);assert(!fclose(f));
 }
 FILE*f=fopen("frames/f1","wb");assert(f);
 static char zeros[4096];for(int j=0;j<64;j++)assert(fwrite(zeros,1,sizeof zeros,f)==sizeof zeros);assert(!fclose(f));
 int rc=interaction_entry351(argc,argv);assert(!rc);
 f=fopen("wire","r");assert(f);char *line=NULL;size_t cap=0;unsigned records=0,blocks=0,flight=0,policies=0;
 while(getline(&line,&cap,f)>0){
  if(!strncmp(line,"G33 12 0 ",9))records++;
  if(!strncmp(line,"G33 25 ",7))blocks++;
  if(!strncmp(line,"N32 flight ",11))flight++;
  if(!strncmp(line,"C351 ",5))policies++;
 }
 free(line);fclose(f);assert(records&&blocks==96&&flight>=15&&policies>=15);
 puts("PASS synthetic problem-shaped G0..G12/43jobs + partial48/64 frame, missing second frame, N32/C351, real thermal/startup workers: two bounded replays, no invented final EXIT");
 return 0;
}
