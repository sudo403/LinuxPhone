// Reuse NI-02 geometry, verified GLES probe and CPU rasterizer off screen.
#define main ni02_helper
#include "gpu.c"
#undef main
#include <fcntl.h>
static void wide_cpu(unsigned char *image,int width,int height) {
  unsigned char (*rgba)[4]=(void*)image;
  for(int i=0;i<count;i++){verts[i].x*=width/256.f; verts[i].y*=height/256.f;}
  for (int i = 0; i < width*height; i++) {
    rgba[i][0] = 9;
    rgba[i][1] = 15;
    rgba[i][2] = 21;
  }
  for (int t = 0; t < count; t += 3) {
    struct vertex a = verts[t], b = verts[t + 1], c = verts[t + 2];
    float det = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y);
    if (fabsf(det) < .0001f)
      continue;
    int x0 = fmaxf(0, fminf(a.x, fminf(b.x, c.x))),
        x1 = fminf(width, ceilf(fmaxf(a.x, fmaxf(b.x, c.x))));
    int y0 = fmaxf(0, fminf(a.y, fminf(b.y, c.y))),
        y1 = fminf(height, ceilf(fmaxf(a.y, fmaxf(b.y, c.y))));
    for (int y = y0; y < y1; y++)
      for (int x = x0; x < x1; x++) {
        float u = ((b.y - c.y) * (x + .5f - c.x) +
                   (c.x - b.x) * (y + .5f - c.y)) /
                  det,
              v = ((c.y - a.y) * (x + .5f - c.x) +
                   (a.x - c.x) * (y + .5f - c.y)) /
                  det,
              w = 1 - u - v;
        if (u < 0 || v < 0 || w < 0)
          continue;
        int tx = (int)(16 * (a.u * u + b.u * v + c.u * w)) & 15,
            ty = (int)(16 * (a.v * u + b.v * v + c.v * w)) & 15;
        unsigned char *p = rgba[y * width + x];
        float l = checker[ty * 16 + tx];
#define MIX(i, ch)                                                             \
  p[i] = fminf(255,                                                            \
               p[i] * (1 - a.a) + a.a * l * (u * a.ch + v * b.ch + w * c.ch))
        MIX(0, r);
        MIX(1, g);
        MIX(2, b);
#undef MIX
      }
  }
}
static void wide_draw(int n,long long *wait) {
  glBindFramebuffer(GL_FRAMEBUFFER, fbo[n % 2]);
  glClearColor(9 / 255.f, 15 / 255.f, 21 / 255.f, 1);
  glClear(GL_COLOR_BUFFER_BIT);
  glVertexAttribPointer(0, 2, GL_FLOAT, 0, sizeof *verts, &verts[0].x);
  glVertexAttribPointer(1, 4, GL_FLOAT, 0, sizeof *verts, &verts[0].r);
  glVertexAttribPointer(2, 2, GL_FLOAT, 0, sizeof *verts, &verts[0].u);
  glDrawArrays(GL_TRIANGLES, 0, count);
  uint64_t t=us();glFinish(); *wait+=us()-t;
}
#ifndef OFFLINE_GL
static int sensors(void){
 FILE *f=fopen("/run/nura/metrics","r");
 if(!f)return 0;
 unsigned long long t;int allowed,temp,peak,busy,mw;
 int rc=fscanf(f,"%llu %d %d %d %d %d",&t,&allowed,&temp,&peak,&busy,&mw);
 fclose(f);
 if(rc!=6||allowed!=1||us()<t||us()-t>3000000)return 0;
 printf("battery_dC=%d peak_mC=%d busy=%d battery_mW=%d\n",temp,peak,busy,mw);
 return 1;
}
#endif
int main(int argc,char **argv){
 if(argc!=3)return 64;
 int hw_on=!strcmp(argv[1],"gles");
 if(!hw_on && strcmp(argv[1],"cpu"))return 64;
 int width=atoi(argv[2]),height=width==256?256:width==540?1200:2400;
 if(width!=256&&width!=540&&width!=1080)return 64;
 static struct ipc02 state;
 box=&state;
 for(int i=0;i<256;i++)checker[i]=((i/4^i/64)&1)?86:255;
#ifndef OFFLINE_GL
 if(getuid()==0||!sensors())return 77;
 if(hw_on) {
  int found=0;
  for(int i=128;i<136;i++){
   char path[64];snprintf(path,sizeof path,"/dev/dri/renderD%d",i);
   int f=open(path,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
   if(f<0)continue;
   box->node=i;
   if(probe(f)&&dup2(f,4)==4)found=1;
   if(f!=4||!found)close(f);
   if(found)break;
  }
  if(!found||jobs()<0)return 77;
 }
#endif
 uint8_t *out=malloc(width*height*4);
 if(!out)return 70;
 if(hw_on){
  if(start()||diagnostic()!=(software?4:2))return 3;
  for(int i=0;i<2;i++){
   glBindTexture(GL_TEXTURE_2D,surface[i]);
   glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,width,height,0,GL_RGBA,GL_UNSIGNED_BYTE,NULL);
   glBindFramebuffer(GL_FRAMEBUFFER,fbo[i]);
   if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE)return 3;
  }
  glBindTexture(GL_TEXTURE_2D,texture);
  glViewport(0,0,width,height);
 }
#ifndef OFFLINE_GL
 long long initial=hw_on?jobs():0;
#endif
 int frames[240];long long copy=0,sync=0,total=0;
 uint64_t wall=us(),cpu=cpu_us();
 for(int i=0;i<240;i++){
#ifndef OFFLINE_GL
  if(i%8==0&&!sensors())return 77;
#endif
  uint64_t begin=us();
  scene(i);
  if(hw_on)wide_draw(i,&sync);
  else wide_cpu(out,width,height);
  uint64_t mark=us();
  if(hw_on){
   glReadPixels(0,0,width,height,GL_RGBA,GL_UNSIGNED_BYTE,out);
   if(glGetError())return 3;
  }
  uint64_t end=us();
  if(hw_on)copy+=end-mark;
  frames[i]=end-begin;total+=frames[i];
  if(i%24==0)printf("scene=%d sample=%u\n",i/24,out[(height/2*width+width/2)*4]);
  if(frames[i]<33333)usleep(33333-frames[i]);
 }
 uint64_t delta=us()-wall;
 qsort(frames,240,sizeof(int),compare);
#ifndef OFFLINE_GL
 if(hw_on){long long completed=jobs()-initial;if(completed<240)return 3;printf("jobs_delta=%lld\n",completed);}
#endif
 printf("backend=%s %dx%d fps=%.2f avg_us=%lld p95=%d p99=%d cpu_pct=%.1f readback_us=%lld glFinish_us=%lld\n",
 hw_on?(software?"GLES-software":"GLES-Panfrost"):"CPU",width,height,240e6/delta,total/240,frames[227],frames[237],100.*(cpu_us()-cpu)/delta,copy/240,sync/240);
 free(out);return 0;
}
