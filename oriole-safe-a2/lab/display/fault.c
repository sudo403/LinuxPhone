// TEST ONLY. Both faults occur after all normal timer guards.
#include "diag.h"
#include <signal.h>
#include <unistd.h>
void screen_worker(struct shared *s){s->screen=READY;raise(SIGKILL);}
void usb_worker(struct shared *s){s->usb[3]=WAITING;for(;;)pause();}
