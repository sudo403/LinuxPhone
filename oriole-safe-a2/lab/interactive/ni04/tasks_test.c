/* Offline fixture. No real process paths or kmsg access. */
#include <assert.h>
#include <fcntl.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
static int line341(const char *path,char *buf,size_t size) {
    return snprintf(buf,size,"%s",strstr(path,"task")?"pool-private":
        "77 (gnome-control-c) S 1 0 0 0 0 0 0 0 0 0 33 11 0 0 0 0 7 0 4567 123 8")>0;
}
static int out;
static ssize_t link44(const char *path,char *buf,size_t len) {
    (void)path;
    return snprintf(buf,len,"/private/gnome-control-center");
}
#define readlink link44
#define open(path,flags) dup(out)
#include "tasks.h"
int main(void) {
    int f[2];
    assert(!pipe(f));
    out=f[1];
    int64_t v[64]={[32]=77,[33]=143,[35]=13,[50]=77,[51]=78,[52]=95};
    long long starts[]={123,0,0};
    busy44(v,1000000,starts);
    busy44(v,2000000,starts);
    starts[0]=4567;
    busy44(v,3000000,starts);
    close(out);
    char buf[2048]={0};
    assert(read(f[0],buf,sizeof buf-1)>0);
    assert(strstr(buf,"us=3000000 dt=1000000 pid=77 start=4567 exe=gnome-control-center"));
    assert(strstr(buf,"ppid=1 group=13 threads=7 ticks=44 delta=143"));
    assert(strstr(buf,"78/glib-pool/95") && !strstr(buf,"private") && !strstr(buf,"us=2000000"));
    puts("PASS NI044 busy PID reuse and privacy");
}
