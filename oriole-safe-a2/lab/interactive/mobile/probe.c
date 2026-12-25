#define NURA_PROBE
#define main original_gpu_main
#include "../gpu.c"
#undef main
static struct ipc02 scratch;

#ifndef OFFLINE_GL
#include "round34.h"
#endif
static int execute33(void){
 box=&scratch;
#ifndef OFFLINE_GL
 if(!getuid())return 77;

 int found=0;
 for(int n=128;n<=255;n++){
  char path[64];snprintf(path,sizeof path,"/dev/dri/renderD%d",n);
  int f=open(path,O_RDWR|O_CLOEXEC);if(f<0)continue;
  box->node=n;
  if(!probe(f)||dup2(f,4)!=4){close(f);continue;}
  if(f!=4)close(f);
  found=1;break;
 }
 if(!found){begin33(0,1,0);finish33(21);return 21;}
#endif
 if(!begin33(0,1,0))return 77;
#ifndef OFFLINE_GL
 long long before=rec.jobs0;
 if(before<0){finish33(22);return 22;}
#endif
 int rc=start();
 if(rc){finish33(rc==4?24:reason33);return reason33;}
 #ifndef OFFLINE_GL
 ns=0;dl_iterate_phdr(inventory,NULL);
#endif
 if(!finish33(0)||!sequence33())return reason33;
#ifdef OFFLINE_GL
 if(fault33("checker")){
  unsigned char zero[256]={0};
  glTexSubImage2D(GL_TEXTURE_2D,0,0,0,16,16,GL_LUMINANCE,GL_UNSIGNED_BYTE,zero);
 }
#endif
 rc=diagnostic();
 if(reason33)return reason33;
 if(rc!=2||software)return software?24:23;
#ifndef OFFLINE_GL
 if(!roundtrip34())return reason33;
 if(probe_display){int dr=display34();if(dr)return dr;}
 if(!mark34(30,0,0))return 28;
 long long after=jobs();
 if(after-before<12)return 58;
 FILE*proof=fopen("/run/nura/ux/proof","wx");if(!proof)return 28;
 fprintf(proof,"%lld %lld 12\n",before,after);
 if(fclose(proof))return 28;
 if(!mark34(30,1,0))return 28;
 puts("G78 readback jobs GBM content PASS");
 return 0;
#else
 return 24;
#endif
}
static int child34(void){
#ifdef OFFLINE_GL
 inject=getenv("NI33_INJECT");
#endif
 int rc=execute33();
#ifndef OFFLINE_GL
 for(unsigned i=0;i<box->messages;i++)if(strstr(box->log[i],"GL_VENDOR=")||strstr(box->log[i],"completed_")||strstr(box->log[i],"FAIL "))puts(box->log[i]);
#endif
 if(unsafe33)rc=77;
 printf("G33 status=%d test=%d stage=%d cause=%d checker=%d bad=%d\n",rc,(int)rec.test,(int)rec.stage,reason33,checker[0],(int)rec.mismatches);
 return rc;
}

#ifdef OFFLINE_GL
int main(void){return child34();}
#else
int main(int argc,char**argv){
 if(!getuid()||mkdir(BASE33,0700))return 28;
 probe_display=argc==2&&!strcmp(argv[1],"display");
 return guard34(child34);
}
#endif
