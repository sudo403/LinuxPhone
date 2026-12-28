// Compiled together with ni04/app.c. Disconnect on timeout or 32 completed paints.
#include <link.h>
static int library(struct dl_phdr_info *i, size_t n, void *data) {
    (void)n; (void)data;
    const char *path=i->dlpi_name;
    const char *name=path?strrchr(path,'/'):NULL;
    if (!name) return 0;
    const char *kinds[]={"/libEGL.","/libGLES","/libgbm.","/libGL.","/libgallium-","/libnura050-","/dri_gbm.","/libepoxy."};
    for (size_t j=0; j<sizeof kinds/sizeof *kinds; ++j) {
        if (strncmp(name,kinds[j],strlen(kinds[j]))) continue;
        const char *root=!strncmp(path,"/opt/ni05-mesa/lib/",19)?"client":
                         !strncmp(path,"/usr/lib/",9)?"system":
                         !strncmp(path,"/opt/ni03-gbm/",14)?"phoc":"other";
        syslog(LOG_WARNING,"NI050 app pid=%d library=%.48s origin=%s",getpid(),name+1,root);
        break;
    }
    return 0;
}
static void sample_node(const char *fd) {
    char path[64], line[128];
    if (strspn(fd,"0123456789")!=strlen(fd)) return;
    snprintf(path,sizeof path,"/proc/self/fdinfo/%.10s",fd);
    FILE *f=fopen(path,"re");
    if (!f) return;
    // Whitelist non-identifying numeric counters. Kernel profiling may be off.
    while (fgets(line,sizeof line,f)) {
        if (!strncmp(line,"drm-engine-",11) || !strncmp(line,"drm-curfreq-",12)) {
            line[strcspn(line,"\n")]=0;
            syslog(LOG_WARNING,"NI050 app pid=%d fd=%s %.96s",getpid(),fd,line);
        }
    }
    fclose(f);
}
static struct {
    Obj clock;
    unsigned long before,after;
    long long start,us[32];
    unsigned count;
} frames;
static long long microseconds(clockid_t id) {
    struct timespec t;
    return clock_gettime(id,&t)?-1:t.tv_sec*1000000LL+t.tv_nsec/1000;
}
static int finish(Obj data) {
    (void)data;
    if (!frames.clock) return 0;
    void (*disconnect)(Obj,unsigned long)=LOOK(g_signal_handler_disconnect,void(*)(Obj,unsigned long));
    if (frames.before) disconnect(frames.clock,frames.before);
    if (frames.after) disconnect(frames.clock,frames.after);
    LOOK(g_object_unref,void(*)(Obj))(frames.clock);
    frames.clock=NULL;
    unsigned count=frames.count;
    syslog(LOG_WARNING,"NI050 app pid=%d wall_ms=%lld cpu_us=%lld paints=%u preparation_us_p50=%lld preparation_us_p95=%lld",
           getpid(),ms()-started,microseconds(CLOCK_PROCESS_CPUTIME_ID),count,
           count?frames.us[(count-1)/2]:-1,count?frames.us[(95*count-1)/100]:-1);
    return 0;
}
static void begin(Obj clock, Obj data) {
    (void)clock; (void)data;
    frames.start=microseconds(CLOCK_MONOTONIC);
}
static void end(Obj clock, Obj data) {
    (void)clock; (void)data;
    if (!frames.start) return;
    long long us=microseconds(CLOCK_MONOTONIC)-frames.start;
    frames.start=0;
    unsigned i=frames.count++;
    for (;i && frames.us[i-1]>us;--i) frames.us[i]=frames.us[i-1];
    frames.us[i]=us;
    if (frames.count==32) finish(NULL);
}
static void measure(Obj clock) {
    typedef unsigned long (*Connect)(Obj,const char*,void(*)(Obj,Obj),Obj,Obj,int);
    Connect connect=LOOK(g_signal_connect_data,Connect);
    Obj (*ref)(Obj)=LOOK(g_object_ref,Obj(*)(Obj));
    unsigned (*timer)(unsigned,Source,Obj)=LOOK(g_timeout_add,unsigned(*)(unsigned,Source,Obj));
    if (!ref || !timer || !timer(8000,finish,NULL)) return;
    frames.clock=ref(clock);
    frames.before=connect(clock,"before-paint",begin,NULL,NULL,0);
    frames.after=connect(clock,"after-paint",end,NULL,NULL,1);
}
