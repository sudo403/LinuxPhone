// Host-only timing test. Fake GObject, syslog and clocks. No display or input.
#define _GNU_SOURCE
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <syslog.h>
#include <time.h>
#include <unistd.h>

typedef void *Obj;
typedef int (*Source)(Obj);
typedef void (*Handler)(Obj,Obj);
static Handler hooks[2];
static Source timer;
static char line[1024];
static long long started, elapsed;
static int refs;
static void write_log(int priority,const char *fmt,...) {
    assert(priority==LOG_WARNING);
    va_list ap;
    va_start(ap,fmt);
    vsnprintf(line,sizeof line,fmt,ap);
    va_end(ap);
}
static long long ms(void){return elapsed/1000;}
static int stamp(clockid_t id,struct timespec *t) {
    assert(id==CLOCK_MONOTONIC || id==CLOCK_PROCESS_CPUTIME_ID);
    t->tv_sec=1;
    t->tv_nsec=elapsed*1000;
    return 0;
}
static Obj g_object_ref(Obj p){++refs; return p;}
static void g_object_unref(Obj p){assert(p); --refs;}
static unsigned g_timeout_add(unsigned ms,Source run,Obj data) {
    assert(ms==8000 && !data); timer=run; return 1;
}
static unsigned long g_signal_connect_data(Obj c,const char *what,Handler h,Obj d,Obj f,int i) {
    assert(c && !d && !f && !strcmp(what,i?"after-paint":"before-paint"));
    hooks[i]=h;
    return i+1;
}
static void g_signal_handler_disconnect(Obj c,unsigned long id) {
    assert(c && id>0 && id<=2 && hooks[id-1]); hooks[id-1]=NULL;
}
#define LOOK(name,type) ((type)name)
#define syslog write_log
#define clock_gettime stamp
#include "frames.h"

int main(void) {
    struct dl_phdr_info info={.dlpi_name="/opt/ni05-mesa/lib/libnura050-26.3.2.so"};
    library(&info,sizeof info,NULL);
    assert(strstr(line,"origin=client"));
    info.dlpi_name="/usr/lib/libGL.so.1";
    library(&info,sizeof info,NULL);
    assert(strstr(line,"origin=system"));
    sample_node("invalid");
    measure(&frames);
    hooks[1](&frames,NULL);
    assert(!frames.count);
    timer(NULL);
    assert(!refs && !hooks[0] && !hooks[1] && strstr(line,"preparation_us_p95=-1"));
    measure(&frames);
    for (unsigned n=32;n>0;--n) {
        hooks[0](&frames,NULL);
        elapsed+=n;
        hooks[1](&frames,NULL);
    }
    assert(!refs && !hooks[0] && !hooks[1] && frames.count==32);
    assert(strstr(line,"preparation_us_p50=16 preparation_us_p95=31"));
    assert(timer(NULL)==0 && refs==0);
    puts("PASS frames: origins, idle, unmatched callback, 32 paints, percentiles, timeout cleanup");
}
