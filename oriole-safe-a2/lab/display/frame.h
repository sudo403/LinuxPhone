// SPDX-License-Identifier: GPL-2.0-only
#pragma once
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
