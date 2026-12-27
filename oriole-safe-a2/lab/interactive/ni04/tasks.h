/* Enrich existing busy samples only. Never export argv, paths, arbitrary
 * comm strings, unit instance names, mapped files or user-controlled data. */
#pragma once
#include <inttypes.h>
#include <string.h>
#include <stdio.h>
#include <unistd.h>
static const char *app44(const char *s, int comm) {
    static const char *const allow[] = {
        "gnome-control-center","phosh-mobile-settings","nautilus","phoc","phosh",
        "firefox","firefox-bin","Web Content","Isolated Web Co","WebExtensions",
        "glycin-thumbnailer","glycin-jxl","glycin-image-rs","glycin-svg","glycin-heif",
        "gnome-system-monitor","loupe","squeekboard","kgx","xdg-desktop-portal",
        "xdg-desktop-portal-gtk","gnome-shell","epiphany","systemd","systemd-journald",
        "gdbus","gmain","NetworkManager","pool-spawner","RenderThread","Renderer",
        "gsd-power","mutter","python3","python3.14","gsettings","gtk4-image-tool"
    };
    for (unsigned i=0; i<sizeof allow/sizeof *allow; i++) {
        if (!strcmp(s,allow[i]) || (comm && strlen(s)==15 && !strncmp(s,allow[i],15)))
            return allow[i];
    }
    if (comm && !strncmp(s,"llvmpipe-",9)) return "llvmpipe";
    if (comm && !strncmp(s,"pool-",5)) return "glib-pool";
    if (comm && !strncmp(s,"mesa",4)) return "mesa";
    if (comm && !strncmp(s,"panfrost",8)) return "panfrost";
    return "other";
}
struct sample44 {
    long long start, ticks, ppid, threads, rss;
    const char *comm;
};
static int read44(long pid, struct sample44 *r) {
    char path[64], b[768];
    snprintf(path,sizeof path,"/proc/%ld/stat",pid);
    if (!line341(path,b,sizeof b)) return 0;
    char *a=strchr(b,'('),*p=strrchr(b,')');
    if (!a || !p || p<=a || p[1]!=' ') return 0;
    *p=0;
    p+=2;
    *r=(struct sample44){.comm=app44(a+1,1)};
    for (int i=3;i<=24;i++) {
        char *v=strsep(&p," ");
        if (!v) return 0;
        if (i==4) r->ppid=atoll(v);
        if (i==14 || i==15) r->ticks+=atoll(v);
        if (i==20) r->threads=atoll(v);
        if (i==22) r->start=atoll(v);
        if (i==24) r->rss=atoll(v);
    }
    return r->start>0;
}
static void busy44(int64_t *v, uint64_t now, const long long *starts) {
    static uint64_t last;
    static unsigned bytes;
    uint64_t dt=now-last;
    last=now;
    if (!dt || dt==now || bytes>=512*1024) return;
    for (int k=32;k<44;k+=4) {
        long pid=v[k];
        struct sample44 p,verify;
        if (pid<=0 || v[k+1]<10 || !read44(pid,&p) || p.start!=starts[(k-32)/4]) continue;
        char path[96], b[256], msg[512];
        snprintf(path,sizeof path,"/proc/%ld/exe",pid);
        ssize_t n=readlink(path,b,sizeof b-1);
        const char *exe="unknown";
        if (n>0 && (size_t)n<sizeof b-1) {
            b[n]=0;
            char *base=strrchr(b,'/');
            if (base) exe=app44(base+1,0);
        }
        const char *thread[2]={"other","other"};
        long tid[2]={0},tick[2]={0};
        for (int j=0;j<2;j++) {
            int m=50+3*j;
            if (v[m]!=pid || v[m+1]<=0) continue;
            tid[j]=v[m+1]; tick[j]=v[m+2];
            snprintf(path,sizeof path,"/proc/%ld/task/%ld/comm",pid,tid[j]);
            if (line341(path,b,sizeof b)) {
                b[strcspn(b,"\n")]=0;
                thread[j]=app44(b,1);
            }
        }
        if (!read44(pid,&verify) || verify.start!=p.start) continue;
        int len=snprintf(msg,sizeof msg,"<6>NI044 task us=%" PRIu64 " dt=%" PRIu64
             " pid=%ld start=%lld exe=%s comm=%.15s ppid=%lld group=%ld threads=%lld"
             " ticks=%lld delta=%ld hz=%ld rssKiB=%lld top=%ld/%s/%ld,%ld/%s/%ld\n",
             now,dt,pid,p.start,exe,p.comm,p.ppid,(long)v[k+3],p.threads,p.ticks,
             (long)v[k+1],sysconf(_SC_CLK_TCK),p.rss*(sysconf(_SC_PAGESIZE)/1024),
             tid[0],thread[0],tick[0],tid[1],thread[1],tick[1]);
        if (len<=0 || len>=(int)sizeof msg) continue;
        int fd=open("/dev/kmsg",O_WRONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
        if (fd>=0) {
            ssize_t used=write(fd,msg,len);
            if (used>0) bytes+=used;
            close(fd);
        }
    }
}
