// SPDX-License-Identifier: GPL-2.0-only
#define UNIT
#define main health_test
#include "init.c"
#undef main
#define MENU_TEST
#include "menu.h"

int main(void) {
    struct frame f;
    struct fb_fix_screeninfo fix={.visual=FB_VISUAL_TRUECOLOR,.line_length=1080*4,.smem_len=1080*2400*4};
    struct fb_var_screeninfo screen={.xres=1080,.yres=2400,.xres_virtual=1080,.yres_virtual=2400,.bits_per_pixel=32,
       .red={16,8,0},.green={8,8,0},.blue={0,8,0}};
    assert(geometry(&f,&fix,&screen));
    f.pixels=calloc(1,f.bytes);
    assert(f.pixels);
    struct view v={0};
    struct input_event power={.type=EV_KEY,.value=1,.code=KEY_POWER};
    struct input_event down={.type=EV_KEY,.value=1,.code=KEY_VOLUMEDOWN};
    struct input_event up={.type=EV_KEY,.value=1,.code=KEY_VOLUMEUP};
    assert(!select_page(&v,down) && v.page==HEALTH && !v.active);
    assert(select_page(&v,power)=='I' && v.active);
    for (int i=0;i<COUNT;i++) {
        assert(i==(int)v.page && !v.armed);
        assert(strlen(rows[i].label)<=25 && strlen(rows[i].help)<=26);
        paint(&f,(struct sample){87,266,39250,4123000},0,v,"USB / ACM CONFIGURED",'A');
        if (!i) assert(fwrite(f.pixels,1,f.bytes,stdout)==f.bytes);
        assert(!select_page(&v,power));
        struct input_event repeat=power;
        repeat.value=2;
        assert(!select_page(&v,repeat));
        if (i>=BOOT || i<RESTART) {
            assert(!v.armed && !select_page(&v,power));
        } else {
            assert(v.armed && select_page(&v,power)=="RBP"[i-RESTART]);
        }
        assert(!select_page(&v,down));
    }
    assert(v.page==HEALTH && !select_page(&v,up) && v.page==STOCK);
    free(f.pixels);
    return 0;
}
