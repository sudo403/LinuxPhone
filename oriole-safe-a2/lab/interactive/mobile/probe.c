#define main original_gpu_main
#include "../gpu.c"
#undef main
#include <fcntl.h>
static struct ipc02 scratch;
static int allowed(void){
 FILE*f=fopen("/run/nura/metrics","r"); unsigned long long stamp;int pass;
 if(!f)return 0;
 int n=fscanf(f,"%llu%d",&stamp,&pass);fclose(f);
 return n==2&&pass==1&&us()>=stamp&&us()-stamp<3000000;
}
int main(void){
 box=&scratch;
 if(!getuid())return 77;
 for(int n=128;n<=135;n++){
  char path[64];snprintf(path,sizeof path,"/dev/dri/renderD%d",n);
  int f=open(path,O_RDWR|O_CLOEXEC);if(f<0)continue;
  box->node=n;
  if(!probe(f)||dup2(f,4)!=4){close(f);continue;}
  if(f!=4)close(f);
  if(!allowed())return 77;
  if(jobs()<0)return 22;
  long long before=jobs();
  int rc=start();
  if(!rc)rc=diagnostic();
  for(unsigned i=0;i<box->messages;i++)if(strstr(box->log[i],"GL_VENDOR=")||strstr(box->log[i],"completed_")||strstr(box->log[i],"FAIL "))puts(box->log[i]);
  fflush(stdout);
  if(!allowed())return 77;
  if(rc!=2)return software?24:23;
  struct gbm_bo*b=gbm_bo_create(gb,256,256,GBM_FORMAT_XRGB8888,GBM_BO_USE_RENDERING|GBM_BO_USE_LINEAR);
  if(!b)return 25;
  struct gbm_import_fd_data data={.fd=gbm_bo_get_fd(b),.width=256,.height=256,.stride=gbm_bo_get_stride(b),.format=GBM_FORMAT_XRGB8888};
  struct gbm_bo*other=data.fd<0?NULL:gbm_bo_import(gb,GBM_BO_IMPORT_FD,&data,GBM_BO_USE_RENDERING);
  if(!other)return 26;
  gbm_bo_destroy(other);close(data.fd);gbm_bo_destroy(b);
  FILE*proof=fopen("/run/nura/ux/proof","w");if(!proof)return 28;fprintf(proof,"%lld %lld 12\n",before,jobs());fclose(proof);
  puts("G78 readback jobs GBM roundtrip PASS");
  return 0;
 }
 return 21;
}
