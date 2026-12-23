// Isolated host-only syscall fixture for minor changes, rejects and late probe.
// No real device node is ever opened.
#include <assert.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
static const char *available[8];
static int live[8],forged=-1;
static int stub_open(const char *path,int flags,...);
static int stub_fstat(int fd,struct stat *st);
static int stub_ioctl(int fd,unsigned long request,...);
static int stub_close(int fd);
#define open stub_open
#define fstat stub_fstat
#define ioctl stub_ioctl
#define close stub_close
#include "screen.c"

static int stub_open(const char *path,int flags,...) {
    int n=-1;
    assert(sscanf(path,"/dev/fb%d",&n)==1 && n>=0 && n<8);
    assert((flags&O_NONBLOCK)&&(flags&O_NOFOLLOW));
    if (!available[n]) {errno=ENOENT;return -1;}
    assert(!live[n]); live[n]=1; return n;
}
static int stub_fstat(int fd,struct stat *st) {
    *st=(struct stat){.st_mode=S_IFCHR,.st_rdev=makedev(fd==forged?8:29,fd)};
    return 0;
}
static int stub_close(int fd) {
    assert(live[fd]);
    live[fd]=0;
    return 0;
}
static int stub_ioctl(int fd,unsigned long request,...) {
    va_list ap;
    va_start(ap,request);
    if (request==FBIOGET_FSCREENINFO) {
        struct fb_fix_screeninfo *fx=va_arg(ap,struct fb_fix_screeninfo *);
        fx->visual=FB_VISUAL_TRUECOLOR;
        fx->smem_len=4352*2400;
        fx->line_length=4352;
        snprintf(fx->id,sizeof fx->id,"%s",available[fd]);
    } else {
        assert(request==FBIOGET_VSCREENINFO);
        struct fb_var_screeninfo *v=va_arg(ap,struct fb_var_screeninfo *);
        *v=(struct fb_var_screeninfo){.xres=1080,.yres=2400,.xres_virtual=1088,.yres_virtual=2400,
            .bits_per_pixel=32,.red={16,8,0},.green={8,8,0},.blue={0,8,0}};
    }
    va_end(ap);
    return 0;
}
static void expect(int index,int driver) {
    struct frame f;
    int id=0,num=-1,fd=open_fb(&f,&id,&num);
    assert(fd==index && num==index && id==driver);
    if(fd>=0) assert(!stub_close(fd));
    for(int i=0;i<8;i++)assert(!live[i]);
}
int main(void) {
    expect(-1,0);
    available[0]="simpledrmdrmfb";
    expect(0,1);
    available[1]="gs101-drmdrmfb";
    expect(1,2);
    available[0]=NULL;
    expect(1,2);
    available[0]="gs101-drmdrmfb";
    available[1]=NULL;
    expect(0,2);
    forged=0;
    expect(-1,0);
    forged=-1;
    available[0]="foreignfb";
    expect(-1,0);
    available[7]="simpledrmdrmfb";
    expect(7,1);
    puts("PASS absent, SimpleDRM to GS101 fb1, recycled fb0, foreign driver, forged major, late fb7 and descriptor accounting");
}
