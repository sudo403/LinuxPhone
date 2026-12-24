// SPDX-License-Identifier: GPL-2.0-only
// ND45 display worker. All rendering goes to private RAM before a bounded
// fbdev write. No physical mappings, modesets, DSI commands or backlight I/O.
#include "diag.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <drm/drm.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#define NS 1000000000ull
#define MAX_BYTES (32u * 1024 * 1024)
#define GRIDX 180
#define GRIDY 400
#define MINT 0x51f1b1
#define LIME 0xceff65
#define LIGHT 0xddeaf0
#define MUTED 0x86a0ae
#define BLUE 0x69cbff
#define RED 0xff776d
#define AMBER 0xffbb53
#define RULE 0x26373f
#define PANEL 0x0e1920
#define BLACK 0

struct frame {
    unsigned w,h,step,pitch,zoom,x0,y0;
    size_t bytes,offset;
    struct fb_bitfield r,g,b,a;
    unsigned char *pixels;
};

// Restrict fbdev to bounded packed, true-colour, no rotation / no wrapping.
static bool geometry(struct frame *f, const struct fb_fix_screeninfo *fix,
                     const struct fb_var_screeninfo *v) {
    if (fix->type!=FB_TYPE_PACKED_PIXELS || fix->visual!=FB_VISUAL_TRUECOLOR ||
        v->nonstd || v->grayscale || v->rotate || (v->vmode & FB_VMODE_YWRAP) ||
        (v->bits_per_pixel!=16 && v->bits_per_pixel!=24 && v->bits_per_pixel!=32) ||
        v->xres<GRIDX || v->yres<GRIDY || v->xres_virtual>4096 || v->yres_virtual>8192 ||
        (uint64_t)v->xoffset+v->xres>v->xres_virtual ||
        (uint64_t)v->yoffset+v->yres>v->yres_virtual ||
        !fix->smem_len || fix->smem_len>MAX_BYTES ||
        fix->line_length<(uint64_t)v->xres_virtual*(v->bits_per_pixel/8) ||
        (uint64_t)fix->line_length*v->yres_virtual>fix->smem_len) return false;
    struct fb_bitfield ch[]={v->red,v->green,v->blue,v->transp};
    uint32_t used=0;
    for (unsigned i=0;i<4;i++) {
        unsigned len=ch[i].length, off=ch[i].offset;
        if (i==3 && !len) break;
        if (ch[i].msb_right || !len || len>8 || off>v->bits_per_pixel-len) return false;
        uint32_t mask=((1u<<len)-1u)<<off;
        if (mask&used) return false;
        used|=mask;
    }
    unsigned zoom=v->xres/GRIDX;
    if (zoom>v->yres/GRIDY) zoom=v->yres/GRIDY;
    *f=(struct frame){
        .w=v->xres,.h=v->yres,.step=v->bits_per_pixel/8,.pitch=fix->line_length,
        .offset=(size_t)v->yoffset*fix->line_length+v->xoffset*(v->bits_per_pixel/8),
        .bytes=fix->smem_len,.r=v->red,.g=v->green,.b=v->blue,.a=v->transp,
        .zoom=zoom,.x0=(v->xres-GRIDX*zoom)/2,.y0=(v->yres-GRIDY*zoom)/2
    };
    return true;
}

static uint32_t bits(unsigned value, struct fb_bitfield c) {
    return c.length ? (((value&255u)>>(8-c.length))<<c.offset) : 0;
}

static bool bounds(const struct frame *f, unsigned x,unsigned y,unsigned w,unsigned h) {
    if (!w || !h || x>=f->w || y>=f->h || w>f->w-x || h>f->h-y ||
        f->offset>f->bytes || !f->pixels) return false;
    uint64_t row_end=(uint64_t)(x+w)*f->step;
    return row_end<=f->pitch && (uint64_t)(y+h-1)*f->pitch+row_end<=f->bytes-f->offset;
}

static void box(struct frame *f,unsigned x,unsigned y,unsigned w,unsigned h,unsigned rgb) {
    if (!bounds(f,x,y,w,h)) return;
    uint32_t color=bits(rgb>>16,f->r)|bits(rgb>>8,f->g)|bits(rgb,f->b)|bits(255,f->a);
    unsigned char *row=f->pixels+f->offset+(size_t)y*f->pitch+(size_t)x*f->step;
    size_t n=(size_t)w*f->step;
    for (size_t i=0;i<n;i+=f->step) memcpy(row+i,&color,f->step);
    for (unsigned j=1;j<h;j++) memcpy(row+(size_t)j*f->pitch,row,n);
}
static void rect(struct frame *f,unsigned x,unsigned y,unsigned w,unsigned h,unsigned rgb) {
    if (x>=GRIDX || y>=GRIDY || w>GRIDX-x || h>GRIDY-y) return;
    box(f,f->x0+x*f->zoom,f->y0+y*f->zoom,w*f->zoom,h*f->zoom,rgb);
}

// Original 5 by 7 bitmap. Each row uses the low five bits, MSB on the left.
static const unsigned char font[128][7]={
 ['A']={14,17,17,31,17,17,17},['B']={30,17,17,30,17,17,30},
 ['C']={15,16,16,16,16,16,15},['D']={30,17,17,17,17,17,30},
 ['E']={31,16,16,30,16,16,31},['F']={31,16,16,30,16,16,16},
 ['G']={15,16,16,23,17,17,15},['H']={17,17,17,31,17,17,17},
 ['I']={31,4,4,4,4,4,31},['J']={7,2,2,2,2,18,12},
 ['K']={17,18,20,24,20,18,17},['L']={16,16,16,16,16,16,31},
 ['M']={17,27,21,21,17,17,17},['N']={17,25,25,21,19,19,17},
 ['O']={14,17,17,17,17,17,14},['P']={30,17,17,30,16,16,16},
 ['Q']={14,17,17,17,21,18,13},['R']={30,17,17,30,20,18,17},
 ['S']={15,16,16,14,1,1,30},['T']={31,4,4,4,4,4,4},
 ['U']={17,17,17,17,17,17,14},['V']={17,17,17,17,17,10,4},
 ['W']={17,17,17,21,21,27,17},['X']={17,17,10,4,10,17,17},
 ['Y']={17,17,10,4,4,4,4},['Z']={31,1,2,4,8,16,31},
 ['0']={14,17,19,21,25,17,14},['1']={4,12,4,4,4,4,14},
 ['2']={14,17,1,2,4,8,31},['3']={30,1,1,14,1,1,30},
 ['4']={2,6,10,18,31,2,2},['5']={31,16,16,30,1,1,30},
 ['6']={14,16,16,30,17,17,14},['7']={31,1,2,4,8,8,8},
 ['8']={14,17,17,14,17,17,14},['9']={14,17,17,15,1,1,14},
 ['-']={0,0,0,31,0,0,0},[':']={0,4,4,0,4,4,0},
 ['/']={1,1,2,4,8,16,16},['.']={0,0,0,0,0,6,6}
};
static void label(struct frame *f,unsigned x,unsigned y,unsigned scale,unsigned rgb,const char *s) {
    for (;*s && x+5*scale<=GRIDX;s++,x+=6*scale) {
        unsigned c=(unsigned char)*s;
        if (c>=128) continue;
        for (unsigned j=0;j<7;j++) for (unsigned i=0;i<5;i++)
            if (font[c][j]&(16u>>i)) rect(f,x+i*scale,y+j*scale,scale,scale,rgb);
    }
}
static void right(struct frame *f,unsigned y,unsigned rgb,const char *s) {
    if (strlen(s)<=25) label(f,171-6*(unsigned)strlen(s),y,1,rgb,s);
}
static void intro(struct frame *f,unsigned phase) {
    // Triangle, diamond, square. Each beat leaves the previous shape visible.
    for (unsigned i=0;i<17;i++) rect(f,46-i,182+2*i,1+2*i,2,MINT);
    if (phase>=1) for (unsigned i=0;i<37;i++) {
        unsigned half= i<18 ? i : 36-i;
        rect(f,90-half,181+i,1+2*half,1,BLUE);
    }
    if (phase>=2) rect(f,118,183,32,32,LIME);
    label(f,49,239,1,LIGHT,"NURA / " BUILD_ID);
}

static void render(struct frame *f,const struct shared *s,uint64_t now,uint64_t first) {
    box(f,0,0,f->w,f->h,BLACK);
    if (now<first || now>=s->deadline_ns) return;
    uint64_t phase=(now-first)/(NS/2);
    if (phase<3) { intro(f,(unsigned)phase); return; }
    unsigned remaining=(unsigned)((s->deadline_ns-now+NS-1)/NS);
    unsigned up=(unsigned)(now/NS);
    unsigned blip=(unsigned)((now/(NS/2))%5);
    char text[48];
    int usb[11]={0},stage=0;
    for (int i=1;i<=10;i++) {
        usb[i]=s->usb[i];
        if (usb[i]<UNKNOWN || usb[i]>FAILED) usb[i]=UNKNOWN;
        if (usb[i]==READY) stage=i;
    }
    rect(f,10,12,4,14,MINT);
    rect(f,18,12,4,14,MINT);
    for (unsigned i=0;i<5;i++) rect(f,13+i,13+2*i,4,4,MINT);
    label(f,30,12,2,LIGHT,"NURA LINUX");
    for (unsigned i=0;i<5;i++) rect(f,151+4*i,13,2,12,i==blip?MINT:RULE);
    label(f,10,34,1,MUTED,"PIXEL 6 / ORIOLE");
    right(f,34,BLUE,BUILD_ID);
    rect(f,10,50,160,1,RULE);
    label(f,10,60,1,LIGHT,"KERNEL / PID 1");
    right(f,60,MINT,s->heartbeat ? "RUNNING":"START");
    label(f,10,74,1,LIGHT,"DT / VENDOR");
    right(f,74,MINT,"MATCH");
    label(f,10,88,1,LIGHT,"UFS / SWAP");
    right(f,88,MINT,"OFF");
    label(f,10,102,1,LIGHT,"FRAMEBUFFER");
    right(f,102,MINT,s->fb_driver==2 ? "GS101":"SIMPLEDRM");
    rect(f,10,119,160,15,PANEL);
    label(f,14,123,1,BLUE,"USB DIAGNOSTICS");
    snprintf(text,sizeof(text),"USB%02d",stage);
    label(f,137,123,1,BLUE,stage ? text:"-----");
    static const char *const names[]={"","PLATFORM","PHY BOUND","DWC3 BOUND","UDC","CONFIGFS",
                                      "ACM","GADGET","CABLE","CONFIGURED","DELIVERY"};
    static const char *const values[]={"UNKNOWN","WAITING","READY","ERROR"};
    static const unsigned colors[]={MUTED,AMBER,MINT,RED};
    for (int i=1;i<=10;i++) {
        unsigned y=143+14*(i-1);
        snprintf(text,sizeof(text),"%02d",i);
        label(f,10,y,1,MUTED,text);
        label(f,29,y,1,LIGHT,names[i]);
        right(f,y,colors[usb[i]],values[usb[i]]);
    }
    rect(f,10,286,160,1,RULE);
    int err=s->usb_error,screen_err=s->screen_error;
    if (s->usb_dead) strcpy(text,"USB EXIT");
    else if (s->logger_dead) strcpy(text,"LOG EXIT");
    else if (err) snprintf(text,sizeof(text),"USB %d",err);
    else if (screen_err) snprintf(text,sizeof(text),"FB %d",screen_err);
    else strcpy(text,"NONE");
    label(f,10,296,1,MUTED,"LAST ERROR");
    right(f,296,strcmp(text,"NONE") ? RED:MUTED,text);
    label(f,10,320,1,MUTED,"UPTIME");
    label(f,110,320,1,MUTED,"REBOOT IN");
    snprintf(text,sizeof(text),"%02u:%02u",up/60%100,up%60);
    label(f,10,336,2,LIGHT,text);
    snprintf(text,sizeof(text),"%02u S",remaining);
    label(f,110,336,2,remaining>5 ? LIME:AMBER,text);
    rect(f,10,361,160,3,RULE);
    rect(f,10,361,remaining*160/DURATION,3,remaining>5 ? LIME:AMBER);
    label(f,10,379,1,MUTED,"GS101");
    right(f,379,MUTED,"RAM ONLY");
}

static int char_dev(const char *path,unsigned maj,unsigned idx,int access_mode) {
    int fd=open(path,access_mode|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK|O_NOCTTY);
    if (fd<0) return -1;
    struct stat st;
    if (fstat(fd,&st)<0 || !S_ISCHR(st.st_mode) ||
        major(st.st_rdev)!=maj || minor(st.st_rdev)!=idx) {
        close(fd);
        errno=ENODEV;
        return -1;
    }
    return fd;
}

static void drm_inventory(struct shared *s) {
    int cards=0,connectors=0;
    bool valid=true;
    for (unsigned i=0;i<8;i++) {
        char path[32];
        snprintf(path,sizeof(path),"/dev/dri/card%u",i);
        int fd=char_dev(path,226,i,O_RDONLY);
        if (fd<0) {
            if (errno!=ENOENT) valid=false;
            continue;
        }
        cards++;
        struct drm_mode_card_res r={0};
        if (ioctl(fd,DRM_IOCTL_MODE_GETRESOURCES,&r)<0 || r.count_connectors>256)
            valid=false;
        else connectors+=(int)r.count_connectors;
        close(fd);
    }
    s->drm_cards=cards;
    s->kms_connectors=(valid && cards)?connectors:-1;
}

static int fb_info(int fd,struct frame *f) {
    struct fb_fix_screeninfo fix={0};
    struct fb_var_screeninfo v={0};
    if (ioctl(fd,FBIOGET_FSCREENINFO,&fix)<0 || ioctl(fd,FBIOGET_VSCREENINFO,&v)<0)
        return -1;
    if (!geometry(f,&fix,&v)) {errno=EINVAL; return -1;}
    if (!strncmp(fix.id,"gs101-drmdrmfb",sizeof(fix.id))) return 2;
    if (!strncmp(fix.id,"simpledrmdrmfb",sizeof(fix.id))) return 1;
    errno=ENOTSUP;
    return -1;
}

static int open_fb(struct frame *f,int *driver,int *num) {
    int best=-1,err=ENOENT;
    *driver=0;
    for (int i=0;i<8 && *driver!=2;i++) {
        char path[32];
        snprintf(path,sizeof(path),"/dev/fb%d",i);
        int fd=char_dev(path,29,i,O_RDWR);
        if (fd<0) {
            if (errno!=ENOENT) err=errno;
            continue;
        }
        struct frame next;
        int id=fb_info(fd,&next);
        if (id>*driver) {
            if (best>=0) close(best);
            *driver=id;
            *num=i;
            *f=next;
            best=fd;
        } else {
            if (id<0) err=errno;
            close(fd);
        }
    }
    if (best<0) errno=err;
    return best;
}

// Explicit fbdev write marks damage even on shadow-buffer devices. Leave row
// padding, virtual pages, hidden columns and off-screen pixels untouched.
static bool submit(int fd,const struct frame *f) {
    if (!bounds(f,0,0,f->w,f->h)) {errno=ERANGE; return false;}
    size_t row=(size_t)f->w*f->step;
    unsigned lines=row==f->pitch ? f->h:1;
    for (unsigned i=0;i<f->h;i+=lines) {
        size_t pos=f->offset+(size_t)i*f->pitch,n=row*lines;
        if (pos>f->bytes || n>f->bytes-pos) {errno=ERANGE; return false;}
        ssize_t done=pwrite(fd,f->pixels+pos,n,(off_t)pos);
        if (done<0) return false;
        if ((size_t)done!=n) {errno=EIO; return false;}
    }
    return true;
}

// Only private render data. Row padding and invisible pages are excluded.
static uint32_t crc32_rows(const unsigned char *p,size_t n,unsigned rows,size_t pitch) {
    static uint32_t table[256];
    if (!table[1]) {
        for (uint32_t i=0;i<256;i++) {
            uint32_t x=i;
            for (int j=0;j<8;j++) x=(x>>1)^((x&1)?0xedb88320u:0);
            table[i]=x;
        }
    }
    uint32_t crc=~0u;
    for (unsigned y=0;y<rows;y++)
        for (size_t x=0;x<n;x++)
            crc=(crc>>8)^table[(crc^p[y*pitch+x])&255u];
    return ~crc;
}

static void preview(struct shared *s,const struct frame *f,unsigned seq) {
    if (!seq || s->preview_frame || !bounds(f,0,0,f->w,f->h)) return;
    unsigned nibble=0;
    for (unsigned i=0;i<GRIDX*GRIDY;i++) {
        unsigned x=f->x0+(i%GRIDX)*f->zoom+f->zoom/2;
        unsigned y=f->y0+(i/GRIDX)*f->zoom+f->zoom/2;
        if (!bounds(f,x,y,1,1)) return;
        uint32_t v=0;
        memcpy(&v,f->pixels+f->offset+y*f->pitch+x*f->step,f->step);
        unsigned bit=(v>>(f->g.offset+f->g.length-1))&1;
        nibble=(nibble<<1)|bit;
        if ((i&3)==3) {
            s->preview[i/4]="0123456789abcdef"[nibble];
            nibble=0;
        }
    }
    s->preview_crc=crc32_rows((unsigned char *)s->preview,sizeof s->preview,1,0);
    s->preview_frame=seq;
}

void screen_worker(struct shared *s) {
    unsigned seq=0;
    uint64_t first=0,next=mono_ns(),inventory=next;
    int previous=0;
    unsigned char *buf=NULL;
    size_t capacity=0;
    s->screen=WAITING;
    while (next && next<s->deadline_ns) {
        uint64_t now=mono_ns();
        if (!now || now>=s->deadline_ns) break;
        struct frame frame={0};
        int driver=0,num=0;
        // Re-select every frame. A deferred GS101 probe may replace an
        // already registered simpledrm on the same minor or on a new one.
        int fd=open_fb(&frame,&driver,&num);
        if (fd<0) {
            int e=errno;
            if (e!=ENOENT || previous) s->screen_error=e;
            s->screen=(e==ENOENT)?WAITING:FAILED;
            s->fb_driver=0;
            s->fb_index_plus1=0;
            previous=0;
        } else {
            if (capacity<frame.bytes) {
                unsigned char *larger=realloc(buf,frame.bytes);
                if (!larger) {
                    s->screen_error=ENOMEM;
                    s->screen=FAILED;
                    close(fd);
                    break;
                }
                buf=larger;
                capacity=frame.bytes;
            }
            frame.pixels=buf;
            if (previous!=driver) first=now;
            s->fb_driver=driver;
            s->fb_index_plus1=num+1;
            render(&frame,s,now,first);
            if (submit(fd,&frame)) {
                uint32_t crc=crc32_rows(frame.pixels+frame.offset,(size_t)frame.w*frame.step,
                                        frame.h,frame.pitch);
                seq++;
                s->frame_token=((uint64_t)seq<<40)|((uint64_t)driver<<36)|((uint64_t)num<<32)|crc;
                if (now-first>=5*NS) preview(s,&frame,seq);
                s->screen=READY;
                previous=driver;
            } else {
                s->screen_error=errno;
                s->screen=FAILED;
                previous=0;
            }
            close(fd);
        }
        if (now>=inventory) {
            drm_inventory(s);
            inventory=now+5*NS;
        }
        next=now+NS/2;
        if (next>=s->deadline_ns) break;
        struct timespec delay={.tv_sec=(time_t)(next/NS),.tv_nsec=(long)(next%NS)};
        if (clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&delay,NULL)) break;
    }
    free(buf);
}
