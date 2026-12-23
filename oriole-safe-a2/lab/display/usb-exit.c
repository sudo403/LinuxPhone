// QEMU fixture: the USB child exits before creating a gadget.
#include "diag.h"
#include <unistd.h>
void usb_worker(struct shared *s){
    (void)s;
    _exit(17);
}
