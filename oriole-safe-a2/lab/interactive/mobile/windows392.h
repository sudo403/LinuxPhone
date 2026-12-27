#include "../ni04/limits.h"
// The first scene retains its original pacing. Later steps are work bounded,
// not paced by a CPU spin or sleep. All sysfs accesses here are reads.
#define DF392 "/sys/class/devfreq/1c500000.gpu/"
static long long value392(const char *path){
 FILE *f=fopen(path,"r"); long long n=-1;
 if(f){if(fscanf(f,"%lld",&n)!=1)n=-1;fclose(f);}
 return n;
}
static int active392(void){
 char path[128],state[32];
 snprintf(path,sizeof path,"/sys/class/drm/renderD%u/device/power/runtime_status",box->node);
 FILE*f=fopen(path,"r");
 if(!f)return -1;
 int n=fscanf(f,"%31s",state);fclose(f);
 return n!=1?-1:!strcmp(state,"active");
}
struct window392 {
 long long index,step,start,end,j0,j1,b0,b1,t0,t1,hz0,hz1,target,active,frames,draw_us,worst_us,
           sensor,cpu,gpu,battery,cooling,allow;
};
_Static_assert(sizeof(struct window392)==23*8,"wire");
static struct window392 w392;
static int out392=-1,scaled392;
static long long gate392[6];
static int gateok392(void){
 if(!permit39())return 0;
 FILE*f=fopen("/run/nura/gate392","r");if(!f)return 0;
 long long *g=gate392;
 int n=fscanf(f,"%lld%lld%lld%lld%lld%lld",g,g+1,g+2,g+3,g+4,g+5);fclose(f);
 long long now=us();
 return n==6&&g[0]>0&&now>=g[0]&&now-g[0]<1500000&&g[1]>=0&&g[1]<NI04_COLD&&
        g[2]>=0&&g[2]<NI04_COLD&&g[3]>=0&&g[3]<NI04_BAT_COLD&&!g[4]&&g[5]==1;
}
static int start392(int step){
 if(!gateok392()||value392(DF392 "polling_interval")!=50)return 0;
 int64_t j,b;counters33(&j,&b);
 w392=(struct window392){.index=w392.index,.step=step,.j0=j,.b0=b,
   .t0=transitions39(),.hz0=current39(),.start=us()};
 return j>=0&&b>=0&&w392.t0>=0&&w392.hz0>0;
}
static int sample392(int flush){
 struct window392 *w=&w392;
 if(!w->frames||(!flush&&(long long)us()-w->start<50000))return 1;
 if(!gateok392()||w->index>=96)return 0;
 int64_t j,b;counters33(&j,&b);
 w->end=us();w->j1=j;w->b1=b;w->hz1=current39();w->t1=transitions39();
 w->target=value392(DF392 "target_freq");w->active=active392();
 w->sensor=gate392[0];w->cpu=gate392[1];w->gpu=gate392[2];w->battery=gate392[3];
 w->cooling=gate392[4];w->allow=gate392[5];
 if(w->end<=w->start||w->end-w->start>200000||j<=w->j0||b<w->b0||w->hz1<=0||
    w->t1<w->t0||w->active<0||write(out392,w,sizeof *w)!=sizeof *w)return 0;
 if(w->t1>w->t0&&w->hz1>w->hz0&&w->active&&b>w->b0)scaled392=1;
 w->index++;w->frames=w->draw_us=w->worst_us=0;
 w->start=w->end;w->j0=j;w->b0=b;w->hz0=w->hz1;w->t0=w->t1;
 return 1;
}
static int frame392(int64_t duration){
 if(duration<=0)return 0;
 w392.frames++;w392.draw_us+=duration;
 if(duration>w392.worst_us)w392.worst_us=duration;
 return !sample392(0)?0:(scaled392&&w392.step?2:1);
}
