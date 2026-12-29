// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
// Only PID 1 may restart. No disks, shell, remote input, sockets or module
// loader.
#include "../../oriole-safe-a2/lab/interactive/ni04/limits.h"
#include <linux/reboot.h>
#include <sys/syscall.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define CFG "/sys/kernel/config"
#define G CFG "/usb_gadget/rescue"
#define F G "/functions/acm.usb0"
#define FG "/sys/class/power_supply/max170xx_battery/"
#define SAFE (MS_NOEXEC | MS_NOSUID | MS_NODEV)
extern unsigned long verify_timer_guards(void);
extern void note(const char *);
struct sample {
  int bat, temp, peak, uv;
};
static int safe(struct sample s) {
  return s.bat >= 30 && s.bat <= 100 && s.temp >= 50 && s.temp < NI04_BAT &&
         s.peak >= 0 && s.peak < NI04_GUARD && s.uv >= 3450000 &&
         s.uv <= 4600000;
}
#ifndef UNIT
static long now(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t))
    return -1;
  return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
static int line(const char *p, char *s, size_t n) {
  FILE *f = fopen(p, "r");
  if (!f)
    return 0;
  int ok = fgets(s, n, f) != NULL && strchr(s, '\n') != NULL;
  fclose(f);
  if (ok)
    s[strcspn(s, "\n")] = 0;
  return ok;
}
static int number(const char *p) {
  char buf[48], *end;
  if (!line(p, buf, sizeof buf))
    return -1;
  long v = strtol(buf, &end, 10);
  return end != buf && !*end && v >= 0 && v < 10000000 ? (int)v : -1;
}
static struct sample read_health(void) {
  static const char *const zones[] = {"big-thermal",    "mid-thermal",
                                      "little-thermal", "g3d-thermal",
                                      "isp-thermal",    "tpu-thermal"};
  struct sample s = {number(FG "capacity"), number(FG "temp"), -1,
                     number(FG "voltage_now")};
  DIR *d = opendir("/sys/class/thermal");
  if (!d)
    return s;
  int mask = 0, peak = -1;
  struct dirent *e;
  while ((e = readdir(d))) {
    if (strncmp(e->d_name, "thermal_zone", 12))
      continue;
    char path[320], name[64];
    snprintf(path, sizeof path, "/sys/class/thermal/%s/type", e->d_name);
    if (!line(path, name, sizeof name))
      continue;
    for (int i = 0; i < 6; i++)
      if (!strcmp(name, zones[i])) {
        snprintf(path, sizeof path, "/sys/class/thermal/%s/temp", e->d_name);
        int temp = number(path);
        if (temp < 0 || (mask & (1 << i))) {
          closedir(d);
          return s;
        }
        mask |= 1 << i;
        if (temp > peak)
          peak = temp;
      }
  }
  closedir(d);
  if (mask == 63)
    s.peak = peak;
  return s;
}
static int put(const char *p, const char *val) {
  int fd = open(p, O_WRONLY | O_NOFOLLOW);
  if (fd < 0)
    return -1;
  int rc = write(fd, val, strlen(val)) == (ssize_t)strlen(val) ? 0 : -1;
  close(fd);
  return rc;
}
static int acm(void) {
  if (mount("none", CFG, "configfs", SAFE, NULL) || mkdir(G, 0700) ||
      put(G "/idVendor", "0x1d6b") || put(G "/idProduct", "0x0104") ||
      mkdir(G "/strings/0x409", 0700) ||
      put(G "/strings/0x409/manufacturer", "Oriole Linux lab") ||
      put(G "/strings/0x409/product", "RAM status only") ||
      mkdir(G "/configs/c.1", 0700) || mkdir(F, 0700) ||
      symlink(F, G "/configs/c.1/acm.usb0") || number(F "/port_num") != 0)
    return -1;
  for (int tries = 0; tries < 30; tries++) {
    DIR *d = opendir("/sys/class/udc");
    if (!d)
      return -1;
    struct dirent *e;
    char name[256] = {0};
    while ((e = readdir(d)))
      if (e->d_name[0] != '.') {
        if (*name) {
          closedir(d);
          return -1;
        }
        snprintf(name, sizeof name, "%s", e->d_name);
      }
    closedir(d);
    if (!*name) {
      usleep(100000);
      continue;
    }
    if (put(G "/UDC", name))
      return -1;
    return open("/dev/ttyGS0", O_WRONLY | O_NOCTTY | O_NONBLOCK | O_NOFOLLOW);
  }
  return -1;
}
// The only data crossing USB are fixed-format measurements. If the gadget
// blocks it cannot hold either the thermal loop or the parent's deadline.
// state 0: running, 1: timer, 2: menu, 3: health, 4: lost samples, 5: loader, 6: poweroff, 7: display lost
struct event60 { struct sample value; int page,changes,state,active; };

static void transmit(int pipefd) {
  int fd = acm();
  if (fd < 0) {
    note("RESCUE ACM unavailable\n");
    _exit(1);
  }
  struct event60 event;
  while (read(pipefd, &event, sizeof event) == sizeof event) {

    struct sample s=event.value;
    char b[128];
    int n = snprintf(b, sizeof b, "NURA60 RESCUE %d %d %d %d %d %d %d %d\n", s.bat, s.temp,
                     s.peak, s.uv,event.page,event.changes,event.state,event.active);
    if (n > 0 && n < (int)sizeof b)
      (void)write(fd, b, n);
  }
  _exit(0);
}
static void sense(int fd) {
  for (;;) {
    struct sample s = read_health();
    if (write(fd, &s, sizeof s) != sizeof s)
      _exit(1);
    usleep(250000);
  }
}
#ifdef LOCAL_MENU
#include "menu.h"
#endif
static int monitor(long start) {
  int a[2], b[2];
  if (pipe2(a, O_CLOEXEC | O_NONBLOCK) || pipe2(b, O_CLOEXEC))
    return 0;
  signal(SIGPIPE, SIG_IGN);
  pid_t reader = fork();
  if (!reader) {
    close(a[0]);
    close(b[0]);
    close(b[1]);
    sense(a[1]);
  }
  if (reader < 0)
    return 0;
  close(a[1]);
  pid_t usb = fork();
  if (!usb) {
    close(a[0]);
    close(b[1]);
    transmit(b[0]);
  }
  close(b[0]);
  if (fcntl(b[1], F_SETFL, O_NONBLOCK) < 0)
    return 0;
#ifdef LOCAL_MENU
  int ui[2], action[2];
  pid_t display = -1;
  if (!pipe2(ui, O_CLOEXEC | O_NONBLOCK) &&
      !pipe2(action, O_CLOEXEC | O_NONBLOCK)) {
    display = fork();
    if (!display) {
      close(a[0]); close(b[1]); close(ui[1]); close(action[0]);
      menu(ui[0], action[1], start);
      _exit(1);
    }
    close(ui[0]); close(action[1]);
  }
#endif
  struct event60 event = {.page=COUNT};
  int good = 0;
  long last = start;
  for (;;) {
    long t = now();
    if (t < start || t - last > 1500) {
      event.state=4;
      break;
    }
    if (!event.active && t - start >= 30000) {
      event.state=1;
      break;
    }
    struct sample s;
    ssize_t n = read(a[0], &s, sizeof s);
    if (n == sizeof s) {
      last = t;
      event.value=s;
      if (safe(s)) {
        good = 1;
#ifdef LOCAL_MENU
        if (display > 0) {
          char cmd;
          (void)write(ui[1], &s, sizeof s);
          for (int budget=8; budget>0 && read(action[0],&cmd,1)==1;--budget){
            if (cmd=='I') event.active=1;
            if (event.active && cmd=='R') {event.state=2;break;}
            if (event.active && cmd=='B') {event.state=5;break;}
            if (event.active && cmd=='P') {event.state=6;break;}
            if(cmd>='a' && cmd<'a'+COUNT){
              int page=cmd-'a';
              if(event.page!=COUNT && event.page!=page)event.changes++;
              event.page=page;
              (void)write(b[1],&event,sizeof event);
            }
          }
          if(event.state)break;
          // UI loss in interactive mode must not strand a headless unit.
          if(event.active && waitpid(display,NULL,WNOHANG)==display) {
            display=-1;
            event.state=7;
            break;
          }
        }
#endif
        (void)write(b[1], &event, sizeof event);
      } else if (good || s.peak >= NI04_GUARD || s.temp >= NI04_BAT ||
                 (s.bat >= 0 && s.bat < 30) || t - start >= 5000) {
        event.state=3;
        note("RESCUE health stop\n");
        break;
      }
    } else if (n >= 0 || (errno != EAGAIN && errno != EINTR))
      break;
    usleep(50000);
  }
  if(!event.state)event.state=4;
  (void)write(b[1],&event,sizeof event);
  if(event.state!=3 && event.state!=4)usleep(50000);
#ifdef LOCAL_MENU
  if (display > 0)
    kill(display, SIGKILL);
#endif
  kill(reader, SIGKILL);
  if (usb > 0)
    kill(usb, SIGKILL);
  return event.state;
}
int main(void) {
  if (getpid() != 1)
    return 1;
  long start = verify_timer_guards() / 1000000;
  note("RESCUE independent PID1\n");
  if (!mount("devtmpfs", "/dev", "devtmpfs", MS_NOEXEC | MS_NOSUID,
             "mode=0755"))
  {
    int state=monitor(start);
    if (state==6) reboot(RB_POWER_OFF);
    if (state==5)
      syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
              LINUX_REBOOT_CMD_RESTART2, "bootloader");
    if (state==5 || state==6) note("RESCUE exit failed, normal restart\n");
  }
  note("RESCUE RESTART\n");
  reboot(RB_AUTOBOOT);
  for (;;)
    pause();
}
#else
#include <assert.h>
int main(void) {
  struct sample s = {30, 370, 44000, 3800000};
  assert(safe(s));
  s.bat = 29;
  assert(!safe(s));
  s.bat = 98;
  s.temp = 420;
  assert(!safe(s));
  s.temp = 419;
  s.peak = 70000;
  assert(!safe(s));
  s.peak = -1;
  assert(!safe(s));
  s.peak = 69999;
  assert(safe(s));
  s.uv = -1;
  assert(!safe(s));
  puts("PASS rescue health");
  return 0;
}
#endif
