// SPDX-License-Identifier: GPL-2.0-only
#include <linux/fb.h>
#include <linux/input.h>
#include <stdint.h>
#include <stdbool.h>
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include "../../oriole-safe-a2/lab/display/frame.h"

enum page { HEALTH, RETURN, COUNT };
static void paint(struct frame *f, struct sample s, int remaining, enum page page) {
    char buf[32];
    box(f,0,0,f->w,f->h,PANEL);
    label(f,12,24,1,MINT,"NURA / NI-05.2");
    label(f,12,43,2,LIGHT,"RECOVERY");
    label(f,12,70,1,MUTED,"GS101   RAM ONLY   NO UFS");
    const char *rows[]={"SYSTEM DIAGNOSTICS","RETURN TO ANDROID"};
    for(int i=0;i<COUNT;i++){
        bool active=(int)page==i;
        rect(f,9,98+29*i,162,24,active?MINT:RULE);
        label(f,16,106+29*i,1,active?PANEL:LIGHT,rows[i]);
    }
    if(page==HEALTH){
        snprintf(buf,sizeof buf,"BATTERY   %d PCT  %d MV",s.bat,s.uv/1000);
        label(f,12,179,1,LIGHT,buf);
        snprintf(buf,sizeof buf,"CELL      %d.%d C",s.temp/10,s.temp%10);
        label(f,12,199,1,LIGHT,buf);
        snprintf(buf,sizeof buf,"SOC MAX   %d.%d C",s.peak/1000,s.peak/100%10);
        label(f,12,219,1,LIGHT,buf);
    } else {
        label(f,12,179,1,AMBER,"POWER TO RESTART");
        label(f,12,199,1,LIGHT,"VOLUME TO CANCEL");
    }
    rect(f,12,251,156,1,RULE);
    label(f,12,266,1,MUTED,"UFS OFF   NO A/B ROOT");
    label(f,12,282,1,MUTED,"ROLLBACK UNAVAILABLE");
    label(f,12,298,1,MUTED,"IMAGE CHECK ON HOST");
    label(f,12,334,1,BLUE,"VOLUME UP OR DOWN TO MOVE");
    snprintf(buf,sizeof buf,"AUTO RETURN IN %d S",remaining);
    label(f,12,362,1,LIGHT,buf);
    rect(f,12,380,(unsigned)remaining*156/30,2,MINT);
}
static bool select_page(enum page *p,struct input_event ev){
    if(ev.type!=EV_KEY||ev.value!=1)return false;
    if(ev.code==KEY_VOLUMEUP||ev.code==KEY_VOLUMEDOWN)*p=(*p+1)%COUNT;
    return ev.code==KEY_POWER && *p==RETURN;
}
#ifndef MENU_TEST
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
// An unresponsive KMS driver must never hold up PID 1 or ACM.
static void menu(int rx,int tx,long start){
    struct frame f;
    int fb=-1,input=-1,driver,index,shown=-1;
    enum page page=HEALTH;
    int reported=-1;
    struct sample s={0};
    while(1){
        long elapsed=now()-start;
        if(elapsed<0||elapsed>=30000)_exit(0);
        if(fb<0){
            fb=open_fb(&f,&driver,&index);
            if(fb<0||driver!=2){
                if(fb>=0)close(fb);
                fb=-1;usleep(100000);continue;
            }
            f.pixels=calloc(1,f.bytes);
            if(!f.pixels)_exit(1);
        }
        if(input<0)input=buttons();
        while(read(rx,&s,sizeof s)==sizeof s){}
        if(!safe(s)){usleep(50000);continue;}
        struct input_event ev;
        while(input>=0 && read(input,&ev,sizeof ev)==sizeof ev){
            if(select_page(&page,ev)){
                (void)write(tx,"R",1);
                _exit(0);
            }
            if(reported!=(int)page){
                if(write(tx,page==RETURN?"1":"0",1)==1)reported=page;
            }
            shown=-1;
        }
        int left=30-elapsed/1000;
        if(shown!=left){
            paint(&f,s,left,page);
            if(!submit(fb,&f))_exit(1);
            if(reported!=(int)page && write(tx,page==RETURN?"1":"0",1)==1)reported=page;
            shown=left;
        }
        usleep(50000);
    }
}
#endif
