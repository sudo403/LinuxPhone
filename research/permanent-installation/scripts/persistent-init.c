/* QEMU virt only. Never referenced by handset init or boot images. */
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
static void ck(int n,const char*s){if(n<0){perror(s);sync();reboot(RB_POWER_OFF);for(;;)pause();}}
static void put(const char*p,const char*s){int f=open(p,O_CREAT|O_TRUNC|O_WRONLY,0600);ck(f,p);ck(write(f,s,strlen(s)),"write");ck(fsync(f),"fsync");close(f);}
static int has(const char*p,const char*s){char b[128]={0};int f=open(p,O_RDONLY);if(f<0)return 0;int n=read(f,b,127);close(f);return n>0&&!strcmp(b,s);}
static int run(char**args){pid_t p=fork();ck(p,"fork");if(!p){ck(chroot("/disk/tools"),"chroot");ck(chdir("/"),"chdir");execv(args[0],args);perror("exec");_exit(127);}int s;waitpid(p,&s,0);return WIFEXITED(s)?WEXITSTATUS(s):128;}
#define RUN(...) do {char*a[]={__VA_ARGS__,NULL};if(run(a)){puts("FAIL command");sync();reboot(RB_POWER_OFF);for(;;)pause();}}while(0)
int main(void){setbuf(stdout,NULL);mkdir("/dev",0755);mkdir("/proc",0755);mkdir("/disk",0755);ck(mount("devtmpfs","/dev","devtmpfs",0,NULL),"devtmpfs");ck(mount("proc","/proc","proc",0,NULL),"proc");for(int i=0;i<50&&access("/dev/vda1",F_OK);i++)usleep(100000);ck(mount("/dev/vda1","/disk","ext4",MS_NODEV,NULL),"ext4");
if(access("/disk/tools/target/usr/share/backgrounds/nura/nura-0.png",R_OK)){puts("FAIL wallpaper asset");goto end;}
if(!has("/disk/state","one\n")&&!has("/disk/state","two\n")){
put("/disk/document.txt","Nura persistent document\n");put("/disk/settings.ini","theme=dark\nwallpaper=file:///usr/share/backgrounds/nura/nura-0.png\n");
RUN("/sbin/apk","--root","/target","--initdb","--no-network","add","/packages/musl.apk","/packages/tree.apk");
RUN("/usr/bin/busybox","chroot","/target","/usr/bin/tree","--version");put("/disk/state","one\n");sync();puts("PERSIST BOOT1 PASS file wallpaper-URI settings signed-apk dependency program");
}else if(has("/disk/state","one\n")){
if(!has("/disk/document.txt","Nura persistent document\n")||!has("/disk/settings.ini","theme=dark\nwallpaper=file:///usr/share/backgrounds/nura/nura-0.png\n")){puts("FAIL persistence");goto end;}
RUN("/usr/bin/busybox","chroot","/target","/usr/bin/tree","--version");
put("/disk/root-A","generation=1\n");put("/disk/root-B","generation=2\n");put("/disk/current.new","B\n");ck(rename("/disk/current.new","/disk/current"),"rename");int d=open("/disk",O_DIRECTORY);ck(fsync(d),"dirsync");close(d);put("/disk/state","two\n");sync();puts("PERSIST BOOT2 CRASH_READY updated-B previous-A saved");for(;;)pause();
}else{
if(!has("/disk/current","B\n")||!has("/disk/root-A","generation=1\n")||!has("/disk/root-B","generation=2\n")||!has("/disk/settings.ini","theme=dark\nwallpaper=file:///usr/share/backgrounds/nura/nura-0.png\n")){puts("FAIL crash recovery");goto end;}
RUN("/usr/bin/busybox","chroot","/target","/usr/bin/tree","--version");
RUN("/sbin/apk","--root","/target","--no-network","del","tree");
put("/disk/current","A\n");sync();puts("PERSIST BOOT3 PASS crash replay package persisted removed fallback-A wallpaper-URI settings preserved");
}end:sync();ck(umount("/disk"),"umount");reboot(RB_POWER_OFF);for(;;)pause();}
