// Host only. Exercise exactly the Android worker's renderer, not a second UI.
#include "screen.c"
#include <assert.h>
#include <limits.h>
#include <sys/mman.h>

static struct shared sample={.start_ns=4*NS,.deadline_ns=(4+DURATION)*NS,.heartbeat=9,.fb_driver=2};

static void test(unsigned depth,unsigned width,unsigned height,unsigned dx,unsigned dy,
                 unsigned pad,bool reversed) {
    struct fb_var_screeninfo v={.xres=width,.yres=height,.xres_virtual=width+2*dx,
        .yres_virtual=height+2*dy,.xoffset=dx,.yoffset=dy,.bits_per_pixel=depth,
        .red={16,8,0},.green={8,8,0},.blue={0,8,0}};
    if (depth==16) {
        v.red=(struct fb_bitfield){11,5,0};v.green=(struct fb_bitfield){5,6,0};
        v.blue=(struct fb_bitfield){0,5,0};
    }
    if (depth==32) v.transp=(struct fb_bitfield){24,8,0};
    if (reversed) {struct fb_bitfield tmp=v.blue;v.blue=v.red;v.red=tmp;}
    struct fb_fix_screeninfo fix={.line_length=v.xres_virtual*depth/8+pad,.visual=FB_VISUAL_TRUECOLOR};
    fix.smem_len=fix.line_length*v.yres_virtual;
    struct frame f;
#define REJECT(prop,value) do{unsigned old=prop;prop=value;assert(!geometry(&f,&fix,&v));prop=old;}while(0)
    REJECT(v.xres,0); REJECT(v.yres,UINT_MAX); REJECT(v.yoffset,UINT_MAX);
    REJECT(v.xres_virtual,UINT_MAX); REJECT(v.yres_virtual,UINT_MAX);
    REJECT(v.xoffset,UINT_MAX); REJECT(fix.smem_len,fix.smem_len-1);
    REJECT(fix.smem_len,UINT_MAX); REJECT(fix.line_length,UINT_MAX);
    REJECT(fix.line_length,1); REJECT(v.red.length,0); REJECT(v.red.offset,UINT_MAX);
    REJECT(v.red.offset,v.blue.offset); REJECT(v.red.msb_right,1);
    REJECT(v.bits_per_pixel,15); REJECT(v.nonstd,1); REJECT(v.rotate,1);
    REJECT(fix.type,FB_TYPE_PLANES); REJECT(fix.visual,FB_VISUAL_PSEUDOCOLOR);
    assert(geometry(&f,&fix,&v));
    unsigned char *mem=malloc(f.bytes+128);
    assert(mem);
    memset(mem,0xa5,f.bytes+128);
    f.pixels=mem+64;
    assert(bounds(&f,0,0,width,height));
    assert(!bounds(&f,0,0,UINT_MAX,UINT_MAX));
    assert(!bounds(&f,UINT_MAX,UINT_MAX,1,1));
    box(&f,width-1,height-1,2,1,LIGHT);
    assert(mem[f.offset+64+(height-1)*f.pitch+(width-1)*f.step]==0xa5);
    box(&f,0,0,1,1,0xff0000);
    uint32_t red=0; memcpy(&red,f.pixels+f.offset,f.step);
    assert(red==(depth==16?(reversed?31u:0xf800u):((depth==32?0xff000000u:0u)|(reversed?255u:0xff0000u))));
    for (unsigned i=0;i<4;i++) render(&f,&sample,4*NS+(NS/2)*i,4*NS);
    render(&f,&sample,16*NS,4*NS);
    int fd=memfd_create("screen-test",MFD_CLOEXEC);
    assert(fd>=0 && write(fd,f.pixels,f.bytes)==(ssize_t)f.bytes);
    render(&f,&sample,17*NS,4*NS);
    assert(submit(fd,&f));
    assert(crc32_rows((const unsigned char *)"123456789",9,1,0)==0xcbf43926u);
    uint32_t before=crc32_rows(f.pixels+f.offset,width*f.step,height,f.pitch);
    if (pad) {
        f.pixels[f.offset+width*f.step]^=1;
        assert(before==crc32_rows(f.pixels+f.offset,width*f.step,height,f.pitch));
        f.pixels[f.offset+width*f.step]^=1;
    }
    sample.preview_frame=0;
    preview(&sample,&f,51);
    assert(sample.preview_frame==51 && memchr(sample.preview,'f',sizeof sample.preview));
    preview(&sample,&f,52);
    assert(sample.preview_frame==51);
    unsigned char *out=malloc(f.bytes);
    assert(out && pread(fd,out,f.bytes,0)==(ssize_t)f.bytes);
    assert(!memcmp(out,f.pixels,f.bytes));free(out);close(fd);
    for (size_t i=0;i<64;i++) assert(mem[i]==0xa5 && mem[f.bytes+64+i]==0xa5);
    for (size_t pos=0;pos<f.bytes;pos++) {
        size_t y=pos/f.pitch,x=pos%f.pitch;
        if (y<dy || y>=dy+height || x<dx*f.step || x>=(dx+width)*f.step)
            assert(f.pixels[pos]==0xa5);
    }
    if (depth==32 && !dx && !pad && !reversed) {
        render(&f,&sample,16*NS,4*NS);
        assert(fwrite(f.pixels,1,f.bytes,stdout)==f.bytes);
    }
    free(mem);
    fprintf(stderr,"PASS %u bpp %ux%u offset %u,%u padding %u reverse %u\n",
            depth,width,height,dx,dy,pad,reversed);
}

int main(void) {
    for(int i=1;i<=7;i++)sample.usb[i]=READY;
    sample.usb[8]=WAITING;
    sample.usb[9]=WAITING;
    test(32,1080,2400,0,0,0,false);
    test(32,1080,2400,0,0,32,false);
    for (unsigned depth=16;depth<=32;depth+=8)
        for (unsigned swaps=0;swaps<=1;swaps++)
            test(depth,543,1243,1,3,17,swaps);
    fprintf(stderr,"PASS 8 render cases, 152 invalid layouts rejected, bounds, guard bytes, padding and memfd readback\n");
}
