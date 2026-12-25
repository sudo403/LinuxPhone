#define NURA_PROBE
#define main original_gpu_main
#include "../gpu.c"
#undef main
static struct ipc02 scratch;

#ifndef OFFLINE_GL
static int roundtrip33(void){
 if(!begin33(23,8,0))return 0;
 rec.format=GBM_FORMAT_XRGB8888;
 struct gbm_bo*bo=gbm_bo_create(gb,256,256,GBM_FORMAT_XRGB8888,GBM_BO_USE_RENDERING|GBM_BO_USE_LINEAR);
 if(!bo)return finish33(25);
 uint32_t stride=0;void*map=NULL;
 unsigned char*ptr=gbm_bo_map(bo,0,0,256,256,GBM_BO_TRANSFER_WRITE,&stride,&map);
 if(!ptr||stride<1024)return finish33(61);
 for(unsigned y=0;y<256;y++)for(unsigned x=0;x<256;x++){
  unsigned char*p=ptr+y*(size_t)stride+x*4;
  p[0]=x^y;p[1]=y;p[2]=x;p[3]=255;
 }
 gbm_bo_unmap(bo,map);
 if(!allowed33())return finish33(77);
 struct gbm_import_fd_data data={.fd=gbm_bo_get_fd(bo),.width=256,.height=256,.stride=gbm_bo_get_stride(bo),.format=GBM_FORMAT_XRGB8888};
 if(data.fd<0)return finish33(62);
 struct gbm_bo*other=gbm_bo_import(gb,GBM_BO_IMPORT_FD,&data,GBM_BO_USE_RENDERING);
 if(!other)return finish33(26);
 ptr=gbm_bo_map(other,0,0,256,256,GBM_BO_TRANSFER_READ,&stride,&map);
 if(!ptr||stride<1024)return finish33(63);
 for(unsigned y=0;y<256;y++)for(unsigned x=0;x<256;x++){
  const unsigned char*p=ptr+y*(size_t)stride+x*4;
  unsigned char*v=rgba[y*256+x];v[0]=p[2];v[1]=p[1];v[2]=p[0];v[3]=255;
 }
 gbm_bo_unmap(other,map);gbm_bo_destroy(other);close(data.fd);gbm_bo_destroy(bo);
 return verify33();
}
#endif
static int execute33(void){
 box=&scratch;
#ifndef OFFLINE_GL
 if(!getuid())return 77;
 if(mkdir(BASE33,0700))return 28;
 int found=0;
 for(int n=128;n<=135;n++){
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
 if(!roundtrip33())return reason33;
 long long after=jobs();
 if(after-before<12)return 58;
 FILE*proof=fopen("/run/nura/ux/proof","wx");if(!proof)return 28;
 fprintf(proof,"%lld %lld 12\n",before,after);
 if(fclose(proof))return 28;
 puts("G78 readback jobs GBM content PASS");
 return 0;
#else
 return 24;
#endif
}
int main(void){
#ifdef OFFLINE_GL
 inject=getenv("NI33_INJECT");
#endif
 int rc=execute33();
#ifndef OFFLINE_GL
 for(unsigned i=0;i<box->messages;i++)if(strstr(box->log[i],"GL_VENDOR=")||strstr(box->log[i],"completed_")||strstr(box->log[i],"FAIL "))puts(box->log[i]);
#endif
 printf("G33 status=%d test=%d stage=%d cause=%d checker=%d bad=%d\n",rc,(int)rec.test,(int)rec.stage,reason33,checker[0],(int)rec.mismatches);
 return unsafe33?77:rc;
}
