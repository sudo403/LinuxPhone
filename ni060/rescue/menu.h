// SPDX-License-Identifier: GPL-2.0-only
#include <linux/fb.h>
#include <linux/input.h>
#include <stdint.h>
#include <stdbool.h>
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include "../../oriole-safe-a2/lab/display/frame.h"

// Commands are local only. Disabled rows carry a reason and have no opcode.
enum page { HEALTH, USB, RESTART, LOADER, OFF, BOOT, PREVIOUS, SAFE_MODE,
            STORAGE, UPDATE, ROLLBACK, BACKUP, STOCK, COUNT };
struct row { const char *label, *help; char command; };
static const struct row rows[COUNT] = {
    [HEALTH]   = {"SYSTEM DIAGNOSTICS", "WATCHING SIX TMU ZONES", 0},
    [USB]      = {"USB MAINTENANCE", "TELEMETRY ONLY / NO SHELL", 0},
    [RESTART]  = {"RESTART CURRENT SLOT", "RESTART WITHOUT CHANGES", 'R'},
    [LOADER]   = {"REBOOT BOOTLOADER", "REQUEST FASTBOOT MODE", 'B'},
    [OFF]      = {"POWER OFF", "REQUEST SHUTDOWN", 'P'},
    [BOOT]     = {"BOOT NURA", "OFF / NO VERIFIED ROOT", 0},
    [PREVIOUS] = {"BOOT PREVIOUS VERSION", "OFF / NO VERIFIED HISTORY", 0},
    [SAFE_MODE]= {"SAFE MODE", "OFF / NO VERIFIED ROOT", 0},
    [STORAGE]  = {"STORAGE DIAGNOSTICS", "OFF / NO UFS DRIVER", 0},
    [UPDATE]   = {"INSTALL UPDATE", "OFF / NO DISK ACCESS", 0},
    [ROLLBACK] = {"ROLLBACK UPDATE", "OFF / NO DISK ACCESS", 0},
    [BACKUP]   = {"BACKUP / RESTORE", "OFF / NO DISK ACCESS", 0},
    [STOCK]    = {"RESTORE STOCK ANDROID", "OFF / SEE HOST STOCK PLAN", 0}
};
struct view { enum page page; bool active, armed; };

static char select_page(struct view *v, struct input_event ev) {
    if (ev.type != EV_KEY || ev.value != 1) return 0;
    if (!v->active) {
        if (ev.code != KEY_POWER) return 0;
        v->active = true;
        return 'I';
    }
    if (ev.code == KEY_VOLUMEUP || ev.code == KEY_VOLUMEDOWN) {
        v->page = (v->page + (ev.code == KEY_VOLUMEUP ? COUNT-1 : 1)) % COUNT;
        v->armed = false;
    } else if (ev.code == KEY_POWER && rows[v->page].command) {
        if (v->armed) return rows[v->page].command;
        v->armed = true;
    }
    return 0;
}
static void paint(struct frame *f, struct sample s, int remaining, struct view v,
                  const char *usb, char slot) {
    char buf[48];
    box(f,0,0,f->w,f->h,PANEL);
    label(f,12,20,1,MINT,"NURA / NI-06.0");
    label(f,12,37,2,LIGHT,"RECOVERY");
    snprintf(buf,sizeof buf,"RAM BOOT OK / SLOT %c",slot);
    label(f,12,62,1,MUTED,buf);
    rect(f,12,78,156,1,RULE);
    const int first = (v.page/5)*5;
    for (int i=first; i<first+5 && i<COUNT; ++i) {
        bool selected=(int)v.page==i;
        int y=89+23*(i-first);
        rect(f,9,y,162,20,selected ? (i>=BOOT ? AMBER : MINT) : RULE);
        label(f,15,y+6,1,selected ? PANEL : (i>=BOOT ? MUTED : LIGHT),rows[i].label);
    }
    snprintf(buf,sizeof buf,"%02d/%02d",v.page+1,COUNT);
    label(f,134,20,1,MUTED,buf);
    label(f,12,214,1,v.armed || v.page>=BOOT ? AMBER : BLUE,
          v.armed ? "POWER AGAIN / VOL CANCEL" : rows[v.page].help);
    snprintf(buf,sizeof buf,"BATTERY   %d PCT  %d MV",s.bat,s.uv/1000);
    label(f,12,237,1,LIGHT,buf);
    snprintf(buf,sizeof buf,"CELL %d.%d C  SOC %d.%d C",s.temp/10,s.temp%10,s.peak/1000,s.peak/100%10);
    label(f,12,253,1,LIGHT,buf);
    label(f,12,269,1,LIGHT,usb);
    rect(f,12,285,156,1,RULE);
    label(f,12,296,1,MUTED,"UFS OFF / CRASH UNKNOWN");
    label(f,12,312,1,MUTED,"OS AND PREVIOUS UNKNOWN");
    if (v.active) {
        label(f,12,342,1,BLUE,"VOLUME MOVE / POWER OK");
        label(f,12,362,1,MINT,"INTERACTIVE / NO TIMER");
    } else {
        label(f,12,342,1,BLUE,"POWER FOR INTERACTIVE");
        snprintf(buf,sizeof buf,"AUTO RETURN IN %d S",remaining);
        label(f,12,362,1,LIGHT,buf);
        rect(f,12,380,(unsigned)remaining*156/30,2,MINT);
    }
}
#ifndef MENU_TEST
static char boot_slot(void) {
    FILE *fp=fopen("/proc/bootconfig","r");
    if (!fp) return '-';
    char linebuf[256],slot='-';
    while (fgets(linebuf,sizeof linebuf,fp)) {
        if (!strcmp(linebuf,"androidboot.slot_suffix = \"_a\"\n")) slot='A';
        if (!strcmp(linebuf,"androidboot.slot_suffix = \"_b\"\n")) slot='B';
    }
    fclose(fp);
    return slot;
}
static const char *usb_state(void) {
    char name[256],path[320],state[64];
    if (!line(G "/UDC",name,sizeof name) || !*name) return "USB / ACM UNBOUND";
    snprintf(path,sizeof path,"/sys/class/udc/%s/state",name);
    if (!line(path,state,sizeof state)) return "USB / STATE UNKNOWN";
    return !strcmp(state,"configured") ? "USB / ACM CONFIGURED" : "USB / NOT CONFIGURED";
}
static int buttons(void){
    for(int i=0;i<32;i++){
        char name[80]={0},dev[64];
        snprintf(dev,sizeof dev,"/dev/input/event%d",i);
        int fd=open(dev,O_RDONLY|O_CLOEXEC|O_NONBLOCK|O_NOFOLLOW);
        if(fd<0)continue;
        if(ioctl(fd,EVIOCGNAME(sizeof name-1),name)>0&&!strcmp(name,"gpio-keys"))
            return fd;
        close(fd);
    }
    return -1;
}
static void menu(int rx,int tx,long start) {
    struct frame f;
    int fb=-1,input=-1,driver,index;
    struct view v={0};
    struct sample s={0};
    char slot=boot_slot();
    long painted=-1000;
    int reported=-1;
    while (1) {
        long elapsed=now()-start;
        if (elapsed<0) _exit(1);
        if (fb<0) {
            fb=open_fb(&f,&driver,&index);
            if (fb<0||driver!=2) {
                if (fb>=0) close(fb);
                fb=-1;usleep(100000);continue;
            }
            f.pixels=calloc(1,f.bytes);
            if (!f.pixels) _exit(1);
        }
        if (input<0) input=buttons();
        while (read(rx,&s,sizeof s)==sizeof s) {}
        if (!safe(s)) {usleep(50000);continue;}
        struct input_event ev;
        // A command requires two distinct presses separated by a completed paint.
        ssize_t size = -1;
        if (input>=0 && reported>=0) {
            size=read(input,&ev,sizeof ev);
            if (!size || (size<0 && errno!=EAGAIN && errno!=EINTR)) _exit(1);
        }
        if (size==sizeof ev) {
            char cmd=select_page(&v,ev);
            if (cmd && write(tx,&cmd,1)!=1) _exit(1);
            // PID 1 checks display liveness while servicing input. Stay alive
            // until it has consumed the command from the nonblocking pipe.
            if (cmd && cmd!='I') for (;;) pause();
            painted=-1000;
        }
        if (elapsed-painted>=1000) {
            int left=elapsed<30000 ? 30-elapsed/1000 : 0;
            paint(&f,s,left,v,usb_state(),slot);
            if (!submit(fb,&f)) _exit(1);
            if (reported!=(int)v.page) {
                char code='a'+v.page;
                if (write(tx,&code,1)==1) reported=v.page;
            }
            painted=elapsed;
        }
        usleep(50000);
    }
}
#endif
