"""Model sysfs link evidence and failure cases without opening host devices."""
from pathlib import Path
import os, subprocess as sp, tempfile

here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    code=(here/'usb.c').read_text()
    # Redirect every probe to local fixture paths. Refuse to include any
    # actual gadget, mount, tty or output implementation.
    code=code[:code.index("static int raw_output")]
    code=code[:code.index("static int put(")]+code[code.index("static int fail("):]
    code=code[:code.index("static int gadget(")]+code[code.index("static int find_udc("):]
    code=code[:code.index("static int bind_acm(")]+code[code.index("static void inspect_platform("):]
    code=code.replace('"/sys/','"./sys/').replace('"/proc/','"./proc/')
    code+=r"""
#include <assert.h>
static struct shared s;
int main(void){
    struct link_state u={0};
    snapshot(&s,&u);
    assert(!u.host_role && s.usb[1]==READY && s.usb[2]==READY && s.usb[3]==WAITING);
    assert(strstr(u.info,"devices_deferred unavailable"));
    assert(find_udc(&s,&u)<0 && s.usb[4]==WAITING);
    assert(!rename("pending","sys/class/udc/dwc3"));
    assert(!find_udc(&s,&u) && s.usb[4]==READY);
    assert(!connected(&s,&u) && s.usb[8]==UNKNOWN && s.usb[9]==UNKNOWN);
    assert(!rename("addressed","sys/class/udc/dwc3/state"));
    assert(!connected(&s,&u) && s.usb[8]==READY && s.usb[9]==WAITING);
    assert(!rename("configured","sys/class/udc/dwc3/state"));
    assert(connected(&s,&u) && s.usb[8]==READY && s.usb[9]==READY);
    assert(!rename("removed","sys/class/udc/dwc3/state"));
    assert(!connected(&s,&u) && s.usb[8]==WAITING && s.usb[9]==WAITING);
    assert(!rename("second","sys/class/udc/other"));
    assert(find_udc(&s,&u)<0 && s.usb[4]==FAILED && s.usb_error==ENOTUNIQ);
    assert(!rename("role","sys/class/usb_role/port/role"));
    snapshot(&s,&u);
    assert(u.host_role);
    puts("PASS sysfs fixture: bound vs pending, debugfs unavailable, late UDC, unknown/addressed/configured/detached, multiple UDC refused, host role detected.");
}
"""
    (d/'fixture.c').write_text(code)
    for node,compatible in [('phy','google,gs101-usb31drd-phy'),('wrapper','google,gs101-dwusb3'),('core','snps,dwc3')]:
        p=d/'sys/bus/platform/devices'/node
        (p/'of_node').mkdir(parents=True)
        (p/'of_node/compatible').write_bytes(compatible.encode()+b'\0')
        if node!='core':
            (p/'driver').symlink_to('testdriver')
    (d/'sys/class/udc').mkdir(parents=True)
    (d/'sys/class/usb_role/port').mkdir(parents=True)
    (d/'sys/class/usb_role/port/role').write_text('device\n')
    (d/'pending').mkdir()
    (d/'second').mkdir()
    for path,value in [('role','host'),('addressed','addressed'),('configured','configured'),('removed','not-attached')]:
        (d/path).write_text(value+'\n')
    sp.run(['clang','-O2','-std=c11','-Wall','-Wextra','-Werror','-I',here,
            '-fsanitize=address,undefined','fixture.c','-o','fixture'],cwd=d,check=True)
    sp.run(['./fixture'],cwd=d,check=True,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=0:halt_on_error=1','UBSAN_OPTIONS':'halt_on_error=1'})
