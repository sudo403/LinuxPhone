// QEMU only. Same supervisor. Force an exit, a blocked GUI, then request return.
#include "diag.h"
#include <signal.h>
#include <unistd.h>
void screen_worker(struct shared *s){
    if(!s->l.respawns)raise(SIGKILL);
    if(s->l.respawns==1)for(;;)pause();
    s->screen=READY;s->l.gui=mono_ns();
    sleep(2);request(&s->l,CONFIRM);
}
