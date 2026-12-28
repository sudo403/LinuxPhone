// SPDX-License-Identifier: GPL-2.0-only
// Minimal command-complete fixture on a new PTY in the isolated QEMU guest.
// No path to a serial port, RF, firmware, pairing or owner address.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

static int receive(int fd, uint8_t *p, int size) {
    while (size > 0) {
        int n = read(fd,p,size);
        if(n<0 && errno==EINTR) continue;
        if(n<=0) return 0;
        size-=n;
        p+=n;
    }
    return 1;
}

static int reply(int master, uint16_t op) {
    uint8_t packet[260] = {4,0x0e,0,1,op&255,op>>8,0};
    uint8_t *data=packet+7;
    int len=0;
    switch(op) {
    case 0x1001: // version HCI and LMP 4.0
        len=8; data[0]=data[3]=6; data[4]=data[5]=255; break;
    case 0x1002: len=64; break;
    case 0x1003: len=8; data[4]=0x40; break; // dual-mode
    case 0x1005: len=7; data[0]=0xfb; data[1]=3; data[3]=8; break;
    case 0x1009: len=6; data[0]=1; data[5]=2; break;
    case 0x0c14: len=248; memcpy(data,"Nura virtual",12); break;
    case 0x0c23: len=3; break;
    case 0x0c25: len=2; break;
    case 0x0c38: len=1; data[0]=1; break;
    case 0x0c39: len=4; data[0]=1; data[1]=0x33; data[2]=0x8b; data[3]=0x9e; break;
    case 0x2002: len=3; data[0]=27; data[2]=4; break;
    case 0x2003: case 0x201c: len=8; break;
    case 0x200f: len=1; data[0]=4; break;
    case 0x0c01: case 0x0c03: case 0x0c05: case 0x0c13:
    case 0x0c16: case 0x0c18: case 0x0c1a: case 0x0c1c: case 0x0c24: case 0x0c2f:
    case 0x0c31: case 0x0c33: case 0x0c52: case 0x0c6d: case 0x2001: case 0x2010:
        break;
    default:
        packet[6]=1; // unknown command
        printf("H4 unsupported %04x\n",op);
    }
    packet[2]=4+len;
    return write(master,packet,7+len)==7+len;
}

int main(void) {
    char dt[64]={0};
    int fd=open("/sys/firmware/devicetree/base/compatible",O_RDONLY);
    if(fd<0 || read(fd,dt,sizeof dt-1)<=0 || strcmp(dt,"linux,dummy-virt"))return 1;
    close(fd);
    int master=posix_openpt(O_RDWR|O_NOCTTY);
    if(master<0 || grantpt(master) || unlockpt(master))return 2;
    char path[64];
    if(ptsname_r(master,path,sizeof path))return 3;
    int slave=open(path,O_RDWR|O_NOCTTY);
    struct termios t;
    if(slave<0 || tcgetattr(slave,&t))return 4;
    cfmakeraw(&t);
    int hci=15;
    if(tcsetattr(slave,TCSANOW,&t) || ioctl(slave,TIOCSETD,&hci) ||
       ioctl(slave,_IOW('U',200,int),0)) {perror("HCI UART");return 5;}
    setbuf(stdout,NULL);
    uint8_t cmd[259];
    while(receive(master,cmd,4)) {
        if(cmd[0]!=1 || !receive(master,cmd+4,cmd[3]))return 6;
        uint16_t op=cmd[1]|(cmd[2]<<8);
        if(!reply(master,op))return 7;
        if(op==0x1009)puts("H4 synthetic controller initialized");
    }
    return 0;
}
