/* QEMU ARM64 virt PID 1. This program has no other entry point or target. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <unistd.h>
#define RTC "/sys/class/rtc/rtc0/"
#define PM "/sys/power/"
#define STATS PM "suspend_stats/"
#define GUARD "ni052_qemu_pl031=once"
static int admitted;
static char data[8192];

static int get_text(const char *name)
{
    int fd = open(name, O_RDONLY|O_CLOEXEC);
    if (fd < 0) return -errno;
    int n = read(fd, data, sizeof data-1);
    int saved = errno;
    close(fd);
    if (n < 0) return -saved;
    data[n] = 0;
    return n;
}

static long number(const char *name)
{
    if (get_text(name)<=0) return -1;
    char *end;
    long n=strtol(data,&end,10);
    return end==data || (*end && *end!='\n') ? -1 : n;
}

static int put_text(const char *name, const char *text)
{
    if (!admitted) return -EPERM;
    int fd=open(name,O_WRONLY|O_CLOEXEC);
    if (fd<0) return -errno;
    ssize_t n=write(fd,text,strlen(text));
    int saved=errno;
    close(fd);
    return n<0 ? -saved : (n==(ssize_t)strlen(text) ? 0 : -EIO);
}

static void finish(const char *stage, int rc)
{
    printf("NI052PM %s %s %d\n", rc ? "STOP" : "PASS",stage,rc);
    if (rc && admitted) {
        printf("NI052PM counters success=%ld fail=%ld errno=%ld\n",
               number(STATS "success"),number(STATS "fail"),number(STATS "last_failed_errno"));
        if (get_text(STATS "last_failed_step")>1) printf("NI052PM last-step %s",data);
        if (get_text(STATS "last_failed_dev")>1) printf("NI052PM last-device %s",data);
    }
    fflush(stdout);
    reboot(RB_POWER_OFF);
    for (;;) pause();
}

static int rtc_irq(void)
{
    if (get_text("/proc/interrupts")<=0) return -1;
    for (char *line=strtok(data,"\n");line;line=strtok(NULL,"\n")) {
        if (strstr(line,"rtc-pl031")) return (int)strtol(line,NULL,10);
    }
    return -1;
}

int main(void)
{
    if (getpid()!=1) return 2;
    setbuf(stdout,NULL);
    if (mount("proc","/proc","proc",0,NULL) || mount("sysfs","/sys","sysfs",0,NULL))
        finish("mount",-errno);
    if (get_text("/sys/firmware/devicetree/base/compatible")<=0 || strcmp(data,"linux,dummy-virt"))
        finish("machine",-EXDEV);
    if (get_text("/proc/cmdline")<=0 || !strstr(data,GUARD))
        finish("guard",-EPERM);
    if (get_text(RTC "name")<=0 || !strstr(data,"pl031")) finish("rtc",-ENODEV);
    if (get_text(RTC "device/power/wakeup")<=0 || strcmp(data,"enabled\n"))
        finish("wakeup",-ENODEV);
    if (get_text(PM "state")<=0 || !strstr(data,"freeze")) finish("state",-ENOTSUP);
    if (get_text(PM "mem_sleep")<=0 || !strstr(data,"[s2idle]")) finish("sleep",-ENOTSUP);
    if (get_text(PM "pm_test")<=0 || !strstr(data,"[none]")) finish("pm-test",-ENOTSUP);
    int irq=rtc_irq();
    if (irq<=0 || get_text(RTC "wakealarm")!=0) finish("occupied",-EBUSY);
    admitted=1;
    printf("NI052PM preflight s2idle PL031 irq=%d\n",irq);
    long ok=number(STATS "success"), bad=number(STATS "fail"), count=number(PM "wakeup_count");
    if (ok || bad || count<0) finish("initial",-EINVAL);
    char text[32];
    snprintf(text,sizeof text,"%ld",count+1);
    if (put_text(PM "wakeup_count",text)!=-EINVAL || number(STATS "success")!=0)
        finish("stale",-EINVAL);
    puts("NI052PM stale count denied");
    long start=number(RTC "since_epoch");
    if (start<=0) finish("clock",-EIO);
    int rc=put_text(RTC "wakealarm","+5");
    if (rc) finish("arm",rc);
    long target=number(RTC "wakealarm");
    if (target<start+5 || target>start+6) finish("readback",-EIO);
    count=number(PM "wakeup_count");
    snprintf(text,sizeof text,"%ld",count);
    if (count<0 || put_text(PM "wakeup_count",text)) finish("race",-EAGAIN);
    printf("NI052PM enter requested=5 count=%ld\n",count);
    rc=put_text(PM "state","freeze");
    if (rc) finish("suspend",rc);
    long after=number(RTC "since_epoch"), cause=number(PM "pm_wakeup_irq");
    ok=number(STATS "success");
    bad=number(STATS "fail");
    printf("NI052PM resume seconds=%ld irq=%ld success=%ld fail=%ld\n",after-start,cause,ok,bad);
    if (cause!=irq || after<target || after>target+3 || ok!=1 || bad)
        finish("evidence",-EIO);
    if (get_text(RTC "wakealarm")!=0) finish("alarm-still-active",-EIO);
    finish("s2idle",0);
    return 0;
}
