// Diskless virt only. Keep ui.c, supervisor.c, gate31() and the actual restart syscall.
#include "live31.h"
extern void note(const char *);
void input_worker(struct shared *s) {
    for (;;) { s->l.input=mono_ns(); usleep(50000); }
}
void power_worker(struct shared *s) {
    s->l.temp=282; s->l.battery=92; s->l.peak=38000; s->l.avail=700000;
    for(int i=0;i<6;i++) s->l.zone[i]=38000;
    s->l.limited=0;
    for (;;) { s->l.sensors=mono_ns(); usleep(50000); }
}
void usb_worker(struct shared *s) {
    (void)s;
    for (;;) pause();  // no USB progress or host ACK
}
void receive03(struct shared *s) {
    int oops=0, panic=0;
    FILE *f=fopen("/proc/sys/kernel/panic_on_oops","r");
    if(f) { if(fscanf(f,"%d",&oops)!=1) oops=0; fclose(f); }
    f=fopen("/proc/sys/kernel/panic","r");
    if(f) { if(fscanf(f,"%d",&panic)!=1) panic=0; fclose(f); }
    if(oops==1 && panic==5) note("VM kernel panic_on_oops=1 panic=5\n");
    s->received31=168u<<20;
    while(!s->l.sensors) usleep(1000);
    while(!s->l.reason) usleep(1000);
    if(s->l.reason==GUI && !s->handoff && gate31(s,RX31)<0 && s->fault31) {
        note(s->events31[s->fault31-1].text);
        note("\n");
    }
    for (;;) pause();  // even a stuck receiver cannot delay restart
}
