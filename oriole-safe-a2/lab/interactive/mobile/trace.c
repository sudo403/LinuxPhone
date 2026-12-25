// Phoc only. No raw input payloads, titles, key codes, coordinates or screenshots.
#define _GNU_SOURCE
#include <wayland-server-core.h>
#include <xf86drm.h>
#include <xf86drmMode.h>
#include <GLES2/gl2.h>
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>
#include <sys/prctl.h>
#define DIR "/run/nura/ux/"
#define REAL(fn) ((__typeof__(&fn))dlsym(RTLD_NEXT,#fn))
typedef unsigned long long U;
static U now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000ULL+t.tv_nsec/1000;}
static U frames,last,submit,delay,base,ev,li,touch,commit,lat,appat,lag;
static unsigned commits,rejected,draws,gl_commits;
static int drew;
void glDrawArrays(GLenum mode,GLint first,GLsizei count){
 REAL(glDrawArrays)(mode,first,count);draws++;drew=1;
}
static unsigned bins[256],n,miss,prime,primefail,format,modified,configure,ack,render,serial,seq;
static int compare(const void*a,const void*b){unsigned x=*(unsigned*)a,y=*(unsigned*)b;return (x>y)-(x<y);}
static void done(void){
 U t=now();
 if(last&&t-last<500000&&n<256){
  unsigned dt=t-last;bins[n++]=dt;
  if(dt>25000)miss+=(dt+8333)/16667-1;
 }
 if(submit&&t>=submit)delay=t-submit;
 if(commit&&submit>=commit&&touch&&appat>=touch&&appat<=commit){
  lat=t-touch;seq++;
  FILE*f=fopen(DIR "lat","w");
  if(f){fprintf(f,"%u %llu %llu %llu %llu %llu %llu %llu\n",seq,ev,li,touch,appat,commit,submit,t);fclose(f);}
  touch=commit=appat=0;
 }
 frames++;last=t;submit=0;
}
static void (*cb)(int,unsigned,unsigned,unsigned,unsigned,void*);
static void (*cb1)(int,unsigned,unsigned,unsigned,void*);
static void flip(int f,unsigned s,unsigned a,unsigned b,unsigned c,void*d){done();cb(f,s,a,b,c,d);}
static void flip1(int f,unsigned s,unsigned a,unsigned b,void*d){done();cb1(f,s,a,b,d);}
int drmHandleEvent(int f,drmEventContextPtr p){
 drmEventContext c=*p;
 if(c.version>=3&&c.page_flip_handler2){cb=c.page_flip_handler2;c.page_flip_handler2=flip;}
 if(c.page_flip_handler){cb1=c.page_flip_handler;c.page_flip_handler=flip1;}
 return REAL(drmHandleEvent)(f,&c);
}
int drmModeAtomicCommit(int fd,drmModeAtomicReqPtr req,uint32_t flags,void*data){
 U t=now();int rc=REAL(drmModeAtomicCommit)(fd,req,flags,data);
 if(!(flags&DRM_MODE_ATOMIC_TEST_ONLY)){
  if(rc)rejected++;else {commits++;if(drew)gl_commits++;drew=0;}
  if(!rc&&(flags&DRM_MODE_PAGE_FLIP_EVENT))submit=t;
 }
 return rc;
}
int drmPrimeFDToHandle(int fd,int src,uint32_t*h){
 int r=REAL(drmPrimeFDToHandle)(fd,src,h);if(r)primefail++;else prime++;return r;
}
int drmModeAddFB2WithModifiers(int f,uint32_t w,uint32_t h,uint32_t fmt,const uint32_t a[4],const uint32_t b[4],const uint32_t c[4],const uint64_t d[4],uint32_t *id,uint32_t flags){
 int r=REAL(drmModeAddFB2WithModifiers)(f,w,h,fmt,a,b,c,d,id,flags);
 if(!r){format=fmt;modified=d&&d[0]!=0;}return r;
}
const GLubyte *glGetString(GLenum key){
 const GLubyte*v=REAL(glGetString)(key);
 if(key==GL_RENDERER&&v){
  const char*t=(const char*)v;
  render=strcasestr(t,"G78")&&strcasestr(t,"Panfrost")?2:3;
 }
 return v;
}
void* pixman_image_create_bits(int fmt,int w,int h,uint32_t*b,int stride){
 if(!render&&getenv("WLR_RENDERER")&&!strcmp(getenv("WLR_RENDERER"),"pixman"))render=1;
 return REAL(pixman_image_create_bits)(fmt,w,h,b,stride);
}
void* pixman_image_create_bits_no_clear(int fmt,int w,int h,uint32_t*b,int stride){
 if(!render&&getenv("WLR_RENDERER")&&!strcmp(getenv("WLR_RENDERER"),"pixman"))render=1;
 return REAL(pixman_image_create_bits_no_clear)(fmt,w,h,b,stride);
}
extern int libinput_event_get_type(void*);
extern void*libinput_event_get_touch_event(void*);
extern uint64_t libinput_event_touch_get_time_usec(void*);
static U raw,dispatched;
void*libinput_get_event(void*ctx){
 void*e=REAL(libinput_get_event)(ctx);
 if(e&&libinput_event_get_type(e)==500){
  raw=libinput_event_touch_get_time_usec(libinput_event_get_touch_event(e));dispatched=now();
  if(dispatched>raw&&dispatched-raw>lag)lag=dispatched-raw;
 }
 return e;
}
static int pidof(struct wl_resource*r){pid_t p;wl_client_get_credentials(wl_resource_get_client(r),&p,NULL,NULL);return p;}
static struct pending{int pid;unsigned id,surface,serial;U sent,ack;} slots[64];
static unsigned cursor;
static U worst;
static void layer(struct pending*p,U commit_time){
 if(commit_time && commit_time-p->sent>worst){
  worst=commit_time-p->sent;
  FILE*slow=fopen(DIR "worst","w");
  if(slow){fprintf(slow,"%d %u %u %llu %llu %llu\n",p->pid,p->id,p->serial,p->sent,p->ack,commit_time);fclose(slow);}
 }
 FILE*f=fopen(DIR "layer","w");
 if(f){fprintf(f,"%d %u %u %llu %llu %llu\n",p->pid,p->id,p->serial,p->sent,p->ack,commit_time);fclose(f);}
}
static unsigned readpid(void){unsigned pid=0;FILE*f=fopen(DIR "test","r");if(f){if(fscanf(f,"%u",&pid)!=1)pid=0;fclose(f);}return pid;}
static void logger(void*u,enum wl_protocol_logger_type direction,const struct wl_protocol_logger_message*m){
 const char*k=wl_resource_get_class(m->resource),*op=m->message->name;
 if(!strcmp(op,"get_layer_surface")&&m->arguments_count>=2&&!strcmp(k,"zwlr_layer_shell_v1")){
  struct pending*p=&slots[cursor++%64];
  *p=(struct pending){pidof(m->resource),m->arguments[0].n,wl_resource_get_id((void*)m->arguments[1].o),0,0,0};
 }else if(!strcmp(k,"zwlr_layer_surface_v1")&&!strcmp(op,"destroy")){
  for(int i=0;i<64;i++)if(slots[i].id==wl_resource_get_id(m->resource)&&slots[i].pid==pidof(m->resource))slots[i]=(struct pending){0};
 }else if(!strcmp(k,"zwlr_layer_surface_v1")&&(!strcmp(op,"configure")||!strcmp(op,"ack_configure"))){
  int sent=!strcmp(op,"configure");if(sent)configure++;else ack++;
  for(int i=0;i<64;i++){
   struct pending*p=&slots[i];
   if(p->id!=wl_resource_get_id(m->resource)||p->pid!=pidof(m->resource))continue;
   if(sent){p->serial=m->arguments[0].u;p->sent=now();p->ack=0;}
   else if(p->serial==m->arguments[0].u)p->ack=now();
   layer(p,0);
  }
 }else if(!strcmp(k,"wl_touch")&&!strcmp(op,"down")){
  unsigned p=readpid();
  if(p&&p==pidof(m->resource)){
   serial=p;touch=now();li=dispatched;ev=raw;commit=appat=0;
   if(!li||touch-li>500000)ev=li=0;
  }
 }else if(!strcmp(k,"wl_surface")&&!strcmp(op,"commit")){
  unsigned id=wl_resource_get_id(m->resource);
  if(touch&&!commit&&serial==pidof(m->resource)&&now()-touch<5000000){
   FILE*f=fopen(DIR "tap","r");U t=0;
   if(f){if(fscanf(f,"%llu",&t)==1&&t>=touch){appat=t;commit=now();}fclose(f);}
  }
  for(int i=0;i<64;i++){
   struct pending*p=&slots[i];
   if(p->ack&&p->surface==id&&p->pid==pidof(m->resource)){
    layer(p,now());
    p->sent=p->ack=0;
   }
  }
 }
}
static struct wl_event_source*timer;
static int flush(void*arg){
 U t=now(),total=0;
 qsort(bins,n,sizeof *bins,compare);
 for(int i=0;i<n;i++)total+=bins[i];
 unsigned fps=total?(10000ULL*n*1000)/total:0;
 FILE*f=fopen(DIR "frame.new","w");
 if(f){
  fprintf(f,"%llu %u %llu %u %u %u %u %u %u %llu %llu %u %u %u %u %u %u %u %llu %llu\n",
    t,render,frames,n,fps,n?bins[(n-1)/2]:0,n?bins[(n*95-1)/100]:0,n?bins[(n*99-1)/100]:0,miss,delay,lag,configure,ack,prime,primefail,format,modified,seq,lat,t-base);
  fclose(f);rename(DIR "frame.new",DIR "frame");
 }
 f=fopen(DIR "kms.new","w");
 if(f){
  fprintf(f,"%llu %u %u %llu %u %u %u\n",t,commits,rejected,frames,render,draws,gl_commits);
  fclose(f);rename(DIR "kms.new",DIR "kms");
 }
 // Up to three outstanding layer transactions, no client labels or input.
 f=fopen(DIR "pending","w");
 if(f){
  int left=3;
  for(int i=0;i<64&&left;i++)if(slots[i].sent&&t>slots[i].sent+250000){
   struct pending*p=&slots[i];
   fprintf(f,"%d %u %u %llu %llu ",p->pid,p->id,p->serial,p->sent,p->ack);left--;
  }
  while(left-->0)fprintf(f,"0 0 0 0 0 ");
  fprintf(f,"%llu\n",t);fclose(f);
 }
 n=miss=lag=delay=0;base=t;
 wl_event_source_timer_update(timer,1000);return 0;
}
struct wl_display*wl_display_create(void){
 struct wl_display*d=REAL(wl_display_create)();
 if(d&&!timer){
  prctl(PR_SET_NAME,"phoc",0,0,0);
  wl_display_add_protocol_logger(d,logger,NULL);
  timer=wl_event_loop_add_timer(wl_display_get_event_loop(d),flush,NULL);
  if(timer){base=now();wl_event_source_timer_update(timer,1000);}
 }
 return d;
}
