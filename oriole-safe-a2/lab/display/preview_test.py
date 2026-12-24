"""Round-trip one rendered software thumbnail through the real C stream writer."""
from pathlib import Path
import os, tempfile, subprocess as sp, json, zlib
from lab.display.usb_summary import preview_image,RENDER

here=Path(__file__).resolve().parent
code=r'''
#include "screen.c"
#include "usb.c"
#include <assert.h>
static struct shared s;
static struct stream w;
static struct link_state u={.id="01234567-1234-4567-89ab-001122334455"};
static unsigned char pixels[1080*2400*4];
int main(void){
    struct frame f={1080,2400,4,4320,6,0,0,sizeof pixels,0,
                    {16,8,0},{8,8,0},{0,8,0},{24,8,0},pixels};
    s.deadline_ns=45*NS;
    s.heartbeat=1;
    s.fb_driver=2;
    render(&f,&s,11*NS,0);
    s.frame_token=(22ull<<40)|(2ull<<36)|crc32_rows(pixels,4320,2400,4320);
    preview(&s,&f,22);
    for(unsigned i=1;i<=10;i++){
        s.heartbeat=i;
        snprintf(s.hb[i-1],sizeof s.hb[0],"NURA " BUILD_ID " PID=1 beat=%u uptime_ms=%u remaining_ms=30000 screen=2 usb=0000000000 dead=000 kmsg=0\n",i,i*1000);
        do {assert(pump(&w,&s,&u,1,i*NS)==1);} while(w.pos<w.len);
    }
    assert(fwrite(pixels,1,sizeof pixels,stderr)==sizeof pixels);
}
'''
with tempfile.TemporaryDirectory() as td:
    binary=Path(td)/'sample'
    sp.run(['clang','-x','c','-std=gnu11','-D_GNU_SOURCE=1','-Wall','-Werror','-fsanitize=address,undefined',
            '-I',here,'-o',binary,'-'],input=code.encode(),check=True)
    q=sp.run([binary],capture_output=True,check=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0'})
    assert len(q.stderr)==1080*2400*4 and len(RENDER.findall(q.stdout))==10
    assert all(int(r[3],16)==zlib.crc32(q.stderr) for r in RENDER.findall(q.stdout))
    seq,pgm=preview_image(q.stdout)
    assert seq==22
    expected=bytes(255 if q.stderr[((y*6+3)*1080+(x*6+3))*4+1]>=128 else 0 for y in range(400) for x in range(180))
    assert pgm==b'P5\n180 400\n255\n'+expected
    p=Path(td)/'session'
    p.mkdir()
    with (p/'events.jsonl').open('w') as h:
        for i in range(0,len(q.stdout),137):
            print(json.dumps(dict(source='phone',text=q.stdout[i:i+137].decode())),file=h)
    out=sp.check_output(['python3',here/'usb_summary.py',td])
    assert b'GS101_DRM_ACTIVE observed' in out and b'FIRST_FRAME_DONE unknown' in out
    assert (Path(td)/'render.pgm').read_bytes()==pgm
    (Path(os.environ['V'])/'checks/software-preview.pgm').write_bytes(pgm)
    print('PASS synthetic GS101 render, all 10368000 bytes CRC32, 10 chunks, 137-byte transport cuts, 72000 samples')
