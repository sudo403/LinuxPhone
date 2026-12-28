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
#include "frame.h"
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
