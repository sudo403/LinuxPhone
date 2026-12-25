// Included only in the one-shot probe, never in Phoc or the UI renderer.
#include "../gpu33.h"
#include <fcntl.h>
#include <errno.h>
#ifdef OFFLINE_GL
#define BASE33 "."
static const char *inject;
static int fault33(const char *s){return inject&&!strcmp(inject,s);}
#else
#define BASE33 ROOT33_GPU
#endif
static struct record33 rec;
static uint64_t started33;
static int saved33,unsafe33;
static void counters33(int64_t*jobs_out,int64_t*busy_out){
 *jobs_out=*busy_out=-1;
#ifndef OFFLINE_GL
 char path[96];long long j,b;
 snprintf(path,sizeof path,"/sys/class/drm/renderD%u/device/nura_jobs",box->node);
 FILE*f=fopen(path,"r");
 if(f){if(fscanf(f,"%lld %lld",&j,&b)==2){*jobs_out=j;*busy_out=b;}fclose(f);}
#endif
}
static int allowed33(void){
#ifdef OFFLINE_GL
 return !fault33("unsafe");
#else
 unsigned long long t;int a,b,c,d,e,hz,limited;
 FILE*f=fopen("/run/nura/metrics","r");
 if(!f)return 0;
 int n=fscanf(f,"%llu%d%d%d%d%d%d%d",&t,&a,&b,&c,&d,&e,&hz,&limited);fclose(f);
 if(n!=8)return 0;
 rec.soc=c;rec.batt=b;rec.mhz=hz;rec.limited=limited;
 return a==1&&!limited&&us()>=t&&us()-t<3000000;
#endif
}
static int store33(const char*path,const void*data,size_t len){
 int fd=open(path,O_WRONLY|O_CLOEXEC|O_NOFOLLOW|O_CREAT|O_EXCL,0600);
 if(fd<0)return 0;
 ssize_t n=write(fd,data,len);int ok=!close(fd);
 return ok&&n==(ssize_t)len;
}
static int finish33(int code){
 rec.admit=allowed33();
 if(!rec.admit){unsafe33=1;if(!code)code=77;}
 rec.code=code;rec.checker0=checker[0];rec.checker_crc=crc33(checker,sizeof checker);
 rec.egl=first_egl;rec.gl=first_gl;
 counters33(&rec.jobs1,&rec.busy1);
 rec.elapsed_us=us()-started33;
 char path[128];snprintf(path,sizeof path,BASE33 "/s%02d",(int)rec.test);
 if(!store33(path,&rec,sizeof rec)&&!code)code=28;
 msg("G33 test=%d stage=%d code=%d checker=%d bad=%d",(int)rec.test,(int)rec.stage,code,checker[0],(int)rec.mismatches);
 reason33=code;
 return !code;
}
static int begin33(int test,int stage,int frame){
 rec=(struct record33){.test=test,.stage=stage,.frame=frame,.slot=-1,.x=-1,.y=-1,
  .channel=-1,.mhz=-1,.soc=-1,.batt=-1,.limited=-1,.fbo_index=-1};
 started33=us();
 counters33(&rec.jobs0,&rec.busy0);
 if(!allowed33()){unsafe33=1;finish33(77);return 0;}
 if(stage>1&&stage<8){
  rec.fbo_index=frame%2;rec.fbo=fbo[frame%2];rec.format=GL_RGBA;
 }
 return 1;
}
static uint32_t pack33(const unsigned char*v){
 return (uint32_t)v[0]|(uint32_t)v[1]<<8|(uint32_t)v[2]<<16|(uint32_t)v[3]<<24;
}
static const unsigned solids33[]={0,0,0xff0000,0x00ff00,0x0000ff,0xffffff};
static int image33(int slot){
 char path[128];snprintf(path,sizeof path,BASE33 "/f%d",slot);
 if(!store33(path,rgba,sizeof rgba))return 0;
 rec.slot=slot;rec.crc=crc33(rgba,sizeof rgba);return 1;
}
static int verify33(void){
 int test=rec.test;
#ifdef OFFLINE_GL
 if(fault33("pass")){
  char path[64];snprintf(path,sizeof path,"read-%02d.rgba",test);
  if(!store33(path,rgba,sizeof rgba))return finish33(28);
 }
 if(fault33("pixel")&&test==11)rgba[9*256+10][0]=0;
 if(fault33("background")&&test==12)rgba[0][1]=30;
 if(fault33("alpha")&&test==13)rgba[0][3]=0;
#endif
 for(int y=0;y<256;y++)for(int x=0;x<256;x++){
  int dx=abs(2*x+1-256),dy=2*y+1;
  int inside=test>=6&&test<=22&&dy>=16&&dx*2+dy<496;
  // Preserve the exact NI-03.2 edge mask and RGB tolerance. Also check alpha.
  if(test>=11&&test<=22&&(abs(dx*2+dy-496)<5||abs(dy-16)<3))continue;
  unsigned char ref[4]={9,15,21,255},*v=rgba[y*256+x];
  if(test<=5){unsigned c=solids33[test];ref[0]=c>>16;ref[1]=c>>8;ref[2]=c;}
  else if(test==23){ref[0]=x;ref[1]=y;ref[2]=x^y;}
  else if(inside){
   if(test==7){
    double h=(y-7.5)/240.,r=(x-7.5)/240.-h/2;
    ref[0]=lround(255*(1-r-h));ref[1]=lround(255*r);ref[2]=lround(255*h);
   }else if(test==10){ref[0]=132;ref[1]=7;ref[2]=10;ref[3]=191;}
   else{
    int bright=255;
    if(test==9&&((((x-8)/60)^((y-8)/60))&1))bright=86;
    memset(ref,0,3);ref[test>=11?rec.frame%3:0]=bright;
   }
  }
  int bad=0;
  for(int j=0;j<4;j++){
   int delta=abs(v[j]-ref[j]);
   if(delta>rec.maxdiff)rec.maxdiff=delta;
   if(delta>(test==23?0:2)){
    if(rec.channel<0){
     rec.channel=j;rec.diff=delta;rec.x=x;rec.y=y;
     rec.expected=pack33(ref);rec.actual=pack33(v);
    }
    bad=1;
   }
  }
  if(bad){rec.mismatches++;if(inside)rec.inside++;else rec.background++;}
 }
 if(rec.mismatches){
  if(!saved33){saved33=1;image33(0);}
  return finish33(test==23?64:57);
 }
 if(reason33==58)return finish33(58);
 if(test>=11&&test<=13&&!image33(test-10))return finish33(28);
 return finish33(0);
}
static GLuint simple33(int constant){
 GLuint vs=shader(GL_VERTEX_SHADER,"attribute vec2 pos;attribute vec4 color;varying vec4 c;void main(){gl_Position=vec4(pos/128.-1.,0.,1.);c=color;}");
 if(glcheck33(41)||!vs){reason33=41;return 0;}
 GLuint fs=shader(GL_FRAGMENT_SHADER,constant?
 "precision mediump float;void main(){gl_FragColor=vec4(1.,0.,0.,1.);}":
 "precision mediump float;varying vec4 c;void main(){gl_FragColor=c;}");
 if(glcheck33(42)||!fs){reason33=42;return 0;}
 GLuint p=glCreateProgram();glAttachShader(p,vs);glAttachShader(p,fs);
 glBindAttribLocation(p,0,"pos");glBindAttribLocation(p,1,"color");
 glLinkProgram(p);GLint ok=0;glGetProgramiv(p,GL_LINK_STATUS,&ok);
 glDeleteShader(vs);glDeleteShader(fs);
 if(glcheck33(43)||!ok){reason33=43;return 0;}
 return p;
}
static int sequence33(void){
 GLuint color=0;
 for(int t=1;t<=10;t++){
  int stage=t<=5?2:t==6?3:t==7?4:t<10?5:6;
  if(!begin33(t,stage,t-1))return 0;
  if(t<=5){
   glBindFramebuffer(GL_FRAMEBUFFER,fbo[(t-1)%2]);
   if(glcheck33(51))return finish33(51);
   unsigned c=solids33[t];
   glClearColor((c>>16)/255.f,((c>>8)&255)/255.f,(c&255)/255.f,1);
   glClear(GL_COLOR_BUFFER_BIT);
   if(glcheck33(52))return finish33(52);
  }else{
   if(t==6||t==7){
    GLuint p=simple33(t==6);if(!p)return finish33(reason33?reason33:48);
    if(t==7)color=p;
    glUseProgram(p);glDisable(GL_BLEND);
   }
   if(t==8||t==9){
    unsigned char white[256];memset(white,255,sizeof white);
    glUseProgram(program);glBindTexture(GL_TEXTURE_2D,texture);
    glTexSubImage2D(GL_TEXTURE_2D,0,0,0,16,16,GL_LUMINANCE,GL_UNSIGNED_BYTE,t==8?white:checker);
    if(glcheck33(46))return finish33(46);
   }
   if(t==10){glUseProgram(color);glEnable(GL_BLEND);}
   if(glcheck33(49))return finish33(49);
   int a=t==10?128:255;
   count=0;
   tri(vertex(8,8,0xff0000,a),vertex(248,8,t==7?0x00ff00:0xff0000,a),vertex(128,248,t==7?0x0000ff:0xff0000,a));
   if(t==9){verts[1].u=1;verts[2].u=.5;verts[2].v=1;}
   if(!hw(t-1))return finish33(reason33);
  }
  if(!publish(t-1,1))return finish33(56);
  if(!verify33())return 0;
 }
 glUseProgram(program);glEnable(GL_BLEND);
 return !glcheck33(49);
}
