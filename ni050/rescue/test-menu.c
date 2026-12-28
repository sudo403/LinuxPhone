#define UNIT
#define main health_test
#include "init.c"
#undef main
#define MENU_TEST
#include "menu.h"
int main(void){
    struct frame f;
    struct fb_fix_screeninfo fix={.visual=FB_VISUAL_TRUECOLOR,.line_length=1080*4,.smem_len=1080*2400*4};
    struct fb_var_screeninfo v={.xres=1080,.yres=2400,.xres_virtual=1080,.yres_virtual=2400,.bits_per_pixel=32,
       .red={16,8,0},.green={8,8,0},.blue={0,8,0}};
    assert(geometry(&f,&fix,&v));
    f.pixels=calloc(1,f.bytes);
    assert(f.pixels);
    enum page p=HEALTH;
    struct input_event ev={.type=EV_KEY,.value=1,.code=KEY_POWER};
    assert(!select_page(&p,ev));
    paint(&f,(struct sample){87,266,39250,4123000},21,p);
    assert(write(1,f.pixels,f.bytes)==(ssize_t)f.bytes);
    ev.code=KEY_VOLUMEDOWN;
    assert(!select_page(&p,ev)&&p==RETURN);
    paint(&f,(struct sample){87,266,39250,4123000},20,p);
    ev.code=KEY_POWER;ev.value=2;
    assert(!select_page(&p,ev));
    ev.value=1;
    assert(select_page(&p,ev));
    ev.code=KEY_VOLUMEUP;
    assert(!select_page(&p,ev)&&p==HEALTH);
    free(f.pixels);
    return 0;
}
