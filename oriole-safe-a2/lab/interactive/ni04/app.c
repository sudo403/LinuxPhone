// In-process, read-only GTK4 diagnostic for the packaged desktop applications.
// Never create/replace a GL context. Stop looking once the first surface maps.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <syslog.h>
#include <unistd.h>
#include <time.h>
#include <dirent.h>
#include <limits.h>

typedef void *Obj;
typedef int (*Source)(Obj);
#define LOOK(name, type) ((type)dlsym(RTLD_DEFAULT, #name))
static int tries;
static long long started;
static long long ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec*1000+t.tv_nsec/1000000;
}
static const char *safe(const char *s) {return s ? s : "unknown";}
static const char *application(void) {
    char path[PATH_MAX];
    const char *names[]={"gnome-control-center","nautilus","phosh-mobile-settings","loupe","gnome-system-monitor"};
    ssize_t n=readlink("/proc/self/exe",path,sizeof path-1);
    if (n>0 && n<(ssize_t)sizeof path-1) {
        path[n]=0;
        char *name=strrchr(path,'/');
        for (size_t i=0;name && i<sizeof names/sizeof *names;i++)
            if (!strcmp(name+1,names[i])) return names[i];
    }
    return "other";
}
static void nodes(void) {
    DIR *dir=opendir("/proc/self/fd");
    if (!dir) return;
    int gpu=0,buf=0;
    struct dirent *entry;
    while ((entry=readdir(dir))) {
        char path[64];
        ssize_t n=readlinkat(dirfd(dir),entry->d_name,path,sizeof path-1);
        if (n<1) continue;
        path[n]=0;
        if (!strncmp(path,"/dev/dri/renderD",16)) gpu++;
        if (!strcmp(path,"/dmabuf:") || !strcmp(path,"anon_inode:dmabuf")) buf++;
    }
    closedir(dir);
    syslog(LOG_WARNING,"NI044 app pid=%d render_fds=%d dmabuf_fds=%d",getpid(),gpu,buf);
}
static void context(void) {
    nodes();
    void *egl=dlopen("libEGL.so.1",RTLD_NOW|RTLD_NOLOAD);
    if (!egl) return;
    Obj (*display)(void)=dlsym(egl,"eglGetCurrentDisplay");
    Obj (*current)(void)=dlsym(egl,"eglGetCurrentContext");
    const char *(*query)(Obj,int)=dlsym(egl,"eglQueryString");
    Obj (*proc)(const char*)=dlsym(egl,"eglGetProcAddress");
    if (display && current && query && proc && current() && display()) {
        const char *(*gl)(unsigned)=proc("glGetString");
        if (gl)
            syslog(LOG_WARNING,"NI044 app pid=%d EGL_VENDOR=%.48s EGL_VERSION=%.24s GL_VENDOR=%.48s GL_RENDERER=%.100s GL_VERSION=%.80s",
                   getpid(),safe(query(display(),0x3053)),safe(query(display(),0x3054)),
                   safe(gl(0x1f00)),safe(gl(0x1f01)),safe(gl(0x1f02)));
    } else {
        syslog(LOG_WARNING,"NI044 app pid=%d EGL_current=unobserved",getpid());
    }
    dlclose(egl);
}
static unsigned long signal_id;
static void painted(Obj clock,Obj data) {
    (void)data;
    void (*disconnect)(Obj,unsigned long)=LOOK(g_signal_handler_disconnect,void(*)(Obj,unsigned long));
    if (disconnect) disconnect(clock,signal_id);
    context();
}
static int inspect(Obj data) {
    (void)data;
    Obj (*windows)(void)=LOOK(gtk_window_get_toplevels,Obj(*)(void));
    unsigned (*length)(Obj)=LOOK(g_list_model_get_n_items,unsigned(*)(Obj));
    Obj (*get)(Obj,unsigned)=LOOK(g_list_model_get_item,Obj(*)(Obj,unsigned));
    void (*drop)(Obj)=LOOK(g_object_unref,void(*)(Obj));
    int (*mapped)(Obj)=LOOK(gtk_widget_get_mapped,int(*)(Obj));
    Obj (*renderer)(Obj)=LOOK(gtk_native_get_renderer,Obj(*)(Obj));
    Obj (*display)(Obj)=LOOK(gtk_widget_get_display,Obj(*)(Obj));
    Obj (*frame)(Obj)=LOOK(gtk_widget_get_frame_clock,Obj(*)(Obj));
    const char *(*type)(Obj)=LOOK(g_type_name_from_instance,const char*(*)(Obj));
    typedef unsigned long (*Connect)(Obj,const char*,void(*)(Obj,Obj),Obj,Obj,int);
    Connect connect=LOOK(g_signal_connect_data,Connect);
    if (!windows || !length || !get || !drop || !mapped || !renderer || !type || !display) return 0;
    Obj list=windows();
    for (unsigned i=0; list && i<length(list);i++) {
        Obj w=get(list,i);
        if (!w) continue;
        Obj r=mapped(w)?renderer(w):NULL;
        if (r) {
            syslog(LOG_WARNING,"NI044 app pid=%d name=%s GSK=%s display=%s mapped_ms=%lld software_env=%d",
                   getpid(),application(),type(r),type(display(w)),ms()-started,!!getenv("LIBGL_ALWAYS_SOFTWARE"));
            if (frame && frame(w) && connect && dlsym(RTLD_DEFAULT,"g_signal_handler_disconnect"))
                signal_id=connect(frame(w),"after-paint",painted,NULL,NULL,1);
            if (!signal_id) context();
            drop(w);
            return 0;
        }
        drop(w);
    }
    return ++tries<80;
}
__attribute__((constructor)) static void setup(void) {
    unsetenv("LD_PRELOAD");
    if (getuid()!=10000 || geteuid()!=getuid() || !dlsym(RTLD_DEFAULT,"gtk_native_get_renderer")) return;
    unsigned (*timer)(unsigned,Source,Obj)=LOOK(g_timeout_add,unsigned(*)(unsigned,Source,Obj));
    started=ms();
    if (timer) timer(250,inspect,NULL);
}
