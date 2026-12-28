"""Share the exact tested fbdev backend. Rasterize Adwaita Sans into a private atlas."""
from pathlib import Path
from PIL import ImageFont
import hashlib
src=Path(__file__).resolve().parent
def prepare(dest):
    screen=(src.parent/'display/screen.c').read_text()
    frame=(src.parent/'display/frame.h').read_text()
    backend=(screen[:screen.index('#include "frame.h"')]+frame[frame.index('#define MAX_BYTES'):frame.index('static void box')]+
             frame[frame.index('static int char_dev'):]+screen[screen.index('static void drm_inventory'):screen.index('static void preview')])
    worker=screen[screen.index('void screen_worker'):]
    worker=worker.replace('uint64_t first=0','uint64_t first=0').replace('if (previous!=driver) first=now;', 'if (!first) first=now;')
    worker=worker.replace('render(&frame,s,now,first);','if (!draw(&frame,s,now)){s->screen_error=EINVAL;close(fd);break;}')
    worker=worker.replace('if (now-first>=5*NS) preview(s,&frame,seq);','present(s,now,seq);')
    worker=worker.replace('next=now+NS/2;', '''s->l.gui=mono_ns();
        if (previous==0 && now>s->start_ns+12*SEC) request(&s->l,GUI);
        next=now+interval(s);''')
    worker=worker.replace('uint64_t first=0,next','uint64_t next').replace('if (!first) first=now;', '')
    worker=worker[:worker.index("        struct timespec delay=")]+"        wait_frame(s,next);\n"+worker[worker.index("    }\n    free(buf);"):]
    worker=worker.replace('s->screen=READY;', 'if(s->screen_error) s->l.g.last_errno=s->screen_error; s->screen_error=0; s->screen=READY;')
    worker=worker.replace("previous==0 && now", "previous==0 && !s->handoff && now")
    backend=backend.replace('struct drm_mode_card_res r={0};', """char name[32]={0};
        struct drm_version ver={.name_len=sizeof(name)-1,.name=name};
        if (!ioctl(fd,DRM_IOCTL_VERSION,&ver) && !strcmp(name,"panfrost")) {
            close(fd);
            continue;
        }
        struct drm_mode_card_res r={0};""")
    (dest/'backend.h').write_text(backend)
    (dest/'worker.h').write_text(worker)
    font=Path('/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf')
    assert hashlib.sha256(font.read_bytes()).hexdigest()=='8381c33b9a44f066f2b99dba3d416a2342891e28c956a35dfd8d16ee2987e6d4'
    data=bytearray()
    with (dest/'atlas.h').open('w') as out:
        print('extern const unsigned char atlas[];\nstatic const struct glyph {int ch,off,w,h,x,y,adv;} glyphs[][256]={',file=out)
        for size,weight in [(31,520),(38,500),(45,590),(58,620),(80,600),(145,550)]:
            f=ImageFont.truetype(font,size)
            f.set_variation_by_axes([22,weight])
            print('{',file=out)
            for c in [*range(32,127),*range(1040,1104),1025,1105,176,183,8230,8212,8594,8592,8722,215,177,178]:
                if size>=80 and chr(c) not in '0123456789:.% -':continue
                mask,(x,y)=f.getmask2(chr(c),mode='L',anchor='ls')
                print('{%d,%d,%d,%d,%d,%d,%d},'%(c,len(data),*mask.size,x,y,round(f.getlength(chr(c)))),file=out)
                data.extend(bytes(mask))
            print('},',file=out)
        print('};',file=out)
        assert len(data)<=1024*1024
        print('#define ATLAS_BYTES',len(data),file=out)
    (dest/'atlas.bin').write_bytes(data)
    (dest/'atlas.S').write_text('.section .rodata\n.global atlas\natlas:\n.incbin "'+str(dest/'atlas.bin')+'"\n.section .note.GNU-stack,"",%progbits\n')
