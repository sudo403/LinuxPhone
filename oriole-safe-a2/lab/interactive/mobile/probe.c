#include "../ni04/limits.h"
#define NURA_PROBE
#define main original_gpu_main
#include "../gpu.c"
#undef main
static struct ipc02 scratch;

#ifndef OFFLINE_GL
#include "round34.h"
static int devfreq39;
extern int render392(int,int (*)(void),int (*)(int64_t));
static int permit39(void) {
 if(!allowed33() || rec.soc<0 || rec.soc>=NI04_COLD) return 0;
 FILE *f=fopen("/run/nura/metrics","r");
 unsigned long long t=0;
 if(!f)return 0;
 int ok=fscanf(f,"%llu",&t)==1;
 fclose(f);
 uint64_t now=us();
 return ok && now>=t && now-t<1500000;
}
static long long transitions39(void) {
 FILE *f=fopen("/sys/class/devfreq/1c500000.gpu/trans_stat","r");
 if(!f)return -1;
 char line[512];
 long long n=-1;
 while(fgets(line,sizeof line,f))if(sscanf(line,"Total transition : %lld",&n)==1)break;
 fclose(f);
 return n;
}
static long long current39(void) {
 FILE *f=fopen("/sys/class/devfreq/1c500000.gpu/cur_freq","r");
 if(!f)return -1;
 long long hz=-1;
 if(fscanf(f,"%lld",&hz)!=1)hz=-1;
 fclose(f);
 return hz;
}
#include "windows392.h"
static int scene39(void){
 int64_t j0,b0,j1,b1;
 long long first=transitions39(),hz=current39();
 counters33(&j0,&b0);
 uint64_t t=us();
 glBindFramebuffer(GL_FRAMEBUFFER,fbo[0]);
 glDisable(GL_BLEND);
 glDisable(GL_SCISSOR_TEST);
 glBindBuffer(GL_ARRAY_BUFFER,0);
 if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE)return 78;
 out392=open("/run/nura/ux/windows392.tmp",O_WRONLY|O_NOFOLLOW|O_CREAT|O_EXCL,0600);
 if(out392<0||!start392(0))return 77;
 int n=render392(0,gateok392,frame392);
 if(!sample392(1))return 77;
 counters33(&j1,&b1);
 FILE *out=fopen("/run/nura/ux/scene39","wx");
 if(!out)return 78;
 fprintf(out,"%lld %lld %lld %lld %lld %lld %d %lld %lld %lld %lld\n",(long long)t,(long long)us(),(long long)j0,(long long)j1,(long long)b0,(long long)b1,n,first,transitions39(),hz,current39());
 if(fclose(out)||n!=60||j0<0||j1<=j0||b0<0||b1<=b0||!gateok392())return 77;
 for(int step=1;step<=3&&!scaled392;step++){
  if(us()-t>4400000||!start392(step)||w392.hz0!=151000000||active392()!=1)return 77;
  if(render392(step,gateok392,frame392)<1||!sample392(1))return 77;
 }
 if(close(out392)||!gateok392()||us()-t>5100000||
    rename("/run/nura/ux/windows392.tmp","/run/nura/ux/windows392"))return 77;
 return 0;
}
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
 if(devfreq39){int err=scene39();if(err)return err;}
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
 devfreq39=argc==2&&!strcmp(argv[1],"devfreq");
 probe_display=argc==2&&!strcmp(argv[1],"display");
 return guard34(child34);
}
#endif
